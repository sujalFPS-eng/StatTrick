"""Out-of-sample check for the clone engine.

The question a clone has to answer is "who plays like this player?". If the engine is any good, a
player's profile built from EARLIER seasons should find his own LATEST season among its closest
matches - the player is the best possible clone of himself. This script:

  1. builds every player's time-decayed profile from the seasons before a holdout season, and a
     second profile from the holdout season alone,
  2. scores each earlier profile against every holdout profile with the real engine,
  3. reports how often the player's own holdout season ranks 1st / top 5 / top 10, and how much
     his top-10 clone list overlaps between the two periods,

once with minutes shrinkage and once without, so the effect of the change is measured, not assumed.

Usage:
    python src/validate_clones.py                 # holdout = latest season with enough players
    python src/validate_clones.py --holdout 2024  # holdout = 2024-25
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from src.common import DATA_DIR, current_season_start, season_label, today, write_json
from src.similarity_engine import MAGNITUDE_BLEND, POSITION_EMPHASIS, ROLE_WEIGHT, STAT_WEIGHTS, STYLE_COLS, PlayerSimilarityEngine

MIN_PAST_MINUTES = 1500        # same bar as the live clone pool
MIN_HOLDOUT_MINUTES = 900      # ten full matches in the holdout season
MIN_HOLDOUT_PLAYERS = 400      # fewer than this and the season in progress is too young to test on
TOP_K = 10


def _positions() -> pd.Series:
    """pkey -> pos_clean, from the live table if reachable, else the local CSV export."""
    try:
        from src.database import read_table
        master = read_table("players_master")
    except Exception as exc:                                    # no DB here: fall back to the CSV
        print(f"(players_master not readable: {exc}; using {DATA_DIR / 'master_scouting_db.csv'})")
        master = pd.read_csv(DATA_DIR / "master_scouting_db.csv", low_memory=False)
    master.columns = [c.lower() for c in master.columns]
    return master.dropna(subset=["pkey", "pos_clean"]).drop_duplicates("pkey").set_index("pkey")["pos_clean"]


def default_holdout(ps: pd.DataFrame) -> int:
    """The latest season enough players have MIN_HOLDOUT_MINUTES in: the one whose stats the app compares on."""
    played = ps.groupby(["season_start", "pkey"])["min"].sum()
    past = ps.groupby("season_start")["pkey"].agg(set)
    counts = {y: sum(m >= MIN_HOLDOUT_MINUTES and any(k in past[p] for p in past.index if p < y)
                     for k, m in played[y].items()) for y in past.index}
    return max(y for y, n in counts.items() if n >= MIN_HOLDOUT_PLAYERS)


def build_pool(ps: pd.DataFrame, holdout: int) -> pd.DataFrame:
    from src.valuation_model import aggregate_players

    past = aggregate_players(ps[ps["season_start"] < holdout], holdout - 1)
    future = aggregate_players(ps[ps["season_start"] == holdout], holdout)
    past = past[past["min"] >= MIN_PAST_MINUTES]
    future = future[future["min"] >= MIN_HOLDOUT_MINUTES]
    both = sorted(set(past["pkey"]) & set(future["pkey"]))

    pos = _positions()
    both = [k for k in both if k in pos.index]
    rows = []
    for tag, frame in (("past", past), ("future", future)):
        f = frame[frame["pkey"].isin(both)].copy()
        f["pos_clean"] = f["pkey"].map(pos)
        f["period"] = tag
        f["player"] = f["pkey"] + "|" + tag                     # unique names for the engine
        rows.append(f)
    return pd.concat(rows, ignore_index=True)


def evaluate(eng: PlayerSimilarityEngine, overlap: bool = True) -> dict:
    """Self-retrieval on a pool built by build_pool, with the engine's current settings."""
    period = eng.df["period"].to_numpy()
    pkey = eng.df["pkey"].to_numpy()
    fut_idx = np.flatnonzero(period == "future")
    past_idx = np.flatnonzero(period == "past")
    fut_row = {pkey[j]: j for j in fut_idx}

    ranks, overlaps = [], []
    for i in past_idx:
        score, _, _ = eng._scored(i)
        own = fut_row[pkey[i]]
        ranks.append(int((score[fut_idx] > score[own]).sum()) + 1)
        if not overlap:
            continue
        # does the player keep the same clones from one period to the next?
        past_others = past_idx[past_idx != i]
        clones_then = set(pkey[past_others[np.argsort(-score[past_others])[:TOP_K]]])
        score_now, _, _ = eng._scored(own)
        fut_others = fut_idx[fut_idx != own]
        clones_now = set(pkey[fut_others[np.argsort(-score_now[fut_others])[:TOP_K]]])
        overlaps.append(len(clones_then & clones_now) / TOP_K)

    ranks = np.array(ranks)
    out = {"players": len(ranks), "top1": float((ranks == 1).mean()), "top5": float((ranks <= 5).mean()),
           "top10": float((ranks <= TOP_K).mean()), "median_rank": float(np.median(ranks)),
           "mrr": float((1.0 / ranks).mean())}
    if overlap:
        out["clone_overlap@10"] = float(np.mean(overlaps))
    return out


