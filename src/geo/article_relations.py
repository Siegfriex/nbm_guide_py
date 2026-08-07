"""Article relation precomputation without embeddings (spec §31-32).

Priority order is lexicographic, never called "semantic similarity":
DIRECT_ENTITY > SAME_ENTITY_CANDIDATE > SAME_AREA > SAME_LABEL.
"""
from __future__ import annotations

from typing import Any

import pandas as pd

_TIER_ORDER = {"DIRECT_ENTITY": 0, "SAME_ENTITY_CANDIDATE": 1, "SAME_AREA": 2, "SAME_LABEL": 3}


def build_article_culture_entity_relation(gold_mentions: pd.DataFrame, entity_candidates: pd.DataFrame) -> pd.DataFrame:
    """Article -> Culture Entity Candidate -> Evidence (DIRECT_ENTITY relation)."""
    rows: list[dict[str, Any]] = []
    mention_to_entity = {}
    if len(entity_candidates):
        for _, row in entity_candidates.iterrows():
            for mid in row["mentionIds"]:
                mention_to_entity[mid] = row["entityCandidateId"]

    for i, m in enumerate(gold_mentions.itertuples(), start=1):
        entity_id = mention_to_entity.get(m.goldMentionId)
        rows.append({
            "relationId": f"relation_{i:05d}",
            "articleId": m.articleId,
            "goldMentionId": m.goldMentionId,
            "entityCandidateId": entity_id,
            "relationType": "DIRECT_ENTITY",
            "evidenceBlockIndex": m.blockIndex,
            "evidenceText": m.evidenceText,
            "confidence": m.goldConfidence,
        })
    return pd.DataFrame(rows)


def build_related_article_candidates(
    manifest: pd.DataFrame, gold_mentions: pd.DataFrame, entity_candidates: pd.DataFrame, label_by_article: dict[str, str]
) -> pd.DataFrame:
    article_ids = sorted(set(manifest["articleId"]))

    entity_by_article: dict[str, set[str]] = {aid: set() for aid in article_ids}
    if len(entity_candidates):
        for _, row in entity_candidates.iterrows():
            for aid in row["articleIds"]:
                entity_by_article.setdefault(aid, set()).add(row["entityCandidateId"])

    area_by_article: dict[str, set[str]] = {}
    for aid in article_ids:
        sub = gold_mentions[(gold_mentions["articleId"] == aid) & (gold_mentions["keyType"] == "AREA")]
        area_by_article[aid] = set(sub["normalizedMention"])

    rows = []
    for source in article_ids:
        candidates = []
        for target in article_ids:
            if target == source:
                continue
            shared_entities = entity_by_article.get(source, set()) & entity_by_article.get(target, set())
            shared_area = area_by_article.get(source, set()) & area_by_article.get(target, set())
            same_label = label_by_article.get(source) == label_by_article.get(target) and label_by_article.get(source)

            if shared_entities:
                tier, method = "SAME_ENTITY_CANDIDATE", "SAME_ENTITY_CANDIDATE"
            elif shared_area:
                tier, method = "SAME_AREA", "SAME_AREA"
            elif same_label:
                tier, method = "SAME_LABEL", "SAME_LABEL"
            else:
                continue
            candidates.append({"target": target, "tier": tier, "method": method})

        candidates.sort(key=lambda c: _TIER_ORDER[c["tier"]])
        for rank, c in enumerate(candidates, start=1):
            rows.append({
                "sourceArticleId": source,
                "targetArticleId": c["target"],
                "relationTier": c["tier"],
                "relationMethod": c["method"],
                "rank": rank,
                "retrievalVersion": "article_relations@1",
            })
    return pd.DataFrame(rows)
