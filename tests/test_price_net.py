"""The price network. Synthetic data only: no database, no network."""
import numpy as np
import pandas as pd
from sklearn.metrics import r2_score

from src import price_net
from src.price_net import PriceModel, PriceNet


def table(n: int, seed: int) -> tuple[pd.DataFrame, np.ndarray]:
    rng = np.random.default_rng(seed)
    X = pd.DataFrame({"age": rng.uniform(17, 37, n), "goals": rng.gamma(2, 0.1, n), "noise": rng.normal(size=n),
                      "league_A": rng.integers(0, 2, n).astype(float)})
    y = 2 - ((X["age"] - 26) / 6) ** 2 + 3 * X["goals"] + 0.5 * X["league_A"] + rng.normal(0, 0.2, n)
    X.loc[::9, "goals"] = np.nan                                      # the real tables have gaps
    return X, y.to_numpy()


def test_the_network_learns_and_past_seasons_help():
    X, y = table(150, 0)
    test, truth = table(400, 1)
    alone = r2_score(truth, PriceNet().fit(X, y).predict(test))
    schooled = r2_score(truth, PriceNet().fit(X, y, table(2000, 2)).predict(test))
    assert schooled > 0.7 and schooled > alone


def test_input_gradient_matches_a_small_nudge():
    net = price_net.Net(6, seed=0)
    A = np.random.default_rng(0).normal(size=(5, 6)).astype("float32")
    g, h = net.input_gradient(A), 1e-3
    for k in range(6):
        up, down = A.copy(), A.copy()
        up[:, k] += h
        down[:, k] -= h
        np.testing.assert_allclose((net.predict(up) - net.predict(down)) / (2 * h), g[:, k], atol=2e-2)


def test_contributions_add_up_and_blame_the_right_stats():
    X, y = table(300, 0)
    m = PriceModel().fit(X, y)
    c = m.contributions(X.iloc[:60])
    np.testing.assert_allclose(c.sum(axis=1), m.predict(X.iloc[:60]), atol=1e-3)
    size = dict(zip(X.columns, np.abs(c[:, :-1]).mean(axis=0)))
    assert size["age"] > size["league_A"] > size["noise"]


def test_a_players_own_past_prices_are_left_out(monkeypatch):
    seen = {}
    monkeypatch.setattr(PriceNet, "fit", lambda self, X, y, history=None: seen.update(n=len(history[1])) or self)
    X, y = table(120, 0)
    past = {"X": X, "y": y, "pkey": np.array([f"p{i % 40}" for i in range(120)])}
    PriceModel().fit(X, y, past, without={"p1", "p2"})
    assert seen["n"] == 114
