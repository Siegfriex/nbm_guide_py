"""culture_key_rules_v3_area_lexicon_span_boundary

Refinement iteration v3 (03a.1 spec §5, §6). Root-caused against the actual
v1/03a-pilot failure: ``_AREA_SUFFIX_RE`` matched "먹어도" (a verb +
topic-marker "도", not a place) in article 5180085 block 0; the region-hint
step then stripped the trailing "도" particle and fed the bare verb stem
"먹어" into a provider query text ("선릉본점 먹어"). Suffix matching for AREA
is removed entirely in this version — verified against
``config/geo/admin_regions_kr_v1.yaml`` (exact/alias lookup) instead.

Everything else (E1 heading, E2 hashtag, E5 event, E6 brand/product, E7
mention dedup, E8 scoring formula) is unchanged from v1
(``src/text/culture_key_rules.py``) — only E3 (AREA) and the VENUE/PLACE_POI
span-boundary handling change in this iteration, per spec: don't tune
against a single article, generalize the fix.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from src.text.admin_region_lexicon import default_lexicon
from src.text.block_normalizer import extract_hashtags, normalize_mention
from src.text.clean import normalize_whitespace

EXTRACTION_VERSION = "culture_key_rules_v3_area_lexicon_span_boundary@1"

_VENUE_SUFFIXES = ("점", "카페", "식당", "호텔", "리조트", "베이커리", "마트", "백화점", "아울렛", "서점", "갤러리", "스튜디오", "펜션", "게스트하우스")
_PLACE_POI_SUFFIXES = ("공원", "해수욕장", "전망대", "타워", "미술관", "박물관", "공연장", "극장", "도서관", "전시관", "수목원", "동물원", "아쿠아리움")
_VENUE_RE = re.compile(r"[가-힣A-Za-z0-9]{1,12}(?:" + "|".join(_VENUE_SUFFIXES) + r")\b")
_PLACE_POI_RE = re.compile(r"[가-힣A-Za-z0-9]{1,12}(?:" + "|".join(_PLACE_POI_SUFFIXES) + r")\b")

_EVENT_SUFFIXES = ("축제", "페스티벌", "박람회", "마라톤", "콘서트", "전시회", "엑스포", "페어")
_EVENT_RE = re.compile(r"[가-힣A-Za-z0-9]{1,14}(?:" + "|".join(_EVENT_SUFFIXES) + r")\b")

_QUOTED_RE = re.compile(r"[‘’'\"“”]([^‘’'\"“”]{2,20})[‘’'\"“”]")
_BRAND_CONTEXT_WORDS = ("브랜드",)
_PRODUCT_CONTEXT_WORDS = ("출시", "신제품", "신상", "컬렉션", "한정판", "리미티드")
_ACTION_INTENT_RE = re.compile(r"방문|추천|예약|영업시간|오픈|다녀왔|가보자|즐기기 좋|들러보|위치한|자리한")
_URL_RE = re.compile(r"https?://[^\s)\]]+")

# spec §5.2: reject inflected/repeated false forms — the exact denylist named
# in the spec plus the prefix-emptiness check that "점점" exemplifies
# (prefix == suffix, i.e. no real name before the suffix).
_REJECTED_MENTIONS = {"점점", "먹어", "했던", "이다", "으로", "에서"}
_TRAILING_BOUNDARY_OK = re.compile(r"^($|[\s.,!?…\"'‘’“”)\]～:;])")
_POSTPOSITION_BOUNDARY_RE = re.compile(r"^(은|는|이|가|을|를|의|도|만|에|에서|으로|로|와|과|랑)")

_PATTERN_SIGNAL = {
    "E4_VENUE": 0.90,
    "E4_PLACE_POI": 0.90,
    "E5_EVENT": 0.85,
    "E3_AREA_LEXICON": 0.80,
    "E6_BRAND": 0.50,
    "E6_PRODUCT": 0.50,
    "OUTBOUND_LINK": 0.95,
    "E1_HEADING": 0.40,
    "E2_HASHTAG": 0.35,
}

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


def _check_span_boundary(text: str, start: int, end: int) -> bool:
    """spec §5.2: a candidate span must end before whitespace, sentence
    punctuation, a closing quote/delimiter, end of block, or a recognized
    postposition — never mid-word into a trailing verb/particle.
    """
    tail = text[end:]
    return bool(_TRAILING_BOUNDARY_OK.match(tail) or _POSTPOSITION_BOUNDARY_RE.match(tail))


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
    span_boundary_valid: bool,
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
    if band == "HIGH" and not span_boundary_valid:
        band = "REVIEW"  # a HIGH candidate with an invalid span is never safe to promote

    return {
        "articleId": article_id,
        "keyType": key_type,
        "blockIndex": block_index,
        "charStart": span[0],
        "charEnd": span[1],
        "candidateCharStart": span[0],
        "candidateCharEnd": span[1],
        "spanBoundaryValid": span_boundary_valid,
        "spanExtractionRule": rule,
        "evidenceText": normalize_whitespace(match_text),
        "mention": mention,
        "headingSignal": heading_signal,
        "contextSignal": context_signal,
        "patternSignal": pattern_signal,
        "hashtagSignal": hashtag_signal,
        "labelPrior": label_prior,
        "cultureKeyScore": round(score, 4),
        "confidenceBand": band,
        "extractionMethod": "lexicon_regex_cascade_v3",
        "extractionRule": rule,
        "extractionVersion": EXTRACTION_VERSION,
        "candidateStatus": "CANDIDATE",
        "rejectionReason": None,
    }


def extract_candidates_for_block(
    article_id: str, block_index: int, block_type: str, text: str, normalized_label: str | None, repo_root: Path
) -> list[dict[str, Any]]:
    if not text or not text.strip():
        return []

    candidates: list[dict[str, Any]] = []

    def add(match_text: str, span: tuple[int, int], key_type: str, rule: str) -> None:
        span_ok = _check_span_boundary(text, span[0], span[1])
        candidates.append(
            _make_candidate(
                article_id=article_id, block_index=block_index, block_type=block_type, full_text=text,
                match_text=match_text, span=span, key_type=key_type, rule=rule,
                normalized_label=normalized_label, span_boundary_valid=span_ok,
            )
        )

    # E1: structural heading phrase (unchanged from v1)
    if block_type == "heading":
        head_part = text.split("#")[0].strip()
        if head_part and not _VENUE_RE.search(head_part) and not _PLACE_POI_RE.search(head_part) and not _EVENT_RE.search(head_part):
            add(head_part, (0, len(head_part)), "VENUE", "E1_HEADING")

    # E2: hashtags (unchanged from v1)
    for tag in extract_hashtags(text):
        if len(tag) >= 2:
            idx = text.find(tag)
            add(tag, (idx, idx + len(tag)), "CULTURE_TOPIC", "E2_HASHTAG")

    # E3 (CHANGED): AREA via exact lexicon/alias lookup only — no suffix regex.
    lexicon = default_lexicon(repo_root)
    for mention_text, span, canonical in lexicon.find_all(text):
        add(mention_text, span, "AREA", "E3_AREA_LEXICON")

    # E4: place/venue lexical suffixes, now with a denylist for known
    # inflected/trivial false forms (spec §5.2: 점점/먹어/했던/이다/으로/에서).
    for m in _VENUE_RE.finditer(text):
        if m.group() in _REJECTED_MENTIONS:
            continue
        add(m.group(), m.span(), "VENUE", "E4_VENUE")
    for m in _PLACE_POI_RE.finditer(text):
        if m.group() in _REJECTED_MENTIONS:
            continue
        add(m.group(), m.span(), "PLACE_POI", "E4_PLACE_POI")

    # E5: event lexical patterns (unchanged from v1)
    for m in _EVENT_RE.finditer(text):
        add(m.group(), m.span(), "EVENT", "E5_EVENT")

    # E6: brand/product context (unchanged from v1)
    if any(w in text for w in _BRAND_CONTEXT_WORDS):
        for m in _QUOTED_RE.finditer(text):
            add(m.group(1), m.span(1), "BRAND", "E6_BRAND")
    if any(w in text for w in _PRODUCT_CONTEXT_WORDS):
        for m in _QUOTED_RE.finditer(text):
            add(m.group(1), m.span(1), "PRODUCT", "E6_PRODUCT")

    for m in _URL_RE.finditer(text):
        add(m.group(), m.span(), "OUTBOUND_LINK", "OUTBOUND_LINK")

    return candidates


def deduplicate_mentions(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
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


def extract_candidates_for_article(blocks: list[dict[str, Any]], normalized_label: str | None, repo_root: Path) -> list[dict[str, Any]]:
    all_candidates: list[dict[str, Any]] = []
    for b in blocks:
        if b["blockType"] == "byline":
            continue
        all_candidates.extend(
            extract_candidates_for_block(b["articleId"], b["blockIndex"], b["blockType"], b["cleanText"], normalized_label, repo_root)
        )
    return deduplicate_mentions(all_candidates)
