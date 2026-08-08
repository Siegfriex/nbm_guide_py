#!/usr/bin/env python3
"""README의 상대 파일 link와 image가 실제로 존재하는지 검사한다."""

from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")


def main() -> int:
    missing = []
    for markdown in [ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md"))]:
        text = markdown.read_text(encoding="utf-8")
        for target in LINK.findall(text):
            target = target.split("#", 1)[0]
            if not target or target.startswith(("http://", "https://", "mailto:")):
                continue
            path = (markdown.parent / target).resolve()
            if not path.exists():
                missing.append(f"{markdown.relative_to(ROOT)} -> {target}")
    print(f"missing_links={len(missing)}")
    for item in missing:
        print(item)
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
