from __future__ import annotations

import argparse
import sys

from src.common import ensure_directories


def main() -> int:
    parser = argparse.ArgumentParser(description="Pipeline do projeto Ciclos da Música Popular")
    parser.add_argument(
        "stage",
        choices=("wikipedia", "musicbrainz", "transform", "validate", "all"),
        help="Etapa a executar.",
    )
    parser.add_argument("--start-year", type=int, default=1946)
    parser.add_argument("--end-year", type=int, default=2025)
    args = parser.parse_args()
    if args.start_year > args.end_year:
        parser.error("--start-year deve ser menor ou igual a --end-year")

    ensure_directories()
    if args.stage in ("wikipedia", "all"):
        from src.wikipedia import collect

        result = collect(range(args.start_year, args.end_year + 1))
        print(f"Wikipedia: {len(result)} entradas extraidas.")
    if args.stage in ("musicbrainz", "all"):
        from src.musicbrainz import collect

        matches, recordings, artists = collect()
        print(
            f"MusicBrainz: {len(matches)} buscas unicas; {len(recordings)} gravacoes detalhadas; "
            f"{len(artists)} artistas de fallback."
        )
    if args.stage in ("transform", "all"):
        from src.transform import transform

        outputs = transform()
        print("Tratamento: " + ", ".join(f"{name}={len(frame)}" for name, frame in outputs.items()))
    if args.stage in ("validate", "all"):
        from src.validate import validate

        report = validate()
        print(f"Auditoria: {report['chart_rows']} linhas; taxa de match {report['match_rate_percent']}%.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
