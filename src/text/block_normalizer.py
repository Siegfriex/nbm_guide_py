"""Mention-level text normalization for culture-key extraction.

Distinct from :mod:`src.text.clean`, which normalizes whole block text.
These helpers operate on short extracted mention spans (a place/venue/event
name candidate), stripping trailing Korean particles and surrounding
punctuation without altering the underlying evidence text stored alongside.
"""
from __future__ import annotations

import re

from src.text.clean import normalize_whitespace

_TRAILING_PARTICLES_RE = re.compile(r"(에서|에는|에도|으로는|으로|에게|까지|부터|이나|에는|는|은|이|가|을|를|의|도|만)$")
_WRAPPING_PUNCT_RE = re.compile(r"^[\"'“”‘’\[\(【<]+|[\"'“”‘’\]\)】>]+$")
_HASHTAG_RE = re.compile(r"#([^\s#]+)")


def normalize_mention(raw_mention: str) -> str:
    text = normalize_whitespace(raw_mention)
    text = _WRAPPING_PUNCT_RE.sub("", text)
    stripped = _TRAILING_PARTICLES_RE.sub("", text)
    # Only strip a particle if it leaves a non-trivial remainder — avoids
    # eating an entire 1-2 char mention that happens to end in a particle-like syllable.
    return stripped if len(stripped) >= 2 else text


def extract_hashtags(text: str) -> list[str]:
    return [normalize_mention(tag) for tag in _HASHTAG_RE.findall(text)]


def mention_key(article_id: str, key_type: str, normalized_mention: str) -> str:
    return f"{article_id}::{key_type}::{normalized_mention}"
