"""Ballon d'Or race tests. Synthetic data only: no database, no network."""
import pandas as pd
import pytest

from src import ballon_dor as bd
from src.backtest_ballon_dor import backtest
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
    return pd.DataFrame({"team": ["Top FC", "Mid FC", "Low FC"], "ppg": [2.5, 1.5, 0.5], "league": "L"})


def ucl_teams(played):
    """League tables plus a Champions League table: Top FC 1st, Mid FC 12th."""
    cl = pd.DataFrame({"team": ["Top FC", "Mid FC"], "position": [1, 12], "played": played, "ppg": [2.4, 1.2],
                       "league": "Champions League"})
    return pd.concat([teams(), cl], ignore_index=True)


def ucl_players(top_games, mid_games):
    return pd.DataFrame({"player_name": ["Star", "Rival"], "team_title": ["Top FC", "Mid FC"],
                         "games": [top_games, mid_games], "goals": [6, 3], "assists": [2, 1]})


def test_minutes_bar_drops_cameos():
    race = bd.compute_race(players(), teams())
    assert "Cameo" not in set(race["player_name"])


def test_team_success_breaks_a_tie_in_output():
    race = bd.compute_race(players(), teams()).set_index("player_name")
    assert race.loc["Star", "individual"] == pytest.approx(race.loc["Rival", "individual"])
    assert race.loc["Star", "rank"] < race.loc["Rival", "rank"]
    assert race.loc["Star", "part_league_form"] == 100 and race.loc["Rival", "part_league_form"] == pytest.approx(50)


def test_mid_season_mover_gets_the_mean_of_his_clubs():
    race = bd.compute_race(players(), teams()).set_index("player_name")
    assert race.loc["Mover", "part_league_form"] == pytest.approx(50.0)        # (100 + 0) / 2


def test_without_team_data_the_score_is_individual_only():
    race = bd.compute_race(players(), None)
    assert race["team"].isna().all()
    assert race["race_score"].values == pytest.approx(race["individual"].values)      # no cards in this data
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


def test_weights_follow_the_awards_own_order():
    assert sum(bd.PART_WEIGHTS.values()) == pytest.approx(1)
    assert bd.WEIGHTS["individual"] > bd.WEIGHTS["team"] > bd.WEIGHTS["fair_play"] > 0


def test_same_output_counts_for_more_in_a_stronger_league():
    df = players().iloc[:2].copy()
    df["league"] = ["Premier League", "Ligue 1"]
    race = bd.compute_race(df).set_index("player_name")
    assert race.loc["Star", "part_output"] == 100
    assert race.loc["Rival", "part_output"] == pytest.approx(100 * bd.LEAGUE_WEIGHTS["Ligue 1"])
    order = sorted(bd.LEAGUE_WEIGHTS, key=bd.LEAGUE_WEIGHTS.get, reverse=True)
    assert order[0] == "Premier League" and order[-1] == "Ligue 1" and bd.LEAGUE_WEIGHTS[order[0]] == 1


def test_a_move_between_leagues_is_one_contender():
    df = players().iloc[[0, 0, 1]].copy()
    df["id"] = [1, 1, 2]
    df["league"] = ["Premier League", "Ligue 1", "Premier League"]
    df["team_title"] = ["Top FC", "Low FC", "Mid FC"]
    df["time"] = [900, 900, 1800]
    race = bd.compute_race(df, teams()).set_index("player_name")
    assert len(race) == 2
    assert race.loc["Star", "g_plus_a"] == 60 and race.loc["Star", "time"] == 1800
    assert race.loc["Star", "league_weight"] == pytest.approx((1 + bd.LEAGUE_WEIGHTS["Ligue 1"]) / 2)
    assert race.loc["Star", "part_league_form"] == pytest.approx(50)


def test_points_add_up_to_the_score_whatever_data_is_missing():
    for t, u in [(None, None), (teams(), None), (ucl_teams([6, 6]), ucl_players(6, 6))]:
        race = bd.compute_race(players(), t, u)
        points = race[[c for c in race.columns if c.startswith("points_")]].sum(axis=1)
        assert points.values == pytest.approx(race["race_score"].values)
        assert race["race_score"].between(0, 100).all()
        assert sum(p["points"] for p in bd.available_parts(race)) == pytest.approx(100, abs=0.5)


def test_champions_league_run_before_and_during_the_knockouts():
    before = bd.compute_race(players(), ucl_teams([6, 6]), ucl_players(6, 6)).set_index("player_name")
    assert before.loc["Star", "part_ucl_run"] == 100 and before.loc["Rival", "part_ucl_run"] == pytest.approx(50)
    # Top FC skipped the play-off: 11 matches = quarter-final. Mid FC played it: 12 matches = last 16.
    after = bd.compute_race(players(), ucl_teams([8, 8]), ucl_players(11, 12)).set_index("player_name")
    assert after.loc["Star", "ucl_stage"] == "QF" and after.loc["Rival", "ucl_stage"] == "R16"
    assert after.loc["Star", "part_ucl_output"] == 100 and after.loc["Rival", "part_ucl_output"] == 50
    assert after.loc["Solid", "ucl_g_plus_a"] == 0


def test_cards_cost_fair_play_and_ratings_feed_all_round_play():
    df = players().assign(yellow_cards=[0, 4, 0, 0, 0], red_cards=[0, 1, 0, 0, 0], rating=[8.0, 7.0, 7.0, None, 9.9])
    race = bd.compute_race(df).set_index("player_name")
    assert race.loc["Star", "part_fair_play"] == 100
    assert race.loc["Rival", "part_fair_play"] == pytest.approx(100 - 20 * 7 / 2)
    assert race.loc["Star", "part_allround"] == 100 and race.loc["Rival", "part_allround"] == pytest.approx(50)
    assert pd.isna(race.loc["Mover", "part_allround"]) and race.loc["Mover", "race_score"] > 0


def test_every_top_contender_has_a_reason():
    race = bd.compute_race(players(), ucl_teams([6, 6]), ucl_players(6, 6))
    assert race["why"].notna().all()
    assert "in the Champions League" in race.set_index("player_name").loc["Star", "why"]


def test_backtest_on_the_last_five_awards():
    """Guards the weights: a change that orders past nominees worse fails here."""
    report = backtest()
    by_award = {s["award"]: s for s in report["seasons"]}
    assert [by_award[y]["winner_rank"] for y in (2022, 2025, 2026)] == [1, 1, 1]
    assert report["mean_order_quality"] >= 0.72
