"""Team styles, the learned similarity and positions. Synthetic data only: no database, no network."""
import numpy as np
import pandas as pd
import pytest

from src import team_style
from src.positions import main_position, settle_pairs, slot
from src.similarity_engine import LearnedDistance, PlayerSimilarityEngine
from src.team_style import STYLE, TS_COLS, attach, closeness, scores, words


def styles(n: int = 80, season: int = 2026) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    d = pd.DataFrame(rng.normal(size=(n, len(STYLE))), columns=STYLE)
    d.index = pd.MultiIndex.from_product([[season], [f"Club{i}" for i in range(n)]], names=["season_start", "squad"])
    return d


# -- how teams play
def test_scores_compare_a_club_with_its_own_season_only():
    old = styles(season=2025) * 3 + 50
    z = scores(pd.concat([styles(), old]))
    assert z.groupby(level=0).mean().abs().max().max() < 0.05 and z.abs().max().max() <= 3.5
    assert scores(styles(n=20)).empty                                      # a season with a few clubs is no yardstick


def test_attach_leaves_unknown_teams_blank():
    ps = pd.DataFrame({"season_start": [2026, 2026, 2019], "squad": ["Club3", "Nobody FC", "Club3"]})
    out = attach(ps, styles())
    assert out.loc[0, TS_COLS].notna().all() and out.loc[[1, 2], TS_COLS].isna().all().all()


def test_words_and_closeness():
    z = pd.DataFrame(0.0, index=["A", "B", "C", "D"], columns=STYLE)
    z.loc["A", "possession"] = z.loc["B", "possession"] = 2.0
    z.loc["C", "possession"], z.loc["C", "long_share"] = -2.0, 1.0
    assert words(z.loc["A"]) == ["keep the ball"] and words(z.loc["C"]) == ["play without the ball", "go long"] and words(z.loc["D"]) == []
    near = closeness(z, "A")
    assert near.idxmax() == "B" and near.idxmin() == "C" and "A" not in near.index


# -- the learned distance
COLS = ["pass_per90", "tkl_per90"]


def model(team: float = 0.0) -> LearnedDistance:
    b = [0.0] * len(STYLE)
    b[0] = team
    return LearnedDistance({"cols": COLS, "share": 1.0, "mix": np.eye(2).tolist(), "weight": {"CB": [1.0, 1.0]}, "team": {"DEF": {"pass_per90": b}}})


def backs(n: int = 60) -> pd.DataFrame:
    rng = np.random.default_rng(2)
    d = pd.DataFrame({"player": [f"p{i}" for i in range(n)], "pos_clean": "CB", "min": 9000.0,
                      "pass_per90": rng.normal(50, 10, n), "tkl_per90": rng.normal(1.5, 0.4, n)})
    d[TS_COLS] = 0.0
    return d


def test_score_is_100_for_the_same_numbers_and_0_for_a_random_pair():
    d = backs()
    d.loc[1, COLS] = d.loc[0, COLS].to_numpy()
    eng = PlayerSimilarityEngine(df=d, learned=model())
    res = eng.find_similar_players("p0", top_n=59, with_stability=False).set_index("Player")["Similarity Score"].str.rstrip("%").astype(float)
    assert res["p1"] == pytest.approx(100, abs=0.1) and res.min() == 0.0 and res.is_monotonic_decreasing
    every = np.concatenate([np.delete(eng._scored(i)[0], i) for i in range(len(d))])
    assert abs(np.median(every)) < 0.1


def test_a_teams_style_is_taken_out_before_players_are_compared():
    d = backs()
    d.loc[0, COLS], d.loc[1, COLS], d.loc[2, COLS] = [70, 1.5], [50, 1.5], [70, 1.5]
    d.loc[0, "ts_possession"] = 2.0                                        # p0 passes a lot in a side that has the ball
    best = lambda m: PlayerSimilarityEngine(df=d, learned=m).find_similar_players("p0", 1, with_stability=False)["Player"].iloc[0]      # noqa: E731
    assert best(model()) == "p2" and best(model(team=10.0)) == "p1"


