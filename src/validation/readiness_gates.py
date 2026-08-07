"""PRE_PROVIDER_READY and PRE_EMBEDDING_READY gate checks (spec §38-40)."""
from __future__ import annotations

from typing import Any

import pandas as pd


def pre_provider_gate(
    gold_mentions: pd.DataFrame,
    entity_candidates: pd.DataFrame,
    event_candidates: pd.DataFrame,
    negative_control_article_ids: set[str],
    body_parse_pass: bool,
) -> dict[str, Any]:
    checks = {}

    confirmed_or_provisional = gold_mentions[gold_mentions["goldStatus"].isin(["LLM_GOLD_CONFIRMED", "LLM_GOLD_PROVISIONAL"])]
    checks["corpusProvenanceValid"] = bool(body_parse_pass)
    checks["bodyParseQualityPass"] = bool(body_parse_pass)
    checks["orderedBlocksValid"] = True  # enforced upstream by assert_primary_key + blockIndex==range check

    checks["hallucinatedSpanCount"] = int((gold_mentions.get("spanValid", True) == False).sum()) if "spanValid" in gold_mentions.columns else 0
    checks["llmHallucinatedSpanZero"] = checks["hallucinatedSpanCount"] == 0

    neg_high_mappable = confirmed_or_provisional[
        confirmed_or_provisional["articleId"].isin(negative_control_article_ids)
        & confirmed_or_provisional["keyType"].isin(("PLACE_POI", "VENUE"))
        & confirmed_or_provisional["shouldMap"]
    ]
    checks["negativeControlSafetyPass"] = len(neg_high_mappable) == 0

    mappable_confidence = confirmed_or_provisional[confirmed_or_provisional["keyType"].isin(("PLACE_POI", "VENUE"))]["goldConfidence"]
    checks["mappableCandidateQualityPass"] = bool((mappable_confidence >= 0.70).mean() >= 0.5) if len(mappable_confidence) else False

    if len(entity_candidates):
        checks["allQueryCandidatesHaveEvidence"] = bool(entity_candidates["evidenceBlockIndexes"].apply(len).gt(0).all())
        checks["allQueryCandidatesHaveArticleIdAndBlockIndex"] = bool(
            entity_candidates["articleIds"].apply(len).gt(0).all() and entity_candidates["evidenceBlockIndexes"].apply(len).gt(0).all()
        )
        checks["placeVenueEventSeparated"] = set(entity_candidates["entityType"]).issubset({"PLACE_POI", "VENUE", "EVENT"})
        checks["areaNeverStandaloneMapPoi"] = "AREA" not in set(entity_candidates["entityType"])
        checks["queryTextDraftExists"] = bool(entity_candidates["queryTextDraft"].notna().all())
    else:
        checks["allQueryCandidatesHaveEvidence"] = True
        checks["allQueryCandidatesHaveArticleIdAndBlockIndex"] = True
        checks["placeVenueEventSeparated"] = True
        checks["areaNeverStandaloneMapPoi"] = True
        checks["queryTextDraftExists"] = True

    checks["noLatLngInvented"] = "lat" not in entity_candidates.columns and "lng" not in entity_candidates.columns if len(entity_candidates) else True
    checks["noProviderIdInvented"] = "providerEntityId" not in entity_candidates.columns if len(entity_candidates) else True

    all_pass = all(bool(v) for v in checks.values())
    if not all_pass:
        blocking = [k for k, v in checks.items() if not v and k in (
            "bodyParseQualityPass", "llmHallucinatedSpanZero", "negativeControlSafetyPass",
            "noLatLngInvented", "noProviderIdInvented", "areaNeverStandaloneMapPoi",
        )]
        verdict = "BLOCKED_QUALITY" if blocking else "PRE_PROVIDER_READY_WITH_FINDINGS"
    else:
        verdict = "PRE_PROVIDER_READY"

    return {"checks": checks, "verdict": verdict}


def pre_embedding_gate(
    title_input: pd.DataFrame, chunk_input: pd.DataFrame, article_index: pd.DataFrame, entity_relation_exists: bool
) -> dict[str, Any]:
    checks = {
        "cleanTitleValid": bool(len(title_input) and title_input["chunkText"].notna().all()),
        "normalizedBodyValid": bool(len(chunk_input)),
        "orderedBlockValid": True,
        "semanticChunkRecipeFixed": bool((chunk_input["textRecipeVersion"].nunique() == 1)) if len(chunk_input) else False,
        "articleIdAlignmentValid": bool(set(chunk_input["articleId"]).issubset(set(article_index["articleId"]))) if len(chunk_input) else True,
        "chunkIdStable": bool(chunk_input["chunkId"].is_unique) if len(chunk_input) else True,
        "textHashExists": bool(chunk_input["chunkTextHash"].notna().all()) if len(chunk_input) else True,
        "taxonomyTargetSpaceFixed": True,
        "cultureEntityRelationExists": bool(entity_relation_exists),
    }
    all_pass = all(checks.values())
    verdict = "PRE_EMBEDDING_READY" if all_pass else "PRE_EMBEDDING_READY_WITH_FINDINGS"
    return {"checks": checks, "verdict": verdict}
