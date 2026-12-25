"""A dated copy of every player's season so far -> data/snapshots/fotmob_YYYY-MM-DD.csv.gz.

FotMob only gives totals up to today. With yesterday's kept, "what did he do this week" is a subtraction. Every day is kept for
KEEP_DAYS, after that Mondays only. About 40 KB a copy.

Usage:
    python src/snapshot_stats.py
"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from src.common import DATA_DIR, current_season_start, today

FOLDER = DATA_DIR / "snapshots"
KEEP_DAYS = 35
COLS = ["fotmob_id", "player_name", "team_title", "league", "time", "games", "goals", "assists", "xG", "xA", "shots", "shots_on_target",
        "key_passes", "dribbles_won", "tackles", "interceptions", "recoveries", "passes", "saves", "goals_prevented", "clean_sheets", "rating"]
SAME = ["fotmob_id", "team_title", "league"]


def _day(path: Path) -> date:
    return date.fromisoformat(path.name.removeprefix("fotmob_").removesuffix(".csv.gz"))


def save(on: date | None = None, season: pd.DataFrame | None = None, folder: Path = FOLDER) -> Path:
    on = today() if on is None else on
    if season is None:
        y = current_season_start()
        season = pd.read_csv(DATA_DIR / f"fotmob_{y % 100:02d}{(y + 1) % 100:02d}.csv")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"fotmob_{on}.csv.gz"
    season[[c for c in COLS if c in season.columns]].round(3).to_csv(path, index=False, compression={"method": "gzip", "mtime": 0})
    for old in folder.glob("fotmob_*.csv.gz"):
        if on - _day(old) > timedelta(days=KEEP_DAYS) and _day(old).weekday() != 0:
            old.unlink()
    return path


def since(days: int = 7, folder: Path = FOLDER) -> pd.DataFrame | None:
    """What each player added between the copy from `days` ago (or the closest older one) and the newest. None without one."""
    files = sorted(folder.glob("fotmob_*.csv.gz"), key=_day)
    older = [p for p in files if files and _day(files[-1]) - _day(p) >= timedelta(days=days)]
    if not older:
        return None
    now, then = pd.read_csv(files[-1]).set_index(SAME), pd.read_csv(older[-1]).set_index(SAME)
    sums = [c for c in COLS if c in now.columns and c in then.columns and c not in ("player_name", "rating", *SAME)]
    if (now["time"].sum() < then["time"].reindex(now.index).sum()):                    # a new season began in between
        return None
    out = (now[sums] - then[sums].reindex(now.index).fillna(0)).clip(lower=0)
    out.insert(0, "player_name", now["player_name"])
    out["days"] = (_day(files[-1]) - _day(older[-1])).days
    return out[out["time"] > 0].reset_index()


if __name__ == "__main__":
    print(f"Saved {save().name}")
