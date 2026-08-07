"""Autonomous LLM Gold: span validation, cross-agent agreement, and
adjudication (MBN LOCAL DATA AUTOPILOT spec §15, §17-19).

This module contains no LLM calls — it only validates/aggregates structured
output that generator/verifier/adjudicator agents (run via the Agent/Workflow
tool from a notebook) have already produced. Keeping it here (not in a
notebook) is what makes the aggregation logic itself unit-testable and
reusable across iterations.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

ALLOWED_KEY_TYPES = (
    "PLACE_POI", "VENUE", "AREA", "EVENT", "CULTURE_TOPIC", "PRODUCT", "BRAND", "OUTBOUND_LINK", "NONE",
)

GOLD_CONFIRMED_THRESHOLD = 0.85
GOLD_PROVISIONAL_THRESHOLD = 0.70

_WEIGHTS = {
    "generatorAgreement": 0.30,
    "verifierAgreement": 0.25,
    "spanAgreement": 0.20,
    "typeAgreement": 0.15,
    "evidenceQuality": 0.10,
}


@dataclass
class SpanValidationResult:
    valid: bool
    reason: str | None = None


def validate_mention(mention_text: str, normalized_mention: str, key_type: str, evidence_block_text: str) -> SpanValidationResult:
    """spec §15 — reject (LLM_REJECT) anything that fails literal-substring
    or basic-shape checks before it ever reaches a verifier."""
    if key_type not in ALLOWED_KEY_TYPES:
        return SpanValidationResult(False, f"disallowed keyType: {key_type}")
    if key_type == "NONE":
        return SpanValidationResult(True)  # NONE is an article/block judgment, not a mention span
    if not mention_text or not mention_text.strip():
        return SpanValidationResult(False, "empty mentionText")
    if not normalized_mention or not normalized_mention.strip():
        return SpanValidationResult(False, "empty normalizedMention")
    if mention_text not in (evidence_block_text or ""):
        return SpanValidationResult(False, "mentionText is not a literal substring of the evidence block (possible hallucination)")
    return SpanValidationResult(True)


def _majority_type(candidates: list[dict[str, Any]]) -> tuple[str | None, float]:
    if not candidates:
        return None, 0.0
    counts: dict[str, int] = {}
    for c in candidates:
        counts[c["keyType"]] = counts.get(c["keyType"], 0) + 1
    best_type = max(counts, key=counts.get)
    agreement = counts[best_type] / len(candidates)
    return best_type, agreement


def _span_agreement(candidates: list[dict[str, Any]]) -> float:
    if len(candidates) <= 1:
        return 1.0 if candidates else 0.0
    spans = {c["normalizedMention"].strip() for c in candidates}
    return 1.0 / len(spans)  # 1.0 if every generator produced the identical normalized span


@dataclass
class AdjudicationResult:
    goldStatus: str
    goldConfidence: float
    keyType: str | None
    normalizedMention: str | None
    generatorAgreement: float
    verifierAgreement: float
    spanAgreement: float
    typeAgreement: float
    evidenceQuality: float
    reasonCode: str


def adjudicate_mention(
    generator_candidates: list[dict[str, Any]],
    verifier_verdicts: list[dict[str, Any]],
    evidence_text: str,
) -> AdjudicationResult:
    """spec §17-19. ``generator_candidates`` are already span-validated (only
    ones that passed :func:`validate_mention`). ``verifier_verdicts`` are
    ACCEPT/ACCEPT_WITH_CORRECTION/REJECT/ABSTAIN for this specific mention
    (already matched to it by the caller).
    """
    if not generator_candidates:
        return AdjudicationResult(
            goldStatus="LLM_ABSTAIN", goldConfidence=0.0, keyType=None, normalizedMention=None,
            generatorAgreement=0.0, verifierAgreement=0.0, spanAgreement=0.0, typeAgreement=0.0,
            evidenceQuality=0.0, reasonCode="no_generator_candidate",
        )

    key_type, type_agreement = _majority_type(generator_candidates)
    generator_agreement = len(generator_candidates) / max(len(generator_candidates), 1)  # of those that proposed this mention at all
    span_agreement = _span_agreement(generator_candidates)
    normalized_mention = generator_candidates[0]["normalizedMention"]

    hard_reject = any(v["verdict"] == "REJECT" for v in verifier_verdicts)
    accepts = [v for v in verifier_verdicts if v["verdict"] in ("ACCEPT", "ACCEPT_WITH_CORRECTION")]
    verifier_agreement = len(accepts) / len(verifier_verdicts) if verifier_verdicts else 0.0

    evidence_quality = 1.0 if evidence_text and evidence_text.strip() else 0.0

    if hard_reject:
        return AdjudicationResult(
            goldStatus="LLM_REJECT", goldConfidence=0.0, keyType=key_type, normalizedMention=normalized_mention,
            generatorAgreement=generator_agreement, verifierAgreement=verifier_agreement, spanAgreement=span_agreement,
            typeAgreement=type_agreement, evidenceQuality=evidence_quality, reasonCode="hard_verifier_reject",
        )

    confirmation_gate = (
        len({c["keyType"] for c in generator_candidates}) == 1 or type_agreement >= (2 / max(len(generator_candidates), 1))
    ) and len(accepts) >= 1 and not hard_reject

    score = (
        _WEIGHTS["generatorAgreement"] * generator_agreement
        + _WEIGHTS["verifierAgreement"] * verifier_agreement
        + _WEIGHTS["spanAgreement"] * span_agreement
        + _WEIGHTS["typeAgreement"] * type_agreement
        + _WEIGHTS["evidenceQuality"] * evidence_quality
    )
    score = max(0.0, min(1.0, score))

    if not confirmation_gate:
        status = "LLM_CONFLICT"
        reason = "confirmation_gate_failed"
    elif score >= GOLD_CONFIRMED_THRESHOLD:
        status = "LLM_GOLD_CONFIRMED"
        reason = "meets_confirmed_threshold"
    elif score >= GOLD_PROVISIONAL_THRESHOLD:
        status = "LLM_GOLD_PROVISIONAL"
        reason = "meets_provisional_threshold"
    else:
        status = "LLM_CONFLICT"
        reason = "below_provisional_threshold"

    return AdjudicationResult(
        goldStatus=status, goldConfidence=round(score, 4), keyType=key_type, normalizedMention=normalized_mention,
        generatorAgreement=round(generator_agreement, 4), verifierAgreement=round(verifier_agreement, 4),
        spanAgreement=round(span_agreement, 4), typeAgreement=round(type_agreement, 4),
        evidenceQuality=evidence_quality, reasonCode=reason,
    )
