"""Extractive why-it-matters drafts, evidence-constrained (spec §33).

No free-generation: the draft is either the literal next paragraph block
after the mention's evidence block, or (if none) a truncation of the
article's own cleanBody — never a fact not present in the source article.
"""
from __future__ import annotations

from typing import Any

import pandas as pd


def build_why_it_matters_drafts(
    entity_candidates: pd.DataFrame, blocks_by_article: dict[str, pd.DataFrame], body_by_article: dict[str, str]
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    if not len(entity_candidates):
        return pd.DataFrame(rows)

    for _, ent in entity_candidates.iterrows():
        source_article = ent["articleIds"][0] if ent["articleIds"] else None
        evidence_block_index = min(ent["evidenceBlockIndexes"]) if ent["evidenceBlockIndexes"] else None
        draft = ""
        if source_article in blocks_by_article and evidence_block_index is not None:
            blocks = blocks_by_article[source_article]
            after = blocks[(blocks["blockIndex"] > evidence_block_index) & (blocks["blockType"] == "paragraph")]
            if len(after):
                draft = after.iloc[0]["cleanText"][:220]
        if not draft and source_article in body_by_article:
            draft = (body_by_article[source_article] or "")[:220]

        rows.append({
            "entityCandidateId": ent["entityCandidateId"],
            "whyItMattersDraft": draft,
            "sourceArticleIds": ent["articleIds"],
            "sourceBlockIndexes": ent["evidenceBlockIndexes"],
            # spec §33 names "LLM_EVIDENCE_CONSTRAINED" as one acceptable method, but this
            # implementation makes zero LLM calls (pure extractive truncation) — labeling it
            # otherwise would misrepresent provenance, so "EXTRACTIVE" is used instead.
            "generationMethod": "EXTRACTIVE" if draft else "NO_EVIDENCE_AVAILABLE",
            "modelId": "n/a_no_llm_call",
            "promptVersion": "n/a_extractive",
            "confidence": 1.0 if draft else 0.0,
        })
    return pd.DataFrame(rows)
