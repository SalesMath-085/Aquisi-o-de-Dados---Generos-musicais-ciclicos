from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "dados_brutos"
INTERIM_DIR = PROJECT_ROOT / "dados_intermediarios"
PROCESSED_DIR = PROJECT_ROOT / "dados_tratados"
META_DIR = PROJECT_ROOT / "metadados"
REPORT_DIR = PROJECT_ROOT / "relatorios"

PROVENANCE_FIELDS = [
    "source",
    "entity",
    "request_url",
    "request_params_json",
    "method",
    "fetched_at_utc",
    "http_status",
    "content_type",
    "raw_path",
    "sha256",
    "bytes",
    "license",
    "notes",
]


def ensure_directories() -> None:
    for path in (RAW_DIR, INTERIM_DIR, PROCESSED_DIR, META_DIR, REPORT_DIR):
        path.mkdir(parents=True, exist_ok=True)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def project_relative(path: Path) -> str:
    return path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()


def atomic_write_bytes(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_bytes(content)
    tmp_path.replace(path)


def atomic_write_json(path: Path, value: Any) -> None:
    payload = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")
    atomic_write_bytes(path, payload)


def append_provenance(row: dict[str, Any]) -> None:
    ensure_directories()
    path = META_DIR / "proveniencia.csv"
    exists = path.exists()
    normalized = {key: row.get(key, "") for key in PROVENANCE_FIELDS}
    with path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=PROVENANCE_FIELDS)
        if not exists:
            writer.writeheader()
        writer.writerow(normalized)


def normalize_text(value: Any) -> str:
    text = "" if value is None else str(value)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = text.casefold()
    text = text.replace("&", " and ")
    text = re.sub(r"\([^)]*(?:version|edit|mix|remaster|mono|stereo)[^)]*\)", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalized_artist_for_search(value: Any) -> str:
    text = "" if value is None else str(value)
    text = re.sub(r"\s*[\[(](?:feat(?:uring)?\.?|with)\b.*?[\])]", "", text, flags=re.I)
    text = re.split(r"\s+(?:feat(?:uring)?\.?|with)\s+", text, maxsplit=1, flags=re.I)[0]
    return text.strip()


def require_contact() -> str:
    contact = os.environ.get("MUSIC_DATA_CONTACT", "").strip()
    if not contact or contact == "SEU_EMAIL_OU_URL_PUBLICA":
        raise RuntimeError(
            "Defina MUSIC_DATA_CONTACT com um e-mail acadêmico ou URL pública antes da coleta."
        )
    return contact


@dataclass
class PoliteSession:
    session: Any
    min_interval_seconds: float
    last_request_monotonic: float = 0.0

    def get(self, url: str, **kwargs: Any) -> Any:
        elapsed = time.monotonic() - self.last_request_monotonic
        wait = self.min_interval_seconds - elapsed
        if wait > 0:
            time.sleep(wait)
        response = self.session.get(url, **kwargs)
        self.last_request_monotonic = time.monotonic()
        return response


def iter_csv(path: Path) -> Iterable[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        yield from csv.DictReader(handle)

