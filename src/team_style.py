"""How teams play, from FotMob's team stats: the ball, long passes, pressing, crosses, defending, chances.

data/fotmob_styles_YYZZ.csv has one row per club and season (src/ingest_fotmob.py writes it, 2016-17 on). Two uses:
  - a player's numbers are partly his team's: how much his side has the ball explains half of what separates two centre-backs'
    pass counts. `attach` puts the style of a player's teams next to his stats, and the similarity engine takes a share of it out.
  - the app says in words how a club plays, and how close that is to where a player is now.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from src.common import DATA_DIR, canon_club

# FotMob team file -> our column, every one per match (possession is a %)
TEAM_STATS = {
    "possession_percentage_team": "possession", "accurate_pass_team": "passes", "accurate_long_balls_team": "long_balls",
    "poss_won_att_3rd_team": "high_wins", "accurate_cross_team": "crosses", "total_tackle_team": "tackles",
    "interception_team": "interceptions", "effective_clearance_team": "clearances", "fk_foul_lost_team": "fouls",
    "expected_goals_team": "xg_for", "expected_goals_conceded_team": "xg_against",
}
SEASON_TOTALS = {"expected_goals_team", "expected_goals_conceded_team"}         # the rest are per match already
# What a style is made of. long_share: long passes out of all passes, so it isn't about having the ball a lot
STYLE = ["possession", "long_share", "high_wins", "crosses", "tackles", "interceptions", "clearances", "fouls", "xg_for", "xg_against"]
HOW = STYLE[:4]                                    # with and without the ball, not how good they are: what two teams are compared on
TS_COLS = [f"ts_{c}" for c in STYLE]
MIN_CLUBS = 60                                     # of about 96; fewer and a season isn't a fair yardstick

# (column, words for a team well above the others, words for one well below)
WORDS = {"possession": ("keep the ball", "play without the ball"), "long_share": ("go long", "pass short"),
         "high_wins": ("win the ball high up", "wait further back"), "crosses": ("cross a lot", "rarely cross")}


def load(data_dir: Path | None = None) -> pd.DataFrame:
    """All seasons, indexed by (season_start, squad), as FotMob gives them plus long_share."""
    files = sorted((data_dir or DATA_DIR).glob("fotmob_styles_[0-9][0-9][0-9][0-9].csv"))
    if not files:
        return pd.DataFrame(columns=STYLE, index=pd.MultiIndex.from_tuples([], names=["season_start", "squad"]))
    d = pd.concat([pd.read_csv(p) for p in files], ignore_index=True)
    d["season_start"], d["squad"] = d["season"].astype(str).str[:4].astype(int), d["team"].map(canon_club)
    d["long_share"] = d["long_balls"] / d["passes"].where(d["passes"] > 0)
    return d.drop_duplicates(["season_start", "squad"]).set_index(["season_start", "squad"])


def scores(styles: pd.DataFrame) -> pd.DataFrame:
    """Each club against the other clubs of its season, in standard deviations."""
    d = styles[STYLE].apply(pd.to_numeric, errors="coerce")
    d = d[d["possession"].groupby(level=0).transform("count") >= MIN_CLUBS] if len(d) else d
    if d.empty:
        return d
    by = d.groupby(level=0)
    return ((d - by.transform("mean")) / by.transform("std")).clip(-3.5, 3.5).fillna(0.0)


def attach(ps: pd.DataFrame, styles: pd.DataFrame | None = None) -> pd.DataFrame:
    """The team's style next to each player-season, blank where we don't know it."""
    z = scores(load() if styles is None else styles)
    at = pd.MultiIndex.from_arrays([ps["season_start"].astype(int), ps["squad"]])
    out = z.reindex(at).to_numpy(float) if len(z) else np.full((len(ps), len(STYLE)), np.nan)
    ps = ps.copy()
    ps[TS_COLS] = out
    return ps


def now(z: pd.DataFrame) -> pd.DataFrame:
    """The newest season's clubs."""
    return z.loc[z.index.get_level_values(0).max()] if len(z) else pd.DataFrame(columns=STYLE)


def words(row: pd.Series, most: int = 2) -> list[str]:
    """What stands out about how a team plays, clearest first; [] for a team in the middle on everything."""
    out = sorted(((abs(row[c]), WORDS[c][0 if row[c] > 0 else 1]) for c in HOW if abs(row[c]) >= 0.7), reverse=True)
    return [w for _, w in out[:most]]


def closeness(z: pd.DataFrame, club: str) -> pd.Series:
    """For every other club, 1 to 99: how much closer its way of playing is to `club`'s than the other clubs' are."""
    if club not in z.index:
        return pd.Series(dtype=float)
    d = np.sqrt(((z[HOW] - z.loc[club, HOW]) ** 2).sum(axis=1)).drop(index=club)
    return (100 * ((-d).rank() - 0.5) / max(len(d), 1)).clip(1, 99)
