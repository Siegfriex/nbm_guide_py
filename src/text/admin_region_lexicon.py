"""Loader for the pilot-local administrative-region lexicon (config/geo/admin_regions_kr_v1.yaml).

Used by culture_key_rules_v3+ to emit AREA candidates via exact/alias
lookup instead of suffix matching (see 03a.1 refinement spec §5.1).
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml


class AdminRegionLexicon:
    def __init__(self, path: Path):
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        self.version = data["version"]
        self.source_note = data["sourceNote"]

        self.mention_to_canonical: dict[str, str] = {}
        self.mention_to_type: dict[str, str] = {}
        all_mentions = []
        for region in data["regions"]:
            canonical = region["canonicalName"]
            for mention in [canonical, *region.get("aliases", [])]:
                self.mention_to_canonical[mention] = canonical
                self.mention_to_type[mention] = region["regionType"]
                all_mentions.append(mention)
        for region in data.get("composite_regions", []):
            canonical = region["canonicalName"]
            self.mention_to_canonical[canonical] = canonical
            self.mention_to_type[canonical] = region["regionType"]
            all_mentions.append(canonical)

        # Longest-match-first so "경기도 고양" matches before "경기도" or "고양" alone.
        ordered = sorted(set(all_mentions), key=len, reverse=True)
        self._pattern = re.compile("|".join(re.escape(m) for m in ordered))

    def find_all(self, text: str) -> list[tuple[str, tuple[int, int], str]]:
        """Return [(mention_text, span, canonicalName), ...] for exact lexicon hits."""
        results = []
        for m in self._pattern.finditer(text):
            mention = m.group()
            results.append((mention, m.span(), self.mention_to_canonical[mention]))
        return results


_DEFAULT_LEXICON: AdminRegionLexicon | None = None


def default_lexicon(repo_root: Path) -> AdminRegionLexicon:
    global _DEFAULT_LEXICON
    if _DEFAULT_LEXICON is None:
        _DEFAULT_LEXICON = AdminRegionLexicon(repo_root / "config" / "geo" / "admin_regions_kr_v1.yaml")
    return _DEFAULT_LEXICON
