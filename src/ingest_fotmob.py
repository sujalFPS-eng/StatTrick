"""FotMob season stats for the Big-5 leagues and the Champions League.

Why: every weekly run since 2 Nov 2026 has come back empty from Understat, because understat.com
shows a "We will come back soon" maintenance page for every URL (still the case on 21 Dec 2026).
FBref is behind a Cloudflare challenge from GitHub Actions and lost its Opta feed after 2024-25.
FotMob publishes Opta-based season stats per league as plain JSON files on data.fotmob.com, which
GitHub Actions can reach, so this script is now the weekly source for the season in progress.

What it publishes that we use: minutes, appearances, goals, assists, xG, xA, shots, shots on
target, chances created, tackles, interceptions, clearances, blocks, saves and goals prevented
(post-shot xG faced minus goals conceded). It does NOT publish progressive passes / carries or
aerial duels, so those stay missing after 2024-25.

Outputs (one row per player and club):
  data/fotmob_YYZZ.csv       Big-5 leagues. Same core columns as understat_YYZZ.csv (player_name,
                             team_title, time, games, goals, assists, shots, xG, xA, key_passes,
                             league, season) plus the defensive / keeper columns, so
                             valuation_model.py can use either file for a season.
  data/fotmob_ucl_YYZZ.csv   Champions League, same columns, for the Ballon d'Or race.
  data/fotmob_teams_YYZZ.csv One row per club and competition (league, or "Champions League"): position,
                             played, points, ppg. For the club part of the Ballon d'Or race.
  data/fotmob_styles_YYZZ.csv One row per club: how the team plays, per match (possession, passes, long passes, balls won
                             high up, crosses, defending, chances), for src/team_style.py.
  data/fotmob_national_YYZZ.csv National team tournaments of this season (data/national_tournaments.csv), from the
                             day each one starts. team_title is the country.
  data/fotmob_health.json    per competition and season: players, newest matchday, stats found.

A competition that fails or looks incomplete keeps its rows from the previous file, so one bad
week never replaces good data with less.

Volume: one page per competition-season (to look up FotMob's season id) plus one small JSON file
per stat, with a pause between requests: about 200 requests for the default run.

Usage:
    python src/ingest_fotmob.py               # season in progress (+ last season if its file is missing)
    python src/ingest_fotmob.py 2025 2026     # explicit season start years
Past seasons (loaded Dec 2026, they don't change): xG from 2020-21, the other detailed stats from 2016-17, and only
goals, assists and cards before that, for some leagues, back to 2010-11.
"""
from __future__ import annotations

import json
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import requests

from src.common import DATA_DIR, current_season_start, name_key, read_json, today, write_json
from src.team_style import SEASON_TOTALS, TEAM_STATS

LEAGUES = {47: "Premier League", 87: "La Liga", 55: "Serie A", 54: "Bundesliga", 53: "Ligue 1"}
UCL = {42: "Champions League"}
SITE = "https://www.fotmob.com"
DATA = "https://data.fotmob.com/stats"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                         "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
           "Accept-Language": "en-US,en;q=0.9"}
PAUSE_S = 1.5

# FotMob stat file -> our column. Each file lists every player with a non-zero value; a player
# missing from a file had none (0), except in the per-90 files, which also leave out everyone below a
# minutes cutoff (they have no rating either); valuation_model reads those 0s as unknown. Files whose title says "per 90" are converted to totals.
STATS = {
    "goals": "goals", "goal_assist": "assists",
    "expected_goals": "xG", "expected_assists": "xA",
    "total_scoring_att": "shots", "ontarget_scoring_att": "shots_on_target",
    "total_att_assist": "key_passes", "big_chance_created": "big_chances_created",
    "won_contest": "dribbles_won", "total_tackle": "tackles", "interception": "interceptions",
    "effective_clearance": "clearances", "outfielder_block": "blocks",
    "poss_won_att_3rd": "poss_won_final_third",
    "saves": "saves", "_goals_prevented": "goals_prevented", "clean_sheet": "clean_sheets",
    "accurate_pass": "passes", "accurate_long_balls": "long_passes", "ball_recovery": "recoveries", "fouls": "fouls",
    "rating": "rating", "yellow_card": "yellow_cards", "red_card": "red_cards",
}
# When a file above is missing, look for a file linked from the league's stats page whose name
# contains this word instead (2025-26 has won_tackle, 2026-27 total_tackle; FBref's Tkl counts all).
FALLBACK_WORD = {"total_tackle": "tackle", "interception": "interception",
                 "effective_clearance": "clearance", "outfielder_block": "block", "saves": "save"}
