from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from .common import INTERIM_DIR, META_DIR, PROCESSED_DIR, normalize_text, normalized_artist_for_search


MACRO_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("Hip-Hop/Rap", ("hip hop", "hip-hop", "rap", "trap", "grime")),
    ("R&B/Soul", ("r&b", "rhythm and blues", "soul", "motown", "funk", "neo soul")),
    ("Rock", ("rock", "metal", "punk", "grunge", "emo", "shoegaze")),
    ("Pop", ("pop", "teen pop", "dance-pop", "synthpop", "electropop")),
    ("Eletronica/Dance", ("electronic", "electronica", "house", "techno", "trance", "edm", "disco", "dance")),
    ("Country/Folk", ("country", "folk", "americana", "bluegrass")),
    ("Latina", ("latin", "reggaeton", "salsa", "bachata", "cumbia", "bossa nova", "samba")),
    ("Jazz/Blues", ("jazz", "blues", "swing", "bebop")),
    ("Reggae/Caribenha", ("reggae", "ska", "dancehall", "dub", "calypso")),
    ("Gospel/Religiosa", ("gospel", "christian", "religious")),
    ("Vocal/Tradicional", ("vocal", "doo-wop", "easy listening", "traditional", "crooner")),
    ("Mundo/Outros", ("world", "afrobeat", "afrobeats", "k-pop", "j-pop")),
]


def macro_genre(genre: str) -> str:
    normalized = normalize_text(genre)
    for macro, terms in MACRO_RULES:
        if any(normalize_text(term) in normalized for term in terms):
            return macro
    return "Outros/Nao classificado"


def _load_json_list(value: Any) -> list[str]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    try:
        parsed = json.loads(str(value))
    except json.JSONDecodeError:
        return []
    return [str(item) for item in parsed if str(item).strip()]


def transform() -> dict[str, pd.DataFrame]:
    chart = pd.read_csv(INTERIM_DIR / "wikipedia_chart_entries.csv")
    matches = pd.read_csv(INTERIM_DIR / "musicbrainz_matches.csv")
    recordings = pd.read_csv(INTERIM_DIR / "musicbrainz_recordings.csv")
    artists_path = INTERIM_DIR / "musicbrainz_artists.csv"
    artists = pd.read_csv(artists_path) if artists_path.exists() else pd.DataFrame()

    chart["title_norm"] = chart["title_raw"].map(normalize_text)
    chart["artist_norm"] = chart["artist_raw"].map(normalized_artist_for_search).map(normalize_text)
    integrated = chart.merge(matches, on=["title_norm", "artist_norm"], how="left", validate="many_to_one")
    integrated = integrated.merge(recordings, on="recording_mbid", how="left", suffixes=("_match", ""), validate="many_to_one")
    integrated["first_release_year"] = pd.to_numeric(
        integrated["first_release_date"].astype("string").str.extract(r"^(\d{4})", expand=False),
        errors="coerce",
    ).astype("Int64")
    integrated["track_age_at_chart"] = (integrated["chart_year"] - integrated["first_release_year"]).astype("Int64")
    integrated["chart_weight"] = 1.0
    integrated["matched"] = integrated["match_status"].eq("auto_accepted")

    artist_styles: dict[str, tuple[list[str], list[str]]] = {}
    if not artists.empty:
        for artist in artists.itertuples(index=False):
            artist_styles[str(artist.artist_mbid)] = (
                _load_json_list(artist.genres_json),
                _load_json_list(artist.tags_json),
            )

    genres_rows: list[dict[str, Any]] = []
    for row in recordings.itertuples(index=False):
        genres = _load_json_list(row.genres_json)
        source_kind = "genre"
        if not genres:
            genres = _load_json_list(row.tags_json)
            source_kind = "positive_tag_fallback"
        if not genres:
            artist_genres: set[str] = set()
            artist_tags: set[str] = set()
            for artist_mbid in _load_json_list(row.artist_mbids_json):
                fallback_genres, fallback_tags = artist_styles.get(artist_mbid, ([], []))
                artist_genres.update(fallback_genres)
                artist_tags.update(fallback_tags)
            if artist_genres:
                genres = sorted(artist_genres)
                source_kind = "artist_genre_fallback"
            elif artist_tags:
                genres = sorted(artist_tags)
                source_kind = "artist_positive_tag_fallback"
        unique_genres = sorted(set(genres))
        weight = 1.0 / len(unique_genres) if unique_genres else 0.0
        for genre in unique_genres:
            genres_rows.append(
                {
                    "recording_mbid": row.recording_mbid,
                    "genre": genre,
                    "macro_genre": macro_genre(genre),
                    "genre_source": source_kind,
                    "genre_weight": weight,
                }
            )
    track_genres = pd.DataFrame(
        genres_rows,
        columns=["recording_mbid", "genre", "macro_genre", "genre_source", "genre_weight"],
    )

    if track_genres.empty:
        genre_year = pd.DataFrame(
            columns=["chart_year", "macro_genre", "fractional_tracks", "chart_weighted_presence", "share_fractional"]
        )
    else:
        genre_events = integrated[["chart_year", "chart_weight", "recording_mbid"]].merge(
            track_genres, on="recording_mbid", how="inner", validate="many_to_many"
        )
        genre_events["chart_weighted_component"] = genre_events["chart_weight"] * genre_events["genre_weight"]
        genre_year = (
            genre_events.groupby(["chart_year", "macro_genre"], as_index=False)
            .agg(
                fractional_tracks=("genre_weight", "sum"),
                chart_weighted_presence=("chart_weighted_component", "sum"),
            )
            .sort_values(["chart_year", "fractional_tracks"], ascending=[True, False])
        )
        totals = genre_year.groupby("chart_year")["fractional_tracks"].transform("sum")
        genre_year["share_fractional"] = genre_year["fractional_tracks"] / totals

    output_columns = [
        "chart_year",
        "chart_category",
        "chart_entry",
        "title_component",
        "rank",
        "title_raw",
        "source_title_raw",
        "artist_raw",
        "source_url",
        "recording_mbid",
        "match_status",
        "match_score",
        "canonical_title",
        "canonical_artist",
        "first_release_date",
        "first_release_year",
        "track_age_at_chart",
        "duration_ms",
        "isrcs_json",
        "release_count",
        "chart_weight",
        "matched",
        "raw_html_path",
        "raw_search_path",
        "raw_lookup_path",
    ]
    for column in output_columns:
        if column not in integrated:
            integrated[column] = pd.NA
    chart_tracks = integrated[output_columns].sort_values(["chart_year", "rank"]).reset_index(drop=True)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    outputs = {
        "chart_tracks": chart_tracks,
        "track_genres": track_genres,
        "genre_year": genre_year,
    }
    for name, frame in outputs.items():
        frame.to_csv(PROCESSED_DIR / f"{name}.csv", index=False, encoding="utf-8")
        frame.to_parquet(PROCESSED_DIR / f"{name}.parquet", index=False)

    pd.DataFrame(
        [
            {"macro_genre": macro, "matching_terms": " | ".join(terms)}
            for macro, terms in MACRO_RULES
        ]
    ).to_csv(META_DIR / "mapa_macro_generos.csv", index=False)
    return outputs
