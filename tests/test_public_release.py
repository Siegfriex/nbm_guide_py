import json
import math
from pathlib import Path

from portfolio.io import load_json, release_root
from portfolio.ranking import available_feature_score
from portfolio.similarity import body_similarity
from portfolio.validation import inspect_release_value, validate_release


ROOT = Path(__file__).resolve().parents[1]
RELEASE_ID = "mbn-guide-701011c9608e4524"


def test_release_integrity() -> None:
    report = validate_release(release_root(RELEASE_ID, ROOT))
    assert report["pass"], report


def test_frontend_ready_gate() -> None:
    gate = load_json(ROOT / "data/evidence/upstream_gates/m14r1_final_gate.json")
    assert gate["promotionVerdict"] == "FRONTEND_READY"
    assert gate["hashMismatch"] == 0
    assert gate["secretLeak"] == 0


def test_body_similarity_formula() -> None:
    assert body_similarity(0.8, 0.6) == 0.74


def test_missing_feature_is_not_zero() -> None:
    score, contributions, active = available_feature_score(
        {"semantic": 0.8, "direct": 1.0, "temporal": None},
        {"semantic": 0.6, "direct": 0.3, "temporal": 0.1},
    )
    assert math.isclose(active, 0.9)
    assert round(score, 6) == round(0.8 * 0.6 / 0.9 + 1.0 * 0.3 / 0.9, 6)
    assert "temporal" not in contributions


def test_release_has_no_forbidden_internal_payload() -> None:
    findings: list[tuple[str, str]] = []
    for path in release_root(RELEASE_ID, ROOT).glob("*.json"):
        payload = json.loads(path.read_text(encoding="utf-8"))
        inspect_release_value(payload, path.name, findings)
    assert findings == []