NOT_TOTALS = {"rating"}                  # averages: never multiplied by minutes
SECOND_VALUE = {"accurate_pass": "pass_success"}      # a file's second number, kept as it is: % of passes that arrive
CORE = {"goals", "expected_goals"}       # without these a competition's file is not saved
MIN_PLAYERS = {**{k: 150 for k in LEAGUES}, **{k: 60 for k in UCL}}
XG_SINCE = 2020                          # first season whose files must include xG
MIN_NATIONAL_PLAYERS = 20                # opening days of a tournament
NATIONAL_SETTLE_DAYS = 10                # keep refreshing this long after a final


def season_name(start: int) -> str:
    return f"{start}/{start + 1}"


def _get(session: requests.Session, url: str) -> requests.Response:
    r = session.get(url, headers=HEADERS, timeout=40)
    time.sleep(PAUSE_S)
    return r


def page_props(html: str) -> dict | None:
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, flags=re.S)
    if not m:
        return None
    return json.loads(m.group(1)).get("props", {}).get("pageProps")


def stat_season_path(props: dict, start: int, edition: str | None = None) -> str | None:
    """FotMob's id for one season of a competition, from the league page's seasonStatLinks.
    Returns the path piece used on data.fotmob.com ('27110', or '27110/<stage>' for split seasons)."""
    links = ((props or {}).get("stats") or {}).get("seasonStatLinks") or []
    # a national tournament goes by its own year: "2026" would also match last summer's World Cup
    wanted = {season_name(start), str(start + 1), str(start)} if edition is None else {edition, season_name(start)}
    for link in links:
        if str(link.get("Name")) in wanted and link.get("TournamentId"):
            return str(link["TournamentId"])
    return None


def table_rows(props) -> list[dict]:
    """The competition's overall standings from a league page: the first list of rows that carry a
    club name, matches played and points, wherever FotMob nests it. Home / away tables are skipped."""
    if isinstance(props, dict):
        rows = props.get("all")
        if isinstance(rows, list) and rows and all(
                isinstance(r, dict) and r.get("name") and "played" in r and "pts" in r for r in rows):
            return rows
        children = [v for k, v in props.items() if k not in ("home", "away", "form", "xg")]
    elif isinstance(props, list):
        children = props
    else:
        return []
    return next((found for found in map(table_rows, children) if found), [])


def teams_frame(rows: list[dict], label: str, start: int) -> pd.DataFrame | None:
    df = pd.DataFrame([{"team": r["name"], "played": r["played"], "points": r["pts"]} for r in rows])
    if df.empty:
        return None
    df[["played", "points"]] = df[["played", "points"]].apply(pd.to_numeric, errors="coerce")
    df["ppg"] = (df["points"] / df["played"].where(df["played"] > 0)).round(4)
    df.insert(1, "position", range(1, len(df) + 1))       # FotMob lists the table in order
    df["league"], df["season"] = label, f"{start}-{start + 1}"
    return df


def page_is_for(props: dict, tournament: str) -> bool:
    """Is this league page about that tournament? Guards against a wrong id in national_tournaments.csv."""
    name = name_key(((props or {}).get("details") or {}).get("name") or "")
    return name_key(tournament).removesuffix(" finals") in name


def find_season_path(session: requests.Session, comp_id: int, start: int, tables: dict | None = None,
                     edition: str | None = None, tournament: str = "") -> str | None:
    """`tables`, when given, collects the standings shown on the same page: {comp_id: rows}."""
    url = f"{SITE}/leagues/{comp_id}/table/x?season={quote(season_name(start), safe='')}"
    r = _get(session, url)
    if r.status_code != 200:
        print(f"    league page: HTTP {r.status_code}")
        return None
    props = page_props(r.text)
    if edition is None and not ((props or {}).get("stats") or {}).get("seasonStatLinks"):
        props_now = page_props(_get(session, f"{SITE}/leagues/{comp_id}/stats/x").text)     # old seasons' own page lists no ids
        props = {**(props or {}), "stats": (props_now or {}).get("stats")}
    if edition is not None and not page_is_for(props, tournament):
        print(f"    league page {comp_id} is not the {tournament}")
        return None
    path = stat_season_path(props, start, edition)
    if tables is not None:
        rows = table_rows(props)
        # up to 2023-24 the Champions League had groups, and the page's first table is only group A
        tables[comp_id] = rows if comp_id not in UCL or len(rows) >= 30 else []
    if path is None and edition is None:
        # fall back to any stats file linked from the page for that season
        m = re.search(rf"{re.escape(DATA)}/{comp_id}/season/(\d+(?:/\w+)?)/", r.text)
        path = m.group(1) if m and start == current_season_start() else None
    return path


