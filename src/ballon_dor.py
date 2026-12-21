"""Ballon d'Or race: who would win if voting closed today.

Since 2021-22 the award covers one season, and voters judge individual performance, team
success and fair play. The Race Score models the first two from data the pipeline already has:

  individual (60%): each measure as a share of the season's best among regular starters:
      goals + assists (40%), npxG + xA (25%), goals + assists per 90 (20%), minutes (15%)
  team (40%): the club's points per game, scaled from the worst Big-5 club (0) to the best (100)

Shares of the best, not percentiles: percentiles squash the top (dozens of players sit at the
99th), and the race is decided exactly there.

Champions League progress and big-match output (planned as "big moments") need data the
pipeline doesn't collect yet, so they are not in the score; their weight went to the two
parts above. Weights are a judgement call, to be tuned by back-testing on past podiums.

Inputs:  data/understat_YYZZ.csv (players) and data/understat_teams_YYZZ.csv (teams) for the
         season in progress, both written by src/ingest_understat.py.
Outputs: data/ballon_dor.csv (the current table) and data/ballon_dor_history.csv (top 50 per
         run, for the week-by-week chart). Run weekly by the MLOps workflow, after ingestion.

Usage:   python src/ballon_dor.py
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from src.common import DATA_DIR, current_season_start

INDIVIDUAL_PARTS = {"output": 0.40, "underlying": 0.25, "per90": 0.20, "availability": 0.15}
WEIGHTS = {"individual": 0.60, "team": 0.40}
MIN_MINUTES_SHARE = 0.35        # a contender has played at least 35% of the busiest player's minutes
HISTORY_TOP_N = 50

RACE_PATH = DATA_DIR / "ballon_dor.csv"
HISTORY_PATH = DATA_DIR / "ballon_dor_history.csv"


def season_label(start: int) -> str:
    return f"{start % 100:02d}{(start + 1) % 100:02d}"


def _share_of_best(s: pd.Series) -> pd.Series:
    """0-100: each value as a share of the largest (0 when nothing is positive)."""
    top = s.max()
    return (s.clip(lower=0) / top * 100) if top and top > 0 else s * 0.0


def _min_max(s: pd.Series) -> pd.Series:
    lo, hi = s.min(), s.max()
    return (s - lo) / (hi - lo) * 100 if hi > lo else s * 0.0 + 50.0


def team_strength(players: pd.DataFrame, teams: pd.DataFrame | None) -> pd.Series:
    """Each player's club points per game, scaled 0-100 across all Big-5 clubs (NaN when unknown).
    A player who moved mid-season ("Aston Villa,Chelsea") gets the mean of his clubs."""
    if teams is None or teams.empty:
        return pd.Series(np.nan, index=players.index)
    t = teams.copy()
    t["team_pct"] = _min_max(pd.to_numeric(t["ppg"], errors="coerce"))
    lookup = dict(zip(t["team"].astype(str), t["team_pct"]))

    def one(titles: str) -> float:
        vals = [lookup.get(x.strip()) for x in str(titles).split(",")]
        vals = [v for v in vals if v is not None and not pd.isna(v)]
        return float(np.mean(vals)) if vals else np.nan

    return players["team_title"].map(one)


def compute_race(players: pd.DataFrame, teams: pd.DataFrame | None = None) -> pd.DataFrame:
    """The full race table, best first. Only players above the minutes bar are ranked."""
    df = players.copy()
    for c in ["time", "games", "goals", "assists", "npg", "npxG", "xA", "xG"]:
        df[c] = pd.to_numeric(df.get(c), errors="coerce").fillna(0.0)
    if df.empty:
        return df
    df = df[df["time"] >= MIN_MINUTES_SHARE * df["time"].max()].copy()

    df["g_plus_a"] = df["goals"] + df["assists"]
    df["npxg_plus_xa"] = df["npxG"] + df["xA"]
    df["g_plus_a_per90"] = df["g_plus_a"] / df["time"].clip(lower=1) * 90
    parts = {"output": _share_of_best(df["g_plus_a"]), "underlying": _share_of_best(df["npxg_plus_xa"]),
             "per90": _share_of_best(df["g_plus_a_per90"]), "availability": _share_of_best(df["time"])}
    for k, v in parts.items():
        df[f"part_{k}"] = v
    df["individual"] = sum(w * parts[k] for k, w in INDIVIDUAL_PARTS.items())
    df["team"] = team_strength(df, teams)

    has_team = df["team"].notna()
    df["race_score"] = np.where(has_team, WEIGHTS["individual"] * df["individual"] + WEIGHTS["team"] * df["team"],
                                df["individual"])
    df = df.sort_values(["race_score", "g_plus_a"], ascending=False).reset_index(drop=True)
    df["rank"] = np.arange(1, len(df) + 1)
    cols = ["rank", "player_name", "team_title", "league", "position", "games", "time", "goals", "assists",
            "npg", "xG", "npxG", "xA", "g_plus_a", "g_plus_a_per90", "part_output", "part_underlying", "part_per90", "part_availability",
            "individual", "team", "race_score", "season"]
    return df[[c for c in cols if c in df.columns]]


def update_history(race: pd.DataFrame, on: str, path: Path = HISTORY_PATH, top_n: int = HISTORY_TOP_N) -> pd.DataFrame:
    """Append this run's top N to the history file (a rerun on the same day replaces that day)."""
    snap = race.head(top_n)[["rank", "player_name", "team_title", "race_score", "season"]].copy()
    snap.insert(0, "date", on)
    if path.exists():
        old = pd.read_csv(path)
        old = old[old["date"] != on]
        snap = pd.concat([old, snap], ignore_index=True)
    snap.to_csv(path, index=False)
    return snap


def load_inputs(start: int | None = None):
    """(players, teams or None) for the season starting `start` (default: the latest file)."""
    if start is None:
        start = current_season_start()
        if not (DATA_DIR / f"understat_{season_label(start)}.csv").exists():
            start -= 1
    players = pd.read_csv(DATA_DIR / f"understat_{season_label(start)}.csv")
    tpath = DATA_DIR / f"understat_teams_{season_label(start)}.csv"
    teams = pd.read_csv(tpath) if tpath.exists() else None
    return players, teams


if __name__ == "__main__":
    players, teams = load_inputs()
    race = compute_race(players, teams)
    race.to_csv(RACE_PATH, index=False)
    update_history(race, date.today().isoformat())
    print(f"Ballon d'Or race: {len(race)} contenders, team data {'yes' if teams is not None else 'MISSING'}")
    print(race.head(10)[["rank", "player_name", "team_title", "g_plus_a", "race_score"]].to_string(index=False))
