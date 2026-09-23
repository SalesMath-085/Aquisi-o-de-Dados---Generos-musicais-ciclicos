from __future__ import annotations

import json
import re
import time
from typing import Any

import pandas as pd
import requests
from lxml import html

from .common import (
    INTERIM_DIR,
    RAW_DIR,
    PoliteSession,
    append_provenance,
    atomic_write_bytes,
    ensure_directories,
    project_relative,
    require_contact,
    sha256_bytes,
    utc_now,
)


START_YEAR = 1946
END_YEAR = 2025
PAGE_URL = "https://en.wikipedia.org/wiki/List_of_Billboard_Year-End_number-one_singles_and_albums"
ROBOTS_URL = "https://en.wikipedia.org/robots.txt"
LICENSE = "CC BY-SA 4.0"
RAW_PAGE = RAW_DIR / "wikipedia" / "billboard_year_end_number_one_singles_and_albums.html"


def _headers(contact: str) -> dict[str, str]:
    return {
        "User-Agent": f"CiclosMusicaisAcademico/1.0 ({contact})",
        "Accept-Language": "en-US,en;q=0.8",
    }


def _request_with_retry(client: PoliteSession, url: str, attempts: int = 5) -> requests.Response:
    last_error: Exception | None = None
    last_response: requests.Response | None = None
    for attempt in range(attempts):
        try:
            response = client.get(url, timeout=(10, 45))
            last_response = response
            if response.status_code == 429 or response.status_code >= 500:
                retry_after = response.headers.get("Retry-After")
                delay = float(retry_after) if retry_after and retry_after.isdigit() else 2.0 ** (attempt + 1)
                wait = min(60.0, max(2.0, delay))
                print(
                    f"Wikipedia respondeu HTTP {response.status_code} para {url}; "
                    f"nova tentativa em {wait:.0f}s.",
                    flush=True,
                )
                time.sleep(wait)
                continue
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            last_error = exc
            if attempt + 1 == attempts:
                raise
            time.sleep(min(60.0, 2.0 ** (attempt + 1)))
    if last_response is not None:
        raise requests.HTTPError(
            f"HTTP {last_response.status_code} persistente para {url}", response=last_response
        )
    if last_error is not None:
        raise last_error
    raise RuntimeError(f"Falha de requisicao sem resposta para {url}")


def _record_response(response: requests.Response, path: Any, entity: str, notes: str) -> None:
    atomic_write_bytes(path, response.content)
    append_provenance(
        {
            "source": "Wikipedia",
            "entity": entity,
            "request_url": response.url,
            "request_params_json": json.dumps({}, ensure_ascii=False),
            "method": "HTTP GET + raspagem direta de tabela HTML",
            "fetched_at_utc": utc_now(),
            "http_status": response.status_code,
            "content_type": response.headers.get("Content-Type", ""),
            "raw_path": project_relative(path),
            "sha256": sha256_bytes(response.content),
            "bytes": len(response.content),
            "license": LICENSE,
            "notes": notes,
        }
    )


def fetch_raw() -> None:
    ensure_directories()
    contact = require_contact()
    session = requests.Session()
    session.headers.update(_headers(contact))
    client = PoliteSession(session, min_interval_seconds=2.0)

    robots_path = RAW_DIR / "wikipedia" / "robots.txt"
    if not robots_path.exists():
        response = _request_with_retry(client, ROBOTS_URL)
        _record_response(
            response,
            robots_path,
            "robots.txt",
            "Consultado antes da raspagem; coleta restrita a uma pagina publica de artigo.",
        )

    if not RAW_PAGE.exists():
        response = _request_with_retry(client, PAGE_URL)
        _record_response(
            response,
            RAW_PAGE,
            "Billboard Year-End number-one singles and albums",
            "HTML bruto preservado sem alteracoes; somente as colunas de singles sao extraidas.",
        )


