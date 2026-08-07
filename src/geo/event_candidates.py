"""Event candidate table, separated from place candidates (spec §30).

Never estimates a date — if no explicit date/period evidence was quoted by
Gold, temporalEvidenceStatus stays UNKNOWN.
"""
from __future__ import annotations

import re
from typing import Any

import pandas as pd

_DATE_HINT_RE = re.compile(r"\d{1,2}월\s*\d{1,2}일|\d{4}년|\d{1,2}~\d{1,2}일|\d{1,2}월")


def build_event_candidates(gold_mentions: pd.DataFrame) -> pd.DataFrame:
    events = gold_mentions[
        (gold_mentions["keyType"] == "EVENT")
        & gold_mentions["goldStatus"].isin(["LLM_GOLD_CONFIRMED", "LLM_GOLD_PROVISIONAL"])
    ].copy()

    rows: list[dict[str, Any]] = []
    for i, (mention, group) in enumerate(events.groupby("normalizedMention"), start=1):
        article_ids = sorted(set(group["articleId"]))
        evidence = list(group["evidenceText"].dropna().unique())
        has_date_evidence = any(_DATE_HINT_RE.search(e) for e in evidence)

        area_mentions = gold_mentions[
            (gold_mentions["articleId"].isin(article_ids)) & (gold_mentions["keyType"] == "AREA")
        ]
        area_hint = sorted(set(area_mentions["normalizedMention"]))[:1]
        venue_mentions = gold_mentions[
            (gold_mentions["articleId"].isin(article_ids)) & (gold_mentions["keyType"].isin(("VENUE", "PLACE_POI")))
        ]
        venue_hint = sorted(set(venue_mentions["normalizedMention"]))[:1]

        confidence = float(group["goldConfidence"].max())
        status = "REVIEW_BY_LLM" if confidence < 0.70 else "QUERY_READY"

        rows.append({
            "eventCandidateId": f"event_{i:04d}",
            "eventName": mention,
            "articleIds": article_ids,
            "evidence": evidence,
            "venueMention": venue_hint[0] if venue_hint else None,
            "areaHint": area_hint[0] if area_hint else None,
            "startDateEvidence": evidence[0] if has_date_evidence else "UNKNOWN",
            "endDateEvidence": "UNKNOWN",
            "temporalEvidenceStatus": "EVIDENCED" if has_date_evidence else "UNKNOWN",
            "preProviderStatus": status,
        })

    return pd.DataFrame(rows)
