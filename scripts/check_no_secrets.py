#!/usr/bin/env python3
"""공개 tree에서 실제 credential 형태와 로컬 절대경로를 탐지한다."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from portfolio.validation import inspect_release_value  # noqa: E402


EXCLUDED_PARTS = {".git", ".venv", "__pycache__", ".pytest_cache", ".ipynb_checkpoints"}
TEXT_SUFFIXES = {".md", ".py", ".json", ".yaml", ".yml", ".txt", ".csv", ".toml", ".ipynb"}
PATTERNS = {
    "google_api_key": re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
    "bearer_literal": re.compile(r"Authorization\s*:\s*Bearer\s+[0-9A-Za-z._-]{12,}"),
    "openai_key": re.compile(r"sk-[0-9A-Za-z_-]{20,}"),
    "local_home": re.compile(r"/(?:home|Users)/[A-Za-z0-9._-]+/"),
    "windows_home": re.compile(r"[A-Za-z]:\\Users\\[^\\]+\\"),
}


def main() -> int:
    findings: list[tuple[str, str]] = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in EXCLUDED_PARTS for part in path.parts):
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for label, pattern in PATTERNS.items():
            if pattern.search(text):
                findings.append((path.relative_to(ROOT).as_posix(), label))

    release_root = ROOT / "data" / "public_release"
    for path in release_root.rglob("*.json"):
        payload = json.loads(path.read_text(encoding="utf-8"))
        inspect_release_value(payload, path.relative_to(ROOT).as_posix(), findings)
    for path, label in findings:
        print(f"{label}: {path}")
    print(f"findings={len(findings)}")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
