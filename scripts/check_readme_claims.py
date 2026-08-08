#!/usr/bin/env python3
"""README의 claim marker 값이 Claim Registry와 같은지 검사한다."""

from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MARKER = re.compile(r"<!--\s*claim:([A-Z0-9_]+)\s*-->(.*?)<!--\s*/claim\s*-->", re.DOTALL)


def main() -> int:
    claims = json.loads((ROOT / "data/evidence/portfolio_claims.json").read_text(encoding="utf-8"))
    expected = {
        row["claimId"]: str(row.get("displayValue", row["value"]))
        for row in claims["claims"]
    }
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    found = {claim_id: value.strip() for claim_id, value in MARKER.findall(text)}
    mismatches = {
        claim_id: {"expected": expected.get(claim_id), "actual": value}
        for claim_id, value in found.items()
        if expected.get(claim_id) != value
    }
    missing = sorted(set(expected) - set(found))
    print(json.dumps({"mismatches": mismatches, "missingMarkers": missing}, ensure_ascii=False, indent=2))
    return 1 if mismatches or missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
