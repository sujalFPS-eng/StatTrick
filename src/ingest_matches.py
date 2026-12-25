"""What every player did in every match, from FotMob's match pages -> data/matches/YYMM.csv.gz, one row per player and match.

The season files (src/ingest_fotmob.py) leave out where a player gets the ball. A match page has it: touches, touches in the
box, passes into the final third, crosses, dribbles and duels tried, headers won, how often he lost the ball. It also says
where he lined up that day. Match pages of past seasons are still there, so a season can be loaded at any time.

One file per month: a finished month never changes, so the daily run rewrites a small file and not the whole season.

Volume: one page per match with a pause after each, about 1,750 matches a season (an hour and a half) and about ten a day.

Usage:
    python src/ingest_matches.py                  # the season in progress: matches played since the last run
    python src/ingest_matches.py 2024 2025        # whole seasons by start year; matches already loaded are skipped
    python src/ingest_matches.py 2025 --minutes 300   # stop after that long, keep what was read
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import requests

from src.common import DATA_DIR, current_season_start
from src.ingest_fotmob import LEAGUES, SITE, _get, page_props

FOLDER = DATA_DIR / "matches"
SAVE_EVERY = 50
MIN_PLAYERS = 20                # fewer with minutes: the page isn't complete yet
GIVE_UP_AFTER = 8               # failed pages in a row

# FotMob's key -> our column; "made/tried" stats fill a second column with the tries
STATS = {
    "minutes_played": "minutes", "rating_title": "rating", "goals": "goals", "assists": "assists", "total_shots": "shots",
    "ShotsOnTarget": "shots_on_target", "expected_goals": "xg", "expected_goals_non_penalty": "npxg",
    "expected_goals_on_target_variant": "xgot", "expected_assists": "xa", "chances_created": "chances",
    "big_chance_created_team_title": "big_chances", "touches": "touches", "touches_opp_box": "box_touches",
    "accurate_passes": "passes", "passes_into_final_third": "final_third_passes", "long_balls_accurate": "long_passes",
    "accurate_crosses": "crosses", "corners": "corners", "dribbles_succeeded": "dribbles", "dispossessed": "dispossessed",
    "was_fouled": "fouls_won", "fouls": "fouls", "Offsides": "offsides", "ground_duels_won": "ground_duels_won",
    "aerials_won": "headers_won", "duel_won": "duels_won", "duel_lost": "duels_lost", "matchstats.headers.tackles": "tackles",
    "interceptions": "interceptions", "clearances": "clearances", "headed_clearance": "headed_clearances", "shot_blocks": "blocks",
    "recoveries": "recoveries", "dribbled_past": "dribbled_past", "saves": "saves", "saves_inside_box": "box_saves",
    "goals_conceded": "conceded", "expected_goals_on_target_faced": "xgot_faced", "keeper_sweeper": "sweeper_actions",
    "keeper_high_claim": "high_claims", "punches": "punches", "player_throws": "throws",
}
TRIED = {"passes": "passes_tried", "long_passes": "long_tried", "crosses": "crosses_tried", "dribbles": "dribbles_tried",
         "ground_duels_won": "ground_duels", "headers_won": "headers", "shots_on_target": None}
ABOUT = ["match_id", "date", "season", "league", "fotmob_id", "player_name", "team_id", "team", "home", "started", "slot"]
COLS = ABOUT + [c for s in STATS.values() for c in ((s, TRIED[s]) if TRIED.get(s) else (s,))]


def finished(props: dict | None) -> list[tuple[str, str]]:
    """(match id, kick-off) of the season's matches that were played to the end, oldest first."""
    games = ((props or {}).get("fixtures") or {}).get("allMatches") or []
    out = [(str(g["id"]), g["status"]["utcTime"]) for g in games
           if (g.get("status") or {}).get("finished") and not g["status"].get("cancelled") and not g["status"].get("awarded")]
    return sorted(out, key=lambda x: x[1])


def slots(lineup: dict | None) -> dict[int, int]:
    """player id -> FotMob's place on the pitch (src/positions.py) for the players who started."""
    return {int(p["id"]): p.get("positionId") for side in ("homeTeam", "awayTeam")
            for p in ((lineup or {}).get(side) or {}).get("starters") or [] if p.get("id")}


