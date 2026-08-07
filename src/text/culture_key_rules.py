"""Local, lexicon/regex-only culture-key extraction cascade (E1-E8).

No NER model, no LLM, no embedding, no classifier. Every rule is a plain
Python regex or lexicon lookup so behavior is fully inspectable and every
candidate row can point at the exact rule that produced it
(``extractionRule``). This is a documented PILOT baseline, not a production
extractor — see ``CultureKeyScore`` weights and confidence bands in the
04b/pilot spec.

Key-type taxonomy (see module docstring in the pilot notebook for the full
table): PLACE_POI, VENUE are mappable; EVENT is an event candidate, not
automatically a coordinate; AREA/CULTURE_TOPIC/PRODUCT/BRAND/OUTBOUND_LINK
are context-only and must never reach the provider query queue.
"""
from __future__ import annotations

import re
from typing import Any

from src.text.block_normalizer import extract_hashtags, normalize_mention
from src.text.clean import normalize_whitespace

EXTRACTION_VERSION = "culture_key_rules@1"

# --- E3: administrative-region / address suffixes -> AREA -------------------
_AREA_SUFFIX_RE = re.compile(r"[가-힣]{1,4}(?:특별시|광역시|자치시|자치도|시|도|군|구|읍|면|동|리)\b")
_ROAD_ADDRESS_RE = re.compile(r"[가-힣]{1,6}(?:로|길)\s?\d{1,4}(?:번길)?")

# --- E4: place/venue lexical suffixes ---------------------------------------
_VENUE_SUFFIXES = ("점", "카페", "식당", "호텔", "리조트", "베이커리", "마트", "백화점", "아울렛", "서점", "갤러리", "스튜디오", "펜션", "게스트하우스")
_PLACE_POI_SUFFIXES = ("공원", "해수욕장", "전망대", "타워", "미술관", "박물관", "공연장", "극장", "도서관", "전시관", "수목원", "동물원", "아쿠아리움")
_VENUE_RE = re.compile(r"[가-힣A-Za-z0-9]{1,12}(?:" + "|".join(_VENUE_SUFFIXES) + r")\b")
_PLACE_POI_RE = re.compile(r"[가-힣A-Za-z0-9]{1,12}(?:" + "|".join(_PLACE_POI_SUFFIXES) + r")\b")

# --- E5: event lexical patterns ----------------------------------------------
_EVENT_SUFFIXES = ("축제", "페스티벌", "박람회", "마라톤", "콘서트", "전시회", "엑스포", "페어")
_EVENT_RE = re.compile(r"[가-힣A-Za-z0-9]{1,14}(?:" + "|".join(_EVENT_SUFFIXES) + r")\b")

# --- E6: brand/product context ------------------------------------------------
_QUOTED_RE = re.compile(r"[‘’'\"“”]([^‘’'\"“”]{2,20})[‘’'\"“”]")
_BRAND_CONTEXT_WORDS = ("브랜드",)
_PRODUCT_CONTEXT_WORDS = ("출시", "신제품", "신상", "컬렉션", "한정판", "리미티드")

# --- context / action-intent signal ------------------------------------------
_ACTION_INTENT_RE = re.compile(r"방문|추천|예약|영업시간|오픈|다녀왔|가보자|즐기기 좋|들러보|위치한|자리한")

# --- E: OUTBOUND_LINK ----------------------------------------------------------
_URL_RE = re.compile(r"https?://[^\s)\]]+")

_PATTERN_SIGNAL = {
    "E4_VENUE": 0.90,
    "E4_PLACE_POI": 0.90,
    "E5_EVENT": 0.85,
    "E3_AREA": 0.60,
    "E3_ROAD": 0.55,
    "E6_BRAND": 0.50,
    "E6_PRODUCT": 0.50,
    "OUTBOUND_LINK": 0.95,
    "E1_HEADING": 0.40,
    "E2_HASHTAG": 0.35,
}

# LabelPrior: weak, capped by the 0.10 formula weight regardless of value here.
_PLACE_ORIENTED_LABELS = {"Find Dining", "Hotel News", "Season Item", "Style", "Travel Trend", "Travel News"}
_MODERATE_PLACE_LABELS = {"Consumer News"}


def _heading_signal(block_type: str) -> float:
    return 1.0 if block_type == "heading" else 0.0


def _hashtag_signal(text: str, mention: str) -> float:
    tags = extract_hashtags(text)
    return 1.0 if any(mention in t or t in mention for t in tags) else (1.0 if text.strip().startswith("#") else 0.0)


def _context_signal(block_type: str, text: str) -> float:
    if _ACTION_INTENT_RE.search(text):
        return 0.8
    if block_type in ("heading", "paragraph"):
        return 0.3
    return 0.1


def _label_prior(key_type: str, normalized_label: str | None) -> float:
    if key_type not in ("PLACE_POI", "VENUE", "EVENT"):
        return 0.3
    if normalized_label in _PLACE_ORIENTED_LABELS:
        return 0.6 if key_type != "EVENT" else 0.3
    if normalized_label in _MODERATE_PLACE_LABELS:
        return 0.4
    return 0.2


