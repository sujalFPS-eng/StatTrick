"""Feature importances from the out-of-fold fit. Synthetic data only: no database, no network."""
import numpy as np
import pandas as pd
from sklearn.model_selection import KFold

from src.common import current_season_start
from src.valuation_model import FOTMOB_EXTRA, Blend, _oof_with_contribs, recent_form


def test_importances_rank_the_real_signal_first():
    rng = np.random.default_rng(0)
    n = 400
    X = pd.DataFrame({"age_clean": rng.uniform(18, 35, n), "min": rng.uniform(1500, 15000, n),
                      "gls_per90": rng.uniform(0, 1, n), "tkl_per90": rng.uniform(0, 3, n)})
    league = rng.choice(["A", "B", "C"], n)
    X = pd.concat([X, pd.get_dummies(pd.Series(league), prefix="league").astype(int)], axis=1)
    y = -0.15 * X["age_clean"] + 2.0 * X["gls_per90"] + 0.8 * (league == "A") + rng.normal(0, 0.1, n)

    _, _, imp = _oof_with_contribs(X, y.to_numpy(), KFold(5, shuffle=True, random_state=0), perm_repeats=2)
    feats = {r["name"]: r for r in imp["features"]}

    # dummies collapse into one 'league' variable; noise features rank last on every measure
    assert set(feats) == {"age_clean", "min", "gls_per90", "tkl_per90", "league"}
    assert feats["league"]["factor"] == "league"
    for m in ("mean_abs_shap", "perm_r2_drop", "gain_share"):
        top3 = sorted(feats, key=lambda f: -feats[f][m])[:3]
        assert set(top3) == {"age_clean", "gls_per90", "league"}, m
    assert abs(sum(r["gain_share"] for r in imp["features"]) - 1) < 1e-3
    assert {r["name"] for r in imp["factors"]} == {"age", "experience", "output", "league"}


def test_blend_contributions_add_up_to_its_predictions():
    rng = np.random.default_rng(0)
    X = pd.DataFrame(rng.normal(size=(300, 4)), columns=list("abcd"))
    X.iloc[::7, 1] = np.nan                                          # the real tables have gaps
    y = 2 * X["a"] - X["b"].fillna(0) + rng.normal(0, 0.1, 300)
    m = Blend().fit(X, y)
    c = m.contributions(X)
    assert c.shape == (300, 5)
    np.testing.assert_allclose(c.sum(axis=1), m.predict(X), atol=1e-3)
    assert m.gain().argmax() == 0 and abs(m.gain().sum() - 1) < 1e-6


def test_recent_form_keeps_seasons_apart():
    cur = current_season_start()
    base = {"gls": 0.0, "ast": 0.0, "xg": 0.0, "xag": 0.0, "fm_rating": 7.0, **{c: 1.0 for c in FOTMOB_EXTRA}}
    ps = pd.DataFrame([{**base, "pkey": "a|2000", "season_start": cur, "min": 900.0, "xg": 5.0},
                       {**base, "pkey": "a|2000", "season_start": cur - 1, "min": 1800.0, "gls": 4.0, "fm_rating": 6.0}])
    df = pd.DataFrame([{"pkey": "a|2000", "born": 2000.0, "min": 2700.0, "eff_min": 2500.0, "min_per_app": 80.0,
                        "n_seasons": 2, "npxg_p90": 0.3, "kp_p90": 1.0}])
    f = recent_form(ps, df).iloc[0]
    assert (f["min_s0"], f["min_s1"], f["min_s2"]) == (900, 1800, 0)
    assert f["xgxa_s0"] == 0.5 and f["ga_s1"] == 0.2 and f["fm_rating_avg"] == 6.5
    assert f["debut_age"] == cur - 1 - 2000 and f["min_per_year"] == 1350
