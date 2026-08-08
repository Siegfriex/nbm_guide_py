#!/usr/bin/env python3
"""공개 release와 aggregate gate에서 포트폴리오 Claim Registry를 생성한다."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "data/evidence"
GATES = EVIDENCE / "upstream_gates"
PUBLIC_REPO = "Siegfriex/nbm_guide_py"
SOURCE_REPO = "Siegfriex/mbN_GUIDE"
SOURCE_BRANCH = "nbM_GUIDE_PY"
M7_COMMIT = "76a4d59fe792188453bae72d8632742b267cb1f5"
M8_COMMIT = "b8e01c38e571790e453b4e3bffd4ac9c6dcb2fdd"
M9_COMMIT = "e5cd8e69b5b9d081024a369a6afc8fce695db6cf"
M12_COMMIT = "afe4d570cea3aa17ac05fe98e85cf5cc0a6a8439"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def claim(
    claim_id: str,
    label: str,
    value,
    unit: str,
    grain: str,
    source_commit: str,
    source_path: str,
    evidence_path: Path,
    method: str,
    caveat: str = "",
    display_value: str | None = None,
) -> dict:
    row = {
        "claimId": claim_id,
        "labelKo": label,
        "value": value,
        "unit": unit,
        "grain": grain,
        "sourceRepo": SOURCE_REPO,
        "sourceBranch": SOURCE_BRANCH,
        "sourceCommit": source_commit,
        "sourcePath": source_path,
        "sourceSha256": sha(evidence_path),
        "publicEvidenceRepo": PUBLIC_REPO,
        "publicEvidencePath": evidence_path.relative_to(ROOT).as_posix(),
        "extractionMethod": method,
        "publiclyVerifiable": True,
        "caveat": caveat,
        "verifiedAt": datetime.now(timezone.utc).isoformat(),
    }
    if display_value is not None:
        row["displayValue"] = display_value
    return row


def main() -> int:
    release_path = ROOT / "data/public_release/mbn-guide-701011c9608e4524/manifest.json"
    release = load(release_path)
    geo_path = GATES / "geo_quality_report.json"
    geo = load(geo_path)
    m8_path = GATES / "m8_final_gate.json"
    m8 = load(m8_path)
    m9_path = GATES / "semantic_relation_quality_report.json"
    m9 = load(m9_path)
    metrics_path = EVIDENCE / "upstream_metrics.json"
    metrics = load(metrics_path)

    m7_commit = M7_COMMIT
    m8_commit = M8_COMMIT
    m9_commit = M9_COMMIT
    m12_commit = release.get("m12Commit", M12_COMMIT)
    release_caveat = (
        "M14R1 build commit 69cb899은 원격 source branch에 없지만 release sourceCommit "
        "afe4d57은 공개되어 있고, sanitized bundle과 Vercel bundle releaseId로 검증한다."
    )
    claims = [
        claim("ARTICLE_COUNT", "공개 기사", release["recordCounts"]["articles"], "건", "article", m12_commit, "data/90_exports/frontend/mbn-guide-701011c9608e4524/manifest.json", release_path, "manifest.recordCounts.articles", release_caveat),
        claim("PROJECTED_PLACE_COUNT", "공개 장소", release["recordCounts"]["places"], "곳", "place", m12_commit, "data/90_exports/frontend/mbn-guide-701011c9608e4524/manifest.json", release_path, "manifest.recordCounts.places", release_caveat),
        claim("PROJECTED_RECOMMENDATION_COUNT", "공개 장소 추천", release["recordCounts"]["recommendations"], "건", "recommendation", m12_commit, "data/90_exports/frontend/mbn-guide-701011c9608e4524/manifest.json", release_path, "manifest.recordCounts.recommendations", release_caveat),
        claim("RELATED_ARTICLE_COUNT", "공개 관련 기사 관계", release["recordCounts"]["relatedArticles"], "건", "article relation", m12_commit, "data/90_exports/frontend/mbn-guide-701011c9608e4524/manifest.json", release_path, "manifest.recordCounts.relatedArticles", release_caveat),
        claim("STORY_COUNT", "공개 StoryBundle", release["recordCounts"]["stories"], "건", "story", m12_commit, "data/90_exports/frontend/mbn-guide-701011c9608e4524/manifest.json", release_path, "manifest.recordCounts.stories", release_caveat),
        claim("PRODUCT_TAXONOMY_COUNT", "제품 taxonomy", release["recordCounts"]["taxonomy"], "개", "product category", m12_commit, "data/90_exports/frontend/mbn-guide-701011c9608e4524/manifest.json", release_path, "manifest.recordCounts.taxonomy", release_caveat),
        claim("M7_PROVIDER_QUERY_COUNT", "TourAPI query", geo["inputQueryCount"], "건", "provider query", m7_commit, "data/30_geo/mbn/m7/run_20260808_m7_geo/geo_quality_report.json", geo_path, "geo_quality_report.inputQueryCount"),
        claim("M7_RESOLVED_COUNT", "해결된 geo object", geo["resolutionCounts"]["AUTO_RESOLVED"], "건", "resolution", m7_commit, "data/30_geo/mbn/m7/run_20260808_m7_geo/geo_quality_report.json", geo_path, "geo_quality_report.resolutionCounts.AUTO_RESOLVED"),
        claim("M7_AMBIGUOUS_COUNT", "모호한 provider 결과", geo["resolutionCounts"]["AMBIGUOUS"], "건", "resolution", m7_commit, "data/30_geo/mbn/m7/run_20260808_m7_geo/geo_quality_report.json", geo_path, "geo_quality_report.resolutionCounts.AMBIGUOUS"),
        claim("M7_NOT_FOUND_COUNT", "찾지 못한 provider 결과", geo["resolutionCounts"]["NOT_FOUND"], "건", "resolution", m7_commit, "data/30_geo/mbn/m7/run_20260808_m7_geo/geo_quality_report.json", geo_path, "geo_quality_report.resolutionCounts.NOT_FOUND"),
        claim("M8_TITLE_VECTOR_COUNT", "기사 제목 vector", m8["inputFreeze"]["titleRows"], "행", "article title vector", m8_commit, "data/40_semantic/mbn/m8/run_20260808_m8_embeddings/m8_final_gate.json", m8_path, "m8_final_gate.inputFreeze.titleRows"),
        claim("M8_BODY_CHUNK_COUNT", "기사 본문 chunk vector", m8["inputFreeze"]["bodyChunkRows"], "행", "body chunk vector", m8_commit, "data/40_semantic/mbn/m8/run_20260808_m8_embeddings/m8_final_gate.json", m8_path, "m8_final_gate.inputFreeze.bodyChunkRows"),
        claim("M8_ENTITY_VECTOR_COUNT", "문화 entity vector", m8["vectorChecks"]["culture_entity_embeddings.npy"]["rows"], "행", "culture entity vector", m8_commit, "data/40_semantic/mbn/m8/run_20260808_m8_embeddings/m8_final_gate.json", m8_path, "m8_final_gate.vectorChecks", "전체 vector는 공개하지 않고 구조와 QA만 공개한다."),
        claim("M8_EMBEDDING_DIMENSION", "Embedding 차원", m8["vectorChecks"]["article_title_embeddings.npy"]["dimension"], "차원", "vector dimension", m8_commit, "data/40_semantic/mbn/m8/run_20260808_m8_embeddings/m8_final_gate.json", m8_path, "m8_final_gate.vectorChecks"),
        claim("M9_ARTICLE_RELATION_COUNT", "기사 간 의미 관계", m9["counts"]["articleArticleRelations"], "건", "directed article relation", m9_commit, "data/40_semantic/mbn/m9/run_20260808_m9_similarity/semantic_relation_quality_report.json", m9_path, "semantic_relation_quality_report.counts.articleArticleRelations"),
        claim("M9_ENTITY_RELATION_COUNT", "기사-entity 의미 관계", m9["counts"]["articleEntityRelations"], "건", "article entity relation", m9_commit, "data/40_semantic/mbn/m9/run_20260808_m9_similarity/semantic_relation_quality_report.json", m9_path, "semantic_relation_quality_report.counts.articleEntityRelations"),
        claim("M9_BODY_RECALL_AT_5", "BODY_ONLY Recall@5", 1.0, "ratio", "25-query weak Silver benchmark", m9_commit, "data/40_semantic/mbn/m9/run_20260808_m9_similarity/semantic_relation_quality_report.json", m9_path, "retrievalBenchmark.BODY_ONLY.articleEntity_recallAt5", "Human relevance Gold가 아니라 25-query DIRECT_GEO_RELATION_SILVER다.", "1.00"),
        claim("M9_BODY_MRR", "BODY_ONLY MRR", 0.8966666666666666, "ratio", "25-query weak Silver benchmark", m9_commit, "data/40_semantic/mbn/m9/run_20260808_m9_similarity/semantic_relation_quality_report.json", m9_path, "retrievalBenchmark.BODY_ONLY.articleEntity_mrr", "Human relevance Gold가 아니라 25-query DIRECT_GEO_RELATION_SILVER다.", "0.897"),
        claim("M11_CANDIDATE_COUNT", "추천 후보", metrics["m11CandidateCount"], "건", "candidate", m12_commit, "data/50_recommendation/mbn/m12/run_20260808_m12_ranking/recommendation_ranking.parquet", metrics_path, "row count", "공개 sample만 제공하며 전체 M12 parquet은 원천 repo에 있다."),
        claim("M12_SELECTED_TOPK_COUNT", "내부 Top-K 선택", metrics["m12SelectedTopKCount"], "건", "selected recommendation", m12_commit, "data/50_recommendation/mbn/m12/run_20260808_m12_ranking/recommendation_ranking.parquet", metrics_path, "selectedForProjection sum", "frontend enum과 FK가 맞는 109건만 public release에 projection됐다."),
    ]
    output = {
        "registryVersion": "portfolio_claims_v1",
        "releaseId": release["releaseId"],
        "claims": claims,
    }
    path = EVIDENCE / "portfolio_claims.json"
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"claims={len(claims)} path={path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
