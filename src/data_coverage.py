"""Weekly data coverage check: is every source fresh, and which stats are missing per season?

Why: from 2 Nov to 14 Dec 2026 every weekly run finished green while Understat, FBref and the
Transfermarkt snapshot all returned nothing new, because each ingest step is allowed to fail.
This step reads what the run actually has and says so in the run summary, and fails the run
(after the data has been committed) when the season in progress has stopped updating, so GitHub
emails the repo owner instead of the app quietly going stale.

Checks
  - season in progress: newest FotMob / Understat data per league (age and matchday)
  - Champions League stats for the Ballon d'Or race (FotMob)
  - Transfermarkt market values: newest valuation date
  - FBref: whether this week's scrape got through (it usually can't from GitHub Actions)
  - per season, the share of player-seasons with each model stat (after the stand-in sources
    have filled what they can)

Output: data/coverage_report.json, and a Markdown table in $GITHUB_STEP_SUMMARY when set.

Usage:
    python src/data_coverage.py            # report; exit 1 only on a critical gap
    python src/data_coverage.py --no-fail  # report only
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from src.common import DATA_DIR, current_season_start, read_json, season_label, today, write_json

LEAGUES = ["Premier League", "La Liga", "Serie A", "Bundesliga", "Ligue 1"]
STATS_MAX_AGE_DAYS = 8          # weekly run + a day of slack
VALUES_MAX_AGE_DAYS = 45        # Transfermarkt updates values every few weeks
NO_FREE_SOURCE = {"prgc", "prgp", "aer_won"}   # Opta-only since FBref lost its feed; FotMob lacks them
MIN_STAT_SHARE = 0.5
KEEPER_STATS = {"saves", "psxg_net"}            # measured among goalkeepers only


def _days_since(stamp) -> float | None:
    try:
        t = pd.Timestamp(stamp)
    except (TypeError, ValueError):
        return None
    if pd.isna(t):
        return None
    t = t.tz_localize("UTC") if t.tzinfo is None else t
    now = pd.Timestamp(today()).tz_localize("UTC") if os.getenv("STATTRICK_TODAY") \
        else pd.Timestamp(datetime.now(timezone.utc))
    return round((now - t).total_seconds() / 86400, 1)


def _label(start: int) -> str:
    return f"{start % 100:02d}{(start + 1) % 100:02d}"


def check_live_stats(start: int) -> list[dict]:
    """Per league: how old is the newest match data for the season in progress, and from where."""
    fm_health = read_json(DATA_DIR / "fotmob_health.json", {}) or {}
    us_health = read_json(DATA_DIR / "understat_health.json", {}) or {}
    files = {"fotmob": DATA_DIR / f"fotmob_{_label(start)}.csv",
             "understat": DATA_DIR / f"understat_{_label(start)}.csv"}
    games = {}
    for src, path in files.items():
        if path.exists():
            df = pd.read_csv(path, usecols=lambda c: c in {"league", "games"})
            if {"league", "games"} <= set(df.columns):
                games[src] = df.groupby("league")["games"].max().to_dict()
    rows = []
    for league in LEAGUES:
        h = fm_health.get(league, {}).get(str(start), {})
        age = _days_since(h.get("saved_at"))
        src = "FotMob"
        if age is None and us_health.get(str(start), {}).get("saved"):
            age, src = 0.0, "Understat"
        matchday = max(games.get("fotmob", {}).get(league, 0), games.get("understat", {}).get(league, 0))
        ok = age is not None and age <= STATS_MAX_AGE_DAYS
        rows.append({"check": f"{league} match stats", "source": src if age is not None else "none",
                     "status": "ok" if ok else "critical",
                     "detail": (f"updated {age:g} days ago" if age is not None else "never updated by this run")
                               + (f", up to matchday {int(matchday)}" if matchday else "")})
    return rows


def check_ucl(start: int) -> dict:
    h = (read_json(DATA_DIR / "fotmob_health.json", {}) or {}).get("Champions League", {}).get(str(start), {})
    age = _days_since(h.get("saved_at"))
    ok = age is not None and age <= STATS_MAX_AGE_DAYS
    return {"check": "Champions League stats", "source": "FotMob", "status": "ok" if ok else "warning",
            "detail": f"updated {age:g} days ago, {h.get('players', 0)} players" if age is not None
                      else "not collected"}


def check_values() -> dict:
    """Market values: FotMob player pages since Dec 2026 (fotmob_values.csv), else Transfermarkt."""
    fm = DATA_DIR / "fotmob_values.csv"
    if fm.exists():
        cache = pd.read_csv(fm, usecols=["market_value_in_eur", "fetched_at"])
        valued = int(cache["market_value_in_eur"].notna().sum())
        age = _days_since(cache["fetched_at"].max())
        oldest = _days_since(cache["fetched_at"].min())
        ok = age is not None and age <= STATS_MAX_AGE_DAYS and valued >= 1_500
        return {"check": "Market values", "source": "FotMob", "status": "ok" if ok else "warning",
                "detail": f"{valued:,} players valued; newest fetch {age:g} days ago, oldest {oldest:g}"}
    path = DATA_DIR / "player_valuations.csv.gz"
    if not path.exists():
        return {"check": "Market values", "source": "Transfermarkt", "status": "warning", "detail": "no file"}
    newest = pd.read_csv(path, usecols=["date"])["date"].max()
    age = _days_since(newest)
    ok = age is not None and age <= VALUES_MAX_AGE_DAYS
    return {"check": "Market values", "source": "Transfermarkt", "status": "ok" if ok else "warning",
            "detail": f"newest valuation {newest} ({age:g} days old)"}


def check_fbref() -> dict:
    """The workflow passes the FBref step's outcome in FBREF_OUTCOME (success / failure)."""
    outcome = os.getenv("FBREF_OUTCOME", "unknown")
    ok = outcome == "success"
    return {"check": "FBref scrape", "source": "FBref", "status": "ok" if ok else "info",
            "detail": "got through this week" if ok else
                      f"{outcome} (usually Cloudflare); FotMob stands in for the season in progress"}


