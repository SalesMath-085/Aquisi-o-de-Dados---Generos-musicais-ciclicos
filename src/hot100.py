"""Rankings anuais da Hot 100 e união com os eventos históricos da Billboard."""
from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict

import pandas as pd
import requests
from lxml import html

from .common import (
    INTERIM_DIR, PROCESSED_DIR, RAW_DIR, REPORT_DIR, PoliteSession, atomic_write_bytes,
    normalize_text, require_contact,
)
from .wikipedia import _headers, _record_response, _request_with_retry

YEARS = range(2000, 2026)
URL = "https://en.wikipedia.org/wiki/Billboard_Year-End_Hot_100_singles_of_{}"
RANKINGS = INTERIM_DIR / "hot100_anual.csv"
CANDIDATES = INTERIM_DIR / "hot100_musicbrainz.csv"
EXTRA = INTERIM_DIR / "hot100_consultas"
KEY = ["chart_year", "rank"]


def clean_title(value):
    return re.sub(r'"\s*/\s*"', ' / ', value.strip().strip('"')).strip()


def parse_year(content, year):
    doc = html.fromstring(content, parser=html.HTMLParser(encoding="utf-8"))
    for table in doc.xpath("//table"):
        headings = " ".join(table.xpath(".//tr[1]//th//text()")).casefold()
        if "title" not in headings or "artist" not in headings:
            continue
        for note in table.xpath(".//sup"):
            note.drop_tree()
        rows = []
        inherited_artist, remaining = "", 0
        for tr in table.xpath("./tbody/tr|./tr"):
            cells = tr.xpath("./th|./td")
            values = [" ".join(c.text_content().split()) for c in cells]
            if not values or not values[0].isdigit():
                continue
            if remaining:
                if len(cells) != 2:
                    raise ValueError(f"Células inesperadas em {year}, posição {values[0]}")
                artist = inherited_artist
                remaining -= 1
            else:
                artist = values[2]
                inherited_artist = artist
                remaining = int(cells[2].get("rowspan", "1")) - 1
            rows.append((year, int(values[0]), clean_title(values[1]), artist, URL.format(year)))
        if [r[1] for r in rows] == list(range(1, 101)):
            return rows
    raise ValueError(f"Tabela anual incompleta em {year}")


def save_csv(df, target):
    atomic_write_bytes(target, df.to_csv(index=False).encode("utf-8"))


def collect_years():
    rows = []
    with requests.Session() as session:
        session.headers.update(_headers(require_contact()))
        client = PoliteSession(session, min_interval_seconds=2.0)
        for year in YEARS:
            response = _request_with_retry(client, URL.format(year))
            rows.extend(parse_year(response.content, year))
            path = RAW_DIR / "wikipedia" / "hot100" / f"{year}.html"
            _record_response(response, path, f"Hot 100 Year-End {year}", "Posições 1 a 100.")
    save_csv(pd.DataFrame(rows, columns=[*KEY, "title_raw", "artist_raw", "source_url"]), RANKINGS)


def track_key(title, artist):
    # Keep version qualifiers and guest credits when reusing a historical recording.
    def key_part(value):
        value = unicodedata.normalize("NFKC", value).casefold().replace("’", "'")
        return " ".join(value.split())
    return key_part(title), key_part(artist)


def validated_rankings():
    df = pd.read_csv(RANKINGS, keep_default_na=False)
    expected = {(year, rank) for year in YEARS for rank in range(1, 101)}
    if len(df) != len(expected) or set(df[KEY].itertuples(index=False, name=None)) != expected:
        raise ValueError("A tabela precisa conter exatamente as posições 1–100 de cada ano.")
    if df[["title_raw", "artist_raw", "source_url"]].eq("").any().any():
        raise ValueError("Falta título, artista ou URL.")
    return df.sort_values(KEY)