def _cell_lines(cell: Any) -> list[str]:
    clone = html.fromstring(html.tostring(cell, encoding="unicode"))
    for sup in clone.xpath(".//sup"):
        sup.drop_tree()
    for br in clone.xpath(".//br"):
        br.tail = "\n" + (br.tail or "")
    text = clone.text_content()
    return [re.sub(r"\s+", " ", line).strip().strip('"') for line in text.splitlines() if line.strip()]


def _split_title_components(title: str) -> list[str]:
    parts = [part.strip().strip('"') for part in title.split('"/"')]
    return [part for part in parts if part]


def _parse_single_cell(cell: Any) -> list[tuple[str, str]]:
    lines = _cell_lines(cell)
    if not lines or lines[0] in {"—", "-", "N/A"}:
        return []
    if len(lines) >= 2 and len(lines) % 2 == 0:
        return [(lines[index], lines[index + 1]) for index in range(0, len(lines), 2)]

    links = [
        re.sub(r"\s+", " ", link.text_content()).strip()
        for link in cell.xpath(".//a[not(starts-with(@href, '#cite'))]")
        if link.text_content().strip()
    ]
    if len(links) >= 2:
        return [(links[0], " & ".join(links[1:]))]
    return []


def _find_main_table(document: Any) -> Any:
    candidates = []
    for table in document.xpath("//table"):
        header = re.sub(r"\s+", " ", table.text_content()).casefold()
        if "r&b" in header and "country" in header and "single" in header and "album" in header:
            candidates.append(table)
    if not candidates:
        raise ValueError("Tabela consolidada Billboard Year-End nao encontrada no HTML bruto.")
    return max(candidates, key=lambda table: len(table.xpath(".//tr")))


def parse_raw(start_year: int = START_YEAR, end_year: int = END_YEAR) -> pd.DataFrame:
    if not RAW_PAGE.exists():
        raise FileNotFoundError(f"HTML bruto ausente: {RAW_PAGE}")
    document = html.fromstring(RAW_PAGE.read_bytes())
    table = _find_main_table(document)
    categories = ((1, "Pop"), (3, "R&B/Soul/Hip-Hop"), (5, "Country"))
    rows: list[dict[str, Any]] = []
    for tr in table.xpath(".//tr"):
        cells = tr.xpath("./th|./td")
        if len(cells) < 7:
            continue
        year_text = re.sub(r"\D", "", cells[0].text_content())
        if len(year_text) != 4:
            continue
        year = int(year_text)
        if year < start_year or year > end_year:
            continue
        for cell_index, category in categories:
            source_entries = _parse_single_cell(cells[cell_index])
            for chart_entry, (source_title, artist) in enumerate(source_entries, start=1):
                title_components = _split_title_components(source_title)
                for title_component, title in enumerate(title_components, start=1):
                    rows.append(
                        {
                            "chart_year": year,
                            "chart_category": category,
                            "chart_entry": chart_entry,
                            "title_component": title_component,
                            "rank": 1,
                            "title_raw": title,
                            "source_title_raw": source_title,
                            "artist_raw": artist,
                            "source_url": PAGE_URL,
                            "raw_html_path": project_relative(RAW_PAGE),
                        }
                    )
    result = pd.DataFrame(rows)
    if result.empty:
        raise ValueError("Nenhuma linha foi extraida da tabela consolidada.")
    key = ["chart_year", "chart_category", "chart_entry", "title_component"]
    result = result.sort_values(key, kind="stable").reset_index(drop=True)
    if result.duplicated(key).any():
        raise ValueError("Componente duplicado na mesma entrada anual e categoria.")
    output = INTERIM_DIR / "wikipedia_chart_entries.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(output, index=False, encoding="utf-8")
    return result


def collect(years: range | list[int] | tuple[int, ...] = range(START_YEAR, END_YEAR + 1)) -> pd.DataFrame:
    selected = list(years)
    if not selected:
        raise ValueError("Informe pelo menos um ano.")
    fetch_raw()
    return parse_raw(min(selected), max(selected))