def test_old_tables_fall_back_to_the_weights_by_hand():
    eng = PlayerSimilarityEngine(df=backs().drop(columns="tkl_per90"), learned=model())
    assert eng.learned is None and eng.find_similar_players("p0") is not None


def test_training_gradient_and_learning():
    from scipy.optimize import check_grad
    from src.train_similarity import POSITIONS, found, learn, loss
    rng = np.random.default_rng(0)
    true = rng.normal(size=(40, 3))
    noise = lambda: true + rng.normal(size=(40, 3)) * [0.1, 0.1, 3.0]                                       # noqa: E731 - the third stat is luck
    lesson = {"past": noise(), "future": noise(), "own": np.arange(40), "pos": np.arange(40) % 2, "apart": np.zeros((40, 40), bool), "moved": np.arange(40) < 10}
    x = np.concatenate([(np.eye(3) + 0.1).ravel(), rng.normal(size=len(POSITIONS) * 3) * 0.1])
    assert check_grad(lambda v: loss(v, [lesson], 3)[0], lambda v: loss(v, [lesson], 3)[1], x) < 1e-4
    mix, even = learn([lesson])
    assert abs(mix[2, 2]) < abs(mix[0, 0]) / 3 and found(lesson, mix, even)["top10"] > found(lesson, np.eye(3), even * 0)["top10"]


# -- positions
def test_slots_have_names():
    assert [slot(c) for c in (11, 32, 38, 35, 64, 75, 79, 68, 85, 87, 103, 105, 115)] == [
        "Goalkeeper", "Right-Back", "Left-Back", "Centre-Back", "Defensive Midfield", "Central Midfield", "Left-Back", "Left-Back",
        "Attacking Midfield", "Left Winger", "Right Winger", "Centre-Forward", "Centre-Forward"]


@pytest.mark.parametrize("games,expected", [
    ({"32": 18, "64": 13, "72": 13, "73": 8, "83": 2, "85": 2}, "Defensive Midfield"),       # Valverde: more games in midfield, spread out
    ({"72": 1, "78": 2, "83": 2, "85": 3, "87": 16, "105": 22}, "Left Winger"),              # Raphinha: up front for a while
    ({"79": 46, "88": 1}, "Left-Back"),                                                       # Dimarco: wing-back
    ({"32": 10, "34": 1, "64": 10, "74": 1}, "Right-Back"),                                   # a near tie stays what FotMob says
    ({"105": 30, "87": 4}, "Centre-Forward"), ({}, None)])
def test_main_position(games, expected):
    assert main_position(games) == expected


def test_a_midfield_pair_has_one_holding_player():
    rng = np.random.default_rng(3)
    n = 80
    d = pd.DataFrame({"tm_sub_position": "Central Midfield", "min": 4000.0, "squad": [f"C{i}" for i in range(n)],
                      **{c: rng.normal(1.5, 0.3, n) for c in ("tkl_per90", "int_per90", "clr_per90", "blk_per90", "xag_per90", "sh_per90", "xg_per90")}})
    d.loc[[0, 1], ["tm_sub_position", "squad"]] = ["Defensive Midfield", "Villa"]
    d.loc[0, ["tkl_per90", "int_per90", "clr_per90", "blk_per90"]] = 2.2
    d.loc[1, ["xag_per90", "sh_per90"]] = 2.0
    out = settle_pairs(d)
    assert out[0] == "Defensive Midfield" and out[1] == "Central Midfield" and (out[2:] == "Central Midfield").all()


def test_archetype_comes_from_the_teams_own_numbers(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    from src.system_fit import archetype_of
    z = lambda **k: pd.Series({**dict.fromkeys(STYLE, 0.0), **k})                                            # noqa: E731
    assert archetype_of(z(possession=1.5)).startswith("Positional") and archetype_of(z(possession=-1.0, long_share=1.0)).startswith("Compact")
    assert archetype_of(z(possession=-0.3, long_share=0.5, high_wins=1.0)).startswith("Vertical") and archetype_of(z()).startswith("Balanced")
    assert team_style.HOW[0] == "possession"