def assemble(historical, rankings, evidence):
    historical = historical.copy()
    historical["chart_scope"] = "lider_categoria"
    historical["genres_json"] = "[]"
    historical["genre_source"] = ""
    known = defaultdict(set)
    metadata = {}
    genres = pd.read_csv(PROCESSED_DIR / "track_genres.csv", keep_default_na=False)
    for mbid, group in genres.groupby("recording_mbid"):
        metadata[mbid] = (json.dumps(sorted(set(group.genre)), ensure_ascii=False), group.genre_source.iat[0])
    for i, row in historical.iterrows():
        if row.match_status == "auto_accepted" and row.recording_mbid:
            known[track_key(row.title_raw, row.artist_raw)].add(row.recording_mbid)
            if row.recording_mbid in metadata:
                historical.loc[i, ["genres_json", "genre_source"]] = metadata[row.recording_mbid]
    previous = historical.loc[historical.match_status.eq("auto_accepted")].drop_duplicates("recording_mbid").set_index("recording_mbid", drop=False)
    lookup = {}
    for item in evidence.to_dict("records"):
        key = (int(item["chart_year"]), int(item["rank"]), *track_key(item["title_raw"], item["artist_raw"]))
        if key in lookup:
            raise ValueError(f"Correspondência duplicada: {key}")
        lookup[key] = item
    extra = []
    for row in rankings.to_dict("records"):
        year, position = row["chart_year"], row["rank"]
        pair = track_key(row["title_raw"], row["artist_raw"])
        item = lookup.get((year, position, *pair))
        ids = known.get(pair, set())
        row.update(chart_scope="hot100_anual", chart_category="Hot 100 Year-End",
                   chart_entry=position, title_component=1, chart_weight=1.0,
                   source_title_raw=row["title_raw"], matched=False, genres_json="[]",
                   match_status="pending_top20" if position <= 20 else "outside_top20")
        if item:
            row.update({k: item[k] for k in ("recording_mbid", "canonical_title", "canonical_artist",
                                               "genres_json", "genre_source", "match_status")})
            row["matched"] = True
            row["musicbrainz_url"] = item["evidence_url"]
        elif len(ids) == 1:
            mbid = next(iter(ids))
            original = previous.loc[mbid]
            release_year = original.first_release_year
            if str(release_year) and float(release_year) > year:
                extra.append(row)
                continue
            for field in ("recording_mbid", "canonical_title", "canonical_artist", "first_release_date",
                          "first_release_year", "duration_ms", "isrcs_json", "release_count", "raw_lookup_path"):
                row[field] = original[field]
            if str(release_year):
                row["track_age_at_chart"] = year - int(float(release_year))
            row.update(match_status="historical_exact", matched=True)
        mbid = row.get("recording_mbid")
        if mbid and mbid in metadata and row["genres_json"] == "[]":
            row["genres_json"], row["genre_source"] = metadata[mbid]
        if mbid:
            row["musicbrainz_url"] = "https://musicbrainz.org/recording/" + mbid
        extra.append(row)
    added = pd.DataFrame(extra)
    merged = pd.concat([historical, added], ignore_index=True)
    if merged.duplicated(["chart_scope","chart_year","chart_category","chart_entry","title_component"]).any():
        raise ValueError("Chave de evento duplicada")
    return merged


def online_evidence(chart, snapshot):
    from .musicbrainz import lookup_recordings, search_recordings
    EXTRA.mkdir(parents=True, exist_ok=True)
    work = chart.loc[chart.chart_scope.eq("hot100_anual") & chart["rank"].le(20) &
                     (chart.matched.eq(False) | chart.genres_json.eq("[]"))]
    if work.empty:
        return snapshot
    matches = search_recordings(work, EXTRA)
    details = lookup_recordings(matches, EXTRA)
    if details.empty:
        return snapshot
    from .common import normalized_artist_for_search
    work = work.copy()
    work["title_norm"] = work.title_raw.map(normalize_text)
    work["artist_norm"] = work.artist_raw.map(normalized_artist_for_search).map(normalize_text)
    found = work[[*KEY, "title_raw", "artist_raw", "title_norm", "artist_norm"]].merge(
        matches.loc[matches.match_status.eq("auto_accepted")], on=["title_norm", "artist_norm"], validate="many_to_one"
    ).merge(details, on="recording_mbid", validate="many_to_one")
    found["genre_source"] = found.genres_json.map(lambda s: "genre" if json.loads(s) else "")
    found["evidence_url"] = "https://musicbrainz.org/recording/" + found.recording_mbid
    # Preserve an already verified series match if the search picked a different version.
    current = snapshot.set_index(KEY).recording_mbid.to_dict()
    found = found.loc[[current.get((r.chart_year, r.rank), r.recording_mbid) == r.recording_mbid
                       for r in found.itertuples()]]
    return pd.concat([snapshot, found[snapshot.columns]], ignore_index=True).drop_duplicates(KEY, keep="last")


def run(refresh=False, enrich=False):
    if refresh or not RANKINGS.exists():
        collect_years()
    rankings = validated_rankings()
    historical = pd.read_csv(PROCESSED_DIR / "chart_tracks.csv", keep_default_na=False)
    evidence = pd.read_csv(CANDIDATES, keep_default_na=False)
    combined = assemble(historical, rankings, evidence)
    if enrich:
        evidence = online_evidence(combined, evidence)
        combined = assemble(historical, rankings, evidence)
        save_csv(evidence, CANDIDATES)
    articles = pd.read_csv(INTERIM_DIR / "hot100_generos_wikipedia.csv", keep_default_na=False)
    articles["chart_scope"] = "hot100_anual"
    combined = combined.merge(articles, how="left", validate="many_to_one",
                              on=["chart_scope", *KEY, "title_raw", "artist_raw"])
    combined["genres_wikipedia_json"] = combined.genres_wikipedia_json.fillna("[]")
    save_csv(combined, PROCESSED_DIR / "chart_tracks_combinado.csv")
    focused = combined.loc[combined.chart_scope.eq("hot100_anual") & combined["rank"].le(20)]
    save_csv(focused, PROCESSED_DIR / "hot100_top20.csv")
    has_mb = focused.genres_json.ne("[]")
    has_wiki = focused.genres_wikipedia_json.ne("[]")
    coverage = focused.assign(
        positions=1, matched_mb=focused.matched.astype(int),
        genre_mb=has_mb.astype(int), genre_wikipedia=has_wiki.astype(int),
        with_genre=(has_mb | has_wiki).astype(int),
    ).groupby("chart_year", as_index=False)[
        ["positions", "matched_mb", "genre_mb", "genre_wikipedia", "with_genre"]
    ].sum()
    save_csv(coverage, REPORT_DIR / "cobertura_hot100.csv")
    print(f"{len(rankings)} posições anuais, {len(combined)} eventos combinados, "
          f"{int(coverage.with_genre.sum())}/{len(focused)} posições do Top 20 com classificação.")
