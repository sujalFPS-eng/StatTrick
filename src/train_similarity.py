"""Learn what makes two players alike -> data/similarity_model.json, for src/similarity_engine.py.

The best match for a player is himself a season later. So: take every player's profile from before a season and find the
distance under which his own season lies closest, among everyone's. That gives the weight of each stat, how stats overlap
(shots and xG say much the same) and what counts in each position. First, how a team's style moves its players' stats is
measured by position (src/team_style.py), so that part of it can be left out.

Learned on the last three finished seasons, never on the one in progress: src/validate_clones.py checks it there.
Run by hand after a season ends, or when a stat is added. A few minutes.

Usage:
    python src/train_similarity.py             # learn, write the file
    python src/train_similarity.py --check     # also: learn on two seasons, test on the third, with and without teams' style
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from src.common import DATA_DIR, POS_GROUP, current_season_start, season_label, today, write_json
from src.similarity_engine import DEAD_STATS, MODEL_FILE, POSITION_WEIGHTS, ROLE_COLS, STYLE_COLS, LearnedDistance, PlayerSimilarityEngine
from src.team_style import STYLE, TS_COLS

SEASONS = 3
TEAM_SHARE = 0.3               # 0, 0.3, 0.5 and 0.7 tried: 0.3 finds the most players who changed clubs, for 0.3 points less overall
MIN_STAT_MINUTES = 450         # for a season to say how a team's style moves a stat
MIN_SEASONS = 200
RIDGE = 30.0
SHARPNESS = 3.0                # how sure the pick of the closest player is, per unit of distance
KEEP_APART, KEEP_SMALL, KEEP_EVEN = 0.02, 0.002, 0.01           # hold back: mixing stats, large weights, differences by position
POSITIONS = list(POSITION_WEIGHTS)


def stat_cols(columns) -> list[str]:
    from src.valuation_model import PER90_COLS
    return [c for c in [*(c for c in PER90_COLS if c.replace("_per90", "") not in DEAD_STATS), *STYLE_COLS, *ROLE_COLS] if c in columns]


def team_effects(ps: pd.DataFrame, positions: pd.Series, cols: list[str]) -> dict:
    """position group -> stat -> how far one standard deviation of each style measure moves it (ridge, by minutes)."""
    known = ps[TS_COLS].notna().all(axis=1) & (ps["min"] >= MIN_STAT_MINUTES)
    d, out = ps[known], {}
    group = d["pkey"].map(positions).map(POS_GROUP)
    for g in ("GK", "DEF", "MID", "ATT"):
        out[g] = {}
        for c in cols:
            if c in ("psxg_net_per90", *ROLE_COLS) or (g != "GK" and c == "saves_per90"):
                continue
            here = d[(group == g) & d[c].notna()]
            if len(here) < MIN_SEASONS or not here[c].std() > 0:
                continue
            X, y, w = here[TS_COLS].to_numpy(float), here[c].to_numpy(float), here["min"].clip(upper=3000).to_numpy(float)
            w = w / w.mean()
            b = np.linalg.solve((X * w[:, None]).T @ X + RIDGE * np.eye(X.shape[1]), (X * w[:, None]).T @ (y - np.average(y, weights=w)))
            out[g][c] = b.round(5).tolist()
    return out


def lesson(pool: pd.DataFrame, spec: dict) -> dict:
    """One season's players as numbers: profiles from before it (past), the season itself (future), and who is who."""
    eng = PlayerSimilarityEngine(df=pool, learned=LearnedDistance(spec))
    period, pkey = eng.df["period"].to_numpy(), eng.df["pkey"].to_numpy()
    past, future = np.flatnonzero(period == "past"), np.flatnonzero(period == "future")
    at = {pkey[j]: n for n, j in enumerate(future)}
    pos = eng.df["pos_clean"].astype(str).str.upper().map({p: n for n, p in enumerate(POSITIONS)}).fillna(POSITIONS.index("CM")).astype(int).to_numpy()
    own, squad = np.array([at[pkey[i]] for i in past]), eng.df["squad"].to_numpy()
    return {"past": eng.Z[past].astype(float), "future": eng.Z[future].astype(float), "own": own, "pos": pos[past],
            "apart": eng.keeper[past][:, None] != eng.keeper[future][None], "moved": squad[past] != squad[future][own]}


def scores(d: dict, mix: np.ndarray, even: np.ndarray):
    """-(distance) of every past profile to every future one, and what the gradient needs of it."""
    q, y, w = d["past"] @ mix, d["future"] @ mix, np.exp(even[d["pos"]])
    dist = np.sqrt(np.clip((w * q * q).sum(axis=1)[:, None] + w @ (y * y).T - 2 * (w * q) @ y.T, 1e-6, None))
    return np.where(d["apart"], -1e4, -SHARPNESS * dist), dist, q, y, w


