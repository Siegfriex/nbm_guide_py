"""culture_key_rules_v4_context_gate_score_rebalance

Refinement iteration v4 (03a.1 spec §5.3, §5.5). Builds directly on v3
(same extraction cascade, same signals) and adds two things on top:

1. A mandatory context gate — a lexical suffix match alone can no longer
   produce a HIGH mappable (PLACE_POI/VENUE) candidate. At least one
   location/venue/event/address context-group keyword must appear in the
   same block.
2. Rebalanced score weights (0.25/0.30/0.25/0.10/0.10 instead of
   0.35/0.25/0.20/0.10/0.10) — HeadingSignal drops from dominant to equal
   weighting with PatternSignal, ContextSignal becomes the largest single
   term, matching the spec's explicit intent that "a lexical suffix alone
   must not create a HIGH mappable candidate."

Does not re-implement E1-E6 — it rescales v3's already-computed candidates.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from src.text.culture_key_rules_v3 import extract_candidates_for_article as _v3_extract

EXTRACTION_VERSION = "culture_key_rules_v4_context_gate_score_rebalance@1"

_LOCATION_VISIT_WORDS = ("위치", "위치한", "소재", "인근", "찾아가다", "방문", "자리하다", "자리한")
_VENUE_BUSINESS_WORDS = ("매장", "지점", "본점", "식당", "카페", "호텔", "극장", "미술관", "박물관", "아트센터", "문화회관", "백화점", "시장")
_EVENT_HOSTING_WORDS = ("공연", "전시", "개최", "상영", "축제", "행사", "팝업")

_WEIGHTS = {"heading": 0.25, "context": 0.30, "pattern": 0.25, "hashtag": 0.10, "label": 0.10}
_MAPPABLE_TYPES = ("PLACE_POI", "VENUE")


def _context_gate_passed(block_text: str, has_area_lexicon_hit_in_block: bool) -> bool:
    if any(w in block_text for w in _LOCATION_VISIT_WORDS):
        return True
    if any(w in block_text for w in _VENUE_BUSINESS_WORDS):
        return True
    if any(w in block_text for w in _EVENT_HOSTING_WORDS):
        return True
    if has_area_lexicon_hit_in_block:
        return True
    return False


def _rescore(candidate: dict[str, Any], context_gate_passed: bool) -> dict[str, Any]:
    c = dict(candidate)
    score = (
        _WEIGHTS["heading"] * c["headingSignal"]
        + _WEIGHTS["context"] * c["contextSignal"]
        + _WEIGHTS["pattern"] * c["patternSignal"]
        + _WEIGHTS["hashtag"] * c["hashtagSignal"]
        + _WEIGHTS["label"] * c["labelPrior"]
    )
    score = max(0.0, min(1.0, score))
    band = "HIGH" if score >= 0.70 else ("REVIEW" if score >= 0.50 else "LOW")

    c["contextGatePassed"] = context_gate_passed
    if c["keyType"] in _MAPPABLE_TYPES and band == "HIGH" and not context_gate_passed:
        band = "REVIEW"  # spec §5.5: a lexical suffix alone must not create a HIGH mappable candidate
    if band == "HIGH" and not c.get("spanBoundaryValid", True):
        band = "REVIEW"

    c["cultureKeyScore"] = round(score, 4)
    c["confidenceBand"] = band
    c["extractionVersion"] = EXTRACTION_VERSION
    return c


def extract_candidates_for_article(blocks: list[dict[str, Any]], normalized_label: str | None, repo_root: Path) -> list[dict[str, Any]]:
    v3_candidates = _v3_extract(blocks, normalized_label, repo_root)

    block_text_by_index = {b["blockIndex"]: b["cleanText"] for b in blocks}
    area_hit_by_block = {
        c["blockIndex"] for c in v3_candidates if c["keyType"] == "AREA"
    }

    rescored = []
    for c in v3_candidates:
        block_text = block_text_by_index.get(c["blockIndex"], "")
        gate = _context_gate_passed(block_text, c["blockIndex"] in area_hit_by_block)
        rescored.append(_rescore(c, gate))
    return rescored
