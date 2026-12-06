from __future__ import annotations

import argparse
import sys

from src.common import ensure_directories


def main() -> int:
    parser = argparse.ArgumentParser(description="Pipeline do projeto Ciclos da Música Popular")
    parser.add_argument(
        "stage",
        choices=("wikipedia", "musicbrainz", "transform", "validate", "hot100", "all"),
        help="Etapa a executar.",
    )
    parser.add_argument("--start-year", type=int, default=1946)
    parser.add_argument("--end-year", type=int, default=2025)
    parser.add_argument("--atualizar-ranking", action="store_true", help="Baixar novamente as 26 tabelas anuais na etapa hot100.")
    parser.add_argument("--consultar-musicbrainz", action="store_true", help="Consultar gravacoes pendentes do Top 20 na etapa hot100.")
    args = parser.parse_args()
    if (args.atualizar_ranking or args.consultar_musicbrainz) and args.stage != "hot100":
        parser.error("As opcoes de atualizacao exigem a etapa hot100.")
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
    if args.stage in ("hot100", "all"):
        from src.hot100 import run

        run(args.atualizar_ranking, args.consultar_musicbrainz)
    return 0


if __name__ == "__main__":
    sys.exit(main())
