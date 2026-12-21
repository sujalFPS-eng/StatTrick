"""Ballon d'Or race tests. Synthetic data only: no database, no network."""
import pandas as pd
import pytest

from src import ballon_dor as bd
from src.ingest_understat import teams_frame


def players():
    rows = [
        # name, team, minutes, goals, assists, npg, npxG, xA
        ("Star", "Top FC", 1800, 20, 10, 18, 15.0, 8.0),
        ("Rival", "Mid FC", 1800, 20, 10, 18, 15.0, 8.0),       # same output, weaker club
        ("Solid", "Top FC", 1700, 5, 3, 5, 4.0, 2.5),
        ("Mover", "Top FC,Low FC", 1500, 8, 2, 8, 6.0, 2.0),
        ("Cameo", "Top FC", 300, 6, 0, 6, 3.0, 0.5),            # under the minutes bar
    ]
    return pd.DataFrame([{"player_name": n, "team_title": t, "time": m, "games": m // 90, "goals": g,
                          "assists": a, "npg": npg, "npxG": xg, "xA": xa, "xG": xg, "league": "L",
                          "position": "F", "season": "2026-2027"} for n, t, m, g, a, npg, xg, xa in rows])


def teams():
    return pd.DataFrame({"team": ["Top FC", "Mid FC", "Low FC"], "ppg": [2.5, 1.5, 0.5]})


def test_minutes_bar_drops_cameos():
    race = bd.compute_race(players(), teams())
    assert "Cameo" not in set(race["player_name"])


def test_team_success_breaks_a_tie_in_output():
    race = bd.compute_race(players(), teams()).set_index("player_name")
    assert race.loc["Star", "individual"] == pytest.approx(race.loc["Rival", "individual"])
    assert race.loc["Star", "rank"] < race.loc["Rival", "rank"]
    assert race.loc["Star", "team"] == 100 and race.loc["Rival", "team"] == 50


def test_mid_season_mover_gets_the_mean_of_his_clubs():
    race = bd.compute_race(players(), teams()).set_index("player_name")
    assert race.loc["Mover", "team"] == pytest.approx(50.0)        # (100 + 0) / 2


def test_without_team_data_the_score_is_individual_only():
    race = bd.compute_race(players(), None)
    assert race["team"].isna().all()
    assert (race["race_score"] == race["individual"]).all()
    assert list(race["rank"]) == list(range(1, len(race) + 1))
    assert race["race_score"].between(0, 100).all()


def test_history_replaces_a_same_day_rerun(tmp_path):
    path = tmp_path / "h.csv"
    race = bd.compute_race(players(), teams())
    bd.update_history(race, "2026-12-14", path)
    bd.update_history(race, "2026-12-21", path)
    h = bd.update_history(race, "2026-12-21", path)
    assert sorted(h["date"].unique()) == ["2026-12-14", "2026-12-21"]
    assert (h["date"] == "2026-12-21").sum() == len(race)


def test_teams_frame_sums_match_history_and_ranks_by_points():
    payload = {
        "1": {"id": "1", "title": "Alpha", "history": [{"pts": 3, "scored": 2, "missed": 0, "xG": 1.5, "xGA": 0.4},
                                                       {"pts": 1, "scored": 1, "missed": 1, "xG": 1.0, "xGA": 1.1}]},
        "2": {"id": "2", "title": "Beta", "history": [{"pts": 3, "scored": 4, "missed": 0, "xG": 2.0, "xGA": 0.2},
                                                      {"pts": 3, "scored": 1, "missed": 0, "xG": 0.9, "xGA": 0.5}]},
    }
    df = teams_frame(payload, "Premier League", 2026).set_index("team")
    assert df.loc["Beta", "rank"] == 1 and df.loc["Alpha", "rank"] == 2
    assert df.loc["Alpha", "points"] == 4 and df.loc["Alpha", "ppg"] == 2
    assert df.loc["Beta", "xG"] == pytest.approx(2.9)
    assert set(df["season"]) == {"2026-2027"}
    assert teams_frame({}, "Premier League", 2026) is None
