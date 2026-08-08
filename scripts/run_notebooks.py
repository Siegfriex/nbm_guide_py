#!/usr/bin/env python3
"""격리된 임시 kernelspec으로 모든 공개 Notebook을 Restart→Run All한다."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOKS = [
    "00공개스냅샷검증.ipynb",
    "01장소검증과지오코딩증거.ipynb",
    "02임베딩과의미관계검증.ipynb",
    "03추천순위화재현.ipynb",
    "04릴리스무결성검증.ipynb",
]


def prepare_kernel() -> None:
    """repository 밖으로 노출하지 않는 임시 kernelspec을 만든다."""
    kernel_dir = ROOT / "artifacts/jupyter/kernels/nbm-guide-public"
    kernel_dir.mkdir(parents=True, exist_ok=True)
    spec = {
        "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
        "display_name": "MBN GUIDE Public Evidence",
        "language": "python",
    }
    (kernel_dir / "kernel.json").write_text(json.dumps(spec), encoding="utf-8")
    current = os.environ.get("JUPYTER_PATH")
    os.environ["JUPYTER_PATH"] = str(ROOT / "artifacts/jupyter") + (os.pathsep + current if current else "")


def main() -> int:
    prepare_kernel()
    for name in NOTEBOOKS:
        path = ROOT / "notebooks" / name
        notebook = nbformat.read(path, as_version=4)
        client = NotebookClient(
            notebook,
            timeout=120,
            kernel_name="nbm-guide-public",
            resources={"metadata": {"path": str(ROOT)}},
        )
        client.execute()
        for cell in notebook.cells:
            # 실행 시각은 검증 결과가 아니며 byte 재현성을 깨므로 저장 전에 제거한다.
            cell.metadata.pop("execution", None)
        nbformat.write(notebook, path)
        print(f"PASS {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
