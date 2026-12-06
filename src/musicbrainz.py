from __future__ import annotations

import json
import re
import time
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from .common import (
    INTERIM_DIR,
    RAW_DIR,
    PoliteSession,
    append_provenance,
    atomic_write_bytes,
    normalize_text,
    normalized_artist_for_search,
    project_relative,
    require_contact,
    sha256_bytes,
    utc_now,
)


API_ROOT = "https://musicbrainz.org/ws/2"
LICENSE_CORE = "CC0 1.0; genres/tags: CC BY-NC-SA 3.0"
SEARCH_LIMIT = 10


def _escape_lucene(value: str) -> str:
    return re.sub(r'([+\-!(){}\[\]^"~*?:\\/])', r"\\\1", value)


def _client() -> PoliteSession:
    contact = require_contact()
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": f"CiclosMusicaisAcademico/1.0 ({contact})",
            "Accept": "application/json",
        }
    )
    return PoliteSession(session, min_interval_seconds=1.10)


def _get_with_retry(client: PoliteSession, url: str, params: dict[str, Any], attempts: int = 6) -> requests.Response:
    for attempt in range(attempts):
        try:
            response = client.get(url, params=params, timeout=(10, 60))
            if response.status_code == 429 or response.status_code >= 500:
                retry_after = response.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else min(60.0, 2.0 ** attempt)
                time.sleep(delay)
                continue
            response.raise_for_status()
            return response
        except requests.RequestException:
            if attempt + 1 == attempts:
                raise
            time.sleep(min(60.0, 2.0 ** attempt))
    raise RuntimeError("Falha inesperada apos tentativas de requisicao.")


def _save_response(
    response: requests.Response,
    path: Path,
    entity: str,
    params: dict[str, Any],
    notes: str,
) -> None:
    atomic_write_bytes(path, response.content)
    append_provenance(
        {
            "source": "MusicBrainz",
            "entity": entity,
            "request_url": response.url.split("?", 1)[0],
            "request_params_json": json.dumps(params, ensure_ascii=False, sort_keys=True),
            "method": "MusicBrainz Web Service 2 / HTTP GET",
            "fetched_at_utc": utc_now(),
            "http_status": response.status_code,
            "content_type": response.headers.get("Content-Type", ""),
            "raw_path": project_relative(path),
            "sha256": sha256_bytes(response.content),
            "bytes": len(response.content),
            "license": LICENSE_CORE,
            "notes": notes,
        }
    )


def _candidate_artist(recording: dict[str, Any]) -> str:
    credit = recording.get("artist-credit") or []
    return "".join(
        f"{entry.get('name') or entry.get('artist', {}).get('name', '')}{entry.get('joinphrase', '')}"
        for entry in credit
    ).strip()


def _artist_mbids(recording: dict[str, Any]) -> list[str]:
    return sorted(
        {
            str(entry.get("artist", {}).get("id", "")).strip()
            for entry in (recording.get("artist-credit") or [])
            if entry.get("artist", {}).get("id")
        }
    )


def _candidate_first_year(recording: dict[str, Any]) -> int | None:
    value = recording.get("first-release-date") or ""
    match = re.match(r"^(\d{4})", value)
    return int(match.group(1)) if match else None


def score_candidate(title: str, artist: str, chart_year: int, candidate: dict[str, Any]) -> dict[str, Any]:
    candidate_title = candidate.get("title") or ""
    candidate_artist = _candidate_artist(candidate)
    title_similarity = SequenceMatcher(None, normalize_text(title), normalize_text(candidate_title)).ratio()
    source_artist_norm = normalize_text(normalized_artist_for_search(artist))
    candidate_artist_norm = normalize_text(candidate_artist)
    artist_similarity = SequenceMatcher(None, source_artist_norm, candidate_artist_norm).ratio()
    if min(len(source_artist_norm), len(candidate_artist_norm)) >= 5 and (
        source_artist_norm in candidate_artist_norm or candidate_artist_norm in source_artist_norm
    ):
        artist_similarity = max(artist_similarity, 0.95)
    mb_score = float(candidate.get("score") or 0) / 100.0
    first_year = _candidate_first_year(candidate)
    if first_year is None:
        temporal = 0.35
    elif first_year <= chart_year and first_year >= chart_year - 3:
        temporal = 1.0
    elif first_year <= chart_year and first_year >= chart_year - 8:
        temporal = 0.7
    elif first_year <= chart_year:
        temporal = 0.45
    else:
        temporal = max(0.0, 1.0 - (first_year - chart_year) * 0.25)
    composite = 0.42 * title_similarity + 0.36 * artist_similarity + 0.12 * mb_score + 0.10 * temporal
    return {
        "recording_mbid": candidate.get("id", ""),
        "candidate_title": candidate_title,
        "candidate_artist": candidate_artist,
        "first_release_date": candidate.get("first-release-date", ""),
        "musicbrainz_score": int(candidate.get("score") or 0),
        "title_similarity": round(title_similarity, 6),
        "artist_similarity": round(artist_similarity, 6),
        "temporal_score": round(temporal, 6),
        "match_score": round(composite, 6),
    }


