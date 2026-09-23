from __future__ import annotations

import json
import csv
from pathlib import Path
from typing import Any

import pandas as pd

from .common import INTERIM_DIR, META_DIR, PROCESSED_DIR, RAW_DIR, REPORT_DIR, sha256_bytes, utc_now


def _safe_pct(numerator: int, denominator: int) -> float:
    return round(100.0 * numerator / denominator, 2) if denominator else 0.0


def validate() -> dict[str, Any]:
    chart = pd.read_csv(PROCESSED_DIR / "chart_tracks.csv")
    genres = pd.read_csv(PROCESSED_DIR / "track_genres.csv")
    yearly = pd.read_csv(PROCESSED_DIR / "genre_year.csv")
    per_year = chart.groupby("chart_year").agg(
        rows=("chart_category", "size"),
        unique_categories=("chart_category", "nunique"),
    )
    per_year["categories_ok"] = per_year["unique_categories"].between(2, 3) & per_year["rows"].ge(
        per_year["unique_categories"]
    )
    event_key = ["chart_year", "chart_category", "chart_entry", "title_component"]
    duplicates = int(chart.duplicated(event_key).sum())
    matched = int(chart["matched"].fillna(False).sum())
    with_genre = int(chart["recording_mbid"].isin(genres["recording_mbid"]).sum()) if not genres.empty else 0

    raw_files = sorted(path for path in RAW_DIR.rglob("*") if path.is_file())
    hashes = {str(path.relative_to(RAW_DIR.parent)): sha256_bytes(path.read_bytes()) for path in raw_files}
    provenance_hashes: dict[str, str] = {}
    provenance_rows = 0
    for provenance_path in sorted(META_DIR.glob("proveniencia*.csv")):
        with provenance_path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                provenance_rows += 1
                raw_path = (row.get("raw_path") or row.get("raw_file") or "").strip()
                raw_path = raw_path.removeprefix("../")
                if raw_path:
                    provenance_hashes[raw_path] = (row.get("sha256") or "").strip()
    raw_without_provenance = sorted(set(hashes) - set(provenance_hashes))
    provenance_hash_mismatches = sorted(
        path for path, digest in hashes.items() if path in provenance_hashes and provenance_hashes[path] != digest
    )
    report: dict[str, Any] = {
        "generated_at_utc": utc_now(),
        "chart_rows": int(len(chart)),
        "columns_chart_tracks": int(len(chart.columns)),
        "year_min": int(chart["chart_year"].min()),
        "year_max": int(chart["chart_year"].max()),
        "years": int(chart["chart_year"].nunique()),
        "duplicate_event_key": duplicates,
        "all_year_categories_valid": bool(per_year["categories_ok"].all()),
        "matched_rows": matched,
        "match_rate_percent": _safe_pct(matched, len(chart)),
        "rows_with_genre": with_genre,
        "genre_coverage_percent_all_rows": _safe_pct(with_genre, len(chart)),
        "genre_relations": int(len(genres)),
        "genre_year_rows": int(len(yearly)),
        "raw_file_count": len(raw_files),
        "provenance_rows": provenance_rows,
        "raw_files_without_provenance": raw_without_provenance,
        "provenance_hash_mismatches": provenance_hash_mismatches,
        "raw_sha256": hashes,
        "checks": {
            "at_least_100_rows": len(chart) >= 100,
            "at_least_10_columns": len(chart.columns) >= 10,
            "no_duplicate_event_key": duplicates == 0,
            "all_years_valid": bool(per_year["categories_ok"].all()),
            "raw_files_exist": bool(raw_files),
            "provenance_exists": (META_DIR / "proveniencia.csv").exists(),
            "all_raw_files_have_provenance": not raw_without_provenance,
            "all_provenance_hashes_match": not provenance_hash_mismatches,
            "csv_and_parquet_exist": all(
                (PROCESSED_DIR / f"{name}.{suffix}").exists()
                for name in ("chart_tracks", "track_genres", "genre_year")
                for suffix in ("csv", "parquet")
            ),
        },
        "per_year": per_year.reset_index().to_dict(orient="records"),
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "auditoria_qualidade.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = [
        "# Auditoria de qualidade",
        "",
        f"Gerada em: {report['generated_at_utc']}",
        "",
        f"- Linhas da base principal: {report['chart_rows']}",
        f"- Colunas da base principal: {report['columns_chart_tracks']}",
        f"- Período: {report['year_min']}–{report['year_max']} ({report['years']} anos)",
        f"- Duplicatas da chave do evento: {report['duplicate_event_key']}",
        f"- Correspondências MusicBrainz aceitas: {report['matched_rows']} ({report['match_rate_percent']}%)",
        f"- Linhas com gênero: {report['rows_with_genre']} ({report['genre_coverage_percent_all_rows']}%)",
        f"- Arquivos brutos preservados: {report['raw_file_count']}",
        "",
        "## Verificações",
        "",
    ]
    lines.extend(f"- {'PASSOU' if value else 'FALHOU'} — {name}" for name, value in report["checks"].items())
    (REPORT_DIR / "auditoria_qualidade.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    per_year.to_csv(REPORT_DIR / "controle_por_ano.csv")
    return report
