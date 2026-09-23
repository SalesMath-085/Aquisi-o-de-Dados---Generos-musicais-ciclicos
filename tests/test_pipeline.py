from __future__ import annotations

import json

import pandas as pd
from lxml import html

from src.common import normalize_text, normalized_artist_for_search
from src.musicbrainz import score_candidate
from src.transform import macro_genre
from src.wikipedia import _parse_single_cell


def test_text_normalization_and_featured_artist() -> None:
    assert normalize_text("Beyoncé & JAY-Z") == "beyonce and jay z"
    assert normalized_artist_for_search("Artist featuring Guest") == "Artist"


def test_candidate_scoring_prefers_exact_old_recording() -> None:
    exact = {
        "id": "correct",
        "title": "The Twist",
        "score": 100,
        "first-release-date": "1960-06",
        "artist-credit": [{"name": "Chubby Checker"}],
    }
    wrong = {
        "id": "wrong",
        "title": "The Twist (Remix)",
        "score": 100,
        "first-release-date": "2012",
        "artist-credit": [{"name": "Chubby Checker"}],
    }
    assert score_candidate("The Twist", "Chubby Checker", 1960, exact)["match_score"] > score_candidate(
        "The Twist", "Chubby Checker", 1960, wrong
    )["match_score"]


def test_wikipedia_single_cell_parser() -> None:
    cell = html.fromstring('<td><i><a href="/wiki/Song">Example Song</a></i><sup>[1]</sup><br/><a href="/wiki/Artist">Example Artist</a></td>')
    assert _parse_single_cell(cell) == [("Example Song", "Example Artist")]


def test_macro_genre_mapping() -> None:
    assert macro_genre("alternative rock") == "Rock"
    assert macro_genre("hip hop") == "Hip-Hop/Rap"
    assert macro_genre("unknown microstyle") == "Outros/Nao classificado"


def test_transform_integration_uses_mbid_and_fractional_weights(tmp_path, monkeypatch) -> None:
    import src.transform as transform_module

    interim = tmp_path / "interim"
    processed = tmp_path / "processed"
    metadata = tmp_path / "metadata"
    interim.mkdir()
    processed.mkdir()
    metadata.mkdir()
    pd.DataFrame(
        [
            {
                "chart_year": 2000,
                "chart_category": "Pop",
                "chart_entry": 1,
                "title_component": 1,
                "rank": 1,
                "title_raw": "Example Song",
                "source_title_raw": "Example Song",
                "artist_raw": "Example Artist",
                "source_url": "https://example.test/chart",
                "raw_html_path": "dados_brutos/example.html",
            }
        ]
    ).to_csv(interim / "wikipedia_chart_entries.csv", index=False)
    pd.DataFrame(
        [
            {
                "title_norm": "example song",
                "artist_norm": "example artist",
                "recording_mbid": "mbid-1",
                "match_status": "auto_accepted",
                "match_score": 0.99,
                "first_release_date": "1999",
                "raw_search_path": "dados_brutos/search.json",
            }
        ]
    ).to_csv(interim / "musicbrainz_matches.csv", index=False)
    pd.DataFrame(
        [
            {
                "recording_mbid": "mbid-1",
                "canonical_title": "Example Song",
                "canonical_artist": "Example Artist",
                "first_release_date": "1999",
                "duration_ms": 180000,
                "isrcs_json": "[]",
                "genres_json": json.dumps(["pop", "rock"]),
                "tags_json": "[]",
                "release_count": 1,
                "raw_lookup_path": "dados_brutos/lookup.json",
            }
        ]
    ).to_csv(interim / "musicbrainz_recordings.csv", index=False)
    monkeypatch.setattr(transform_module, "INTERIM_DIR", interim)
    monkeypatch.setattr(transform_module, "PROCESSED_DIR", processed)
    monkeypatch.setattr(transform_module, "META_DIR", metadata)

    outputs = transform_module.transform()

    assert outputs["chart_tracks"].loc[0, "recording_mbid"] == "mbid-1"
    assert outputs["chart_tracks"].loc[0, "track_age_at_chart"] == 1
    assert outputs["track_genres"]["genre_weight"].sum() == 1.0
    assert (processed / "chart_tracks.parquet").exists()