def _variant_conflict(source_title: str, candidate_title: str) -> bool:
    terms = {"remix", "mix", "live", "karaoke", "instrumental", "remaster", "alternate", "demo", "edit"}
    source_tokens = set(normalize_text(source_title).split())
    candidate_tokens = set(normalize_text(candidate_title).split())
    return bool((candidate_tokens & terms) - (source_tokens & terms))


def _unique_search_rows(chart: pd.DataFrame) -> pd.DataFrame:
    frame = chart.copy()
    frame["title_norm"] = frame["title_raw"].map(normalize_text)
    frame["artist_search"] = frame["artist_raw"].map(normalized_artist_for_search)
    frame["artist_norm"] = frame["artist_search"].map(normalize_text)
    frame = frame.sort_values(["chart_year", "rank"])
    return frame.drop_duplicates(["title_norm", "artist_norm"], keep="first").reset_index(drop=True)


def _search_filename(row: pd.Series) -> Path:
    digest = sha256_bytes(f"{row.title_norm}|{row.artist_norm}".encode("utf-8"))[:16]
    return RAW_DIR / "musicbrainz" / "search" / f"{digest}.json"


def search_recordings(chart: pd.DataFrame, output_dir: Path = INTERIM_DIR) -> pd.DataFrame:
    client = _client()
    unique = _unique_search_rows(chart)
    rows: list[dict[str, Any]] = []
    for index, source in unique.iterrows():
        raw_path = _search_filename(source)
        if raw_path.exists():
            payload = json.loads(raw_path.read_text(encoding="utf-8"))
        else:
            title = _escape_lucene(str(source.title_raw))
            artist = _escape_lucene(str(source.artist_search))
            year = int(source.chart_year)
            query = f'recording:"{title}" AND artist:"{artist}" AND firstreleasedate:[{year - 3} TO {year}]'
            params: dict[str, Any] = {"query": query, "fmt": "json", "limit": SEARCH_LIMIT}
            response = _get_with_retry(client, f"{API_ROOT}/recording", params)
            payload = response.json()
            if not payload.get("recordings"):
                dated_path = raw_path.with_name(raw_path.stem + "_dated_empty.json")
                _save_response(
                    response,
                    dated_path,
                    f"search-dated-empty:{source.title_raw} — {source.artist_raw}",
                    params,
                    "Busca temporal sem candidatos; resposta preservada antes do fallback sem data.",
                )
                params["query"] = f'recording:"{title}" AND artist:"{artist}"'
                response = _get_with_retry(client, f"{API_ROOT}/recording", params)
                payload = response.json()
                if not payload.get("recordings"):
                    artist_path = raw_path.with_name(raw_path.stem + "_artist_empty.json")
                    _save_response(
                        response,
                        artist_path,
                        f"search-artist-empty:{source.title_raw} — {source.artist_raw}",
                        params,
                        "Busca por titulo e artista sem candidatos; resposta preservada antes do fallback por titulo.",
                    )
                    simpler_title = _escape_lucene(str(source.title_raw).split(" / ", 1)[0])
                    params["query"] = f'recording:"{simpler_title}"'
                    response = _get_with_retry(client, f"{API_ROOT}/recording", params)
                    payload = response.json()
            _save_response(
                response,
                raw_path,
                f"search:{source.title_raw} — {source.artist_raw}",
                params,
                "Lista de candidatos preservada; selecao reproduzivel feita localmente.",
            )

        candidates = [
            score_candidate(str(source.title_raw), str(source.artist_raw), int(source.chart_year), item)
            for item in payload.get("recordings", [])
        ]
        candidates.sort(key=lambda item: item["match_score"], reverse=True)
        best = candidates[0] if candidates else {
            "recording_mbid": "",
            "candidate_title": "",
            "candidate_artist": "",
            "first_release_date": "",
            "musicbrainz_score": 0,
            "title_similarity": 0.0,
            "artist_similarity": 0.0,
            "temporal_score": 0.0,
            "match_score": 0.0,
        }
        exactish = best["title_similarity"] >= 0.90 and best["artist_similarity"] >= 0.82
        first_year_match = re.match(r"^(\d{4})", str(best["first_release_date"]))
        future_conflict = bool(first_year_match and int(first_year_match.group(1)) > int(source.chart_year))
        version_conflict = _variant_conflict(str(source.title_raw), str(best["candidate_title"]))
        source_title_norm = normalize_text(source.title_raw)
        candidate_title_norm = normalize_text(best["candidate_title"])
        source_artist_norm = normalize_text(normalized_artist_for_search(source.artist_raw))
        candidate_artist_norm = normalize_text(best["candidate_artist"])
        containment_match = bool(
            first_year_match
            and int(first_year_match.group(1)) == int(source.chart_year)
            and min(len(source_title_norm), len(candidate_title_norm)) >= 6
            and (source_title_norm in candidate_title_norm or candidate_title_norm in source_title_norm)
            and min(len(source_artist_norm), len(candidate_artist_norm)) >= 5
            and (source_artist_norm in candidate_artist_norm or candidate_artist_norm in source_artist_norm)
        )
        high_confidence = best["match_score"] >= 0.88 and exactish
        dated_containment = best["match_score"] >= 0.82 and containment_match
        if (high_confidence or dated_containment) and not future_conflict and not version_conflict:
            status = "auto_accepted"
        elif best["match_score"] >= 0.72:
            status = "needs_review"
        else:
            status = "unmatched"
        rows.append(
            {
                "title_norm": source.title_norm,
                "artist_norm": source.artist_norm,
                "search_title": source.title_raw,
                "search_artist": source.artist_search,
                "reference_chart_year": int(source.chart_year),
                **best,
                "match_status": status,
                "candidate_count": len(candidates),
                "raw_search_path": project_relative(raw_path),
            }
        )
        if (index + 1) % 100 == 0:
            pd.DataFrame(rows).to_csv(output_dir / "musicbrainz_matches.partial.csv", index=False)

    result = pd.DataFrame(rows)
    result.to_csv(output_dir / "musicbrainz_matches.csv", index=False)
    result[result["match_status"] != "auto_accepted"].to_csv(
        output_dir / "musicbrainz_revisao_manual.csv", index=False
    )
    partial = output_dir / "musicbrainz_matches.partial.csv"
    if partial.exists():
        partial.unlink()
    return result


