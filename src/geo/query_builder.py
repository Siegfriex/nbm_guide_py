"""Builds dry-run provider query records from HIGH-confidence culture-key candidates.

Only ``PLACE_POI`` / ``VENUE`` / ``EVENT`` candidates at ``confidenceBand ==
HIGH`` are eligible. This module never calls a provider — it only shapes the
query text/route/priority and computes a stable ``queryHash`` so the same
candidate always produces the same query record.
"""
from __future__ import annotations

import hashlib
from typing import Any

from src.geo.provider_adapter import ProviderRoute
from src.geo.provider_adapter import ResolutionMode, ResolutionStatus

QUERY_BUILDER_VERSION = "query_builder@1"

_ROUTE_BY_KEY_TYPE = {
    "PLACE_POI": ProviderRoute.PLACE_PROVIDER,
    "VENUE": ProviderRoute.PLACE_PROVIDER,
    "EVENT": ProviderRoute.CULTURE_EVENT_PROVIDER,
}

ELIGIBLE_KEY_TYPES = frozenset(_ROUTE_BY_KEY_TYPE)


def is_query_eligible(key_type: str, confidence_band: str) -> bool:
    return key_type in ELIGIBLE_KEY_TYPES and confidence_band == "HIGH"


def _query_hash(query_text: str, region_hint: str | None, provider_route: str) -> str:
    payload = f"{provider_route}|{query_text}|{region_hint or ''}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_query_text(evidence_text: str, region_hint: str | None) -> str:
    parts = [evidence_text.strip()]
    if region_hint:
        parts.append(region_hint.strip())
    return " ".join(p for p in parts if p)


def build_query_record(
    candidate: dict[str, Any],
    *,
    query_id: str,
    region_hint: str | None,
    category_hint: str | None,
    priority: int,
) -> dict[str, Any]:
    key_type = candidate["keyType"]
    provider_route = _ROUTE_BY_KEY_TYPE[key_type].value
    query_text = build_query_text(candidate["evidenceText"], region_hint)

    return {
        "queryId": query_id,
        "articleId": candidate["articleId"],
        "cultureKeyId": candidate["cultureKeyId"],
        "keyType": key_type,
        "providerRoute": provider_route,
        "queryText": query_text,
        "regionHint": region_hint,
        "categoryHint": category_hint,
        "evidenceBlockIndexes": candidate["blockIndex"],
        "cultureKeyScore": candidate["cultureKeyScore"],
        "priority": priority,
        "queryHash": _query_hash(query_text, region_hint, provider_route),
        "queryStatus": "PENDING_PROVIDER",
        "queryBuilderVersion": QUERY_BUILDER_VERSION,
        "resolutionStatus": ResolutionStatus.NOT_QUERIED.value,
        "resolutionMode": ResolutionMode.DRY_RUN_LOCAL_ONLY.value,
    }
