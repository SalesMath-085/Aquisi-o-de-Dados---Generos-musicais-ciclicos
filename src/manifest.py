from __future__ import annotations

import csv
from pathlib import Path

from .common import PROJECT_ROOT, sha256_bytes


EXCLUDED_PARTS = {".venv", ".pytest_cache", "__pycache__", ".ipynb_checkpoints"}
EXCLUDED_NAMES = {"entrega_trabalho1.zip", "manifesto_arquivos.csv", "entrega_trabalho1.sha256"}


def build_manifest() -> Path:
    output = PROJECT_ROOT / "manifesto_arquivos.csv"
    files = sorted(
        path
        for path in PROJECT_ROOT.rglob("*")
        if path.is_file()
        and not (set(path.relative_to(PROJECT_ROOT).parts) & EXCLUDED_PARTS)
        and path.name not in EXCLUDED_NAMES
    )
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["path", "bytes", "sha256"])
        writer.writeheader()
        for path in files:
            content = path.read_bytes()
            writer.writerow(
                {
                    "path": path.relative_to(PROJECT_ROOT).as_posix(),
                    "bytes": len(content),
                    "sha256": sha256_bytes(content),
                }
            )
    return output


if __name__ == "__main__":
    print(build_manifest())