def _lookup_path(mbid: str) -> Path:
    return RAW_DIR / "musicbrainz" / "recording" / f"{mbid}.json"


def lookup_recordings(matches: pd.DataFrame, output_dir: Path = INTERIM_DIR) -> pd.DataFrame:
    client = _client()
    mbids = sorted(set(matches.loc[matches["match_status"] == "auto_accepted", "recording_mbid"].dropna()))
    rows: list[dict[str, Any]] = []
    for index, mbid in enumerate(mbids):
        if not mbid:
            continue
        raw_path = _lookup_path(str(mbid))
        params = {"fmt": "json", "inc": "artist-credits+isrcs+genres+tags+releases"}
        if raw_path.exists():
            payload = json.loads(raw_path.read_text(encoding="utf-8"))
        else:
            response = _get_with_retry(client, f"{API_ROOT}/recording/{mbid}", params)
            payload = response.json()
            _save_response(
                response,
                raw_path,
                f"recording:{mbid}",
                params,
                "Metadados completos da gravacao aceita automaticamente.",
            )
        artist_credit = _candidate_artist(payload)
        genres = sorted(
            {
                str(item.get("name", "")).strip().casefold()
                for item in (payload.get("genres") or [])
                if item.get("name")
            }
        )
        tags = sorted(
            {
                str(item.get("name", "")).strip().casefold()
                for item in (payload.get("tags") or [])
                if item.get("name") and int(item.get("count") or 0) > 0
            }
        )
        rows.append(
            {
                "recording_mbid": mbid,
                "canonical_title": payload.get("title", ""),
                "canonical_artist": artist_credit,
                "artist_mbids_json": json.dumps(_artist_mbids(payload), ensure_ascii=False),
                "first_release_date": payload.get("first-release-date", ""),
                "duration_ms": payload.get("length"),
                "isrcs_json": json.dumps(sorted(payload.get("isrcs") or []), ensure_ascii=False),
                "genres_json": json.dumps(genres, ensure_ascii=False),
                "tags_json": json.dumps(tags, ensure_ascii=False),
                "release_count": len(payload.get("releases") or []),
                "raw_lookup_path": project_relative(raw_path),
            }
        )
        if (index + 1) % 100 == 0:
            pd.DataFrame(rows).to_csv(output_dir / "musicbrainz_recordings.partial.csv", index=False)
    result = pd.DataFrame(rows)
    result.to_csv(output_dir / "musicbrainz_recordings.csv", index=False)
    partial = output_dir / "musicbrainz_recordings.partial.csv"
    if partial.exists():
        partial.unlink()
    return result


