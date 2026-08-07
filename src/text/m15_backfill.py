"""M15 one-year historical backfill control-plane helpers.

The module is intentionally narrow: it reuses the frozen MBN list/article
parsers and rule-v4 extractor, writes only the M15 output zones, and never
touches M7--M14 artifacts or the immutable frontend release.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from src.collection.mbn_article_collector import collect_article
from src.collection.mbn_index_collector import (
    INDEX_COLLECTION_VERSION,
    collect_section_index,
)
from src.io.hashing import sha256_file
from src.parsing.mbn_article_parser import (
    parse_article,
    result_to_author_record,
    result_to_block_records,
    result_to_body_record,
)
from src.parsing.mbn_index_parser import (
    INDEX_PARSER_VERSION,
    extract_bracket_label,
    survey_articles_to_index_records,
)
from src.text.culture_key_rules_v4 import extract_candidates_for_article
from src.validation.autopilot_resume import atomic_json, atomic_parquet


RUN_ID = "run_20260808_m15_backfill_1y"
PERIOD_START = "2025-08-08T00:00:00+09:00"
PERIOD_END = "2025-12-31T23:59:59+09:00"
SECTIONS = ("life", "culture")
PARSER_VERSION = "mbn_article_parser@1"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False, suffix=".tmp") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
        temp = handle.name
    os.replace(temp, path)


def _write_json(path: Path, value: Any) -> None:
    _atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2, default=str))


def _baseline_tables(repo_root: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    indexes: list[pd.DataFrame] = []
    labels: list[pd.DataFrame] = []
    bodies: list[pd.DataFrame] = []
    blocks: list[pd.DataFrame] = []
    authors: list[pd.DataFrame] = []
    for section in SECTIONS:
        root = repo_root / "data/20_processed/mbn" / section
        indexes.append(pd.read_parquet(root / "article_index.parquet"))
        labels.append(pd.read_parquet(root / "title_labels.parquet"))
        bodies.append(pd.read_parquet(root / "article_body.parquet"))
        blocks.append(pd.read_parquet(root / "article_body_block.parquet"))
        authors.append(pd.read_parquet(root / "article_authors.parquet"))
    return tuple(pd.concat(items, ignore_index=True) for items in (indexes, labels, bodies, blocks, authors))  # type: ignore[return-value]


def _normalize_labels(index: pd.DataFrame, repo_root: Path) -> pd.DataFrame:
    cfg = yaml.safe_load((repo_root / "config/label_normalization.yaml").read_text(encoding="utf-8"))
    aliases = cfg["aliases"]
    excluded = set(cfg["excluded_editorial_labels"])
    rows: list[dict[str, Any]] = []
    for row in index.itertuples(index=False):
        token = extract_bracket_label(str(row.rawTitle))
        if token is None:
            continue
        rows.append(
            {
                "articleId": str(row.articleId),
                "rawBracketToken": token,
                "normalizedBracketToken": aliases.get(token, token),
                "normalizationMethod": "alias" if token in aliases else "identity",
                "normalizationVersion": cfg["version"],
                "isExcludedEditorialLabel": token in excluded,
                "extractionMethod": "regex_leading_bracket",
                "extractionVersion": INDEX_PARSER_VERSION,
            }
        )
    output = pd.DataFrame(rows)
    if output.articleId.duplicated().any():
        raise RuntimeError("M15_IDENTITY_CORRUPTION: duplicate article label identity")
    return output


def _parse_cached_article(article_id: str, html_path: Path, repo_root: Path, collected_at: str) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    raw_html = html_path.read_text(encoding="utf-8")
    result = parse_article(raw_html)
    raw_sha = sha256_file(html_path)
    return (
        result_to_body_record(article_id, result, str(html_path.relative_to(repo_root)), raw_sha, collected_at),
        result_to_block_records(article_id, result),
        result_to_author_record(article_id, result),
    )


def _manifest_entries(repo_root: Path, roots: list[Path]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.name == "artifact_manifest.json":
                continue
            row: dict[str, Any] = {
                "path": str(path.relative_to(repo_root)),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
            if path.suffix == ".parquet":
                row["rows"] = len(pd.read_parquet(path))
            entries.append(row)
    return entries


def build_backfill(repo_root: Path) -> dict[str, Any]:
    """Collect, parse, combine, and rule-extract M15 inputs atomically by table.

    This is deliberately the frozen-V1 *pre-LLM* portion.  Later LLM
    verification and provider resolution need independent verifier checkpoints
    and are not synthesized here.
    """
    raw_root = repo_root / "data/10_raw/mbn/backfill_20250808_20251231"
    corpus_root = repo_root / "data/20_corpus/mbn/one_year_v1"
    quality_root = repo_root / "data/80_quality/mbn/m15" / RUN_ID
    for directory in (raw_root / "index", raw_root / "articles", corpus_root, quality_root):
        directory.mkdir(parents=True, exist_ok=True)
    collected_at = _now()
    stage = {"runId": RUN_ID, "stage": "STARTED", "generatedAt": collected_at, "periodStart": PERIOD_START, "periodEnd": PERIOD_END}
    _write_json(quality_root / "run_state.json", stage)

    new_index_frames: list[pd.DataFrame] = []
    index_attempt_frames: list[pd.DataFrame] = []
    for section in SECTIONS:
        survey_path = raw_root / "index" / f"mbn_{section}_backfill.source.json"
        if survey_path.exists():
            survey = json.loads(survey_path.read_text(encoding="utf-8"))
        else:
            articles, pages, attempts = collect_section_index(section, period_start=PERIOD_START, period_end=PERIOD_END)
            page_dir = raw_root / "index" / section
            page_dir.mkdir(parents=True, exist_ok=True)
            page_records: list[dict[str, Any]] = []
            for page in pages:
                saved = {key: value for key, value in page.items() if key != "html"}
                html = page.get("html")
                if html is not None:
                    html_path = page_dir / f"page_{int(page['pageNo']):03d}.html"
                    _atomic_text(html_path, str(html))
                    saved["rawHtmlPath"] = str(html_path.relative_to(repo_root))
                    saved["rawSha256"] = sha256_file(html_path)
                page_records.append(saved)
            survey = {
                "period": {"start": PERIOD_START, "end": PERIOD_END},
                "section": section,
                "collectionVersion": INDEX_COLLECTION_VERSION,
                "total_articles": len(articles),
                "labeled_count": sum(1 for row in articles if row["label"]),
                "unlabeled_count": sum(1 for row in articles if not row["label"]),
                "articles": articles,
                "pages": page_records,
            }
            _write_json(survey_path, survey)
            atomic_parquet(pd.DataFrame(attempts), quality_root / f"{section}_index_fetch_attempts.parquet")
        source_sha = sha256_file(survey_path)
        records = survey_articles_to_index_records(survey, source="mbn", section=section, collected_at=collected_at, raw_sha256=source_sha)
        frame = pd.DataFrame(records)
        if frame.articleId.duplicated().any():
            raise RuntimeError(f"M15_IDENTITY_CORRUPTION: duplicate {section} source article identity")
        new_index_frames.append(frame)
        _write_json(quality_root / f"{section}_index_checkpoint.json", {"section": section, "sourceSurvey": str(survey_path.relative_to(repo_root)), "sourceSha256": source_sha, "rows": len(frame)})

    new_index = pd.concat(new_index_frames, ignore_index=True)
    if new_index.articleId.duplicated().any():
        raise RuntimeError("M15_IDENTITY_CORRUPTION: duplicate backfill article identity across approved sections")
    atomic_parquet(new_index, corpus_root / "backfill_article_index.parquet")
    new_labels = _normalize_labels(new_index, repo_root)
    atomic_parquet(new_labels, corpus_root / "backfill_title_labels.parquet")
    eligible_new = new_index.merge(new_labels.loc[~new_labels.isExcludedEditorialLabel, ["articleId", "normalizedBracketToken"]], on="articleId", how="inner")
    atomic_parquet(eligible_new, corpus_root / "backfill_eligible_articles.parquet")

    body_rows: list[dict[str, Any]] = []
    block_rows: list[dict[str, Any]] = []
    author_rows: list[dict[str, Any]] = []
    attempt_rows: list[dict[str, Any]] = []
    for row in eligible_new.sort_values("articleId").itertuples(index=False):
        article_id = str(row.articleId)
        html_dir = raw_root / "articles" / str(row.section)
        html_dir.mkdir(parents=True, exist_ok=True)
        html_path = html_dir / f"{article_id}.html"
        if html_path.exists():
            body, blocks, author = _parse_cached_article(article_id, html_path, repo_root, collected_at)
        else:
            result = collect_article(article_id, str(row.url), raw_html_dir=html_dir, repo_root=repo_root, collected_at=collected_at)
            attempt_rows.extend([{**attempt, "section": row.section} for attempt in result["attempts"]])
            if not result["ok"]:
                body = {"articleId": article_id, "rawHtmlPath": None, "rawBody": "", "cleanBody": "", "bodyLength": 0, "paragraphCount": 0, "language": "ko", "bodySha256": None, "parserVersion": PARSER_VERSION, "parseStatus": "fetch_failed", "collectedAt": collected_at}
                blocks, author = [], {"articleId": article_id, "authorRaw": None, "authorName": None, "authorEmail": None, "authorParseMethod": "not_found", "authorParseStatus": "not_found"}
            else:
                body, blocks, author = result["body_record"], result["block_records"], result["author_record"]
        body_rows.append(body)
        block_rows.extend(blocks)
        author_rows.append(author)
    new_body = pd.DataFrame(body_rows)
    new_blocks = pd.DataFrame(block_rows)
    new_authors = pd.DataFrame(author_rows)
    if new_body.articleId.duplicated().any() or (len(new_blocks) and new_blocks.duplicated(["articleId", "blockIndex"]).any()):
        raise RuntimeError("M15_IDENTITY_CORRUPTION: duplicate backfill body/block identity")
    atomic_parquet(new_body, corpus_root / "backfill_article_body.parquet")
    atomic_parquet(new_blocks, corpus_root / "backfill_article_body_block.parquet")
    atomic_parquet(new_authors, corpus_root / "backfill_article_authors.parquet")
    atomic_parquet(pd.DataFrame(attempt_rows), quality_root / "backfill_body_fetch_attempts.parquet")

    base_index, base_labels, base_body, base_blocks, base_authors = _baseline_tables(repo_root)
    combined_index = pd.concat([base_index, new_index], ignore_index=True)
    combined_labels = pd.concat([base_labels, new_labels], ignore_index=True)
    combined_body = pd.concat([base_body, new_body], ignore_index=True)
    combined_blocks = pd.concat([base_blocks, new_blocks], ignore_index=True)
    combined_authors = pd.concat([base_authors, new_authors], ignore_index=True)
    for name, frame, pk in (("article", combined_index, ["articleId"]), ("labels", combined_labels, ["articleId"]), ("body", combined_body, ["articleId"]), ("blocks", combined_blocks, ["articleId", "blockIndex"])):
        frame["articleId"] = frame.articleId.astype(str)
        if frame.duplicated(pk).any():
            raise RuntimeError(f"M15_IDENTITY_CORRUPTION: duplicate combined {name} identity")
    eligible = combined_index.merge(combined_labels.loc[~combined_labels.isExcludedEditorialLabel, ["articleId", "normalizedBracketToken"]], on="articleId", how="inner")
    eligible = eligible.merge(combined_body.loc[combined_body.parseStatus.eq("ok"), ["articleId", "cleanBody", "bodySha256", "parseStatus"]], on="articleId", how="inner")
    eligible_ids = set(eligible.articleId)
    eligible_blocks = combined_blocks[combined_blocks.articleId.astype(str).isin(eligible_ids)].copy()
    if eligible.articleId.duplicated().any() or eligible_blocks.duplicated(["articleId", "blockIndex"]).any():
        raise RuntimeError("M15_IDENTITY_CORRUPTION: invalid eligible article/block grain")
    for name, frame in (("one_year_article_index", combined_index), ("one_year_title_labels", combined_labels), ("one_year_article_body", combined_body), ("one_year_article_body_block", combined_blocks), ("one_year_article_authors", combined_authors), ("one_year_eligible_articles", eligible), ("one_year_eligible_article_body_block", eligible_blocks)):
        atomic_parquet(frame, corpus_root / f"{name}.parquet")

    mentions: list[dict[str, Any]] = []
    label_by_id = eligible.set_index("articleId").normalizedBracketToken.to_dict()
    for article_id, group in eligible_blocks.groupby(eligible_blocks.articleId.astype(str), sort=True):
        input_blocks = group[["articleId", "blockIndex", "blockType", "cleanText"]].to_dict("records")
        for candidate in extract_candidates_for_article(input_blocks, label_by_id.get(str(article_id)), repo_root):
            candidate["mentionId"] = f"m15_mention_{len(mentions)+1:07d}"
            candidate["normalizedMention"] = str(candidate["mention"]).strip()
            candidate["confidence"] = float(candidate["cultureKeyScore"])
            mentions.append(candidate)
    mention_frame = pd.DataFrame(mentions)
    if len(mention_frame) and mention_frame.mentionId.duplicated().any():
        raise RuntimeError("M15_IDENTITY_CORRUPTION: duplicate mention identity")
    atomic_parquet(mention_frame, corpus_root / "culture_entity_mentions_v1.parquet")

    quality = {
        "runId": RUN_ID,
        "status": "M15_PRE_LLM_BACKFILL_COMPLETE",
        "periodStart": PERIOD_START,
        "periodEnd": PERIOD_END,
        "existingIndexCount": len(base_index),
        "backfillIndexCount": len(new_index),
        "combinedIndexCount": len(combined_index),
        "existingEligibleCount": 461,
        "backfillEligibleCount": len(eligible_new),
        "combinedEligibleCount": len(eligible),
        "backfillBodyParseStatus": new_body.parseStatus.value_counts(dropna=False).to_dict(),
        "combinedBodyParseStatus": combined_body.parseStatus.value_counts(dropna=False).to_dict(),
        "candidateMentionCount": len(mention_frame),
        "mappableCandidateCount": int(mention_frame.keyType.isin(["PLACE_POI", "VENUE", "EVENT"]).sum()) if len(mention_frame) else 0,
        "parserVersion": PARSER_VERSION,
        "indexParserVersion": INDEX_PARSER_VERSION,
        "entityPipelineVersion": "culture_key_rules_v4_context_gate_score_rebalance@1",
        "llmVerificationStatus": "PENDING_INDEPENDENT_CHECKPOINTS",
        "providerResolutionStatus": "NOT_STARTED",
        "generatedAt": _now(),
    }
    atomic_json(quality_root / "m15_quality_report.json", quality)
    corpus_manifest = {
        "runId": RUN_ID,
        "periodStart": PERIOD_START,
        "periodEnd": PERIOD_END,
        "sourceSections": list(SECTIONS),
        "existingArticleCount": len(base_index),
        "backfillArticleCount": len(new_index),
        "combinedArticleCount": len(combined_index),
        "existingEligibleCount": 461,
        "backfillEligibleCount": len(eligible_new),
        "combinedEligibleCount": len(eligible),
        "parserVersion": PARSER_VERSION,
        "entityPipelineVersion": "culture_key_rules_v4_context_gate_score_rebalance@1",
        "llmVerificationVersion": "PENDING_INDEPENDENT_CHECKPOINTS",
        "geoResolutionVersion": "PENDING_VERIFIED_QUERY_QUEUE",
        "embeddingModel": "BGE-M3 (frozen baseline; incremental encoding pending)",
        "semanticRecipe": "BODY_ONLY (frozen baseline; graph replay pending)",
        "generatedAt": _now(),
    }
    atomic_json(corpus_root / "one_year_corpus_manifest.json", corpus_manifest)
    _write_json(quality_root / "run_state.json", {"runId": RUN_ID, "stage": "PRE_LLM_COMPLETE", "generatedAt": _now(), "qualityReport": str((quality_root / "m15_quality_report.json").relative_to(repo_root))})
    # The terminal checkpoint is itself inventory material, so freeze it before
    # calculating the M15 artifact manifest rather than mutating it afterward.
    entries = _manifest_entries(repo_root, [raw_root, corpus_root, quality_root])
    atomic_json(quality_root / "artifact_manifest.json", {"runId": RUN_ID, "generatedAt": _now(), "files": entries})
    return {"rawRoot": raw_root, "corpusRoot": corpus_root, "qualityRoot": quality_root, "quality": quality, "manifest": corpus_manifest}