def stat_coverage(seasons: list[str]) -> dict:
    """Share of player-seasons with each model stat, after Understat / FotMob filled what they can."""
    from src.valuation_model import RAW_STATS, build_player_seasons
    ps = build_player_seasons()
    out = {}
    for season in seasons:
        g = ps[ps["season"] == season]
        if g.empty:
            continue
        keepers = g[g["pos"].astype(str).str.upper().str.startswith("GK")]
        out[season] = {"players": int(len(g)),
                       "stats": {s: round(float((keepers if s in KEEPER_STATS else g)[s].notna().mean()), 3)
                                 for s in RAW_STATS}}
    return out


def stat_rows(coverage: dict) -> list[dict]:
    rows = []
    for season, c in coverage.items():
        gaps = [s for s, share in c["stats"].items() if share < MIN_STAT_SHARE]
        fixable = [s for s in gaps if s not in NO_FREE_SOURCE]
        rows.append({"check": f"{season} model stats", "source": "all",
                     "status": "warning" if fixable else "ok",
                     "detail": (f"missing for most players: {', '.join(gaps)}" if gaps else "all present")
                               + (" (no free source for progressive passes/carries or aerials)"
                                  if set(gaps) & NO_FREE_SOURCE else "")})
    return rows


def markdown(rows: list[dict], coverage: dict) -> str:
    icon = {"ok": "✅", "warning": "⚠️", "critical": "❌", "info": "ℹ️"}
    lines = ["## Data coverage", "", "| | Check | Source | Detail |", "|---|---|---|---|"]
    lines += [f"| {icon[r['status']]} | {r['check']} | {r['source']} | {r['detail']} |" for r in rows]
    if coverage:
        stats = list(next(iter(coverage.values()))["stats"])
        lines += ["", "### Share of player-seasons with each stat (keeper stats: share of goalkeepers)", "",
                  "| Season | Players | " + " | ".join(stats) + " |", "|---" * (len(stats) + 2) + "|"]
        for season, c in coverage.items():
            lines.append(f"| {season} | {c['players']:,} | "
                         + " | ".join(f"{c['stats'][s]:.0%}" for s in stats) + " |")
    return "\n".join(lines) + "\n"


def main(fail: bool = True) -> int:
    start = current_season_start()
    rows = check_live_stats(start) + [check_ucl(start), check_values(), check_fbref()]
    coverage = stat_coverage([season_label(start - 1), season_label(start)])
    rows += stat_rows(coverage)
    report = {"checked_on": str(today()), "season_in_progress": season_label(start),
              "checks": rows, "stat_coverage": coverage}
    write_json(DATA_DIR / "coverage_report.json", report)
    md = markdown(rows, coverage)
    print(md)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(md)
    critical = [r["check"] for r in rows if r["status"] == "critical"]
    if critical and fail:
        print(f"FAILED: season-in-progress data is stale for {', '.join(critical)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(fail="--no-fail" not in sys.argv))
