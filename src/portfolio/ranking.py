"""M12의 missing-feature-aware 점수 결합을 공개 sample로 재현한다."""

from __future__ import annotations

from collections.abc import Mapping


def available_feature_score(
    values: Mapping[str, float | None], weights: Mapping[str, float]
) -> tuple[float, dict[str, float], float]:
    """존재하는 feature만 분모에 포함해 base score와 기여도를 계산한다."""
    active = {
        name: (float(values[name]), float(weight))
        for name, weight in weights.items()
        if name in values and values[name] is not None
    }
    weight_sum = sum(weight for _, weight in active.values())
    if weight_sum <= 0:
        raise ValueError("사용 가능한 ranking feature가 없습니다.")
    contributions = {
        name: value * weight / weight_sum
        for name, (value, weight) in active.items()
    }
    return sum(contributions.values()), contributions, weight_sum
