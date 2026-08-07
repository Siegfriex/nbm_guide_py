"""Local, evidence-only culture-entity canonicalization (spec §27-28).

Groups confirmed/provisional Gold mentions that share a normalized surface
form into a single pre-provider candidate entity. This is NOT deduplication
by real-world identity — two different real places with the same name stay
merged here (that disambiguation is explicitly deferred to a provider call,
per §27: "동명이인 여부... 는 확정하지 않는다").
"""
from __future__ import annotations

from typing import Any

import pandas as pd

MAPPABLE_TYPES = ("PLACE_POI", "VENUE")
QUERYABLE_TYPES = ("PLACE_POI", "VENUE", "EVENT")

CATEGORY_HINT_BY_LABEL = {
    "Find Dining": "restaurant", "Style": "beauty_retail", "Hotel News": "hotel",
    "Consumer News": "department_store", "Travel Trend": "travel_spot", "Travel News": "travel_spot",
    "Movie": "cinema", "Musical": "theater", "Music": "concert_venue", "Gallery": "gallery",
    "Tour List": "travel_spot", "Overseas Trip": "travel_spot", "Pet": "pet_friendly",
}


def _region_hints_for_article(gold_mentions: pd.DataFrame, article_id: str) -> list[str]:
    sub = gold_mentions[(gold_mentions["articleId"] == article_id) & (gold_mentions["keyType"] == "AREA")]
    return sorted(set(sub["normalizedMention"].dropna()))


def build_pre_provider_entity_candidates(
    gold_mentions: pd.DataFrame, label_by_article: dict[str, str]
) -> pd.DataFrame:
    """spec §28. One row per (keyType, normalizedMention) group across mappable+event types."""
    eligible = gold_mentions[
        gold_mentions["keyType"].isin(QUERYABLE_TYPES)
        & gold_mentions["goldStatus"].isin(["LLM_GOLD_CONFIRMED", "LLM_GOLD_PROVISIONAL"])
    ].copy()

    rows: list[dict[str, Any]] = []
    for i, ((key_type, mention), group) in enumerate(eligible.groupby(["keyType", "normalizedMention"]), start=1):
        article_ids = sorted(set(group["articleId"]))
        region_hints = sorted({h for aid in article_ids for h in _region_hints_for_article(gold_mentions, aid)})
        labels_here = {label_by_article.get(aid) for aid in article_ids if label_by_article.get(aid)}
        category_hints = sorted({CATEGORY_HINT_BY_LABEL[l] for l in labels_here if l in CATEGORY_HINT_BY_LABEL})

        confidence = float(group["goldConfidence"].max())
        has_conflict = bool((group["goldStatus"] == "LLM_CONFLICT").any())
        should_map_any = bool(group["shouldMap"].any())

        if has_conflict:
            status = "CONFLICT"
        elif key_type in MAPPABLE_TYPES and should_map_any and confidence >= 0.70:
            status = "QUERY_READY"
        elif confidence >= 0.50:
            status = "REVIEW_BY_LLM"
        else:
            status = "DO_NOT_QUERY"

        query_text = " ".join([mention] + (region_hints[:1] if region_hints else []))

        rows.append({
            "entityCandidateId": f"entity_{i:04d}",
            "canonicalQueryName": mention,
            "entityType": key_type,
            "surfaceForms": sorted(set(group["mentionText"])),
            "articleIds": article_ids,
            "mentionIds": sorted(set(group["goldMentionId"])),
            "evidenceBlockIndexes": sorted(set(group["blockIndex"].dropna().astype(int).tolist())),
            "regionHints": region_hints,
            "categoryHints": category_hints,
            "llmGoldConfidence": confidence,
            "shouldResolve": bool(group["shouldResolve"].any()),
            "shouldMap": should_map_any,
            "queryPriority": None,  # assigned after sort, below
            "queryTextDraft": query_text,
            "preProviderStatus": status,
        })

    df = pd.DataFrame(rows)
    if len(df):
        df = df.sort_values("llmGoldConfidence", ascending=False).reset_index(drop=True)
        df["queryPriority"] = df.index + 1
    return df
