"""Club fit. Synthetic data only: no database, no network."""
import numpy as np
import pandas as pd
import pytest

from src.club_fit import FEATURES, STYLE_STATS, ClubFit, reasons
from src.validate_fit import learn, score


def players() -> pd.DataFrame:
    """Six clubs of six midfielders. Even clubs shoot, odd clubs tackle; clubs 0-2 are dear and in league A."""
    rng = np.random.default_rng(1)
    rows = []
    for c in range(6):
        for k in range(6):
            r = {"player": f"p{c}{k}", "squad": f"Club{c}", "league": "A" if c < 3 else "B", "pos_clean": "CM",
                 "min": 2000.0, "actual_value_m": (60.0 if c < 3 else 5.0) * rng.uniform(0.8, 1.2)}
            r.update({s: 1 + rng.normal(0, 0.1) for s in STYLE_STATS})
            r["sh_per90" if c % 2 == 0 else "tkl_per90"] += 2
            rows.append(r)
    return pd.DataFrame(rows)


def test_each_part_does_its_own_job():
    df = players()
    style = ClubFit(df, {"style": 1.0}).rank(0)["score"]
    assert style[["Club0", "Club2", "Club4"]].min() > style[["Club1", "Club3", "Club5"]].max()
    level = ClubFit(df, {"price_gap2": -1.0}).rank(0)["score"]
    assert level[["Club0", "Club1", "Club2"]].min() > level[["Club3", "Club4", "Club5"]].max()
    both = ClubFit(df).rank(0)
    assert both["score"].idxmax() in {"Club0", "Club2"} and both["score"].between(1, 99).all()


def test_player_is_not_compared_with_himself():
    df = players()
    df.loc[0, STYLE_STATS] = 50.0                       # an outlier would otherwise match his own club perfectly
    assert ClubFit(df).features(0).loc["Club0", "near"] < 0.999


def test_missing_stats_prices_and_old_players_do_not_break_it():
    df = players().drop(columns=["npxg_p90", "kp_p90", "xgc_p90", "xgb_p90"])      # tables from before Dec 2026
    df.loc[1, "actual_value_m"] = np.nan
    df["last_season"] = "2026-27"
    df.loc[df["squad"] == "Club5", "last_season"] = "2025-26"                       # nobody there any more
    fit = ClubFit(df)
    for i in (1, 35):
        r = fit.rank(i)
        assert "Club5" not in r.index and r["score"].notna().all()


def test_reasons_are_plain_words():
    row = pd.Series({"style": 80, "price_gap": -1.0, "league": 0.0})
    assert reasons(row, "Getafe", "MID", "La Liga") == [
        "Plays a lot like Getafe's midfielders", "Costs less than most of them", "Would be new to La Liga"]


def test_learning_finds_what_drives_the_moves():
    rng = np.random.default_rng(0)
    parts = []
    for m in range(300):
        d = pd.DataFrame(rng.normal(size=(20, len(FEATURES))), columns=FEATURES)
        pull = 2.0 * d["style"] - 1.0 * d["price_gap2"] + rng.gumbel(size=20)
        parts.append(d.assign(move=m, joined=(np.arange(20) == pull.argmax()).astype(int)))
    d = pd.concat(parts, ignore_index=True)
    w = learn(d)
    assert w["style"] == pytest.approx(2.0, abs=0.35) and w["price_gap2"] == pytest.approx(-1.0, abs=0.3)
    assert score(d, w)["beats"] > 0.85 > 0.6 > score(d, {"near": 1.0})["beats"]


def test_past_clubs_and_compatriots_pull():
    df = players().assign(past_clubs="", nationality="Spain")
    df.loc[df["squad"] == "Club4", "nationality"] = "Brazil"
    df.loc[0, ["past_clubs", "nationality"]] = ["Club5|Elsewhere", "Brazil"]
    f = ClubFit(df).features(0)
    assert f["been_there"].to_dict() == {f"Club{c}": float(c == 5) for c in range(6)}
    assert f.loc["Club4", "compatriots"] == 1 and f.loc["Club1", "compatriots"] == 0
    assert ClubFit(players()).features(0)[["been_there", "compatriots"]].to_numpy().sum() == 0      # older tables


def test_no_price_means_no_word_on_price_and_an_old_league_is_not_new():
    df = players()
    i = 0
    df.loc[i, "actual_value_m"] = np.nan
    fit = ClubFit(df)
    row = fit.rank(i).iloc[0]
    assert not any("Costs" in r for r in reasons(row, "X", "MID", "La Liga"))
    elsewhere = row.copy()
    elsewhere["league"] = 0.0
    assert "Has played in La Liga before" in reasons(elsewhere, "X", "MID", "La Liga", knows_league=True)
    assert "Would be new to La Liga" in reasons(elsewhere, "X", "MID", "La Liga")


def test_a_club_is_judged_without_the_player_only_where_he_plays():
    df = players()
    f, z = ClubFit(df).features(0), ClubFit(df).price
    own, other = df.index[(df["squad"] == "Club0") & (df.index != 0)], df.index[df["squad"] == "Club1"]
    assert f.loc["Club0", "price_gap"] == pytest.approx(z[0] - z[own].mean())
    assert f.loc["Club1", "price_gap"] == pytest.approx(z[0] - z[other].mean())
    assert f.loc["Club1", "club_gap"] == pytest.approx(z[other].mean() - z[own].mean())


def test_the_quick_score_is_the_same_as_the_full_ranking():
    fit = ClubFit(players())
    for i in (0, 20, 35):
        pd.testing.assert_series_equal(fit.score(i), fit.rank(i)["score"], check_names=False)