# The stats compared before Dec 2026: the dead ones still in, no style stats, no weights of their own
OLD_STATS = {"stat_weights": {}, "skip": ()}


# Variants compared on the test season. "original" is the engine as it was before Oct 2026.
def variants(tuned: dict) -> dict:
    return {
        "original": dict(shrink=False, blend=0.35, emphasis=1.0, role_weight=0.0, **OLD_STATS),
        "before December 2026": dict(shrink=True, blend=0.2, emphasis=0.5, role_weight=0.25, **OLD_STATS),
        "current settings": dict(shrink=True, blend=MAGNITUDE_BLEND, emphasis=POSITION_EMPHASIS,
                                 role_weight=ROLE_WEIGHT),
        **({"tuned (this run)": dict(shrink=True, **tuned)} if tuned else {}),
    }


GRID = {"blend": [0.0, 0.2, 0.35, 0.5, 0.7, 1.0], "emphasis": [0.0, 0.5, 1.0, 1.5],
        "role_weight": [0.0, 0.5, 1.0, 2.0]}


def tune(pool: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    """Grid search on the TUNING season only (mean reciprocal rank of the player's own season).
    The chosen settings are then judged on a later season they never saw."""
    eng = PlayerSimilarityEngine(df=pool, shrink=True)
    rows = []
    for blend in GRID["blend"]:
        for emphasis in GRID["emphasis"]:
            for role_weight in GRID["role_weight"]:
                eng.blend, eng.emphasis, eng.role_weight = blend, emphasis, role_weight
                r = evaluate(eng, overlap=False)
                rows.append({"blend": blend, "emphasis": emphasis, "role_weight": role_weight,
                             "mrr": r["mrr"], "top10": r["top10"], "median_rank": r["median_rank"]})
    grid = pd.DataFrame(rows).sort_values("mrr", ascending=False).reset_index(drop=True)
    best = grid.iloc[0]
    return {"blend": float(best["blend"]), "emphasis": float(best["emphasis"]),
            "role_weight": float(best["role_weight"])}, grid


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--holdout", type=int, default=None,
                    help="start year of the test season (default: the latest with enough players)")
    ap.add_argument("--tune", action="store_true",
                    help="grid-search blend / position emphasis / role weight on the season before the "
                         "test season, then report the tuned settings on the test season")
    args = ap.parse_args()

    from src.valuation_model import build_player_seasons
    ps = build_player_seasons()
    if args.holdout is None:
        args.holdout = default_holdout(ps)

    tuned, tuning = {}, None
    if args.tune:
        tune_pool = build_pool(ps, args.holdout - 1)
        tuned, grid = tune(tune_pool)
        n_tune = int((tune_pool["period"] == "past").sum())
        print(f"\nTuning season {season_label(args.holdout - 1)} ({n_tune:,} players), best 5 of {len(grid)}:")
        print(grid.head(5).to_string(index=False))
        tuning = {"season": season_label(args.holdout - 1), "players": n_tune, "best": tuned,
                  "grid_size": len(grid)}

    pool = build_pool(ps, args.holdout)
    n = int((pool["period"] == "past").sum())
    print(f"\nTest season {season_label(args.holdout)}: {n:,} players with >= {MIN_PAST_MINUTES:,} earlier "
          f"minutes and >= {MIN_HOLDOUT_MINUTES} test-season minutes\n")
    results = {}
    for name, kw in variants(tuned).items():
        shrink = kw.pop("shrink")
        old = kw.get("skip") == ()
        results[name] = evaluate(PlayerSimilarityEngine(df=pool.drop(columns=STYLE_COLS, errors="ignore") if old else pool,
                                                        shrink=shrink, **kw))

    # the Methodology tab in the app reads this file
    payload = {"holdout": season_label(args.holdout), "players": n, "run_on": str(today()),
               "variants": {k: {m: round(v, 4) for m, v in r.items()} for k, r in results.items()},
               "settings": {"blend": MAGNITUDE_BLEND, "emphasis": POSITION_EMPHASIS, "role_weight": ROLE_WEIGHT,
                            "stat_weights": STAT_WEIGHTS}}
    if tuning:
        payload["tuning"] = tuning
    write_json(DATA_DIR / "clone_validation.json", payload)

    res = pd.DataFrame(results).T.drop(columns=["players"])
    for c in ("top1", "top5", "top10", "clone_overlap@10"):
        res[c] = (res[c] * 100).map("{:.1f}%".format)
    res["mrr"] = res["mrr"].map("{:.3f}".format)
    print(res.to_string())
    print(f"\ntop-k = share of players whose own {season_label(args.holdout)} season is among the k closest "
          f"of {n:,} test-season profiles to his earlier profile (chance for top 10: {TOP_K / max(n, 1):.1%}).")


if __name__ == "__main__":
    main()