def stat_rows(payload: dict) -> tuple[str, list]:
    """(title, StatList) from one data.fotmob.com stats file."""
    top = (payload.get("TopLists") or [{}])[0]
    return str(top.get("Title") or ""), list(top.get("StatList") or [])


def to_totals(stat: str, title: str, rows: list, field: str = "StatValue") -> dict:
    """{fotmob player id: (name, team, minutes, matches, value as a season total)}. field="SubStatValue": the file's
    second number, as it is."""
    per90 = "per 90" in title.lower() and stat not in NOT_TOTALS and field == "StatValue"
    out = {}
    for row in rows:
        pid = row.get("ParticiantId") or row.get("ParticipantId")     # sic: FotMob's spelling
        if not pid:
            continue
        mins = float(row.get("MinutesPlayed") or 0)
        value = row.get(field)
        if value is None:
            continue
        value = float(value)
        if per90:
            value = value * mins / 90.0
        out[pid] = (row.get("ParticipantName"), row.get("TeamName"), mins,
                    float(row.get("MatchesPlayed") or 0), value)
    return out


def build_frame(per_stat: dict, label: str, start: int) -> pd.DataFrame:
    """One row per player from {our column: to_totals(...)}. Missing from a stat file = 0."""
    players: dict = {}
    for col, values in per_stat.items():
        for pid, (name, team, mins, games, value) in values.items():
            p = players.setdefault(pid, {"fotmob_id": pid, "player_name": name, "team_title": team,
                                         "time": 0.0, "games": 0.0})
            p["time"], p["games"] = max(p["time"], mins), max(p["games"], games)
            p[col] = value
    df = pd.DataFrame(list(players.values()))
    if df.empty:
        return df
    for col in per_stat:
        if col not in df.columns:
            df[col] = 0.0
        if col not in ("rating", *SECOND_VALUE.values()):
            df[col] = df[col].fillna(0.0)
    df["league"] = label
    df["season"] = f"{start}-{start + 1}"
    return df


def without_hollow_xg(df: pd.DataFrame) -> pd.DataFrame:
    """Before 2020-21 FotMob's xG files exist but hold a handful of players (a whole league season adds up to 5 xG for
    1,000 goals). Missing-means-zero would turn that into "no xG at all" for everyone, so those columns go."""
    if "xG" in df.columns and df["goals"].sum() >= 100 and df["xG"].sum() < 0.5 * df["goals"].sum():
        return df.drop(columns=[c for c in ("xG", "xA", "goals_prevented") if c in df.columns])
    return df


def linked_stat_files(html: str, comp_id: int, path: str) -> list[str]:
    """Names of the stats files a FotMob stats page links to for one season."""
    found = re.findall(rf"{re.escape(DATA)}/{comp_id}/season/{re.escape(path)}/([A-Za-z0-9_]+)\.json", html)
    return sorted(set(found))


def _fill_renamed(session, comp_id: int, start: int, path: str, missing: list, per_stat: dict,
                  found: list, edition: str | None = None) -> list:
    """Retry missing stats under the file name the stats page now links to. Returns still-missing."""
    url = f"{SITE}/leagues/{comp_id}/stats/x?season={quote(edition or season_name(start), safe='')}"
    r = _get(session, url)
    names = linked_stat_files(r.text, comp_id, path) if r.status_code == 200 else []
    print(f"    stats page links {len(names)} files")
    still = []
    for stat in missing:
        word = FALLBACK_WORD.get(stat)
        alt = next((n for n in names if word and word in n and not n.endswith("_team")
                    and n not in STATS), None)
        if alt is None:
            still.append(stat)
            continue
        r = _get(session, f"{DATA}/{comp_id}/season/{path}/{alt}.json")
        if r.status_code != 200:
            still.append(stat)
            continue
        title, rows = stat_rows(r.json())
        per_stat[STATS[stat]] = to_totals(alt, title, rows)
        found.append(f"{stat} (as {alt})")
        print(f"    {stat}: using {alt} ({title})")
    return still


