"""Semantic-chunk INPUT preparation — no embedding is computed here (spec §41-42).

Produces the text/hash/eligibility rows a future embedding step would
consume. Never imports an embedding library, never computes a vector.
"""
from __future__ import annotations

import hashlib
from typing import Any

import pandas as pd

TEXT_RECIPE_VERSION = "embedding_input@1"


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_title_embedding_input(article_index: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for r in article_index.itertuples():
        clean_title = r.rawTitle  # no separate cleaned-title field upstream; rawTitle is immutable and reused verbatim
        rows.append({
            "articleId": r.articleId,
            "chunkId": f"{r.articleId}_title",
            "blockIndexes": [],
            "chunkText": clean_title,
            "chunkTextHash": _hash(clean_title),
            "textRecipeVersion": TEXT_RECIPE_VERSION,
            "embeddingEligibility": "ELIGIBLE" if clean_title and clean_title.strip() else "INELIGIBLE_EMPTY",
        })
    return pd.DataFrame(rows)


def build_body_chunk_embedding_input(blocks: pd.DataFrame) -> pd.DataFrame:
    """Chunk recipe: a heading + its immediately adjacent paragraph block(s),
    up to the next heading. Falls back to a single paragraph-only chunk when
    an article has no headings at all.
    """
    rows = []
    for article_id, grp in blocks.groupby("articleId"):
        grp = grp.sort_values("blockIndex")
        current_chunk_blocks: list[Any] = []
        chunk_seq = 0

        def flush():
            nonlocal chunk_seq, current_chunk_blocks
            if not current_chunk_blocks:
                return
            chunk_seq += 1
            text = " ".join(b.cleanText for b in current_chunk_blocks if b.cleanText)
            block_indexes = [int(b.blockIndex) for b in current_chunk_blocks]
            rows.append({
                "articleId": article_id,
                "chunkId": f"{article_id}_chunk_{chunk_seq}",
                "blockIndexes": block_indexes,
                "chunkText": text,
                "chunkTextHash": _hash(text),
                "textRecipeVersion": TEXT_RECIPE_VERSION,
                "embeddingEligibility": "ELIGIBLE" if text.strip() else "INELIGIBLE_EMPTY",
            })
            current_chunk_blocks = []

        for b in grp.itertuples():
            if b.blockType == "byline":
                continue
            if b.blockType == "heading" and current_chunk_blocks:
                flush()
            current_chunk_blocks.append(b)
        flush()

    return pd.DataFrame(rows)
