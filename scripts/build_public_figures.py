#!/usr/bin/env python3
"""Claim Registry에서 README용 집계 그림을 재생성한다."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/images/data"


def save_bar(filename: str, title: str, labels: list[str], values: list[float], color: str) -> None:
    fig, ax = plt.subplots(figsize=(8, 4.5))
    bars = ax.bar(labels, values, color=color)
    ax.set_title(title, fontweight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    ax.bar_label(bars, fmt="%g", padding=3)
    ax.set_ylim(0, max(values) * 1.18 if max(values) else 1)
    fig.tight_layout()
    fig.savefig(OUTPUT / filename, dpi=160)
    plt.close(fig)


def main() -> int:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    registry = json.loads((ROOT / "data/evidence/portfolio_claims.json").read_text(encoding="utf-8"))
    claims = {row["claimId"]: row["value"] for row in registry["claims"]}
    save_bar(
        "geo_resolution.png",
        "TourAPI resolution state",
        ["Resolved", "Ambiguous", "Not found"],
        [claims["M7_RESOLVED_COUNT"], claims["M7_AMBIGUOUS_COUNT"], claims["M7_NOT_FOUND_COUNT"]],
        "#3f7f6b",
    )
    save_bar(
        "embedding_spaces.png",
        "Frozen BGE-M3 vector rows",
        ["Title", "Body chunk", "Entity"],
        [claims["M8_TITLE_VECTOR_COUNT"], claims["M8_BODY_CHUNK_COUNT"], claims["M8_ENTITY_VECTOR_COUNT"]],
        "#7467ad",
    )
    save_bar(
        "release_projection.png",
        "Public frontend projection",
        ["Article", "Place", "Recommendation", "Story"],
        [claims["ARTICLE_COUNT"], claims["PROJECTED_PLACE_COUNT"], claims["PROJECTED_RECOMMENDATION_COUNT"], claims["STORY_COUNT"]],
        "#d47a43",
    )
    print(f"figures=3 output={OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
