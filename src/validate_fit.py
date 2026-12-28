"""Does club fit pick the clubs players really join?

For every player who changed Big 5 club over a summer, all clubs are ranked using only what was known before the
season, and the club he joined is looked up in that ranking. The weights are learned on earlier summers and tested on
later ones. Also reported: the old score (style against the club's average style) and each part on its own.

Usage:
    python src/validate_fit.py        # writes data/fit_validation.json and prints the weights for src/club_fit.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from src.club_fit import FEATURES, PARTS, ClubFit
from src.common import DATA_DIR, POS_GROUP, current_season_start, season_label, today, write_json
from src.transfermarkt_prices import average_history

MIN_MINUTES = 900               # before the move, to have a profile at all
TEST_SUMMERS = 3
FIRST_SUMMER = 2022             # older moves are known since the 2016-17 backfill, but learning from them changed nothing
OLD_STATS = ["prgp_per90", "prgc_per90", "xg_per90", "xag_per90", "sh_per90", "tkl_per90", "int_per90", "clr_per90",
             "blk_per90", "aer_won_per90"]


def prices_before(year: int) -> pd.Series:
    h = average_history(pd.read_csv(DATA_DIR / "fotmob_value_history.csv.gz", usecols=["fotmob_id", "date", "value"]))
    h = h[h["date"].astype(str) <= f"{year}-06-30"].sort_values("date").drop_duplicates("fotmob_id", keep="last")
    return h.set_index("fotmob_id")["value"] / 1e6


def moves(ps: pd.DataFrame, positions: pd.Series, year: int) -> pd.DataFrame:
    """One row per (player who moved in the summer of `year`, club he could have joined); joined = 1 for the real one."""
    from src.valuation_model import aggregate_players, classify_role, nationalities
    pool = aggregate_players(ps[ps["season_start"] < year], year - 1)
    pool = pool[(pool["min"] >= MIN_MINUTES) & (pool["last_season_start"] == year - 1)].reset_index(drop=True)
    pool["pos_clean"] = pool["pkey"].map(positions).fillna(pool.apply(classify_role, axis=1))
    pool = pool[pool["pos_clean"].map(POS_GROUP) != "GK"].reset_index(drop=True)
    pool["actual_value_m"] = pool["fotmob_id"].map(prices_before(year))
    pool["past_clubs"], pool["nationality"] = pool["career_squads"].map("|".join), nationalities(pool)
    after = (ps[ps["season_start"] == year].sort_values("min").drop_duplicates("pkey", keep="last")
             .set_index("pkey")["squad"])
    fit = ClubFit(pool)
    old = pool[OLD_STATS].astype(float)
    grp = pool["pos_clean"].map(POS_GROUP)
    old = ((old - old.groupby(grp).transform("mean")) / old.groupby(grp).transform("std")).fillna(0).to_numpy()
    out = []
    for i, (pkey, home) in enumerate(zip(pool["pkey"], pool["squad"])):
        new = after.get(pkey)
        units = dict(fit.units.get(fit.group[i], []))
        if new is None or new == home or new not in units:
            continue
        f = fit.features(i).drop(index=home, errors="ignore")
        club = np.array([np.average(old[units[c]], axis=0, weights=fit.mins[units[c]]) for c in f.index])
        f["old_score"] = club @ old[i] / (np.linalg.norm(club, axis=1) * np.linalg.norm(old[i]) + 1e-9)
        out.append(f.assign(move=f"{year}|{pkey}", year=year, joined=(f.index == new).astype(int)))
    return pd.concat(out).reset_index(names="squad")


def learn(d: pd.DataFrame, feats: list[str] = FEATURES, l2: float = 1.0) -> dict[str, float]:
    """Conditional logit: the weights that make the clubs really joined the likeliest among the options."""
    sd = d[feats].std().replace(0, 1.0)
    X, move, y = (d[feats] / sd).to_numpy(float), pd.factorize(d["move"])[0], d["joined"].to_numpy()
    X = X - X.mean(axis=0)
    n, joined = move.max() + 1, X[y == 1]

    def loss(b):
        u = X @ b
        top = np.full(n, -np.inf)
        np.maximum.at(top, move, u)
        e = np.exp(u - top[move])
        s = np.bincount(move, e, n)
        return (top + np.log(s)).sum() - (joined @ b).sum() + l2 * b @ b / 2, X.T @ (e / s[move]) - joined.sum(axis=0) + l2 * b
    b = minimize(loss, np.zeros(len(feats)), jac=True, method="L-BFGS-B").x
    return dict(zip(feats, b / sd.to_numpy()))


def score(d: pd.DataFrame, weights: dict[str, float]) -> dict:
    s = sum(d[f] * w for f, w in weights.items())
    by = s.groupby(d["move"])
    beaten = ((by.rank() - 1) / (by.transform("size") - 1))[d["joined"] == 1]
    return {"moves": int(len(beaten)), "beats": round(float(beaten.mean()), 3),
            "margin": round(float(1.96 * beaten.std() / len(beaten) ** 0.5), 3), "top10pct": round(float((beaten >= 0.9).mean()), 3)}


def main() -> None:
    from src.validate_clones import _positions
    from src.valuation_model import build_player_seasons
    ps, positions = build_player_seasons(), _positions()
    cur, first = current_season_start(), max(FIRST_SUMMER, int(ps["season_start"].min()) + 1)
    d = pd.concat([moves(ps, positions, y) for y in range(first, cur + 1)], ignore_index=True)

    tests = range(cur - TEST_SUMMERS + 1, cur + 1)
    parts = {"new score": FEATURES, "style only": PARTS["style"], "level only": PARTS["level"],
             "before nationality and past clubs": FEATURES[:8]}
    held = {name: [] for name in parts}
    for y in tests:                                          # learned on the summers before, never on this one
        for name, feats in parts.items():
            w = learn(d[d["year"] < y], feats)
            held[name].append(d[d["year"] == y].assign(old_score=lambda t: sum(t[f] * v for f, v in w.items())))
    late = d[d["year"].isin(tests)]
    results = {"old score": score(late, {"old_score": 1.0})}
    # scores of different years are only ranked within a move, so they can be pooled
    results.update({name: score(pd.concat(t), {"old_score": 1.0}) for name, t in held.items()})
    by_year = {str(y): score(t, {"old_score": 1.0}) for y, t in zip(tests, held["new score"])}
    weights = {f: round(float(v), 4) for f, v in learn(d).items()}
    write_json(DATA_DIR / "fit_validation.json", {
        "run_on": str(today()), "tested_on": [season_label(y) for y in tests], "moves_learned_from": int(d["joined"].sum()),
        "clubs": int(d.groupby("move").size().median()), "results": results, "by_summer": by_year, "weights": weights})
    print(pd.DataFrame(results).T.to_string(), "\n", by_year, "\nWEIGHTS =", weights)


if __name__ == "__main__":
    main()