def match_rows(props: dict | None, match_id: str, league: str, start: int) -> list[dict]:
    """A row for everyone who played. [] when the page is of another match or has no player stats."""
    general, content = (props or {}).get("general") or {}, (props or {}).get("content") or {}
    if str(general.get("matchId")) != str(match_id):
        return []
    place, home, out = slots(content.get("lineup")), (general.get("homeTeam") or {}).get("id"), []
    for p in (content.get("playerStats") or {}).values():
        row = {"match_id": int(match_id), "date": str(general.get("matchTimeUTCDate"))[:10], "season": f"{start}-{start + 1}",
               "league": league, "fotmob_id": int(p["id"]), "player_name": p.get("name"), "team_id": p.get("teamId"),
               "team": p.get("teamName"), "home": int(str(p.get("teamId")) == str(home)),
               "started": int(int(p["id"]) in place), "slot": place.get(int(p["id"]))}
        for group in p.get("stats") or []:
            for item in (group.get("stats") or {}).values():
                col, stat = STATS.get(item.get("key")), item.get("stat") or {}
                if col:
                    row[col] = stat.get("value")
                    if TRIED.get(col):
                        row[TRIED[col]] = stat.get("total")
        if row.get("minutes"):
            out.append(row)
    return out


def loaded() -> set[str]:
    """Ids of the matches in the files."""
    return {str(m) for f in FOLDER.glob("*.csv.gz") for m in pd.read_csv(f, usecols=["match_id"])["match_id"].unique()}


def save(rows: list[dict]) -> None:
    """Add rows to the files of their months."""
    new = pd.DataFrame(rows).reindex(columns=COLS)
    FOLDER.mkdir(parents=True, exist_ok=True)
    for month, part in new.groupby(new["date"].str[2:4] + new["date"].str[5:7]):
        path = FOLDER / f"{month}.csv.gz"
        if path.exists():
            part = pd.concat([pd.read_csv(path), part.dropna(axis=1, how="all")]).reindex(columns=COLS)
        part = part.drop_duplicates(["match_id", "fotmob_id"], keep="last").sort_values(["date", "match_id", "fotmob_id"])
        part.to_csv(path, index=False, compression={"method": "gzip", "mtime": 0})


def ingest(starts: list[int], minutes: float | None = None) -> int:
    """Read what is missing of these seasons; how many matches were added."""
    until, have, rows, added, failed = time.time() + 60 * (minutes or 1e6), loaded(), [], 0, 0
    with requests.Session() as session:
        for start in starts:
            for comp, league in LEAGUES.items():
                url = f"{SITE}/leagues/{comp}/fixtures/x?season={start}-{start + 1}"
                todo = [m for m, _ in finished(page_props(_get(session, url).text)) if m not in have]
                print(f"{league} {start}-{start + 1}: {len(todo)} matches to read", flush=True)
                for m in todo:
                    if time.time() > until or failed >= GIVE_UP_AFTER:
                        break
                    try:
                        got = match_rows(page_props(_get(session, f"{SITE}/match/{m}").text), m, league, start)
                    except Exception as exc:                               # noqa: BLE001  one match less, tried again next run
                        print(f"  {m}: {type(exc).__name__}: {str(exc)[:100]}")
                        got = []
                    if len(got) < MIN_PLAYERS:
                        failed += 1
                        time.sleep(5 * failed)
                        continue
                    failed, added = 0, added + 1
                    rows += got
                    if added % SAVE_EVERY == 0:
                        save(rows)
                        rows = []
                        print(f"  {added} matches read", flush=True)
    if rows:
        save(rows)
    print(f"{added} matches added" + (", stopped early: too many pages failed" if failed >= GIVE_UP_AFTER else ""))
    return added


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("seasons", nargs="*", type=int, help="start years; none: the season in progress")
    ap.add_argument("--minutes", type=float, default=None, help="stop after this many minutes")
    a = ap.parse_args()
    ingest(a.seasons or [current_season_start()], a.minutes)
