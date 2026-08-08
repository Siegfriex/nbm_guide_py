#!/usr/bin/env python3
"""공개 release와 upstream gate를 한 번에 검증한다."""

from __future__ import annotations

import json
from pathlib import Path

from portfolio.io import load_json, repository_root, release_root
from portfolio.validation import validate_release


def main() -> int:
    root = repository_root(Path(__file__).resolve())
    snapshot = load_json(root / "data" / "evidence" / "source_snapshot.json")
    release_dir = release_root(snapshot["release"]["releaseId"], root)
    report = validate_release(release_dir)
    gate = load_json(root / "data" / "evidence" / "upstream_gates" / "m14r1_final_gate.json")
    report["validationStatus"] = gate["validationStatus"]
    report["promotionVerdict"] = gate["promotionVerdict"]
    report["pass"] = (
        report["pass"]
        and gate["promotionVerdict"] == "FRONTEND_READY"
        and gate["hashMismatch"] == 0
        and gate["secretLeak"] == 0
    )
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
