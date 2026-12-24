"""How well the Race Score orders past Ballon d'Or nominees.

Runs compute_race on five finished seasons and compares it with the real vote. Measures per season:
  winner_rank    where the score put the real winner
  top10          how many of the real top ten (those in the Big-5 data) the score had in its own top ten
  order_quality  nDCG@30 with gain 1/real rank: 1.0 is a perfect order, and the top places count most

Inputs in data/ballon_dor_backtest/, compiled by hand in Dec 2026 (names in Understat's spelling):
  results.csv       real rankings. Points only where the press published them; some 2023 clubs differ.
  club_seasons.csv  final league tables and Champions League round reached (Wikipedia).
  ucl_players.csv   Champions League goals and assists from ESPN's top-50 lists. The lists stop at 2 or 3,
                    so lower totals are often missing and count as 0. Club given only where two players
                    share a name.
  national_players.csv  who did what at each national tournament (ESPN's top-50 lists), plus the winners'
                    squads from FotMob's trophy lists. A player outside those lists is missing: anyone
                    without a goal or assist, and most one-goal scorers of the 2026 World Cup. Results are in data/national_tournaments.csv.
League player stats are data/understat_YYZZ.csv. They have no match ratings, so the all-round part uses
its stand-in (xG chain) here.

Output: data/ballon_dor_backtest.json (served by the API as `track_record`).
Usage:  python src/backtest_ballon_dor.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from src.ballon_dor import DISPLAY_NAMES, compute_race, season_label, season_tournaments
from src.common import DATA_DIR, name_key, write_json

INPUTS = DATA_DIR / "ballon_dor_backtest"
OUTPUT = DATA_DIR / "ballon_dor_backtest.json"
SEASONS = range(2021, 2026)


def season_race(start: int) -> pd.DataFrame:
    season = f"{start}-{start + 1}"
    clubs = pd.read_csv(INPUTS / "club_seasons.csv")
    clubs = clubs[clubs["season"] == season].assign(ppg=lambda d: d["points"] / d["played"])
    ucl = pd.read_csv(INPUTS / "ucl_players.csv")
    players = pd.read_csv(DATA_DIR / f"understat_{season_label(start)}.csv")
    national = pd.read_csv(INPUTS / "national_players.csv")
    return compute_race(players, clubs, ucl[ucl["season"] == season], season_tournaments(start),
                        national[national["season"] == season])


def compare(race: pd.DataFrame, real: pd.DataFrame) -> dict:
    ours = {}
    for name, rank in zip(race["player_name"].map(name_key), race["rank"]):
        ours.setdefault(name, int(rank))                  # namesakes: the better-placed one
    real = real.assign(player_name=real["player_name"].replace(DISPLAY_NAMES))
    pairs = [(int(r), ours[name_key(n)]) for r, n in zip(real["rank"], real["player_name"]) if name_key(n) in ours]
    top10 = [mine for theirs, mine in pairs if theirs <= 10]
    gained = sum(1 / theirs / np.log2(mine + 1) for theirs, mine in pairs if mine <= 30)
    ideal = sum(1 / theirs / np.log2(i + 2) for i, (theirs, _) in enumerate(sorted(pairs)))
    return {"winner_rank": ours.get(name_key(real["player_name"].iloc[0])),
            "top10_hits": sum(m <= 10 for m in top10), "top10_in_data": len(top10),
            "order_quality": round(gained / ideal, 3)}


def backtest() -> dict:
    results = pd.read_csv(INPUTS / "results.csv")
    seasons = []
    for start in SEASONS:
        race = season_race(start)
        real = results[results["season"] == f"{start}-{start + 1}"].sort_values("rank")
        seasons.append({"season": f"{start}-{start + 1}", "award": start + 1, "winner": real["player_name"].iloc[0],
                        "score_top3": race["player_name"].head(3).tolist(), **compare(race, real),
                        "tournaments": season_tournaments(start)["tournament"].tolist()})
    return {"seasons": seasons,
            "winners_first": sum(s["winner_rank"] == 1 for s in seasons),
            "mean_order_quality": round(float(np.mean([s["order_quality"] for s in seasons])), 3)}


if __name__ == "__main__":
    report = backtest()
    write_json(OUTPUT, report)
    print(pd.DataFrame(report["seasons"]).to_string(index=False))
    print(f"Winner ranked first in {report['winners_first']} of {len(report['seasons'])}; "
          f"mean order quality {report['mean_order_quality']}")
