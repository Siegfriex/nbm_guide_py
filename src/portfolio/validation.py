"""immutable frontend release의 bytes, SHA-256, PK/FK와 좌표를 검증한다."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

from .io import load_json


FORBIDDEN_RELEASE_KEYS = {
    "rawbody",
    "cleanbody",
    "bodyblocks",
    "rawhtml",
    "providerrawresponse",
    "embeddingvector",
    "apikey",
    "servicekey",
    "authorization",
    "credential",
    "prompt",
}


def inspect_release_value(value: object, path: str, findings: list[tuple[str, str]]) -> None:
    """공개 release JSON에 금지 필드나 전체 vector 형태가 없는지 재귀 검사한다."""
    if isinstance(value, dict):
        for key, child in value.items():
            if key.lower() in FORBIDDEN_RELEASE_KEYS:
                findings.append((path, f"forbidden_release_key:{key}"))
            inspect_release_value(child, path, findings)
    elif isinstance(value, list):
        if len(value) >= 128 and all(isinstance(item, (int, float)) for item in value):
            findings.append((path, "full_numeric_vector"))
        for child in value:
            inspect_release_value(child, path, findings)


def sha256_file(path: Path) -> str:
    """파일의 SHA-256을 chunk 단위로 계산한다."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def payload_rows(path: Path) -> int:
    """frontend JSON의 canonical top-level array row 수를 계산한다."""
    payload = load_json(path)
    if path.name == "quality_report.json":
        return 1
    key_by_file = {
        "articles.json": "articles",
        "places.json": "places",
        "stories.json": "stories",
        "recommendations.json": "recommendations",
        "related_articles.json": "relatedArticles",
        "taxonomy.json": "categories",
    }
    key = key_by_file[path.name]
    return len(payload[key])


def _duplicates(values: list[str]) -> int:
    return len(values) - len(set(values))


def validate_release(release_dir: Path) -> dict[str, Any]:
    """공개 release를 수정하지 않고 구조·무결성 검사를 수행한다."""
    manifest = load_json(release_dir / "manifest.json")
    file_checks = []
    for item in manifest["files"]:
        path = release_dir / item["path"]
        file_checks.append(
            {
                "path": item["path"],
                "exists": path.is_file(),
                "bytesMatch": path.is_file() and path.stat().st_size == item["bytes"],
                "sha256Match": path.is_file() and sha256_file(path) == item["sha256"],
                "rowsMatch": path.is_file() and payload_rows(path) == item["rows"],
            }
        )

    articles = load_json(release_dir / "articles.json")["articles"]
    places = load_json(release_dir / "places.json")["places"]
    stories = load_json(release_dir / "stories.json")["stories"]
    recommendations = load_json(release_dir / "recommendations.json")["recommendations"]
    related = load_json(release_dir / "related_articles.json")["relatedArticles"]

    article_ids = {str(row["articleId"]) for row in articles}
    place_ids = {str(row["placeId"]) for row in places}
    story_ids = {str(row["storyId"]) for row in stories}
    projected = {
        "article": article_ids,
        "place": place_ids,
        "story": story_ids,
    }

    broken_fk = 0
    for article in articles:
        broken_fk += sum(str(value) not in place_ids for value in article.get("linkedPlaceIds", []))
    for rec in recommendations:
        broken_fk += int(str(rec["contextId"]) not in projected.get(rec["contextType"], set()))
        broken_fk += int(str(rec["targetId"]) not in projected.get(rec["targetType"], set()))
    for rel in related:
        broken_fk += int(str(rel["contextArticleId"]) not in article_ids)
        broken_fk += int(str(rel["relatedArticleId"]) not in article_ids)

    invalid_coordinates = sum(
        not (
            math.isfinite(float(row["coordinates"]["lat"]))
            and math.isfinite(float(row["coordinates"]["lng"]))
            and -90 <= float(row["coordinates"]["lat"]) <= 90
            and -180 <= float(row["coordinates"]["lng"]) <= 180
        )
        for row in places
    )
    missing_why = sum(
        not str(row.get("localeContent", {}).get("ko", {}).get("whyItMatters", "")).strip()
        for row in places
    )
    duplicate_ids = (
        _duplicates([str(row["articleId"]) for row in articles])
        + _duplicates([str(row["placeId"]) for row in places])
        + _duplicates([str(row["recommendationId"]) for row in recommendations])
        + _duplicates([str(row["sourceRecommendationId"]) for row in related])
    )
    failures = [
        check["path"]
        for check in file_checks
        if not all(check[key] for key in ("exists", "bytesMatch", "sha256Match", "rowsMatch"))
    ]
    return {
        "releaseId": manifest["releaseId"],
        "recordCounts": manifest["recordCounts"],
        "fileChecks": file_checks,
        "duplicateIds": duplicate_ids,
        "brokenFK": broken_fk,
        "invalidCoordinates": invalid_coordinates,
        "missingWhyItMatters": missing_why,
        "manifestFileFailures": failures,
        "pass": not failures
        and duplicate_ids == 0
        and broken_fk == 0
        and invalid_coordinates == 0
        and missing_why == 0,
    }
