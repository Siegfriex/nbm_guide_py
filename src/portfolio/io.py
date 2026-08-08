"""공개 snapshot 파일을 일관된 경로와 인코딩으로 읽는다."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def repository_root(start: Path | None = None) -> Path:
    """현재 파일 또는 지정 경로에서 공개 저장소 루트를 찾는다."""
    candidate = (start or Path.cwd()).resolve()
    for path in (candidate, *candidate.parents):
        if (path / "data" / "public_release").exists() and (path / "config").exists():
            return path
    return Path(__file__).resolve().parents[2]


def release_root(release_id: str, root: Path | None = None) -> Path:
    """releaseId에 대응하는 immutable 공개 release 경로를 반환한다."""
    base = root or repository_root()
    path = base / "data" / "public_release" / release_id
    if not path.is_dir():
        raise FileNotFoundError(f"공개 release를 찾을 수 없습니다: {release_id}")
    return path


def load_json(path: Path) -> Any:
    """UTF-8 JSON을 읽는다."""
    return json.loads(path.read_text(encoding="utf-8"))