def fetch_competition(session: requests.Session, comp_id: int, label: str, start: int, tables: dict | None = None,
                      edition: str | None = None):
    """(frame or None, health dict) for one competition-season."""
    health = {"saved": False}
    path = find_season_path(session, comp_id, start, tables, edition, label)
    if path is None:
        health["error"] = "season id not found on the league page"
        return None, health
    health["season_id"] = path
    per_stat, found, missing = {}, [], []
    for stat, col in STATS.items():
        url = f"{DATA}/{comp_id}/season/{path}/{stat}.json"
        try:
            r = _get(session, url)
            if r.status_code != 200:
                missing.append(stat)
                continue
            title, rows = stat_rows(r.json())
        except Exception as exc:                                       # noqa: BLE001
            print(f"    {stat}: {type(exc).__name__}: {str(exc)[:100]}")
            missing.append(stat)
            continue
        per_stat[col] = to_totals(stat, title, rows)
        if stat in SECOND_VALUE:
            per_stat[SECOND_VALUE[stat]] = to_totals(stat, title, rows, "SubStatValue")
        found.append(stat)
    if any(st in FALLBACK_WORD for st in missing):
        missing = _fill_renamed(session, comp_id, start, path, missing, per_stat, found, edition)
    health.update(stats_found=found, stats_missing=missing)
    # smaller tournaments and seasons before 2020 may have no xG, and before 2016-17 only goals, assists and cards
    core = CORE if edition is None and start >= XG_SINCE else {"goals"}
    if not core <= set(found):
        health["error"] = f"core stats missing: {sorted(core - set(found))}"
        return None, health
    df = without_hollow_xg(build_frame(per_stat, label, start))
    health.update(players=int(len(df)), max_games=int(df["games"].max()) if len(df) else 0)
    health["detailed"] = "total_scoring_att" in found
    if health["detailed"] and len(df) < MIN_PLAYERS.get(comp_id, MIN_NATIONAL_PLAYERS):
        health["error"] = f"only {len(df)} players"
        return None, health
    health["saved"] = True
    return df, health


def styles_frame(per_stat: dict, label: str, start: int) -> pd.DataFrame | None:
    """One row per club from {FotMob team file: its StatList}. None unless every stat covers every club."""
    clubs = {stat: {r["ParticipantName"]: float(r["StatValue"]) / (max(float(r.get("MatchesPlayed") or 0), 1.0) if stat in SEASON_TOTALS else 1.0)
                    for r in rows if r.get("ParticipantName") and r.get("StatValue") is not None} for stat, rows in per_stat.items()}
    if set(clubs) != set(TEAM_STATS) or len({frozenset(c) for c in clubs.values()}) != 1 or len(next(iter(clubs.values()))) < 10:
        return None
    df = pd.DataFrame({TEAM_STATS[s]: c for s, c in clubs.items()}).round(4).rename_axis("team").reset_index()
    df["league"], df["season"] = label, f"{start}-{start + 1}"
    return df


def fetch_styles(session: requests.Session, comp_id: int, label: str, start: int, path: str) -> pd.DataFrame | None:
    per_stat = {}
    for stat in TEAM_STATS:
        try:
            r = _get(session, f"{DATA}/{comp_id}/season/{path}/{stat}.json")
            if r.status_code == 200:
                per_stat[stat] = stat_rows(r.json())[1]
        except Exception as exc:                                       # noqa: BLE001  last week's file stays
            print(f"    {stat}: {type(exc).__name__}: {str(exc)[:100]}")
    return styles_frame(per_stat, label, start)


def _label(start: int) -> str:
    return f"{start % 100:02d}{(start + 1) % 100:02d}"


def merge_with_previous(frames: dict, path: Path) -> pd.DataFrame | None:
    """New rows per competition; a competition that failed keeps its rows from the old file."""
    old = pd.read_csv(path) if path.exists() else None
    parts = []
    for label, df in frames.items():
        if df is not None:
            parts.append(df)
        elif old is not None and "league" in old.columns:
            kept = old[old["league"] == label]
            if len(kept):
                print(f"  {label}: kept {len(kept)} rows from the previous {path.name}")
                parts.append(kept)
    return pd.concat(parts, ignore_index=True) if parts else None


def national_due(start: int, on: date) -> pd.DataFrame:
    """This season's national tournaments that are being played, or ended a few days ago."""
    path = DATA_DIR / "national_tournaments.csv"
    if not path.exists():
        return pd.DataFrame()
    t = pd.read_csv(path, dtype=str, keep_default_na=False)
    t = t[t["season"] == f"{start}-{start + 1}"]
    settled = (on - timedelta(days=NATIONAL_SETTLE_DAYS)).isoformat()
    return t[(t["starts"] <= on.isoformat()) & (t["ends"] >= settled)]


