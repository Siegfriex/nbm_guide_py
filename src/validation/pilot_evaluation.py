"""Gold-based evaluation for a culture-key candidate set (03a.1 spec §7, §10).

Matching grain is (articleId, keyType, canonicalized mention) — set-based,
not blockIndex-aligned, since both Gold and candidates legitimately repeat
the same entity across several blocks and a strict per-block alignment would
undercount. This is a documented pilot-scale simplification, not a general
NER evaluation protocol.
"""
from __future__ import annotations

import re
from typing import Any

import pandas as pd

MAPPABLE_TYPES = ("PLACE_POI", "VENUE")

_PUNCT_RE = re.compile(r"[\s\(\)\[\]{}·,\.:;!?\"'‘’“”\-…]")


def canon(text: str) -> str:
    if text is None or (isinstance(text, float)):
        return ""
    return _PUNCT_RE.sub("", str(text)).lower()


def _gold_keys(gold: pd.DataFrame, key_types: tuple[str, ...] | None = None) -> set[tuple[str, str, str]]:
    rows = gold[gold["expectedKeyType"] != "NONE"]
    if key_types:
        rows = rows[rows["expectedKeyType"].isin(key_types)]
    # articleId can load as int64 from CSV vs str from parquet — normalize both
    # sides to str so the join key never silently fails on a dtype mismatch.
    return {(str(r.articleId), r.expectedKeyType, canon(r.expectedMention)) for r in rows.itertuples()}


def _candidate_keys(candidates: pd.DataFrame, key_types: tuple[str, ...] | None = None) -> set[tuple[str, str, str]]:
    if candidates.empty:
        return set()
    rows = candidates
    if key_types:
        rows = rows[rows["keyType"].isin(key_types)]
    return {(str(r.articleId), r.keyType, canon(r.mention)) for r in rows.itertuples()}