def loss(x: np.ndarray, lessons: list[dict], n: int):
    """How surprised we are, on average, by which season is the player's own. With its gradient."""
    mix, even = x[:n * n].reshape(n, n), x[n * n:].reshape(len(POSITIONS), n)
    total, g_mix, g_even = 0.0, np.zeros_like(mix), np.zeros_like(even)
    for d in lessons:
        s, dist, q, y, w = scores(d, mix, even)
        s = s - s.max(axis=1, keepdims=True)
        p = np.exp(s)
        p /= p.sum(axis=1, keepdims=True)
        rows, m = np.arange(len(q)), len(q) * len(lessons)
        total -= np.log(np.maximum(p[rows, d["own"]], 1e-300)).sum() / m
        p[rows, d["own"]] -= 1.0
        h = np.where(d["apart"], 0.0, -SHARPNESS * p / dist) / m                 # d loss / d (distance squared) * 2
        g_q = w * (q * h.sum(axis=1)[:, None] - h @ y)
        g_y = y * (h.T @ w) - h.T @ (w * q)
        g_mix += d["past"].T @ g_q + d["future"].T @ g_y
        np.add.at(g_even, d["pos"], 0.5 * w * (q * q * h.sum(axis=1)[:, None] - 2 * q * (h @ y) + h @ (y * y)))
    diag = np.diag(np.diag(mix))
    off = mix - diag
    total += KEEP_APART * (off ** 2).sum() + KEEP_SMALL * (diag ** 2).sum() + KEEP_EVEN * (even ** 2).sum()
    g_mix += 2 * KEEP_APART * off + 2 * KEEP_SMALL * diag
    return total, np.concatenate([g_mix.ravel(), (g_even + 2 * KEEP_EVEN * even).ravel()])


def learn(lessons: list[dict], steps: int = 150) -> tuple[np.ndarray, np.ndarray]:
    n = lessons[0]["past"].shape[1]
    start = np.concatenate([(0.6 * np.eye(n)).ravel(), np.zeros(len(POSITIONS) * n)])
    x = minimize(loss, start, args=(lessons, n), jac=True, method="L-BFGS-B", options={"maxiter": steps}).x
    return x[:n * n].reshape(n, n), x[n * n:].reshape(len(POSITIONS), n)


def found(d: dict, mix: np.ndarray, even: np.ndarray) -> dict:
    s = scores(d, mix, even)[0]
    rank = (s > s[np.arange(len(s)), d["own"]][:, None]).sum(axis=1) + 1
    share = lambda who: round(float((rank[who] <= 10).mean()), 3)                             # noqa: E731
    return {"top1": round(float((rank == 1).mean()), 3), "top10": share(rank > 0), "changed club": share(d["moved"]), "stayed": share(~d["moved"])}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    from src.validate_clones import _positions, build_pool
    from src.valuation_model import build_player_seasons
    ps, positions, cur = build_player_seasons(), _positions(), current_season_start()
    seasons = list(range(cur - SEASONS, cur))
    cols = stat_cols(ps.columns.union(ROLE_COLS))

    def spec_for(share: float, before: int) -> dict:
        n = len(cols)
        return {"cols": cols, "share": share, "team": team_effects(ps[ps["season_start"] < before], positions, [c for c in cols if c in ps]),
                "mix": np.eye(n).tolist(), "weight": {p: [1.0] * n for p in POSITIONS}}
    pools = {y: build_pool(ps, y) for y in seasons}
    if args.check:
        for share in (0.0, TEAM_SHARE):
            lessons = {y: lesson(pools[y], spec_for(share, y)) for y in seasons}
            for y in seasons:
                print(f"team share {share}, tested on {season_label(y)}:", found(lessons[y], *learn([lessons[k] for k in seasons if k != y])), flush=True)
    lessons = [lesson(pools[y], spec_for(TEAM_SHARE, y)) for y in seasons]
    mix, even = learn(lessons)
    write_json(DATA_DIR / MODEL_FILE, {
        **spec_for(TEAM_SHARE, cur), "style": STYLE, "learned_on": [season_label(y) for y in seasons], "players": int(sum(len(d["own"]) for d in lessons)),
        "run_on": str(today()), "mix": mix.round(4).tolist(), "weight": {p: np.exp(even[i]).round(4).tolist() for i, p in enumerate(POSITIONS)}})
    model = LearnedDistance.load()
    print("What counts most, by position:")
    for p in POSITIONS:
        print(f"  {p:9s}", ", ".join(f"{c} {v:.1f}" for v, c in sorted(zip(model.importance(p), cols), reverse=True)[:7]))


if __name__ == "__main__":
    main()
