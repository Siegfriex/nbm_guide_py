#!/usr/bin/env python3
"""원천 SSOT에서 본문·vector를 제외한 공개 sample만 추출한다."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import pandas as pd


RELEASE_ID = "mbn-guide-701011c9608e4524"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def deterministic_sample(frame: pd.DataFrame, group: str, rows_per_group: int) -> pd.DataFrame:
    """ID 정렬 후 group별 같은 수를 선택해 재현 가능한 sample을 만든다."""
    return (
        frame.sort_values(list(frame.columns))
        .groupby(group, group_keys=False, dropna=False)
        .head(rows_per_group)
        .reset_index(drop=True)
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    source = args.source_root.resolve()
    output = args.output_root.resolve()
    sample_dir = output / "data/public_samples"
    evidence_dir = output / "data/evidence"
    release_out = output / "data/public_release" / RELEASE_ID
    sample_dir.mkdir(parents=True, exist_ok=True)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    release_out.mkdir(parents=True, exist_ok=True)

    release_source = source / "data/90_exports/frontend" / RELEASE_ID
    for path in sorted(release_source.glob("*.json")):
        shutil.copy2(path, release_out / path.name)

    geo = pd.read_parquet(
        source / "data/30_geo/mbn/m7/run_20260808_m7_geo/resolution_decisions.parquet"
    )
    geo_columns = [
        "queryId",
        "entityCandidateId",
        "resolutionStatus",
        "resolutionScore",
        "mapEligible",
        "reasonCode",
    ]
    geo_sample = deterministic_sample(geo[geo_columns], "resolutionStatus", 20)
    geo_sample.to_parquet(sample_dir / "geo_resolution_sample.parquet", index=False)

    semantic = pd.read_parquet(
        source
        / "data/40_semantic/mbn/m9/run_20260808_m9_similarity/article_article_semantic_relation.parquet"
    )
    semantic_columns = [
        "relationId",
        "fromArticleId",
        "toArticleId",
        "titleSimilarity",
        "bodyMaxSimilarity",
        "bodyTop3MeanSimilarity",
        "bodySimilarity",
        "semanticSimilarity",
        "retrievalRank",
        "similarityRecipeVersion",
        "retrievalMethod",
    ]
    semantic_sample = (
        semantic.loc[semantic["retrievalRank"].isin([1, 5, 10, 20]), semantic_columns]
        .sort_values(["fromArticleId", "retrievalRank"])
        .groupby("retrievalRank", group_keys=False)
        .head(25)
        .reset_index(drop=True)
    )
    semantic_sample.to_parquet(sample_dir / "semantic_relation_sample.parquet", index=False)

    ranking = pd.read_parquet(
        source / "data/50_recommendation/mbn/m12/run_20260808_m12_ranking/recommendation_ranking.parquet"
    )
    ranking_columns = [
        "recommendationId",
        "candidateId",
        "candidateSet",
        "contextType",
        "contextId",
        "targetType",
        "targetId",
        "semanticScoreRaw",
        "semanticScoreNorm",
        "geoScore",
        "editorialLabelWeakMatch",
        "recencyScore",
        "temporalScore",
        "directContextScore",
        "contextBridgeScore",
        "sharedCanonicalEntity",
        "availableFeatureMask",
        "activeWeightSum",
        "baseScore",
        "semanticContribution",
        "contextContribution",
        "editorialWeakContribution",
        "recencyContribution",
        "directContribution",
        "temporalContribution",
        "geoContribution",
        "entitySemanticContribution",
        "finalRank",
        "finalScore",
        "selectedForProjection",
    ]
    ranking_sample = deterministic_sample(ranking[ranking_columns], "candidateSet", 30)
    ranking_sample.to_parquet(sample_dir / "ranking_feature_sample.parquet", index=False)

    upstream_metrics = {
        "m11CandidateCount": int(len(ranking)),
        "m12SelectedTopKCount": int(ranking["selectedForProjection"].sum()),
        "candidateSetCounts": {
            str(key): int(value) for key, value in ranking["candidateSet"].value_counts().items()
        },
        "sampleFiles": [
            {
                "path": path.relative_to(output).as_posix(),
                "rows": int(len(pd.read_parquet(path))),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
            for path in sorted(sample_dir.glob("*.parquet"))
        ],
    }
    (evidence_dir / "upstream_metrics.json").write_text(
        json.dumps(upstream_metrics, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(upstream_metrics, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
