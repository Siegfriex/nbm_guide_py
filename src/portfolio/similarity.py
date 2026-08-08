"""공개 sample에서 M9 BODY_ONLY 수식을 재현한다."""

from __future__ import annotations

import numpy as np


def body_similarity(
    body_max_similarity: float | np.ndarray,
    body_top3_mean_similarity: float | np.ndarray,
    max_weight: float = 0.70,
    top3_weight: float = 0.30,
) -> float | np.ndarray:
    """M9 고정 수식으로 article body 유사도를 계산한다."""
    if not np.isclose(max_weight + top3_weight, 1.0):
        raise ValueError("body similarity weight 합은 1이어야 합니다.")
    return max_weight * body_max_similarity + top3_weight * body_top3_mean_similarity


def formula_mismatch_count(frame, tolerance: float = 1e-6) -> int:
    """공개 semantic sample의 저장값과 재계산값 불일치 수를 계산한다."""
    recomputed = body_similarity(frame["bodyMaxSimilarity"], frame["bodyTop3MeanSimilarity"])
    return int((np.abs(recomputed - frame["bodySimilarity"]) > tolerance).sum())