def _precision_recall(gold_keys: set, cand_keys: set) -> dict[str, Any]:
    tp = len(gold_keys & cand_keys)
    fp = len(cand_keys - gold_keys)
    fn = len(gold_keys - cand_keys)
    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / (tp + fn) if (tp + fn) else None
    return {"tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall}


def evaluate(candidates: pd.DataFrame, gold: pd.DataFrame, manifest: pd.DataFrame) -> dict[str, Any]:
    gold_all = _gold_keys(gold)
    cand_all = _candidate_keys(candidates)
    overall = _precision_recall(gold_all, cand_all)

    gold_mappable = _gold_keys(gold, MAPPABLE_TYPES)
    cand_mappable = _candidate_keys(candidates, MAPPABLE_TYPES)
    mappable = _precision_recall(gold_mappable, cand_mappable)

    per_type = {}
    for key_type in ("AREA", "VENUE", "EVENT", "PLACE_POI"):
        gk = _gold_keys(gold, (key_type,))
        ck = _candidate_keys(candidates, (key_type,))
        per_type[key_type] = _precision_recall(gk, ck)

    false_mappable_count = mappable["fp"]

    high = candidates[candidates["confidenceBand"] == "HIGH"] if len(candidates) else candidates
    high_keys = {(r.articleId, r.keyType, canon(r.mention)) for r in high.itertuples()} if len(high) else set()
    high_confidence_fp = len(high_keys - gold_all)

    has_block = candidates["blockIndex"].notna() if len(candidates) else pd.Series([], dtype=bool)
    has_text = candidates["evidenceText"].astype(str).str.len() > 0 if len(candidates) else pd.Series([], dtype=bool)
    evidence_coverage = float((has_block & has_text).mean()) if len(candidates) else None

    span_boundary_failures = (
        int((~candidates["spanBoundaryValid"]).sum()) if "spanBoundaryValid" in candidates.columns and len(candidates) else 0
    )

    negative_control_ids = set(manifest.loc[manifest["pilotRole"] == "NEGATIVE_CONTROL", "articleId"])
    neg_high_mappable = (
        high[high["articleId"].isin(negative_control_ids) & high["keyType"].isin(MAPPABLE_TYPES)]
        if len(high)
        else high
    )
    neg_violators = set(neg_high_mappable["articleId"]) if len(neg_high_mappable) else set()
    negative_control_pass_rate = 1 - (len(neg_violators) / max(len(negative_control_ids), 1))

    return {
        "candidatePrecision": overall["precision"],
        "candidateRecall": overall["recall"],
        "mappableCandidatePrecision": mappable["precision"],
        "mappableCandidateRecall": mappable["recall"],
        "areaPrecision": per_type["AREA"]["precision"],
        "venuePrecision": per_type["VENUE"]["precision"],
        "eventPrecision": per_type["EVENT"]["precision"],
        "placePoiPrecision": per_type["PLACE_POI"]["precision"],
        "negativeControlPassRate": negative_control_pass_rate,
        "negativeControlViolatorArticleIds": sorted(neg_violators),
        "falseMappableCandidateCount": false_mappable_count,
        "highConfidenceFalsePositiveCount": high_confidence_fp,
        "evidenceCoverage": evidence_coverage,
        "spanBoundaryFailureCount": span_boundary_failures,
        "counts": {"overall": overall, "mappable": mappable, "perType": per_type},
    }


# --- error taxonomy (spec §10) -------------------------------------------

E_CODES = (
    "E01_SAME_NAME_ENTITY", "E02_AREA_PLACE_CONFUSION", "E03_PRODUCT_PLACE_CONFUSION",
    "E04_WORK_EVENT_CONFUSION", "E05_BRAND_PLACE_CONFUSION", "E06_QUOTED_EXTERNAL_LOCATION",
    "E07_ADDRESS_CONTEXT_MISS", "E08_STRUCTURE_PARSE_ERROR", "E09_NORMALIZATION_ERROR",
)

_FOREIGN_REFERENCE_MARKERS = ("비교", "스타일", "연상시키는", "테마")


def _classify_false_positive(row: pd.Series, gold_by_article_mention: dict[tuple, list[str]]) -> str:
    key = (str(row["articleId"]), canon(row["mention"]))
    other_types = gold_by_article_mention.get(key, [])
    if other_types:
        gold_type = other_types[0]
        pairs = {
            ("AREA", "PLACE_POI"), ("AREA", "VENUE"), ("PLACE_POI", "AREA"), ("VENUE", "AREA"),
        }
        if (row["keyType"], gold_type) in pairs:
            return "E02_AREA_PLACE_CONFUSION"
        if (row["keyType"], gold_type) in {("PLACE_POI", "PRODUCT"), ("VENUE", "PRODUCT"), ("PRODUCT", "PLACE_POI"), ("PRODUCT", "VENUE")}:
            return "E03_PRODUCT_PLACE_CONFUSION"
        if (row["keyType"], gold_type) in {("EVENT", "CULTURE_TOPIC"), ("CULTURE_TOPIC", "EVENT"), ("EVENT", "PRODUCT")}:
            return "E04_WORK_EVENT_CONFUSION"
        if (row["keyType"], gold_type) in {("PLACE_POI", "BRAND"), ("VENUE", "BRAND"), ("BRAND", "PLACE_POI"), ("BRAND", "VENUE")}:
            return "E05_BRAND_PLACE_CONFUSION"
        return "E01_SAME_NAME_ENTITY"
    if not row.get("spanBoundaryValid", True):
        return "E08_STRUCTURE_PARSE_ERROR"
    return "E09_NORMALIZATION_ERROR"


def _classify_false_negative(row: pd.Series) -> str:
    if row["expectedKeyType"] == "AREA":
        notes = str(row.get("notes", ""))
        if any(m in notes for m in _FOREIGN_REFERENCE_MARKERS):
            return "E06_QUOTED_EXTERNAL_LOCATION"
        return "E07_ADDRESS_CONTEXT_MISS"
    return "E09_NORMALIZATION_ERROR"


def error_taxonomy_table(candidates: pd.DataFrame, gold: pd.DataFrame) -> pd.DataFrame:
    gold_nonnull = gold[gold["expectedKeyType"] != "NONE"]
    gold_keys = {(str(r.articleId), r.expectedKeyType, canon(r.expectedMention)) for r in gold_nonnull.itertuples()}
    cand_keys = {(str(r.articleId), r.keyType, canon(r.mention)) for r in candidates.itertuples()} if len(candidates) else set()

    gold_by_article_mention: dict[tuple, list[str]] = {}
    for r in gold_nonnull.itertuples():
        gold_by_article_mention.setdefault((str(r.articleId), canon(r.expectedMention)), []).append(r.expectedKeyType)

    rows = []
    if len(candidates):
        for _, row in candidates.iterrows():
            k = (str(row["articleId"]), row["keyType"], canon(row["mention"]))
            if k not in gold_keys:
                rows.append({
                    "errorType": "FALSE_POSITIVE",
                    "articleId": row["articleId"],
                    "keyType": row["keyType"],
                    "mention": row["mention"],
                    "errorCode": _classify_false_positive(row, gold_by_article_mention),
                })
    for r in gold_nonnull.itertuples():
        k = (str(r.articleId), r.expectedKeyType, canon(r.expectedMention))
        if k not in cand_keys:
            rows.append({
                "errorType": "FALSE_NEGATIVE",
                "articleId": r.articleId,
                "keyType": r.expectedKeyType,
                "mention": r.expectedMention,
                "errorCode": _classify_false_negative(pd.Series(r._asdict())),
            })
    return pd.DataFrame(rows, columns=["errorType", "articleId", "keyType", "mention", "errorCode"])