def ingest_national(session: requests.Session, start: int, report: dict, now: str) -> None:
    path = DATA_DIR / f"fotmob_national_{_label(start)}.csv"
    due = national_due(start, today())
    if due.empty:
        return
    old = pd.read_csv(path) if path.exists() else pd.DataFrame(columns=["league"])
    fresh = {}
    for t in due.itertuples():
        print(f"  {t.tournament} {t.edition} ...")
        try:
            df, health = fetch_competition(session, int(t.fotmob_id), t.tournament, start, edition=t.edition)
        except Exception as exc:                                       # noqa: BLE001  the leagues matter more
            df, health = None, {"saved": False, "error": f"{type(exc).__name__}: {str(exc)[:100]}"}
        report.setdefault(t.tournament, {}).setdefault(str(start), {}).update(health, checked_at=now)
        print(f"    {'OK' if df is not None else 'FAILED'}: {health}")
        if df is None:
            continue
        if "assists" not in df.columns:
            df["assists"] = 0.0
        if t.tournament == "Nations League Finals":       # FotMob's totals cover the whole campaign, not the finals
            df[["goals", "assists"]] = float("nan")
        fresh[t.tournament] = df
    if fresh:
        out = pd.concat([old[~old["league"].isin(list(fresh))], *fresh.values()], ignore_index=True)
        out.to_csv(path, index=False)
        print(f"  saved {len(out):,} rows -> {path.name}")


def ingest(seasons: list[int]) -> dict:
    report = read_json(DATA_DIR / "fotmob_health.json", {}) or {}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    with requests.Session() as session:
        for start in seasons:
            team_frames, style_frames = {}, {}
            for comps, prefix in ((LEAGUES, "fotmob"), (UCL, "fotmob_ucl")):
                frames = {}
                for comp_id, label in comps.items():
                    print(f"  {label} {season_name(start)} ...")
                    tables: dict = {}
                    df, health = fetch_competition(session, comp_id, label, start, tables)
                    team_frames[label] = teams_frame(tables.get(comp_id) or [], label, start)
                    health["table_clubs"] = 0 if team_frames[label] is None else int(len(team_frames[label]))
                    frames[label] = df
                    if comp_id in LEAGUES:
                        style_frames[label] = fetch_styles(session, comp_id, label, start, health["season_id"]) if "season_id" in health else None
                        health["styles"] = style_frames[label] is not None
                    print(f"    {'OK' if df is not None else 'FAILED'}: {health}")
                    entry = report.setdefault(label, {}).setdefault(str(start), {})
                    entry.update(health, checked_at=now)
                    if df is not None:
                        entry["saved_at"] = now
                out = merge_with_previous(frames, DATA_DIR / f"{prefix}_{_label(start)}.csv")
                if out is not None:
                    out.to_csv(DATA_DIR / f"{prefix}_{_label(start)}.csv", index=False)
                    print(f"  saved {len(out):,} rows -> {prefix}_{_label(start)}.csv")
            teams_path = DATA_DIR / f"fotmob_teams_{_label(start)}.csv"
            teams = merge_with_previous(team_frames, teams_path)
            if teams is not None:
                teams.to_csv(teams_path, index=False)
                print(f"  saved {len(teams):,} clubs -> {teams_path.name}")
            styles_path = DATA_DIR / f"fotmob_styles_{_label(start)}.csv"
            styles = merge_with_previous(style_frames, styles_path)
            if styles is not None:
                styles.to_csv(styles_path, index=False)
                print(f"  saved {len(styles):,} clubs' playing styles -> {styles_path.name}")
    write_json(DATA_DIR / "fotmob_health.json", report)
    with requests.Session() as session:
        for start in sorted({current_season_start() - 1, *seasons}):    # July finals belong to the season before
            ingest_national(session, start, report, now)
    write_json(DATA_DIR / "fotmob_health.json", report)
    return report


def default_seasons() -> list[int]:
    cur = current_season_start()
    prev_missing = not all((DATA_DIR / f"fotmob_{kind}{_label(cur - 1)}.csv").exists() for kind in ("", "teams_"))
    return [cur - 1, cur] if prev_missing else [cur]


if __name__ == "__main__":
    wanted = [int(a) for a in sys.argv[1:]] or default_seasons()
    print(f"FotMob ingestion for seasons starting {wanted}")
    result = ingest(wanted)
    cur = str(current_season_start())
    if not any(result.get(lbl, {}).get(cur, {}).get("saved") for lbl in LEAGUES.values()) \
            and str(current_season_start()) in map(str, wanted):
        sys.exit("FATAL: no league came back for the season in progress (site layout changed, or blocked).")
