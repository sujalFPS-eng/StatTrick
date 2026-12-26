import numpy as np
import pandas as pd
import pytest

from src import match_profile as mp


def rows(player, season, n, **stats):
    base = dict.fromkeys(["passes", *mp.PER_90.values(), *(c for s in mp.SHARES.values() for c in s[:2])], np.nan)
    return [{**base, "fotmob_id": player, "season": season, "minutes": 90, "slot": 84, **stats} for _ in range(n)]


def test_a_season_is_added_up_and_blanks_are_zeros():
    p = mp.season_profiles(pd.DataFrame(rows(1, "2025-2026", 3, box_touches=6, touches=60) + rows(1, "2025-2026", 1, touches=60)))
    r = p.iloc[0]
    assert len(p) == 1 and r["season_start"] == 2025
    assert r["mt_box_touches"] == pytest.approx(18 / 4) and r["mt_box_share"] == pytest.approx(18 / 240)


def test_one_header_won_of_one_does_not_read_as_always():
    p = mp.season_profiles(pd.DataFrame(rows(1, "2025-2026", 1, headers=1, headers_won=1) + rows(2, "2025-2026", 30, headers=10, headers_won=8)))
    one, many = p.set_index("fotmob_id")["mt_header_pct"][[1, 2]]
    assert one < 0.56 and many > 0.75


def test_place_needs_enough_minutes_as_a_starter():
    sub = rows(2, "2025-2026", 10, slot=np.nan)
    p = mp.season_profiles(pd.DataFrame(rows(1, "2025-2026", 5, slot=32) + sub)).set_index("fotmob_id")
    assert list(p.loc[1, list(mp.PLACES)]) == [3, 3, -3] and p.loc[2, list(mp.PLACES)].isna().all()


def test_headers_won_fill_only_the_seasons_without_them(monkeypatch):
    m = pd.DataFrame(rows(1, "2024-2025", 10, headers=4, headers_won=2) + rows(1, "2026-2027", 10, headers=4, headers_won=3))
    monkeypatch.setattr(mp, "matches", lambda: m)
    ps = pd.DataFrame({"fotmob_id": [1, 1, 1], "season_start": [2024, 2026, 2020], "min": [900, 450, 900], "aer_won": [50.0, np.nan, np.nan]})
    out = mp.attach(ps)
    assert list(out["aer_won"][:2]) == [50.0, 15.0] and pd.isna(out["aer_won"][2])       # 3 a match, over half the minutes
    assert out["mt_headers_tried"][1] == 4


def test_without_match_files_the_columns_are_blank(tmp_path, monkeypatch):
    monkeypatch.setattr(mp, "FOLDER", tmp_path)
    out = mp.attach(pd.DataFrame({"fotmob_id": [1], "season_start": [2026], "min": [900], "aer_won": [np.nan]}))
    assert set(mp.MATCH_COLS) <= set(out.columns) and out[mp.MATCH_COLS].isna().all().all()


def test_touches_in_the_box_are_a_stat_and_touches_are_not():
    from api.studio import MISSING_STATS, STAT_ALIASES, _cut
    assert "touches" in MISSING_STATS and "touches in the box" in STAT_ALIASES["box_per90"]
    assert _cut("most touches", MISSING_STATS)[1] == ["touches"]


def test_a_leaderboard_leaves_out_who_hardly_plays_now():
    from api.studio import _played_lately
    df = pd.DataFrame({"player": ["Regular", "Hardly", "Unknown"], "eff_min": [2500.0, 199.75, np.nan]})
    assert list(_played_lately(df)["player"]) == ["Regular"]
    assert len(_played_lately(df.drop(columns="eff_min"))) == 3