def lookup_artists(recordings: pd.DataFrame) -> pd.DataFrame:
    columns = ["artist_mbid", "artist_name", "genres_json", "tags_json", "raw_artist_path"]
    if recordings.empty:
        result = pd.DataFrame(columns=columns)
        result.to_csv(INTERIM_DIR / "musicbrainz_artists.csv", index=False)
        return result

    missing_style = recordings[
        recordings["genres_json"].eq("[]") & recordings["tags_json"].eq("[]")
    ]
    artist_mbids: set[str] = set()
    for value in missing_style["artist_mbids_json"]:
        artist_mbids.update(json.loads(value))

    client = _client()
    rows: list[dict[str, Any]] = []
    for index, artist_mbid in enumerate(sorted(artist_mbids)):
        raw_path = RAW_DIR / "musicbrainz" / "artist" / f"{artist_mbid}.json"
        params = {"fmt": "json", "inc": "genres+tags"}
        if raw_path.exists():
            payload = json.loads(raw_path.read_text(encoding="utf-8"))
        else:
            response = _get_with_retry(client, f"{API_ROOT}/artist/{artist_mbid}", params)
            payload = response.json()
            _save_response(
                response,
                raw_path,
                f"artist:{artist_mbid}",
                params,
                "Fallback de genero em nivel de artista para gravacao sem genero ou tag.",
            )
        genres = sorted(
            {
                str(item.get("name", "")).strip().casefold()
                for item in (payload.get("genres") or [])
                if item.get("name")
            }
        )
        tags = sorted(
            {
                str(item.get("name", "")).strip().casefold()
                for item in (payload.get("tags") or [])
                if item.get("name") and int(item.get("count") or 0) > 0
            }
        )
        rows.append(
            {
                "artist_mbid": artist_mbid,
                "artist_name": payload.get("name", ""),
                "genres_json": json.dumps(genres, ensure_ascii=False),
                "tags_json": json.dumps(tags, ensure_ascii=False),
                "raw_artist_path": project_relative(raw_path),
            }
        )
        if (index + 1) % 100 == 0:
            pd.DataFrame(rows, columns=columns).to_csv(
                INTERIM_DIR / "musicbrainz_artists.partial.csv", index=False
            )
    result = pd.DataFrame(rows, columns=columns)
    result.to_csv(INTERIM_DIR / "musicbrainz_artists.csv", index=False)
    partial = INTERIM_DIR / "musicbrainz_artists.partial.csv"
    if partial.exists():
        partial.unlink()
    return result


def collect() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    chart_path = INTERIM_DIR / "wikipedia_chart_entries.csv"
    if not chart_path.exists():
        raise FileNotFoundError("Execute primeiro a etapa wikipedia.")
    chart = pd.read_csv(chart_path)
    matches = search_recordings(chart)
    recordings = lookup_recordings(matches)
    artists = lookup_artists(recordings)
    return matches, recordings, artists
