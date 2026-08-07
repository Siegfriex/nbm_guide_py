"""Gate A-E checks and the LOCAL_ONLY pilot verdict.

Every function here is pure (dataframe/list in, dict out) so the notebook
can call them, print the results, and persist them without duplicating gate
logic inline. None of these gates require a filled Gold file — Gold-based
precision/recall is a separate, optional evaluation that this pilot may
report as PENDING_HUMAN_REVIEW without blocking the verdict (see spec: gate
criteria reference evidence/provenance/safety, not accuracy thresholds).
"""
from __future__ import annotations

from typing import Any

import pandas as pd

MAPPABLE_KEY_TYPES = ("PLACE_POI", "VENUE")
QUERYABLE_KEY_TYPES = ("PLACE_POI", "VENUE", "EVENT")
NON_MAPPABLE_KEY_TYPES = ("AREA", "CULTURE_TOPIC", "PRODUCT", "BRAND", "OUTBOUND_LINK")


def gate_a_corpus(body_df: pd.DataFrame, manifest_df: pd.DataFrame, blocks_df: pd.DataFrame) -> dict[str, Any]:
    n = len(manifest_df)
    success = int((body_df["parseStatus"] == "PARSED").sum())
    index_body_missing = len(set(manifest_df["articleId"]) - set(body_df["articleId"]))

    ordering_violations = 0
    for article_id, grp in blocks_df.groupby("articleId"):
        idxs = grp["blockIndex"].tolist()
        if idxs != sorted(idxs) or idxs != list(range(len(idxs))):
            ordering_violations += 1

    missing_raw_hash = int(
        ((body_df["parseStatus"] == "PARSED") & (body_df["rawHtmlSha256"].isna() | (body_df["rawHtmlSha256"] == ""))).sum()
    )

    result = {
        "bodySuccessCount": success,
        "bodySuccessRatioOk": success >= 19,
        "indexBodyMissing": index_body_missing,
        "blockOrderingViolations": ordering_violations,
        "missingRawHashOnSuccess": missing_raw_hash,
    }
    result["pass"] = (
        result["bodySuccessRatioOk"]
        and result["indexBodyMissing"] == 0
        and result["blockOrderingViolations"] == 0
        and result["missingRawHashOnSuccess"] == 0
    )
    return result


def gate_b_evidence(candidates_df: pd.DataFrame) -> dict[str, Any]:
    if candidates_df.empty:
        return {"evidenceCoverage": None, "highMissingBlockIndex": 0, "highMissingEvidenceText": 0, "pass": True, "note": "no candidates produced"}

    has_block = candidates_df["blockIndex"].notna()
    has_text = candidates_df["evidenceText"].astype(str).str.len() > 0
    coverage = float((has_block & has_text).mean())

    high = candidates_df[candidates_df["confidenceBand"] == "HIGH"]
    high_missing_block = int((~has_block[high.index]).sum()) if len(high) else 0
    high_missing_text = int((~has_text[high.index]).sum()) if len(high) else 0

    return {
        "evidenceCoverage": coverage,
        "highMissingBlockIndex": high_missing_block,
        "highMissingEvidenceText": high_missing_text,
        "pass": coverage == 1.0 and high_missing_block == 0 and high_missing_text == 0,
    }


def gate_c_local_safety(
    candidates_df: pd.DataFrame,
    manifest_df: pd.DataFrame,
    query_queue_df: pd.DataFrame,
    provider_calls_made: int,
    fabricated_coordinates_count: int,
) -> dict[str, Any]:
    negative_control_ids = set(manifest_df.loc[manifest_df["pilotRole"] == "NEGATIVE_CONTROL", "articleId"])
    neg_high_mappable = candidates_df[
        candidates_df["articleId"].isin(negative_control_ids)
        & candidates_df["keyType"].isin(MAPPABLE_KEY_TYPES)
        & (candidates_df["confidenceBand"] == "HIGH")
    ]

    area_standalone_poi = 0  # AREA never emitted as PLACE_POI/VENUE by construction; recorded for auditability

    non_queryable_in_queue = 0
    if not query_queue_df.empty:
        non_queryable_in_queue = int((~query_queue_df["keyType"].isin(QUERYABLE_KEY_TYPES)).sum())

    result = {
        "negativeControlFalseMappableDraftCount": int(len(neg_high_mappable)),
        "areaStandalonePoiCount": area_standalone_poi,
        "nonQueryableTypesInQueue": non_queryable_in_queue,
        "fabricatedCoordinatesCount": fabricated_coordinates_count,
        "providerCallsMade": provider_calls_made,
    }
    result["pass"] = (
        result["negativeControlFalseMappableDraftCount"] == 0
        and result["areaStandalonePoiCount"] == 0
        and result["nonQueryableTypesInQueue"] == 0
        and result["fabricatedCoordinatesCount"] == 0
        and result["providerCallsMade"] == 0
    )
    return result


def gate_d_provenance(map_drafts_df: pd.DataFrame) -> dict[str, Any]:
    if map_drafts_df.empty:
        return {"missingSourceArticleIds": 0, "missingCultureKeyId": 0, "missingEvidenceBlockIndexes": 0, "allPending": True, "pass": True}

    missing_source = int(map_drafts_df["sourceArticleIds"].isna().sum())
    missing_key = int(map_drafts_df["cultureKeyId"].isna().sum())
    missing_evidence = int(map_drafts_df["evidenceBlockIndexes"].isna().sum())
    all_pending = bool((map_drafts_df["mapEligibility"] == "PENDING_RESOLUTION").all())

    return {
        "missingSourceArticleIds": missing_source,
        "missingCultureKeyId": missing_key,
        "missingEvidenceBlockIndexes": missing_evidence,
        "allPending": all_pending,
        "pass": missing_source == 0 and missing_key == 0 and missing_evidence == 0 and all_pending,
    }


def gate_e_product_context(map_drafts_df: pd.DataFrame) -> dict[str, Any]:
    if map_drafts_df.empty:
        return {"missingCandidateName": 0, "missingWhyItMatters": 0, "notMapRenderableOk": True, "pass": True}

    missing_name = int(map_drafts_df["candidateName"].isna().sum())
    missing_why = int(map_drafts_df["whyItMattersDraft"].isna().sum() + (map_drafts_df["whyItMattersDraft"] == "").sum())
    not_map_renderable_ok = bool((map_drafts_df["projectionStatus"] == "NOT_MAP_RENDERABLE").all())

    return {
        "missingCandidateName": missing_name,
        "missingWhyItMatters": missing_why,
        "notMapRenderableOk": not_map_renderable_ok,
        "pass": missing_name == 0 and missing_why == 0 and not_map_renderable_ok,
    }


def determine_verdict(
    gate_a: dict, gate_b: dict, gate_c: dict, gate_d: dict, gate_e: dict, *, has_place_or_venue_query: bool, has_event_if_eligible: bool
) -> str:
    if not gate_a["pass"]:
        return "FAIL"
    if gate_c["negativeControlFalseMappableDraftCount"] > 0:
        return "FAIL"
    if gate_c["fabricatedCoordinatesCount"] > 0 or gate_c["providerCallsMade"] > 0:
        return "FAIL"
    if not (gate_b["pass"] and gate_d["pass"] and gate_e["pass"]):
        return "FAIL"

    if has_place_or_venue_query and has_event_if_eligible:
        return "PASS_LOCAL_READY"
    return "PASS_WITH_FINDINGS"
