from src.hot100 import parse_year, validated_rankings


def test_source_html_first_position_rowspan_and_notes():
    rows = ['<tr><th>No.</th><th>Title</th><th>Artist(s)</th></tr>',
            '<tr><td>1</td><td>"Canção"<sup>[1]</sup></td><td rowspan="2">A &amp; B</td></tr>',
            '<tr><td>2</td><td>"Song B"</td></tr>']
    rows += [f'<tr><td>{i}</td><td>T{i}</td><td>A{i}</td></tr>' for i in range(3, 101)]
    result = parse_year(('<table>' + ''.join(rows) + '</table>').encode(), 2025)
    assert result[0][2:4] == ('Canção', 'A & B')
    assert result[1][2:4] == ('Song B', 'A & B')
    assert result[-1][1:4] == (100, 'T100', 'A100')


def test_snapshot_known_entries_and_all_positions():
    frame = validated_rankings().set_index(['chart_year', 'rank'])
    assert frame.loc[(2000, 23), 'artist_raw'] == 'Marc Anthony'
    assert frame.loc[(2024, 7), 'title_raw'] == 'Espresso'
    assert frame.loc[(2025, 1), 'title_raw'].lower() == 'die with a smile'


def test_historical_match_keeps_versions_and_featured_artists_distinct():
    from src.hot100 import track_key
    assert track_key("Song", "A") != track_key("Song (Remix)", "A")
    assert track_key("Song", "A") != track_key("Song", "A featuring B")


def test_combined_output_preserves_all_historical_cells():
    import pandas as pd
    from src.common import PROCESSED_DIR
    original = pd.read_csv(PROCESSED_DIR / "chart_tracks.csv", dtype=str, keep_default_na=False)
    combined = pd.read_csv(PROCESSED_DIR / "chart_tracks_combinado.csv", dtype=str, keep_default_na=False)
    kept = combined.loc[combined.chart_scope.eq("lider_categoria"), original.columns]
    pd.testing.assert_frame_equal(kept.reset_index(drop=True), original)
