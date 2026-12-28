"""This season match by match: what each player did over it, and what the league table would be without one man's goals."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

COUNTS = ["goals", "assists", "shots", "xg", "passes", "offsides", "fouls_won", "dispossessed", "touches"]


def load(folder: Path, year: int) -> pd.DataFrame:
    """Every player's league matches of the season that began in `year`, only the minutes he was on the pitch."""
    months = [f"{y % 100:02d}{m:02d}" for y, m in [*((year, m) for m in range(7, 13)), *((year + 1, m) for m in range(1, 7))]]
    m = pd.concat([pd.read_csv(f) for x in months if (f := folder / f"{x}.csv.gz").exists()], ignore_index=True)
    m = m[(m.season == f"{year}-{year + 1}") & (m.minutes > 0)].copy()
    m[COUNTS] = m[COUNTS].fillna(0)                          # an empty cell in a match he played means none
    return m


def totals(m: pd.DataFrame) -> pd.DataFrame:
    """One row a player: sums, matches, matches he scored in, goals at home, and the club and league he is in now."""
    m = m.sort_values("date").assign(scored=m.goals > 0, home_goals=m.goals * m.home)
    out = m.groupby("fotmob_id").agg(name=("player_name", "last"), league=("league", "last"), leagues=("league", "nunique"), games=("match_id", "nunique"), minutes=("minutes", "sum"),
                                     scored_in=("scored", "sum"), home_goals=("home_goals", "sum"), **{c: (c, "sum") for c in COUNTS})
    whole = [c for c in COUNTS if c != "xg"] + ["scored_in", "home_goals"]
    out[whole] = out[whole].astype(int)
    return out


def table(results: list[tuple], extra: dict[int, int] | None = None, less: dict[tuple[int, int], int] | None = None) -> dict[int, tuple[int, int, int]]:
    """club -> (place, points, wins), best first. results: (match, home, away, home goals, away goals).
    extra: points given or taken by the league. less: (match, club) -> goals to take away."""
    t: dict[int, list[int]] = {}
    for match, h, a, x, y in results:
        x, y = x - (less or {}).get((match, h), 0), y - (less or {}).get((match, a), 0)
        for club, own, other in ((h, x, y), (a, y, x)):
            r = t.setdefault(club, [(extra or {}).get(club, 0), 0, 0, 0])
            r[0] += 3 * (own > other) + (own == other); r[1] += own - other; r[2] += own; r[3] += own > other
    order = sorted(t, key=lambda c: [-v for v in t[c][:3]])
    return {c: (i + 1, t[c][0], t[c][3]) for i, c in enumerate(order)}