def _make_candidate(
    *,
    article_id: str,
    block_index: int,
    block_type: str,
    full_text: str,
    match_text: str,
    span: tuple[int, int],
    key_type: str,
    rule: str,
    normalized_label: str | None,
) -> dict[str, Any]:
    mention = normalize_mention(match_text)
    heading_signal = _heading_signal(block_type)
    hashtag_signal = _hashtag_signal(full_text, match_text)
    pattern_signal = _PATTERN_SIGNAL.get(rule, 0.3)
    context_signal = _context_signal(block_type, full_text)
    label_prior = _label_prior(key_type, normalized_label)

    score = (
        0.35 * heading_signal
        + 0.25 * context_signal
        + 0.20 * pattern_signal
        + 0.10 * hashtag_signal
        + 0.10 * label_prior
    )
    score = max(0.0, min(1.0, score))
    band = "HIGH" if score >= 0.70 else ("REVIEW" if score >= 0.50 else "LOW")

    return {
        "articleId": article_id,
        "keyType": key_type,
        "blockIndex": block_index,
        "charStart": span[0],
        "charEnd": span[1],
        "evidenceText": normalize_whitespace(match_text),
        "mention": mention,
        "headingSignal": heading_signal,
        "contextSignal": context_signal,
        "patternSignal": pattern_signal,
        "hashtagSignal": hashtag_signal,
        "labelPrior": label_prior,
        "cultureKeyScore": round(score, 4),
        "confidenceBand": band,
        "extractionMethod": "lexicon_regex_cascade",
        "extractionRule": rule,
        "extractionVersion": EXTRACTION_VERSION,
        "candidateStatus": "CANDIDATE",
        "rejectionReason": None,
    }


def extract_candidates_for_block(
    article_id: str, block_index: int, block_type: str, text: str, normalized_label: str | None
) -> list[dict[str, Any]]:
    """Run the full E1-E6 cascade over one block's text. E7/E8 (dedup + scoring
    across the whole article) happen in :func:`extract_candidates_for_article`.
    """
    if not text or not text.strip():
        return []

    candidates: list[dict[str, Any]] = []

    def add(match_text: str, span: tuple[int, int], key_type: str, rule: str) -> None:
        candidates.append(
            _make_candidate(
                article_id=article_id,
                block_index=block_index,
                block_type=block_type,
                full_text=text,
                match_text=match_text,
                span=span,
                key_type=key_type,
                rule=rule,
                normalized_label=normalized_label,
            )
        )

    # E1: whole heading as a structural-phrase candidate (name is usually
    # everything before the first hashtag on that line).
    if block_type == "heading":
        head_part = text.split("#")[0].strip()
        if head_part and not _VENUE_RE.search(head_part) and not _PLACE_POI_RE.search(head_part) and not _EVENT_RE.search(head_part):
            add(head_part, (0, len(head_part)), "VENUE", "E1_HEADING")

    # E2: hashtags
    for tag in extract_hashtags(text):
        if len(tag) >= 2:
            idx = text.find(tag)
            add(tag, (idx, idx + len(tag)), "CULTURE_TOPIC", "E2_HASHTAG")

    # E3: address / administrative region
    for m in _AREA_SUFFIX_RE.finditer(text):
        add(m.group(), m.span(), "AREA", "E3_AREA")
    for m in _ROAD_ADDRESS_RE.finditer(text):
        add(m.group(), m.span(), "AREA", "E3_ROAD")

    # E4: place / venue lexical suffixes
    for m in _VENUE_RE.finditer(text):
        add(m.group(), m.span(), "VENUE", "E4_VENUE")
    for m in _PLACE_POI_RE.finditer(text):
        add(m.group(), m.span(), "PLACE_POI", "E4_PLACE_POI")

    # E5: event lexical patterns
    for m in _EVENT_RE.finditer(text):
        add(m.group(), m.span(), "EVENT", "E5_EVENT")

    # E6: organization / brand / product context (quoted name near a context word)
    if any(w in text for w in _BRAND_CONTEXT_WORDS):
        for m in _QUOTED_RE.finditer(text):
            add(m.group(1), m.span(1), "BRAND", "E6_BRAND")
    if any(w in text for w in _PRODUCT_CONTEXT_WORDS):
        for m in _QUOTED_RE.finditer(text):
            add(m.group(1), m.span(1), "PRODUCT", "E6_PRODUCT")

    # Outbound links (never mappable, never a place/venue/event)
    for m in _URL_RE.finditer(text):
        add(m.group(), m.span(), "OUTBOUND_LINK", "OUTBOUND_LINK")

    return candidates


def deduplicate_mentions(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """E7: collapse exact-duplicate (block, mention, keyType) matches produced
    by overlapping rules within the SAME block into one row, taking the max
    of each signal. Mentions of the same place in DIFFERENT blocks are never
    merged — each remains its own evidence row (see module docstring).
    """
    groups: dict[tuple[str, int, str, str], dict[str, Any]] = {}
    order: list[tuple[str, int, str, str]] = []
    for c in candidates:
        key = (c["articleId"], c["blockIndex"], c["mention"], c["keyType"])
        if key not in groups:
            groups[key] = dict(c)
            order.append(key)
            continue
        existing = groups[key]
        for sig in ("headingSignal", "contextSignal", "patternSignal", "hashtagSignal"):
            existing[sig] = max(existing[sig], c[sig])
        existing["cultureKeyScore"] = max(existing["cultureKeyScore"], c["cultureKeyScore"])
        existing["confidenceBand"] = (
            "HIGH" if existing["cultureKeyScore"] >= 0.70 else ("REVIEW" if existing["cultureKeyScore"] >= 0.50 else "LOW")
        )
        existing["extractionRule"] = existing["extractionRule"] + "+" + c["extractionRule"]

    return [groups[k] for k in order]


def extract_candidates_for_article(blocks: list[dict[str, Any]], normalized_label: str | None) -> list[dict[str, Any]]:
    all_candidates: list[dict[str, Any]] = []
    for b in blocks:
        if b["blockType"] == "byline":
            continue  # bylines are author metadata, never culture-key evidence
        all_candidates.extend(
            extract_candidates_for_block(b["articleId"], b["blockIndex"], b["blockType"], b["cleanText"], normalized_label)
        )
    return deduplicate_mentions(all_candidates)
