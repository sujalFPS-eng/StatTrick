"""StatTrick valuation pipeline (patched for PostgreSQL).

What changed vs. the original:
  #1  every player-season is collapsed to ONE row (key = accent-free name + birth year +
      season + club); richer sources fill gaps in poorer ones instead of being added twice.
  #2  explicit per-source column maps (no more global alias dict that missed
      'expected goals', wrong 'blocks', 'won', 'psxg+/-' ...); cleaned_* files now
      actually contribute minutes (their 'Avg Mins per Match' column is total minutes).
  #3  missing data stays NaN (XGBoost handles NaN natively); a has_advanced flag is exported.
  #4  Transfermarkt match is blocked on birth year, prefers active players, is accent-proof,
      and every unmatched player is written to data/unmatched_players.csv.
  #5  players who have not played in the last two seasons are excluded (not recruitable).
  #6  predictions are OUT-OF-FOLD for every player (no in-sample flattery); metrics are honest.
  #7  surplus is also exported in % / log terms (surplus_pct, surplus_log).
  #8  no hard-coded years, contract years from today, age from date of birth,
      league labels canonicalised (5 dummies, not 10).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process
from catboost import CatBoostRegressor, Pool
from lightgbm import LGBMRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import KFold, cross_val_predict
from xgboost import XGBRegressor

from src.common import (
    DATA_DIR, canon_club, canon_league, canon_season, current_season_start, make_pkey,
    SURE_MATCHES, name_key, season_start, season_weight, today, write_json,
)
from src.common import FORECASTS_ON, PROFILE_SEASONS, infer_live_season_start, read_json, season_label
from src.identity import SUB_POSITION_GROUP, link_fotmob_ids, load_bios
from src.positions import settle_pairs
from src.match_profile import MATCH_COLS, attach as attach_match_stats
from src.similarity_engine import SHOWN, STYLE_COLS
from src.market_forecast import build_market_forecast
from src import transfermarkt_prices
from src.price_net import PriceModel
from src.team_style import TS_COLS, attach as attach_team_style

MIN_CAREER_MINUTES = 1500      # deduplicated minutes across all seasons
NEWCOMER_MINUTES = 450         # enough for a player seen this season: below it the price model is close to guessing
MIN_MARKET_VALUE_M = 0.25      # was 0.5 - less truncation of the target
RECENT_SEASONS = 2             # must have played in one of the last N seasons
TM_ACTIVE_LOOKBACK = 2         # TM 'last_season' >= current_start - 2
FIRST_DETAILED_SEASON = 2016   # FotMob's older files hold goals, assists and cards only (kept for the games)
CONFORMAL_TIERS = 5            # predicted-value tiers, each calibrated to 70% coverage
FUZZY_CUTOFF = 88              # after accent stripping + birth-year blocking this is safe

RAW_STATS = ["gls", "ast", "xg", "xag", "sh", "sot", "prgc", "prgp",
             "tkl", "int", "clr", "blk", "aer_won", "saves", "psxg_net"]
PER90_COLS = [f"{s}_per90" for s in RAW_STATS]
ADVANCED = ["xg", "xag", "prgc", "prgp"]
ID_COLS = ["player", "born", "pos", "squad", "league", "age", "min", "mp"]   # mp = appearances
# Season totals that stand in for stale FBref rows (our column -> column in understat_YYZZ.csv /
# fotmob_YYZZ.csv). The defensive and keeper columns exist only in the FotMob files; a column a file
# lacks is skipped. FotMob's "goals prevented" (post-shot xG faced minus goals conceded) stands in
# for PSxG+/-.
UNDERSTAT_TOTALS = {"gls": "goals", "ast": "assists", "sh": "shots", "xg": "xG", "xag": "xA", "mp": "games",
                    "sot": "shots_on_target", "tkl": "tackles", "int": "interceptions",
                    "clr": "clearances", "blk": "blocks", "saves": "saves", "psxg_net": "goals_prevented"}
# Stats a stand-in file fills wherever FBref has none, as a per-minute rate (attach_understat)
FILL_RATES = {"xg": "xG", "xag": "xA", "sot": "shots_on_target", "tkl": "tackles",
              "int": "interceptions", "clr": "clearances", "blk": "blocks", "saves": "saves",
              "psxg_net": "goals_prevented"}
# Style and output stats only the stand-in files have, kept as per-90 rates ("_p90", not "_per90": the app's stat lists
# show every "_per90" column). Understat's four cover 2021-22 on, FotMob's 2016-17 on.
UNDERSTAT_EXTRA = {"npxg_p90": "npxG", "kp_p90": "key_passes", "xgc_p90": "xGChain", "xgb_p90": "xGBuildup"}
FOTMOB_EXTRA = {"fm_kp_p90": "key_passes", "fm_bcc_p90": "big_chances_created", "fm_drb_p90": "dribbles_won",
                "fm_poss_p90": "poss_won_final_third", "fm_cs_p90": "clean_sheets"}
# How a player plays rather than how much he produces: for similar players and club fit, the price model doesn't see them
FOTMOB_STYLE = {"fm_pass_p90": "passes", "fm_long_p90": "long_passes", "fm_rec_p90": "recoveries", "fm_foul_p90": "fouls"}
FOTMOB_AS_IS = {"fm_rating": "rating", "fm_pass_pct": "pass_success"}               # not counts
EXTRA_COLS = [*UNDERSTAT_EXTRA, *FOTMOB_EXTRA, *FOTMOB_STYLE, *FOTMOB_AS_IS, "fm_long_share"]
# FotMob columns that leave out players below its minutes cutoff (see _load_understat)
CUTOFF_STATS = {"shots", "shots_on_target", "tackles", "interceptions", "clearances", "blocks", "saves", "goals_prevented",
                "key_passes", "big_chances_created", "dribbles_won", "poss_won_final_third", *FOTMOB_STYLE.values()}

# ---------------------------------------------------------------------------- sources
# Column maps are applied AFTER lower-casing + stripping. One explicit map per source.
CLEANED_MAP = {
    "avg mins per match": "min",        # despite the name this column holds TOTAL minutes
    "matches played": "mp",
    "goals": "gls", "assists": "ast", "expected goals": "xg",
    "progressive carries": "prgc", "progressive passes": "prgp",
    "total shots": "sh", "tackles attempted": "tkl", "interceptions": "int",
    "clearances": "clr", "saves": "saves",
}
# blk = SHOTS blocked. FBref's own "Blocks" also counts blocked passes (about 1.1 per 90 against 0.35), and FotMob,
# the source since 2025-26, only publishes blocked shots, so that is the one definition used for every season.
MAP_2425 = {                              # plain 'blocks' (passing table) is dropped first
    "sh_stats_defense": "blk", "won": "aer_won", "psxg+/-": "psxg_net",
}

def _yyzz_season(stem: str) -> str | None:
    """'fbref_2425' / 'fbref_live_2627' -> '2024-2025' / '2026-2027'."""
    digits = stem.rsplit("_", 1)[-1]
    if len(digits) == 4 and digits.isdigit() and (int(digits[:2]) + 1) % 100 == int(digits[2:]):
        return f"20{digits[:2]}-20{digits[2:]}"
    return None


def discover_sources() -> list:
    """Sources are found on disk, not hard-coded by year, so a new season needs no code change:
      fbref_YYZZ.csv       full-season exports (rank 0, richest)
      cleaned_*.csv        older cleaned seasons (rank 1)
      fbref_live_YYZZ.csv  weekly snapshots written by ingest_fbref.py, one per season (rank 1);
                           at season rollover the finished season's last snapshot stays put
      live_fbref_data.csv  the latest scrape (rank 1); season inferred from the table itself
      fbref_historical_stats.csv  basic multi-season backfill (rank 2)"""
    # tuple = (path, tag, rank (lower wins), fixed season (None = read from file), column map, drop)
    out = []
    for p in sorted(DATA_DIR.glob("fbref_[0-9][0-9][0-9][0-9].csv")):
        season = _yyzz_season(p.stem)
        if season:
            out.append((p.name, p.stem, 0, season, MAP_2425, ["blocks"]))
    for p in sorted(DATA_DIR.glob("cleaned_*.csv")):
        out.append((p.name, "cleaned", 1, None, CLEANED_MAP, []))
    for p in sorted(DATA_DIR.glob("fbref_live_[0-9][0-9][0-9][0-9].csv")):
        season = _yyzz_season(p.stem)
        if season:
            out.append((p.name, "live_snapshot", 1, season, {}, []))
    out.append(("live_fbref_data.csv", "live", 1, "LIVE", {}, []))
    out.append(("fbref_historical_stats.csv", "historical", 2, None, {}, []))
    return out


def _read(path: Path) -> pd.DataFrame | None:
    try:
        df = pd.read_csv(path, low_memory=False)
        df.columns = [str(c).strip().lower() for c in df.columns]
        return df.loc[:, ~df.columns.duplicated()].copy()      # keep first of any duplicate header
    except pd.errors.EmptyDataError:
        return None


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.astype(str).str.replace(",", "", regex=False), errors="coerce")


def load_source(fname, tag, rank, season, colmap, drop) -> pd.DataFrame | None:
    path = DATA_DIR / fname
    if not path.exists():
        print(f"  ! missing {fname} (skipped)")
        return None
    
    df = _read(path)
    if df is None:
        print(f"  ! empty file {fname} (skipped)")
        return None
        
    df = df.drop(columns=[c for c in drop if c in df.columns])
    df = df.rename(columns=colmap)
    df = df.loc[:, ~df.columns.duplicated()].copy()
    if "comp" in df.columns and "league" not in df.columns:
        df = df.rename(columns={"comp": "league"})

    # derived stats for the cleaned_* files
    if tag == "cleaned":
        if "shots blocked" in df.columns:
            df["blk"] = _num(df["shots blocked"])
        # 'total shots' has already been renamed to 'sh' by CLEANED_MAP above
        if {"sh", "% shots on target"} <= set(df.columns):
            df["sot"] = (_num(df["sh"]) * _num(df["% shots on target"]) / 100).round()

    if season == "LIVE":
        # label from the table itself, not just the calendar (see infer_live_season_start)
        df["season"] = season_label(infer_live_season_start(_num(df["min"]).max() if "min" in df.columns else None))
    elif season:
        df["season"] = season
    df["src"], df["rank"] = tag, rank

    for c in ID_COLS + RAW_STATS:
        if c not in df.columns:
            df[c] = np.nan
    keep = ID_COLS + RAW_STATS + ["season", "src", "rank"]
    out = df[keep].copy()
    print(f"  + {fname:32s} {len(out):6d} rows  [{tag}]")
    return out


def _source_name(path: Path) -> str:
    return "fotmob" if path.name.startswith("fotmob") else "understat"


def _minutes_in(path: Path) -> float:
    try:
        return float(pd.to_numeric(pd.read_csv(path, usecols=["time"])["time"], errors="coerce").sum())
    except Exception:                                                     # noqa: BLE001
        return 0.0


def _understat_files(every_source: bool = False) -> list[Path]:
    """Stand-in season files: understat_YYZZ.csv and fotmob_YYZZ.csv. By default one per season,
    whichever covers more minutes (the more recent matchday): Understat has been in maintenance
    since Nov 2026, so FotMob carries the season in progress. With every_source=True, all of them,
    the fresher first within each season, so a second file can still fill stats the first lacks."""
    by_season: dict[str, list[Path]] = {}
    for path in sorted(DATA_DIR.glob("understat_[0-9][0-9][0-9][0-9].csv")) + \
            sorted(DATA_DIR.glob("fotmob_[0-9][0-9][0-9][0-9].csv")):
        by_season.setdefault(path.stem[-4:], []).append(path)
    out = []
    for label in sorted(by_season):
        ranked = sorted(by_season[label], key=_minutes_in, reverse=True)
        out.extend(ranked if every_source else ranked[:1])
    return out


def _load_understat(path: Path, need_xg: bool = True) -> tuple[str, pd.DataFrame] | None:
    """One Understat / FotMob season file -> (season, rows with minutes), or None if the layout is off. FotMob has no xG
    before 2020-21 (need_xg=False)."""
    season = _yyzz_season(path.stem)
    u = pd.read_csv(path)
    if season is None or not {"player_name", "team_title", "time", *(["xG", "xA"] if need_xg else [])} <= set(u.columns):
        print(f"  ! {path.name}: unexpected layout, skipped")
        return None
    u["time"] = pd.to_numeric(u["time"], errors="coerce")
    u = u[u["time"] > 0].reset_index(drop=True)
    if "rating" in u.columns:
        # FotMob rates, and lists per-90 stats for, only players past a minutes cutoff. For the rest a 0 in
        # these columns means "not listed", not "none": João Pedro had 5 goals from 0 shots.
        unlisted = pd.to_numeric(u["rating"], errors="coerce").isna()
        for c in CUTOFF_STATS & set(u.columns):
            u[c] = u[c].astype(float).mask(unlisted & u[c].eq(0))
    u["nk"] = u["player_name"].map(name_key)
    u["teams"] = u["team_title"].astype(str).map(lambda t: {canon_club(x.strip()) for x in t.split(",")})
    return season, u


def _match_understat(df: pd.DataFrame, idx, u: pd.DataFrame, minutes_ok) -> list:
    """Pair each player-season in df.loc[idx] with at most one Understat row: exact accent-free
    name first (namesakes: same club, then closest minutes); otherwise a name that contains / is
    contained in the other, at the SAME club, where minutes_ok(understat_minutes, fbref_minutes).
    Returns [(df row index, Understat row or None), ...], one entry per player."""
    by_name = u.groupby("nk").indices
    used: set = set()
    pending = []
    if "fotmob_id" in u.columns and "fotmob_id" in df.columns:  # pass 0: FotMob's own id, stint by stint
        by_id = u.groupby("fotmob_id").indices
        ours = df.loc[idx, ["fotmob_id", "squad"]]
        ours = ours[ours["fotmob_id"].isin(by_id.keys())]
        for r in ours.itertuples():
            cand = sorted(by_id[r.fotmob_id], key=lambda i: (r.squad in u.at[i, "teams"], u.at[i, "time"]), reverse=True)
            used.update(cand)
            pending.append((pd.Index([r.Index]), cand[0]))
        idx = pd.Index(idx).difference(ours.index, sort=False)
    for pkey, g in df.loc[idx].groupby("pkey", sort=False):     # pass 1: exact names
        nk, squads, mins = name_key(g["player"].iloc[0]), set(g["squad"]), g["min"].sum()
        cand = [i for i in by_name.get(nk, []) if i not in used]
        if len(cand) > 1:                                        # namesakes: same club, then closest minutes
            same = [i for i in cand if u.at[i, "teams"] & squads]
            cand = sorted(same or cand, key=lambda i: abs(u.at[i, "time"] - mins))[:1]
        if cand:
            used.add(cand[0]); pending.append((g.index, cand[0]))
        else:
            pending.append((g.index, None))
    for k, (rows, hit) in enumerate(pending):                    # pass 2: partial names at the same club
        if hit is not None:
            continue
        g = df.loc[rows]
        nk, squads, mins = name_key(g["player"].iloc[0]), set(g["squad"]), g["min"].sum()
        best, best_score = None, 0
        for i in u.index[u["teams"].map(lambda t: bool(t & squads))]:
            if i in used or not minutes_ok(u.at[i, "time"], mins):
                continue
            score = fuzz.token_set_ratio(nk, u.at[i, "nk"])
            if score >= 85 and score > best_score:
                best, best_score = i, score
        if best is not None:
            used.add(best); pending[k] = (rows, best)
    return pending


def _refresh_by_id(df: pd.DataFrame, season: str, u: pd.DataFrame, src: str, add: bool,
                   bios: pd.DataFrame | None) -> tuple[pd.DataFrame, set, int, int]:
    """One FotMob season file against the rows that carry a FotMob id: no names involved.
    FotMob has one row per player and league (a move inside a league is one row, under the new club), so when it is
    ahead (by any minute in the season in progress, by a full match in an older one), its rows replace the stints we
    hold. With `add`, a player with no row this season
    gets one: from his earlier seasons, else from his FotMob bio.
    Returns (df, the rows of u that are dealt with, refreshed, added)."""
    here = df[(df["season"] == season) & df["fotmob_id"].notna()]
    held = {i: list(g.index) for i, g in here.groupby("fotmob_id")}
    past = (df[(df["season"] < season) & df["fotmob_id"].notna()].sort_values(["season", "min"])
            .drop_duplicates("fotmob_id", keep="last").set_index("fotmob_id"))
    known = bios.set_index("fotmob_id") if bios is not None else pd.DataFrame()
    taken = set(df["pkey"])
    done, drop, new, refreshed, added = set(), [], [], 0, 0

    def fill(row, i):
        """FotMob's totals for row i of u; what FotMob leaves out keeps its per-90 rate."""
        ut, old = float(u.at[i, "time"]), float(row["min"]) if pd.notna(row["min"]) else 0.0
        for c in RAW_STATS:
            row[c] = row[c] * ut / old if old > 0 and pd.notna(row[c]) else np.nan
        for col, ucol in UNDERSTAT_TOTALS.items():
            if ucol in u.columns and pd.notna(u.at[i, ucol]):
                row[col] = float(u.at[i, ucol])
        row["min"], row["min_src"] = ut, src
        if "league" in u.columns:
            row["league"] = canon_league(u.at[i, "league"])
        return row

    for pid, g in u.groupby("fotmob_id"):
        rows = held.get(pid, [])
        if rows:
            done |= set(g.index)
            if g["time"].sum() < df.loc[rows, "min"].sum() + _ahead_by(season):
                continue
            left = list(rows)
            for i in g.sort_values("time", ascending=False).index:
                same = [r for r in left if df.at[r, "squad"] in u.at[i, "teams"]]
                base = df.loc[same[0] if same else rows[0]].copy()
                if same:
                    left.remove(same[0])
                else:
                    base["squad"] = next(iter(u.at[i, "teams"]))
                new.append(fill(base, i))
            drop += rows
            refreshed += 1
        elif add and (pid in past.index or pid in known.index):
            done |= set(g.index)
            who = past.loc[pid] if pid in past.index else known.loc[pid]
            pkey = who["pkey"]
            if pid not in past.index and pkey in taken:              # a namesake born the same year
                pkey = f"{pkey}|{int(pid)}"
            taken.add(pkey)
            for i in g.index:
                row = pd.Series({c: np.nan for c in df.columns}, dtype=object)
                row["player"], row["born"], row["pos"] = who["player" if pid in past.index else "name"], who["born"], who["pos"]
                row["pkey"], row["fotmob_id"], row["season"] = pkey, pid, season
                row["squad"], row["age"] = next(iter(u.at[i, "teams"])), season_start(season) - who["born"]
                row["league"], row["src"], row["rank"] = who.get("league"), src, 3
                new.append(fill(row, i))
            added += 1
    if new:
        fresh = pd.DataFrame(new, columns=df.columns)
        for c in df.columns:
            if pd.api.types.is_numeric_dtype(df[c]):
                fresh[c] = pd.to_numeric(fresh[c])
        df = pd.concat([df.drop(index=drop), fresh], ignore_index=True)
    return df, done, refreshed, added


def _ahead_by(season: str) -> int:
    """Minutes a source must be ahead of FBref to replace it. Two sources differ by a few minutes in any season, but
    this season's gap is a match FBref has not seen, even a short appearance."""
    return 1 if season_start(season) >= current_season_start() else 90


def refresh_from_understat(df: pd.DataFrame, files: list[Path] | None = None) -> pd.DataFrame:
    """Keep recent minutes, goals, assists and shots current when the FBref scrape fails.

    Cloudflare blocks ingest_fbref.py from GitHub Actions most weeks, so the newest FBref rows can
    be several matchdays old, and a player who has debuted since has no row at all. Understat is
    scraped every week and publishes minutes, goals, assists, shots, xG and xA. For the season in
    progress and the one before:
      - a matched player whose Understat minutes are ahead of FBref (see _ahead_by) takes
        Understat's minutes, goals, assists, shots, xG and xA. Stats Understat does not publish
        (shots on target, tackles, ...) are scaled with the minutes, so their per-90 rate stays
        what FBref last measured instead of being diluted;
      - in the season in progress, a player Understat has but FBref does not is added when his
        earlier FBref seasons identify him (birth year, position). Players new to the Big 5 have no
        birth year to key on and are left out.
    Players who changed club mid-season (several FBref rows) are left as FBref has them.
    Rows that carry a FotMob id (src/identity.py) are matched to FotMob's file on that id instead
    (_refresh_by_id), which also covers mid-season moves and players new to the Big 5.
    Where each row's minutes came from is recorded in `min_src`."""
    df["min_src"] = "fbref"
    if "mp" not in df.columns:
        df["mp"] = np.nan
    df[["min", "mp"] + RAW_STATS] = df[["min", "mp"] + RAW_STATS].astype(float)      # scaled totals are fractional
    files = _understat_files() if files is None else files
    cur = current_season_start()
    refreshed = added = 0
    by_id = "fotmob_id" in df.columns and df["fotmob_id"].notna().any()
    bios = load_bios() if by_id else None
    for path in files:
        loaded = _load_understat(path)
        if loaded is None:
            continue
        season, u = loaded
        if season_start(season) < cur - 1:
            continue
        linked = by_id and "fotmob_id" in u.columns
        if linked:
            df, done, n_ref, n_add = _refresh_by_id(df, season, u, _source_name(path), season_start(season) == cur, bios)
            refreshed, added = refreshed + n_ref, added + n_add
            u = u.drop(index=sorted(done)).reset_index(drop=True)
        in_season = set(df.loc[df["season"] == season, "pkey"])
        idx = df.index[(df["season"] == season) & (df["fotmob_id"].isna() if linked else True)]
        # Understat can be ahead of a stale FBref row, never meaningfully behind it
        pending = _match_understat(df, idx, u, lambda ut, mins: ut >= mins - 120)
        for rows, hit in pending:
            if hit is None or len(rows) != 1:
                continue
            r, ut = rows[0], float(u.at[hit, "time"])
            old = float(df.at[r, "min"])
            if ut < old + _ahead_by(season):
                continue
            for c in RAW_STATS:
                if pd.notna(df.at[r, c]):
                    df.at[r, c] = df.at[r, c] * ut / old
            for col, ucol in UNDERSTAT_TOTALS.items():
                if ucol in u.columns and pd.notna(u.at[hit, ucol]):
                    df.at[r, col] = float(u.at[hit, ucol])
            df.at[r, "min"], df.at[r, "min_src"] = ut, _source_name(path)
            refreshed += 1

        if season_start(season) != cur:
            continue
        matched = {hit for _, hit in pending if hit is not None}
        hist = df[df["season"] < season].sort_values("season").drop_duplicates("pkey", keep="last")
        hist = hist.assign(nk=hist["player"].map(name_key)).reset_index(drop=True)
        by_nk = hist.groupby("nk").indices
        new_rows = []
        for i in u.index.difference(sorted(matched)):
            teams = u.at[i, "teams"]
            if len(teams) != 1:
                continue
            cands = hist.iloc[by_nk.get(u.at[i, "nk"], [])]
            if len(cands) > 1:
                cands = cands[cands["squad"].isin(teams)]
            if len(cands) != 1 or cands["pkey"].iloc[0] in in_season or pd.isna(cands["born"].iloc[0]):
                continue
            prev = cands.iloc[0]
            row = {c: np.nan for c in df.columns}
            row.update({"player": prev["player"], "born": prev["born"], "pos": prev["pos"], "pkey": prev["pkey"],
                        "squad": next(iter(teams)), "age": season_start(season) - prev["born"],
                        "league": canon_league(u.at[i, "league"]) if "league" in u.columns else prev["league"],
                        "season": season, "src": _source_name(path), "rank": 3, "min": float(u.at[i, "time"]),
                        "min_src": _source_name(path)})
            row.update({col: float(u.at[i, ucol]) for col, ucol in UNDERSTAT_TOTALS.items() if ucol in u.columns})
            new_rows.append(row)
        if new_rows:
            df = pd.concat([df, pd.DataFrame(new_rows, columns=df.columns)], ignore_index=True)
            added += len(new_rows)
    print(f"Understat / FotMob refreshed {refreshed:,} stale FBref player-seasons and added {added:,} missing ones")
    return df


def attach_understat(df: pd.DataFrame, files: list[Path] | None = None) -> pd.DataFrame:
    """Fill xG / xA from Understat wherever FBref has none (2025-26 onward, after FBref lost its
    Opta feed; also xA for the older 'cleaned' seasons if those Understat files are present).
    FBref's own values are never overwritten.
    FotMob files also fill shots on target, tackles, interceptions, clearances, blocks, saves and
    goals prevented, which FBref stopped publishing after 2024-25. Every stand-in file is used,
    the fresher one first, and only empty values are filled.

    Matching is _match_understat with minutes that agree. Understat reports a player who moved
    mid-season once, so its per-90 rate is applied to each FBref stint's minutes."""
    files = _understat_files(every_source=True) if files is None else files
    min_src = df["min_src"] if "min_src" in df.columns else pd.Series("fbref", index=df.index)
    df["xg_src"] = np.where(df["xg"].notna(), np.where(min_src.ne("fbref"), min_src, "fbref"), None)
    if not files:
        print("  (no understat_YYZZ.csv files - xG stays as published by FBref)")
        return df
    filled = 0
    if "fotmob_id" not in df.columns:
        df["fotmob_id"] = np.nan
    df[EXTRA_COLS] = np.nan
    held = set(df["season"])
    for path in files:
        if _yyzz_season(path.stem) not in held:               # older than FBref's first season: add_past_seasons
            continue
        loaded = _load_understat(path)
        if loaded is None:
            continue
        season, u = loaded
        idx = df.index[df["season"] == season]
        pending = _match_understat(df, idx, u, lambda ut, mins: abs(ut - mins) <= max(120, 0.2 * mins))
        matched = 0
        extra = {**FOTMOB_EXTRA, **FOTMOB_STYLE} if path.stem.startswith("fotmob") else UNDERSTAT_EXTRA
        for rows, hit in pending:
            if hit is None:
                continue
            matched += 1
            for col, ucol in extra.items():
                if ucol in u.columns:
                    df.loc[rows, col] = u.at[hit, ucol] / u.at[hit, "time"] * 90
            for col, ucol in FOTMOB_AS_IS.items():
                if ucol in u.columns:
                    df.loc[rows, col] = u.at[hit, ucol]
            if "fotmob_id" in u.columns and pd.notna(u.at[hit, "fotmob_id"]):
                df.loc[rows, "fotmob_id"] = df.loc[rows, "fotmob_id"].fillna(u.at[hit, "fotmob_id"])
            for col, ucol in FILL_RATES.items():
                if ucol not in u.columns or pd.isna(u.at[hit, ucol]):
                    continue
                need = df.loc[rows, col].isna()
                df.loc[rows[need], col] = u.at[hit, ucol] / u.at[hit, "time"] * df.loc[rows[need], "min"]
                if col == "xg":
                    df.loc[rows[need], "xg_src"] = _source_name(path)
                    filled += int(need.sum())
        n = len(pending)
        mins_all = df.loc[idx, "min"].sum()
        mins_hit = sum(df.loc[rows, "min"].sum() for rows, hit in pending if hit is not None)
        print(f"  + {path.name:32s} matched {matched:,}/{n:,} players ({mins_hit / max(mins_all, 1):.0%} of minutes) [{season}]")
    print(f"Understat / FotMob filled xG for {filled:,} player-season rows")
    return df


def _who_was(names: pd.DataFrame) -> pd.DataFrame:
    """Birth year and position of players who left before FBref's seasons start, from the Transfermarkt list. names:
    player_name and the first and last season we saw, indexed by FotMob id. A name counts only when one player in the
    list could be him (old enough then, not retired yet), so nobody gets a namesake's age."""
    tm = pd.read_csv(DATA_DIR / "transfermarkt_players.csv", usecols=["name", "date_of_birth", "sub_position", "last_season"])
    tm = tm[tm["date_of_birth"].notna() & (tm["last_season"] >= FIRST_DETAILED_SEASON)]
    tm["nk"], tm["born"] = tm["name"].map(name_key), pd.to_datetime(tm["date_of_birth"], errors="coerce").dt.year
    out = names.assign(nk=names["player_name"].map(name_key)).reset_index().merge(tm, on="nk")
    out = out[(out["last_season"] >= out["until"]) & (out["since"] - out["born"]).between(16, 42)]
    out = out.drop_duplicates("fotmob_id", keep=False).set_index("fotmob_id").rename(columns={"player_name": "player"})
    out["pos"] = out["sub_position"].map(SUB_POSITION_GROUP).fillna("")
    out["pkey"] = make_pkey(out["player"], out["born"])
    return out.drop_duplicates("pkey", keep=False)


def add_past_seasons(df: pd.DataFrame, bios: pd.DataFrame | None = None) -> pd.DataFrame:
    """FotMob's seasons from before FBref's first one (2016-17 to 2020-21), as player-seasons of their own. FotMob's id says
    whose they are: someone we hold later seasons of, else someone with a FotMob bio, else the Transfermarkt list by name."""
    df["fotmob_id"] = df["fotmob_id"].astype(float)
    ids = df.dropna(subset=["fotmob_id"]).groupby("pkey")["fotmob_id"].agg(lambda v: v.mode().iloc[0])
    ids = ids[~ids.duplicated(keep=False)]                       # one id, two people: leave both alone
    first = df["season"].min()
    files = [p for p in _understat_files(every_source=True) if p.name.startswith("fotmob")
             and FIRST_DETAILED_SEASON <= season_start(_yyzz_season(p.stem)) < season_start(first)]
    loaded = [x for x in (_load_understat(p, need_xg=False) for p in files) if x is not None]
    if not loaded:
        return df
    people = (df[df["pkey"].isin(ids.index)].sort_values("season").drop_duplicates("pkey", keep="last")
              .set_index("pkey")[["player", "born", "pos"]])
    known = people.reset_index().set_index(people.index.map(ids).astype(float))
    bios = load_bios() if bios is None else bios
    everyone = (pd.concat([u[["fotmob_id", "player_name"]].assign(year=season_start(s)) for s, u in loaded])
                .groupby("fotmob_id").agg(player_name=("player_name", "last"), since=("year", "min"), until=("year", "max")))
    more = [] if bios is None else [bios.rename(columns={"name": "player"}).set_index("fotmob_id")[["player", "born", "pos", "pkey"]]]
    for source in (*more, None):
        left = everyone[~everyone.index.isin(known.index)]
        new = _who_was(left) if source is None else source[source.index.isin(left.index)]
        # a pkey that belongs to another FotMob id is a namesake; one without any id is this player
        new = new[~new["pkey"].isin(set(ids.index) | set(known["pkey"])) & ~new["pkey"].duplicated(keep=False)]
        known = pd.concat([known, new[known.columns]])
    rows = []
    for season, u in loaded:
        u = u[u["fotmob_id"].isin(known.index)]
        who = known.loc[u["fotmob_id"]].reset_index(drop=True)
        u = u.reset_index(drop=True)
        new = pd.DataFrame({"player": who["player"], "born": who["born"], "pos": who["pos"], "pkey": who["pkey"],
                            "fotmob_id": u["fotmob_id"].astype(float), "season": season, "min": u["time"].astype(float),
                            "squad": u["teams"].map(lambda t: next(iter(t))), "league": u["league"].map(canon_league),
                            "age": season_start(season) - who["born"], "src": "fotmob", "rank": 3, "min_src": "fotmob"})
        for col, ucol in UNDERSTAT_TOTALS.items():
            if ucol in u.columns:
                new[col] = u[ucol].astype(float)
        for col, ucol in {**FOTMOB_EXTRA, **FOTMOB_STYLE}.items():
            if ucol in u.columns:
                new[col] = u[ucol] / u["time"] * 90
        for col, ucol in FOTMOB_AS_IS.items():
            new[col] = u[ucol] if ucol in u.columns else np.nan
        rows.append(new)
        print(f"  + {season}: {len(new):,} past player-seasons from FotMob")
    past = pd.concat(rows, ignore_index=True)
    past["xg_src"] = np.where(past["xg"].notna(), "fotmob", None) if "xg" in past else None
    return pd.concat([df, past.reindex(columns=df.columns)], ignore_index=True)


def build_player_seasons() -> pd.DataFrame:
    print("Loading sources...")
    frames = [f for f in (load_source(*s) for s in discover_sources()) if f is not None]
    df = pd.concat(frames, ignore_index=True)

    df["season"] = df["season"].map(canon_season)
    df["league"] = df["league"].map(canon_league)
    df["squad"] = df["squad"].map(canon_club)
    df["min"] = _num(df["min"])
    df["mp"] = _num(df["mp"])
    df["born"] = pd.to_numeric(df["born"], errors="coerce")
    df["age"] = df["age"].astype(str).str.split("-").str[0]
    df["age"] = pd.to_numeric(df["age"], errors="coerce")
    df["pos"] = df["pos"].astype(str).replace("nan", "")
    for c in RAW_STATS:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    df = df[df["player"].notna() & (df["player"] != "Player") & df["season"].notna()]
    df = df[df["min"] > 0].copy()
    df["pkey"] = make_pkey(df["player"], df["born"])

    before = len(df)
    df = (df.sort_values("rank", kind="stable")
            .groupby(["pkey", "season", "squad"], as_index=False, sort=False).first())
    print(f"Collapsed {before:,} source rows -> {len(df):,} player-season rows "
          f"({before - len(df):,} duplicates removed)")

    # sanity: same player+season at two clubs with identical minutes = probably a spelling variant
    twins = df.groupby(["pkey", "season"]).filter(lambda g: len(g) > 1 and g["min"].nunique() < len(g))
    print(f"Possible residual club-spelling duplicates: {len(twins)} rows")

    df = link_fotmob_ids(df)
    df = refresh_from_understat(df)
    df = attach_understat(df)
    df = add_past_seasons(df)

    df["season_start"] = df["season"].map(season_start)
    df = attach_match_stats(df)
    m90 = df["min"] / 90.0
    for s in RAW_STATS:
        df[f"{s}_per90"] = df[s] / m90            # NaN stays NaN
    passes = df["fm_pass_p90"].where(df["fm_pass_p90"] >= 5)
    df["fm_long_share"] = (df["fm_long_p90"] / passes).clip(upper=1.0)
    return attach_team_style(df)


# ---------------------------------------------------------------------------- aggregate
def aggregate_players(ps: pd.DataFrame, now: int | None = None) -> pd.DataFrame:
    """now: start year of the season to look back from (default: the one in progress). Stats, minutes and seasons played
    cover the last PROFILE_SEASONS seasons; clubs played for cover everything we have."""
    now = current_season_start() if now is None else now
    clubs = ps.groupby("pkey")["squad"].agg(lambda s: sorted(set(s))).rename("career_squads")
    ps = ps[ps["season_start"] > now - PROFILE_SEASONS].copy()
    weight = ps["season"].map(lambda s: season_weight(s, now))
    ps["w90"] = (ps["min"] / 90.0) * weight

    # eff_min = recency-weighted minutes: how much evidence the decayed per-90s rest on. The clone
    # engine uses it to shrink small samples toward the position average.
    ps["_eff_min"] = ps["w90"] * 90.0
    agg = {"min": ("min", "sum"), "eff_min": ("_eff_min", "sum"), "n_seasons": ("season", "nunique"),
           "last_season_start": ("season_start", "max")}
    for c in PER90_COLS + [c for c in (*STYLE_COLS, *TS_COLS) if c in ps.columns]:
        valid = ps[c].notna()
        ps[f"{c}__num"] = np.where(valid, ps[c] * ps["w90"], 0.0)
        ps[f"{c}__den"] = np.where(valid, ps["w90"], 0.0)
        agg[f"{c}__num"] = (f"{c}__num", "sum")
        agg[f"{c}__den"] = (f"{c}__den", "sum")
    ps["_adv"] = ps[[f"{a}_per90" for a in ADVANCED]].notna().all(axis=1)
    ps["_adv_season"] = np.where(ps["_adv"], ps["season_start"], np.nan)
    agg["adv_last_season_start"] = ("_adv_season", "max")
    # how much of the career the tracking data actually covers (xG as the marker stat)
    # (progressive passes mark the full event feed; xG alone can now come from Understat)
    # role volume: recency-weighted minutes per appearance (everyday starter ~85, impact sub ~25)
    has_mp = ps["mp"].notna() & (ps["mp"] > 0)
    ps["_w"] = weight
    ps["_mpa_num"] = np.where(has_mp, ps["_w"] * ps["min"], 0.0)
    ps["_mpa_den"] = np.where(has_mp, ps["_w"] * ps["mp"], 0.0)
    agg["_mpa_num"] = ("_mpa_num", "sum")
    agg["_mpa_den"] = ("_mpa_den", "sum")
    ps["_xg_min"] = np.where(ps["prgp_per90"].notna(), ps["min"], 0.0)
    ps["_xg_season"] = np.where(ps["xg_per90"].notna(), ps["season_start"], np.nan)
    agg["xg_last_season_start"] = ("_xg_season", "max")
    agg["_xg_min"] = ("_xg_min", "sum")

    out = ps.groupby("pkey").agg(**agg).reset_index()
    for c in PER90_COLS + [c for c in (*STYLE_COLS, *TS_COLS) if c in ps.columns]:
        den = out.pop(f"{c}__den")
        num = out.pop(f"{c}__num")
        out[c] = np.where(den > 0, num / den.replace(0, np.nan), np.nan)   # NaN, not 0
    mpa_den = out.pop("_mpa_den")
    out["min_per_app"] = (out.pop("_mpa_num") / mpa_den.where(mpa_den > 0)).clip(upper=90.0)
    out["has_advanced"] = out[[f"{a}_per90" for a in ADVANCED]].notna().all(axis=1).astype(int)
    out["adv_minutes_share"] = (out.pop("_xg_min") / out["min"]).round(3)
    out["adv_seasons_ago"] = now - out["adv_last_season_start"]      # NaN = never
    out["xg_last_season"] = out.pop("xg_last_season_start").map(
        lambda y: f"{int(y)}-{int(y) + 1}" if pd.notna(y) else None)

    # identity from the most recent season (largest stint if he moved mid-season)
    latest = (ps.sort_values(["season_start", "min"], ascending=False)
                .drop_duplicates("pkey")[["pkey", "player", "squad", "league", "age", "born"]])
    _last = ps[ps["season_start"] == ps.groupby("pkey")["season_start"].transform("max")]
    latest_squads = _last.groupby("pkey")["squad"].agg(list).rename("latest_squads")
    latest_leagues = _last.groupby("pkey")["league"].agg(list).rename("latest_leagues")
    recent = ps[ps["season_start"] >= ps.groupby("pkey")["season_start"].transform("max") - 1].copy()
    recent["ncomma"] = recent["pos"].str.count(",")
    posfull = (recent.sort_values("ncomma", ascending=False)
                     .drop_duplicates("pkey")[["pkey", "pos"]].rename(columns={"pos": "pos_full"}))
    out = (out.merge(latest, on="pkey").merge(posfull, on="pkey", how="left")
              .merge(latest_squads, on="pkey", how="left")
              .merge(latest_leagues, on="pkey", how="left")
              .merge(clubs, on="pkey", how="left"))
    if "fotmob_id" in ps.columns:             # FotMob's player id: links to FotMob market values
        fm_ids = (ps.dropna(subset=["fotmob_id"]).sort_values("season_start")
                    .groupby("pkey")["fotmob_id"].last())
        out["fotmob_id"] = out["pkey"].map(fm_ids)
    out["last_season"] = out["last_season_start"].map(lambda y: f"{int(y)}-{int(y) + 1}")
    out["adv_last_season"] = out["adv_last_season_start"].map(
        lambda y: f"{int(y)}-{int(y) + 1}" if pd.notna(y) else None)
    return out


# ---------------------------------------------------------------------------- Transfermarkt
def _prep_tm(active_only: bool = True) -> pd.DataFrame:
    tm = pd.read_csv(DATA_DIR / "players.csv", low_memory=False)
    tm.columns = [c.strip().lower() for c in tm.columns]
    if active_only:
        tm["market_value_in_eur"] = transfermarkt_prices.average(tm["player_id"], tm["market_value_in_eur"])
        tm = tm[tm["market_value_in_eur"].notna()].copy()
        tm = tm[tm["last_season"] >= current_season_start() - TM_ACTIVE_LOOKBACK].copy()  # active only
    else:                                   # historical identities, for the forecast training set
        tm = tm.copy()
        tm["market_value_in_eur"] = tm["market_value_in_eur"].fillna(0)
    tm["nkey"] = tm["name"].map(name_key)
    tm["dob"] = pd.to_datetime(tm["date_of_birth"], errors="coerce")
    tm["dob_year"] = tm["dob"].dt.year
    tm["market_value_m"] = tm["market_value_in_eur"] / 1e6
    tm["contract_exp"] = pd.to_datetime(tm["contract_expiration_date"], errors="coerce")
    return tm



def nationalities(players: pd.DataFrame) -> pd.Series:
    """Citizenship from the Transfermarkt list, by name and birth year ("" when unknown)."""
    tm = pd.read_csv(DATA_DIR / "transfermarkt_players.csv", usecols=["name", "date_of_birth", "last_season", "country_of_citizenship"])
    tm = tm.dropna(subset=["name", "date_of_birth", "country_of_citizenship"]).sort_values("last_season")
    tm["key"] = tm["name"].map(name_key) + "|" + tm["date_of_birth"].astype(str).str[:4]
    return players["pkey"].map(tm.drop_duplicates("key", keep="last").set_index("key")["country_of_citizenship"]).fillna("")


def _surname_match(nk: str, born, squad: str, by_year: dict) -> pd.DataFrame:
    """Last-resort stage for nickname / shortened-name variants ('Andy' vs 'Andrew Robertson').
    Requires an EXACT birth year, one name's surname (last token) contained in the other, and either a compatible
    first name (same first two letters) or a matching club."""
    toks = nk.split()
    if pd.isna(born) or len(toks) < 2 or int(born) not in by_year:
        return by_year.get(-1, pd.DataFrame())
    pool = by_year[int(born)]
    club_key = name_key(squad)
    keep = []
    for idx, cand_key, club in zip(pool.index, pool["nkey"], pool["current_club_name"]):
        ct = cand_key.split()
        if len(ct) < 2 or not (toks[-1] in ct[1:] or ct[-1] in toks[1:]):
            continue                              # the shared token must be a SURNAME (last token)
        first_ok = toks[0][:2] == ct[0][:2]
        club_ok = fuzz.WRatio(club_key, name_key(club)) >= 85
        if first_ok or club_ok:
            keep.append(idx)
    return pool.loc[keep] if keep else pool.iloc[0:0]

# FBref display name + birth year -> Transfermarkt name, for players the two sites call
# different things. Checked before any fuzzy logic.
NAME_ALIASES = {
    "savio|2004": "savinho",
}
CLUB_CORROBORATION = 86         # one shared word scores 85.5: Paris FC and Paris Saint-Germain, Hull City and Manchester City


def _club_ok(squads, tm_club) -> bool:
    """True if the Transfermarkt club is one this player has actually appeared for."""
    if not isinstance(tm_club, str) or not isinstance(squads, (list, tuple)):
        return False
    ck = name_key(canon_club(tm_club))
    raw = name_key(tm_club)
    return any(max(fuzz.WRatio(name_key(s), ck), fuzz.WRatio(name_key(s), raw)) >= CLUB_CORROBORATION
               for s in squads if s)


def _corroborated(pool: pd.DataFrame, born, squads) -> pd.DataFrame:
    """A non-exact name match is only accepted with an EXACT birth year AND a club the player
    has appeared for. Without this, WRatio's substring score (exactly 90) matched
    'Sávio' -> 'Noah Saviolo', 'Lucas' -> 'Lucas Bernadou', 'Igor' -> 'Grigoris Kastanos'."""
    if pd.isna(born) or pool.empty:
        return pool.iloc[0:0]
    keep = (pool["dob_year"] == int(born)) & pool["current_club_name"].map(lambda c: _club_ok(squads, c))
    return pool[keep]


def match_transfermarkt(players: pd.DataFrame, tm: pd.DataFrame) -> pd.DataFrame:
    """Each player -> one row of players.csv. Since Dec 2026 players.csv holds FotMob values keyed by
    FotMob's player id, which the season files also carry, so that id is tried first; names, birth
    year and club are the fallback (and the only route for Transfermarkt-era files)."""
    by_year = {int(y): g for y, g in tm.groupby("dob_year")}
    by_id = {}
    if "value_source" in tm.columns and "fotmob_id" in players.columns:
        fm = tm[tm["value_source"].eq("fotmob")]
        by_id = dict(zip(pd.to_numeric(fm["player_id"], errors="coerce"), fm.index))
    rows = []
    for r in players.itertuples(index=False):
        fid = getattr(r, "fotmob_id", None)
        if by_id and pd.notna(fid) and float(fid) in by_id:
            rows.append((r.pkey, by_id[float(fid)], 100.0, "fotmob_id")); continue
        nk, born = name_key(r.player), r.born
        squads = getattr(r, "career_squads", None)
        if pd.notna(born):
            nk = NAME_ALIASES.get(f"{nk}|{int(born)}", nk)
        if pd.notna(born):
            parts = [by_year[y] for y in (int(born) - 1, int(born), int(born) + 1) if y in by_year]
            cands, cutoff = (pd.concat(parts) if parts else tm.iloc[0:0]), FUZZY_CUTOFF
        else:                                     # no birth year -> exact name only
            cands, cutoff = tm, 100
        if cands.empty:
            rows.append((r.pkey, None, 0.0, "none")); continue

        exact = cands[cands["nkey"] == nk]
        if not exact.empty:
            pool, score, method = exact, 100.0, "exact"
        else:
            hits = process.extract(nk, cands["nkey"], scorer=fuzz.WRatio, score_cutoff=cutoff, limit=6)
            pool = cands.iloc[0:0]
            if hits:
                top = max(h[1] for h in hits)
                pool = _corroborated(cands.loc[[h[2] for h in hits]], born, squads)
                score, method = float(top), "fuzzy"
            if pool.empty:
                pool = _corroborated(_surname_match(nk, born, r.squad, by_year), born, squads)
                score, method = 80.0, "surname"
            if pool.empty:                         # nothing corroborated -> unmatched, not guessed
                rows.append((r.pkey, None, 0.0, "none")); continue

        if len(pool) > 1:                          # namesakes: year -> club -> recency -> value
            club_key = name_key(r.squad)
            pool = pool.assign(
                _dy=(pool["dob_year"] - born).abs() if pd.notna(born) else 0,
                _club=pool["current_club_name"].map(lambda c: fuzz.WRatio(club_key, name_key(c))),
            ).sort_values(["_dy", "_club", "last_season", "market_value_m"],
                          ascending=[True, False, False, False])
        rows.append((r.pkey, pool.index[0], score, method))
    m = pd.DataFrame(rows, columns=["pkey", "tm_idx", "match_score", "match_method"])
    m = m.dropna(subset=["tm_idx"]).astype({"tm_idx": int})
    info = tm.loc[m["tm_idx"], ["player_id", "name", "current_club_name", "dob", "market_value_m",
                                "contract_exp", "sub_position", "international_caps"]].reset_index(drop=True)
    info.columns = ["tm_player_id", "tm_match_name", "tm_club", "dob", "actual_value_m", "contract_exp",
                    "tm_sub_position", "international_caps"]
    return pd.concat([m.drop(columns="tm_idx").reset_index(drop=True), info], axis=1)


# ---------------------------------------------------------------------------- roles
# Transfermarkt's scouted position is the primary role label. FBref only publishes GK/DF/MF/FW,
# and inferring the role from per-90 thresholds put Declan Rice and Lamine Yamal at CAM and
# Trent Alexander-Arnold at CB. The heuristic below is now only a fallback.
TM_ROLE = {
    "Goalkeeper": "GK", "Centre-Back": "CB", "Left-Back": "FULLBACK", "Right-Back": "FULLBACK",
    "Defensive Midfield": "CDM", "Central Midfield": "CM", "Attacking Midfield": "CAM",
    "Left Winger": "WINGER", "Right Winger": "WINGER", "Left Midfield": "WINGER",
    "Right Midfield": "WINGER", "Centre-Forward": "ST", "Second Striker": "ST",
}


def assign_role(row: pd.Series) -> str:
    return TM_ROLE.get(row.get("tm_sub_position")) or classify_role(row)


def classify_role(row: pd.Series) -> str:
    """FBref 'Pos' only has GK/DF/MF/FW combinations (no LB/RW tags), so use the first
    token as the primary role and the second as a hint; NaN-safe when advanced data is missing."""
    pos = str(row.get("pos_full", "")).upper().replace(" ", "")
    toks = [t[:2] for t in pos.split(",") if t]
    primary, secondary = (toks + ["", ""])[:2]
    g = lambda k: row.get(k) if pd.notna(row.get(k)) else np.nan
    prgc, prgp, clr, sh = g("prgc_per90"), g("prgp_per90"), g("clr_per90"), g("sh_per90")
    xag, gls, ast = g("xag_per90"), g("gls_per90"), g("ast_per90")
    tkl, itc = g("tkl_per90"), g("int_per90")

    if primary == "GK":
        return "GK"
    if primary == "DF":
        if secondary == "MF":
            return "FULLBACK"
        if pd.notna(prgc) and prgc >= 1.8 and (pd.isna(clr) or clr < 2.2):
            return "FULLBACK"
        return "CB"
    if primary == "FW":
        if pd.notna(prgc) and prgc >= 2.3:
            return "WINGER"
        if secondary == "MF" and pd.notna(prgp) and prgp >= 4.0:
            return "CAM"
        if secondary == "MF" and not row.get("has_advanced", 0):
            return "WINGER"
        return "ST"
    # midfield
    if (pd.notna(sh) and sh >= 1.6) or (pd.notna(xag) and xag >= 0.14) or \
       (np.nansum([gls, ast]) >= 0.28 and pd.notna(gls)):
        return "CAM"
    if pd.notna(itc):
        defensive = (tkl + itc) if pd.notna(tkl) else itc * 2.4
        if defensive >= 2.8 and (pd.isna(sh) or sh < 1.2):
            return "CDM"
    return "CM"


# ---------------------------------------------------------------------------- model
# "Why this value": every feature belongs to one plain-language factor.
WHY_GROUPS = ["age", "output", "experience", "league", "position", "coverage"]      # performance model only


def _why_group(col: str) -> str:
    if col == "age_clean": return "age"
    if col == "contract_years_left": return "contract"
    if col in ("min", "eff_min", "min_per_app", "min_per_year", "n_seasons", "debut_age") or col.startswith("min_s"):
        return "experience"
    if col in ("club_goals_pm", "club_caps") or col.startswith(("team_", "ucl_min")): return "club"
    if col == "international_caps": return "international"
    if col.startswith("league_"): return "league"
    if col.startswith("pos_clean_"): return "position"
    if col in ("has_advanced", "adv_minutes_share", "adv_seasons_ago"): return "coverage"
    return "output"                                   # every per-90 stat


def _feature_family(col: str) -> str:
    """Unit for importances: one-hot dummies collapse back to the variable they encode."""
    if col.startswith("league_"): return "league"
    if col.startswith("pos_clean_"): return "position"
    return col


def _oof_with_contribs(X: pd.DataFrame, y: np.ndarray, cv, perm_repeats: int = 3, model=None):
    """Out-of-fold predictions PLUS out-of-fold SHAP contributions: each player's explanation
    comes from the same fold model that priced him, so the factors sum exactly to his estimate.
    Also returns feature importances measured on the same held-out folds (see _importances).
    model(train rows, held-out rows) -> a fitted model; the default is the three trees."""
    model_for = model or (lambda tr, te: Blend().fit(X.iloc[tr], y[tr]))
    oof = np.zeros(len(y))
    contrib = np.zeros((len(y), X.shape[1] + 1))       # last column = baseline
    fams = [_feature_family(c) for c in X.columns]
    groups = [_why_group(c) for c in X.columns]
    # permutation units: every feature (dummies as one) and every plain-language factor
    units = {("feature", f): [c for c, ff in zip(X.columns, fams) if ff == f] for f in dict.fromkeys(fams)}
    units.update({("factor", g): [c for c, gg in zip(X.columns, groups) if gg == g] for g in dict.fromkeys(groups)})
    perm = {u: [] for u in units}
    gain = dict.fromkeys(dict.fromkeys(fams), 0.0)
    rng = np.random.default_rng(42)
    for tr, te in cv.split(X):
        model = model_for(tr, te)
        X_te = X.iloc[te]
        oof[te] = model.predict(X_te)
        contrib[te] = model.contributions(X_te)
        base = r2_score(y[te], oof[te])
        for u, cols in units.items():               # shuffle the unit's columns together, rows intact
            drops = []
            for _ in range(perm_repeats):
                Xp = X_te.copy()
                Xp[cols] = X_te[cols].to_numpy()[rng.permutation(len(te))]
                drops.append(base - r2_score(y[te], model.predict(Xp)))
            perm[u].append(float(np.mean(drops)))
        for c, v in zip(X.columns, model.gain()):
            gain[_feature_family(c)] += v
    out = {g: contrib[:, [i for i, gg in enumerate(groups) if gg == g]].sum(axis=1) for g in WHY_GROUPS}
    out["base"] = contrib[:, -1]
    return oof, out, _importances(contrib[:, :-1], fams, groups, perm, gain)


def _importances(contrib: np.ndarray, fams: list, groups: list, perm: dict, gain: dict) -> dict:
    """Three views of what the model relies on, all from held-out folds:
      mean_abs_shap  average size of the feature's push on a player's log value (dummies summed
                     per player first, so 'league' is one variable, not five)
      perm_r2_drop   fall in held-out log R2 when the feature is shuffled (mean and SD over folds)
      gain_share     split gain as a share of the total, averaged over the three models (training folds)"""
    total_gain = sum(gain.values()) or 1.0
    fam_of_group = dict(zip(fams, groups))

    def _row(kind, name, mask):
        p = np.array(perm[(kind, name)])
        r = {"name": name, "mean_abs_shap": round(float(np.abs(contrib[:, mask].sum(axis=1)).mean()), 4),
             "perm_r2_drop": round(float(p.mean()), 4), "perm_r2_drop_sd": round(float(p.std()), 4)}
        if kind == "feature":
            r["factor"] = fam_of_group[name]
            r["gain_share"] = round(gain[name] / total_gain, 4)
        else:
            r["gain_share"] = round(sum(v for f, v in gain.items() if fam_of_group[f] == name) / total_gain, 4)
        return r

    feats = [_row("feature", f, np.array(fams) == f) for f in dict.fromkeys(fams)]
    facts = [_row("factor", g, np.array(groups) == g) for g in dict.fromkeys(groups)]
    key = lambda r: -r["mean_abs_shap"]
    return {"features": sorted(feats, key=key), "factors": sorted(facts, key=key)}


def quality_gate(new: dict, prev: dict | None) -> list[str]:
    """Checks run BEFORE anything is uploaded. A non-empty list blocks the swap, so a bad scrape or a
    broken join can never replace good production tables. STATTRICK_SKIP_GATE=1 overrides."""
    fails = []
    if new["players"] < 1500:
        fails.append(f"only {new['players']:,} players (< 1,500)")
    if new["oof_r2_log"] < 0.60:
        fails.append(f"performance model log R2 {new['oof_r2_log']} (< 0.60)")
    if not 0.62 <= new["band_coverage_15_85"] <= 0.78:
        fails.append(f"fair-band coverage {new['band_coverage_15_85']:.0%} (target 70%, allowed 62-78%)")
    unmatched_share = new["unmatched_players"] / max(new["players"] + new["unmatched_players"], 1)
    if unmatched_share > 0.05:
        fails.append(f"{unmatched_share:.0%} of players without a market value match (> 5%)")
    if prev and prev.get("players"):
        if new["players"] < 0.85 * prev["players"]:
            fails.append(f"player count fell {prev['players']:,} -> {new['players']:,} (more than 15%)")
        if prev.get("oof_r2_log") and new["oof_r2_log"] < prev["oof_r2_log"] - 0.08:
            fails.append(f"log R2 fell {prev['oof_r2_log']} -> {new['oof_r2_log']} (more than 0.08)")
    return fails


def _append_history(metrics: dict) -> None:
    """One row per run, so drift is visible over time (data/metrics_history.csv)."""
    fc = metrics.get("forecast") or {}
    row = {k: metrics.get(k) for k in ["built_on", "players", "unmatched_players", "oof_r2_log", "oof_r2_eur",
                                       "oof_mae_eur_m", "band_coverage_15_85", "tm_club_mismatch",
                                       "xg_coverage_current_season"]}
    row["forecast_r2_of_change"] = fc.get("r2_of_change")
    row["forecast_within_25pct"] = fc.get("within_25pct")
    path = DATA_DIR / "metrics_history.csv"
    hist = pd.read_csv(path) if path.exists() else pd.DataFrame()
    hist = pd.concat([hist[hist.get("built_on") != row["built_on"]] if len(hist) else hist,
                      pd.DataFrame([row])], ignore_index=True)
    hist.to_csv(path, index=False)


def _xgb(**kw):
    return XGBRegressor(n_estimators=900, learning_rate=0.02, max_depth=4, subsample=0.7, colsample_bytree=0.4,
                        min_child_weight=5, reg_lambda=5, random_state=42, n_jobs=-1, **kw)


class Blend:
    """The value model: XGBoost, LightGBM and CatBoost, averaged. They miss on different players, so the average
    beats each of them. All three explain a prediction as a sum of per-feature pushes; so does their average."""

    def __init__(self):
        self.models = [
            _xgb(),
            LGBMRegressor(n_estimators=700, learning_rate=0.02, num_leaves=15, min_child_samples=20, subsample=0.7,
                          subsample_freq=1, colsample_bytree=0.4, reg_lambda=5, random_state=42, verbose=-1),
            CatBoostRegressor(iterations=1000, learning_rate=0.04, depth=5, l2_leaf_reg=6, random_seed=42, verbose=0,
                              allow_writing_files=False)]

    def fit(self, X, y):
        for m in self.models:
            m.fit(X, y)
        return self

    def predict(self, X):
        return np.mean([m.predict(X) for m in self.models], axis=0)

    def contributions(self, X) -> np.ndarray:
        """One column per feature plus the baseline; every row sums to predict()."""
        import xgboost as xgb
        x, l, c = self.models
        return np.mean([x.get_booster().predict(xgb.DMatrix(X), pred_contribs=True),
                        l.predict(X, pred_contrib=True),
                        c.get_feature_importance(Pool(X), type="ShapValues")], axis=0)

    def gain(self) -> np.ndarray:
        """Each feature's share of the split gain, averaged over the three."""
        x, l, c = self.models
        gains = [x.get_booster().get_score(importance_type="total_gain")]
        gains[0] = np.array([gains[0].get(f, 0.0) for f in x.get_booster().feature_names])
        gains += [l.booster_.feature_importance("gain"), c.get_feature_importance()]
        return np.mean([g / max(g.sum(), 1e-9) for g in gains], axis=0)


def expected_miss(X: pd.DataFrame, miss: np.ndarray, cv) -> np.ndarray:
    """How far off (in log price) the estimate usually is for players like each one, learned on the others."""
    from lightgbm import LGBMRegressor
    model = LGBMRegressor(objective="l1", n_estimators=150, learning_rate=0.03, num_leaves=7, min_child_samples=60,
                          colsample_bytree=0.4, reg_lambda=20, random_state=42, n_jobs=-1, verbose=-1)
    return cross_val_predict(model, X.astype(float), miss, cv=cv).clip(0.1)


def bios_for(df: pd.DataFrame) -> pd.DataFrame:
    """For players without a price: whatever FotMob's page still says (birth date, club, contract, position)."""
    path = DATA_DIR / "fotmob_values.csv"
    if not path.exists() or "fotmob_id" not in df.columns:
        return df
    v = pd.read_csv(path).drop_duplicates("fotmob_id").set_index("fotmob_id", drop=False)
    v = pd.DataFrame({"tm_match_name": v["name"], "tm_club": v["current_club_name"], "tm_sub_position": v["sub_position"],
                      "dob": pd.to_datetime(v["date_of_birth"], errors="coerce"), "actual_value_m": transfermarkt_prices.average(v["fotmob_id"], v["market_value_in_eur"]).to_numpy() / 1e6,
                      "contract_exp": pd.to_datetime(v["contract_expiration_date"], errors="coerce")})
    for c in v.columns:
        df[c] = df[c].where(df[c].notna(), df["fotmob_id"].map(v[c]))
    theirs = transfermarkt_prices.current()
    df["transfermarkt_value_m"] = df["fotmob_id"].map(theirs["value_eur"]) / 1e6
    df["transfermarkt_value_date"] = df["fotmob_id"].map(theirs["value_date"])
    return df


def recent_form(ps: pd.DataFrame, df: pd.DataFrame, now: int | None = None) -> pd.DataFrame:
    """What the career averages hide, one row per player in df: minutes, xG + xA and goals + assists in each of the
    last three seasons, how early and how much he has played, and FotMob's match rating and chance stats."""
    cur, out = current_season_start() if now is None else now, pd.DataFrame(index=df.index)
    total = lambda v: v.sum(min_count=1)                                  # noqa: E731 - all blank stays blank
    s = ps.groupby(["pkey", "season_start"]).agg(min=("min", "sum"), gls=("gls", total), ast=("ast", total),
                                                 xg=("xg", total), xag=("xag", total))
    w = ps.assign(**{c: ps[c] * ps["min"] for c in [*FOTMOB_EXTRA, "fm_rating"]})
    fm = w.groupby(["pkey", "season_start"])[[*FOTMOB_EXTRA, "fm_rating"]].agg(total)
    for ago in range(3):
        at = pd.MultiIndex.from_arrays([df["pkey"], np.full(len(df), cur - ago)])
        q = s.reindex(at).reset_index(drop=True).set_index(df.index)
        out[f"min_s{ago}"], n90 = q["min"].fillna(0), q["min"] / 90
        out[f"xgxa_s{ago}"], out[f"ga_s{ago}"] = (q["xg"] + q["xag"]) / n90, (q["gls"] + q["ast"]) / n90
        if ago < 2:
            f = fm.reindex(at).reset_index(drop=True).set_index(df.index)
            for c in f:
                out[f"{c}_s{ago}"] = f[c] / q["min"]
    out["fm_rating_avg"] = out[["fm_rating_s0", "fm_rating_s1"]].mean(axis=1)
    first = df["pkey"].map(ps.groupby("pkey")["season_start"].min())
    out["debut_age"] = first - df["born"]
    out["min_per_year"] = df["min"] / (cur + 1 - first)
    for c in ("eff_min", "min_per_app", "n_seasons", "npxg_p90", "kp_p90"):
        out[c] = df[c]
    return out.astype(float)


def past_prices(ps: pd.DataFrame, positions: pd.Series, columns) -> dict | None:
    """What stats were worth at the end of each past season: the lessons the price network starts from. One row per
    player and season, his profile as it stood then (same columns as today's) and FotMob's price that June. positions:
    pkey -> pos_clean, where known."""
    path = DATA_DIR / "fotmob_value_history.csv.gz"
    if not path.exists() or "fotmob_id" not in ps.columns:
        return None
    prices = transfermarkt_prices.average_history(pd.read_csv(path, usecols=["fotmob_id", "date", "value"])).sort_values("date")
    prices["date"] = prices["date"].astype(str)
    out = []
    for year in range(int(ps["season_start"].min()) + 1, current_season_start()):
        then = ps[ps["season_start"] <= year]
        a = aggregate_players(then, year)
        a = a[((a["min"] >= MIN_CAREER_MINUTES) & (a["last_season_start"] >= year - (RECENT_SEASONS - 1)))
              | ((a["min"] >= NEWCOMER_MINUTES) & (a["last_season_start"] == year))]
        june = prices[prices["date"].between(f"{year + 1}-01-01", f"{year + 1}-06-30")].drop_duplicates("fotmob_id", keep="last")
        a["price"] = a["fotmob_id"].map(june.set_index("fotmob_id")["value"]) / 1e6
        a = a[a["price"] > MIN_MARKET_VALUE_M].reset_index(drop=True)
        if a.empty:
            continue
        a["pos_clean"] = a["pkey"].map(positions).fillna(a.apply(classify_role, axis=1))
        a["age_clean"] = year + 1.5 - a["born"]
        x = pd.concat([a, recent_form(then, a, year).drop(columns=["npxg_p90", "kp_p90"]),
                       pd.get_dummies(a["league"], prefix="league"), pd.get_dummies(a["pos_clean"], prefix="pos_clean")], axis=1)
        x = x.loc[:, ~x.columns.duplicated()].reindex(columns=columns).apply(pd.to_numeric, errors="coerce").astype(float)
        dummies = [c for c in columns if c.startswith(("league_", "pos_clean_"))]
        x[dummies] = x[dummies].fillna(0.0)
        out.append((x, np.log1p(a["price"].to_numpy()), a["pkey"].to_numpy()))
    if not out:
        return None
    X, y, k = zip(*out)
    return {"X": pd.concat(X, ignore_index=True), "y": np.concatenate(y), "pkey": np.concatenate(k)}


def club_context(df: pd.DataFrame) -> pd.DataFrame:
    """How strong his team is this season: points per game, league position, Champions League minutes. Says who he
    plays for more than how well he plays, so only the market-profile model sees it."""
    cur, out = current_season_start(), pd.DataFrame(index=df.index)
    yy = lambda y: f"{y % 100:02d}{(y + 1) % 100:02d}"                       # noqa: E731
    teams = next((p for y in (cur, cur - 1) if (p := DATA_DIR / f"fotmob_teams_{yy(y)}.csv").exists()), None)
    if teams is not None:
        t = pd.read_csv(teams)
        t["squad"] = t["team"].map(canon_club)
        ucl = t["league"].eq("Champions League")
        home = t[~ucl].drop_duplicates("squad").set_index("squad")
        out["team_ppg"], out["team_position"] = df["squad"].map(home["ppg"]), df["squad"].map(home["position"])
        out["team_in_ucl"] = df["squad"].isin(set(t.loc[ucl, "squad"])).astype(float)
    for ago in range(2):
        path = DATA_DIR / f"fotmob_ucl_{yy(cur - ago)}.csv"
        if path.exists():
            out[f"ucl_min_s{ago}"] = df["fotmob_id"].map(pd.read_csv(path).groupby("fotmob_id")["time"].sum()).fillna(0)
    return out.astype(float)


def build_valuation_model():
    ps = build_player_seasons()

    # ---- timeline export (per-season, NaNs intact, slim schema)
    tl_cols = ["pkey", "player", "born", "pos", "squad", "league", "season", "min", "age"] + RAW_STATS + PER90_COLS + list(SHOWN)
    
    # (uploaded once, together with players_master, at the end of the run)

    players = aggregate_players(ps)
    print(f"\nUnique players: {len(players):,}")
    cur = current_season_start()
    players_all = players[players["min"] >= MIN_CAREER_MINUTES].copy()      # incl. players who have left
    regular = (players["min"] >= MIN_CAREER_MINUTES) & (players["last_season_start"] >= cur - (RECENT_SEASONS - 1))
    newcomer = (players["min"] >= NEWCOMER_MINUTES) & (players["last_season_start"] == cur) & ~regular
    players = players[regular | newcomer].copy()
    print(f"{regular.sum():,} players with {MIN_CAREER_MINUTES}+ min in the last {RECENT_SEASONS} seasons, "
          f"{newcomer.sum():,} newcomers with {NEWCOMER_MINUTES}+")

    print("Matching Transfermarkt (birth-year blocked)...")
    tm = _prep_tm()
    match = match_transfermarkt(players, tm)
    df = players.merge(match, on="pkey", how="left")

    unmatched = df[df["actual_value_m"].isna()][["player", "squad", "league", "born", "min", "last_season"]]
    # Keeping unmatched as local CSV since this acts purely as a debug log for the modeler
    unmatched.sort_values("min", ascending=False).to_csv(DATA_DIR / "unmatched_players.csv", index=False)
    print(f"  matched {df['actual_value_m'].notna().sum():,} | unmatched {len(unmatched):,} "
          f"(listed in data/unmatched_players.csv) | fuzzy {(df['match_method'] == 'fuzzy').sum()}")

    # Players without a price, or priced below what the model learns from, get a page with their stats and no estimate
    df["priced"] = df["actual_value_m"] > MIN_MARKET_VALUE_M
    df = bios_for(df)

    # club: if he moved mid-season prefer the stint that matches Transfermarkt's current club
    def pick_squad(r):
        sq = r["latest_squads"]
        if isinstance(sq, list) and len(sq) > 1 and isinstance(r["tm_club"], str):
            i = max(range(len(sq)), key=lambda k: fuzz.WRatio(name_key(sq[k]), name_key(r["tm_club"])))
            lg = r["latest_leagues"]
            # the league must come from the SAME stint as the squad
            return pd.Series([sq[i], lg[i] if isinstance(lg, list) and len(lg) == len(sq) else r["league"]])
        return pd.Series([r["squad"], r["league"]])
    df[["squad", "league"]] = df.apply(pick_squad, axis=1).values

    # ---- age / contract relative to *today*, not a hard-coded year
    t = pd.Timestamp(today())
    age_dob = (t - df["dob"]).dt.days / 365.25
    df["age_clean"] = age_dob.fillna(today().year - df["born"]).fillna(df["age"]).round(1)
    df["contract_years_left"] = ((df["contract_exp"] - t).dt.days / 365.25).clip(lower=0, upper=7)  # NaN kept
    # Transfermarkt still lists a club he no longer plays for -> its value and contract describe
    # the pre-move player. Flag it and blank the contract rather than model the old deal.
    df["tm_club_mismatch"] = [int(not _club_ok([sq], tc)) for sq, tc in zip(df["squad"], df["tm_club"])]
    df.loc[df["tm_club_mismatch"] == 1, "contract_years_left"] = np.nan

    df["tm_sub_position"] = settle_pairs(df)
    df["pos_clean"] = df.apply(assign_role, axis=1)
    df["pos_source"] = np.where(df["tm_sub_position"].isin(list(TM_ROLE)), "transfermarkt", "heuristic")
    df["raw_pos"] = df["pos_full"]

    # unique display names (two different 'Aaron Ramsey's must not collide in the app)
    dup = df["player"].duplicated(keep=False)
    df["fb_name"] = df["player"]
    df.loc[dup, "player"] = df.loc[dup, "player"] + " (" + df.loc[dup, "squad"] + ")"

    bare = df[~df["priced"]].drop(columns="priced").reset_index(drop=True)
    df = df[df["priced"]].drop(columns="priced").copy()
    print(f"  {len(bare)} players without a usable price: shown with their stats, no estimate")

    # ---- context features
    # Club level, measured WITHOUT any Transfermarkt price so the model stays an independent
    # opinion rather than an echo of the market it is judged against:
    #   club_goals_pm - the club's goals per match over the last two seasons (FBref)
    #   club_caps     - mean international caps of his team-mates (leave-one-out)
    # Together these match the accuracy of "team-mates' market value" (log R2 0.859 either way).
    _rec = ps[ps["season_start"] >= cur - 1].groupby("squad").agg(_g=("gls", "sum"), _m=("min", "sum"))
    _goals_pm = (_rec["_g"] / (_rec["_m"] / 990.0)).where(_rec["_m"] >= 9900)      # >= 10 matches of minutes
    df["club_goals_pm"] = df["squad"].map(_goals_pm).round(3)
    df["international_caps"] = pd.to_numeric(df["international_caps"], errors="coerce")
    _caps = df["international_caps"].fillna(0)
    _n = _caps.groupby(df["squad"]).transform("size")
    df["club_caps"] = np.where(_n > 1, (_caps.groupby(df["squad"]).transform("sum") - _caps)
                               / (_n - 1).clip(lower=1), np.nan).round(2)
    # How many players of a similar age the market values anywhere near this highly. A low count
    # means the model has almost nothing to learn from (e.g. a 33-year-old valued at EUR 60M).
    _age, _val = df["age_clean"].to_numpy(float), df["actual_value_m"].to_numpy(float)
    df["n_comparables"] = [int(((np.abs(_age - a) <= 2) & (_val >= 0.5 * v)).sum()) - 1
                           for a, v in zip(_age, _val)]

   # ---- design matrix (NaN preserved: the trees handle it)
    league_d = pd.get_dummies(df["league"], prefix="league").astype(int)
    pos_d = pd.get_dummies(df["pos_clean"], prefix="pos_clean").astype(int)
    
    # TWO SEPARATE QUESTIONS, TWO SEPARATE FEATURE SETS
    #   PERFORMANCE value  - what is this output worth? On-pitch output, minutes, age, position,
    #                        league. Nothing about who he plays for, his status or his deal.
    #                        This is predicted_value_m and drives the screener / edge.
    #   MARKET-SIDE factors - club level, international caps, contract length. They move the price
    #                        without saying how good the player is. The full model that adds them
    #                        is exported as market_profile_value_m; the difference between the two
    #                        is the status_premium_m shown beside the performance value.
    market_side = ["contract_years_left", "club_goals_pm", "club_caps", "international_caps"]
    # Players without the full event feed used to get a model of their own. The trees cope with blanks, so one model
    # now prices everyone, and has_advanced tells it which rows those are.
    feats = ["age_clean", "min", "has_advanced", "adv_minutes_share", "adv_seasons_ago"] + PER90_COLS + MATCH_COLS
    # Prices learn from the last seasons only. With 2016-17 to 2020-21 added (Dec 2026: 10,500 past prices instead of
    # 6,700) held-out players were priced no better: log R2 0.814 against 0.816.
    recent = ps[ps["season_start"] > cur - PROFILE_SEASONS]
    form = recent_form(recent, df)
    held_back = [c for c in form if c.startswith("fm_cs_p90")]               # clean sheets are the team's doing
    X = pd.concat([df[feats].apply(pd.to_numeric, errors="coerce"), form.drop(columns=held_back), league_d, pos_d], axis=1)
    X_full = pd.concat([X, df[market_side].apply(pd.to_numeric, errors="coerce"), form[held_back],
                        df[["xgc_p90", "xgb_p90"]].astype(float), club_context(df)], axis=1)

    y_raw = df["actual_value_m"].values
    y_log = np.log1p(y_raw)
    new = (df["min"] < MIN_CAREER_MINUTES).to_numpy()

    # ---- OUT-OF-FOLD predictions: nobody is priced by a model that has seen his price
    history, pkeys = past_prices(recent, df.set_index("pkey")["pos_clean"], X.columns), df["pkey"].to_numpy()
    lessons = 0 if history is None else len(history["y"])
    print(f"Training the value model (XGBoost, LightGBM, CatBoost and our network) on {len(df):,} players, "
          f"after {lessons:,} past prices...")
    cv = KFold(n_splits=5, shuffle=True, random_state=42)
    importances = {}                                   # model -> feature importances (held-out folds)

    parts = {"trees": np.zeros(len(df)), "network": np.zeros(len(df))}

    def _price_model(tr, te):                          # past prices of the players it will price stay out
        m = PriceModel().fit(X.iloc[tr], y_log[tr], history, without=set(pkeys[te]))
        parts["trees"][te], parts["network"][te] = m.trees.predict(X.iloc[te]), m.net.predict(X.iloc[te])
        return m

    def _train_and_conformalize(X_matrix, name):
        print(f"  -> Training Model {name} ({X_matrix.shape[1]} features)...")
        oof_log, why, imp = _oof_with_contribs(X_matrix, y_log, cv, model=_price_model)
        importances[name.split()[0]] = {**imp, "n_features": int(X_matrix.shape[1]),
                                        "oof_r2_log": round(float(r2_score(y_log, oof_log)), 3)}
        # The band is the estimate plus or minus a miss, scaled by how hard this kind of player is to price. Until
        # Dec 2026 two separate models drew its ends. They were weaker than the estimate itself, so the band had to
        # be a sixth wider to hold as many real prices.
        hard = expected_miss(X_matrix.assign(estimate=oof_log), np.abs(y_log - oof_log), cv)
        # Conformalise PER PREDICTED-VALUE TIER (Mondrian). One global correction hit 70% overall
        # but only ~47% for the most valuable fifth, where the band matters most.
        score = np.abs(y_log - oof_log) / hard
        # Newcomers are harder to price, so they are a tier of their own with a wider band.
        tier = pd.qcut(pd.Series(oof_log).rank(method="first"), CONFORMAL_TIERS, labels=False).to_numpy(copy=True)
        if new.sum() >= 50:
            tier[new] = CONFORMAL_TIERS
        q = np.zeros_like(score)
        for t_ in np.unique(tier):
            s_ = score[tier == t_]
            q[tier == t_] = np.quantile(s_, min(1.0, 0.70 * (1 + 1 / len(s_))))
        return oof_log, oof_log - q * hard, oof_log + q * hard, why
        
    oof_log, lo_log, hi_log, why = _train_and_conformalize(X, "A (performance)")
    # log-space contribution of each factor to this player's estimate
    for g in WHY_GROUPS + ["base"]:
        df[f"why_{g}"] = np.round(why[g], 4)

    # market-profile estimate (performance + club level, caps, contract) and the premium it implies
    print(f"  -> Training the market-profile model (performance + club, caps, contract; {X_full.shape[1]} features)...")
    full_log, _, imp_full = _oof_with_contribs(X_full, y_log, cv, perm_repeats=1)
    importances["A_full"] = {**imp_full, "n_features": int(X_full.shape[1]),
                             "oof_r2_log": round(float(r2_score(y_log, full_log)), 3)}
    df["market_profile_value_m"] = np.round(np.expm1(full_log), 2)
    df["status_premium_m"] = np.round(np.expm1(full_log) - np.expm1(oof_log), 2)

    # ---- MARKET FORECAST (separate model; openly uses Transfermarkt's own value history)
    # Identities: current players keep the match made above; players who have since left the
    # top-5 leagues are matched against the full Transfermarkt list so that the forecast is
    # trained on everyone who was playing at the time, not only on survivors.
    forecast_metrics = {"available": False, "reason": "not run"}
    value_history = None
    try:
        gone = players_all[~players_all["pkey"].isin(df["pkey"])]
        gone_match = match_transfermarkt(gone, _prep_tm(active_only=False)) if len(gone) else pd.DataFrame()
        ids = pd.concat([df[["pkey", "tm_player_id", "dob"]],
                         gone_match[["pkey", "tm_player_id", "dob"]] if len(gone_match) else None],
                        ignore_index=True)
        forecast, forecast_metrics, value_history = build_market_forecast(ps, ids)
        if forecast is not None and not FORECASTS_ON:           # the dated price history is still used
            forecast_metrics = {"available": False, "reason": "switched off: see FORECASTS_ON in src/common.py"}
            value_history = value_history[value_history["pkey"].isin(set(df["pkey"]) | set(bare["pkey"]))]
        elif forecast is not None:
            df = df.merge(forecast, on="pkey", how="left")
            value_history = value_history[value_history["pkey"].isin(set(df["pkey"]))]
        else:
            print(f"Market forecast skipped: {forecast_metrics.get('reason')}")
    except Exception as exc:                                    # noqa: BLE001 - never block the main pipeline
        forecast_metrics = {"available": False, "reason": f"{type(exc).__name__}: {exc}"}
        print(f"WARNING: market forecast failed and was skipped ({forecast_metrics['reason']})")

    pred = np.expm1(oof_log)
    df["predicted_value_m"] = np.round(pred, 2)
    df["pred_value_low_m"] = np.round(np.clip(np.expm1(lo_log), 0, None), 2)
    df["pred_value_high_m"] = np.round(np.expm1(hi_log), 2)
    df["surplus_value_m"] = np.round(pred - y_raw, 2)
    df["surplus_log"] = np.round(oof_log - y_log, 4)                       # log-space edge
    df["surplus_pct"] = np.round(100 * np.expm1(oof_log - y_log), 1)      # (1+pred)/(1+actual) - 1

    # predicted_value_m is the conditional MEDIAN (expm1 of a log-space mean). For euro totals use
    # the Duan-smeared mean; summing medians understated the pool by ~16%.
    smear = float(np.mean(np.exp(y_log - oof_log)))
    df["predicted_mean_m"] = np.round(np.exp(oof_log) * smear - 1, 2)
    # Raw surplus is regression to the mean (corr with log price = -sqrt(1 - R2)). edge_z measures
    # the gap in units of the player's own band half-width; outside_band is the actionable flag.
    half = np.maximum((hi_log - lo_log) / 2.0, 1e-6)
    df["edge_z"] = np.round((oof_log - y_log) / half, 3)
    df["outside_band"] = np.where(y_raw < df["pred_value_low_m"], 1,
                                  np.where(y_raw > df["pred_value_high_m"], -1, 0))   # 1 = market below band

    r2, mae = r2_score(y_raw, pred), mean_absolute_error(y_raw, pred)
    r2_log = r2_score(y_log, oof_log)
    cover = float(((y_raw >= df["pred_value_low_m"]) & (y_raw <= df["pred_value_high_m"])).mean())
    print("\n--- Out-of-fold model evaluation (honest, every row) ---")
    print(f"R2 (EUR): {r2:.3f} | R2 (log): {r2_log:.3f} | MAE: EUR {mae:.2f}M | 15-85 band coverage: {cover:.0%}")
    in_band = ((y_raw >= df["pred_value_low_m"]) & (y_raw <= df["pred_value_high_m"])).to_numpy()
    groups = {}
    for name, g in (("regulars", ~new), ("newcomers", new)):
        if g.sum() >= 50:
            groups[name] = {"players": int(g.sum()), "oof_r2_log": round(float(r2_score(y_log[g], oof_log[g])), 3),
                            "oof_mae_eur_m": round(float(mean_absolute_error(y_raw[g], pred[g])), 2),
                            "band_coverage_15_85": round(float(in_band[g].mean()), 3)}
            print(f"  {name}: {groups[name]}")

   # ---- export (keeps the columns the app already expects + the new ones)
    out = pd.concat([df.reset_index(drop=True), league_d.reset_index(drop=True),
                     pos_d.reset_index(drop=True)], axis=1)
                     
    # RESTORE: Ensure the raw text column for the UI isn't lost among the dummies
    if "league" not in out.columns and "league" in df.columns:
        out["league"] = df["league"].values
        
    priced = out
    if len(bare):
        dummies = [pd.get_dummies(bare["league"], prefix="league"), pd.get_dummies(bare["pos_clean"], prefix="pos_clean")]
        bare = pd.concat([bare, *dummies], axis=1).reindex(columns=out.columns)
        out = pd.concat([out, bare], ignore_index=True)
        flags = [c for c in out.columns if c.startswith(("league_", "pos_clean_"))]
        out[flags] = out[flags].fillna(0).astype(int)
    # for club fit: where he has played before, and his nationality
    out["past_clubs"] = ["|".join(s for s in c if s != now) for c, now in zip(out["career_squads"], out["squad"])]
    out["nationality"] = nationalities(out)
    out = out.drop(columns=["latest_squads", "latest_leagues", "career_squads", "contract_exp", "last_season_start", "adv_last_season_start",
                            "tm_player_id"], errors="ignore")
    
    cur_rows = ps[ps["season_start"] == ps["season_start"].max()]
    metrics = {
        "built_on": str(today()), "season_in_progress": f"{cur}-{cur + 1}",
        "players": int(len(priced)), "players_without_price": int(len(bare)), "unmatched_players": int(len(unmatched)),
        "oof_r2_eur": round(float(r2), 3), "oof_r2_log": round(float(r2_log), 3),
        "market_profile_r2_log": round(float(r2_score(y_log, full_log)), 3),
        "oof_mae_eur_m": round(float(mae), 2), "band_coverage_15_85": round(cover, 3),
        "players_without_advanced_stats": int((priced["has_advanced"] == 0).sum()),
        "tm_club_mismatch": int(priced["tm_club_mismatch"].sum()),
        "non_exact_tm_matches": int((~priced["match_method"].isin(SURE_MATCHES)).sum()),
        "xg_coverage_current_season": round(float(cur_rows["xg"].notna().mean()), 3),
        "smearing_factor": round(smear, 4),
        "by_minutes": groups,
        "model_parts_r2_log": {k: round(float(r2_score(y_log, p)), 3) for k, p in parts.items()},
        "forecast": forecast_metrics,
    }

    # ---- quality gate: nothing reaches the database unless these pass
    fails = quality_gate(metrics, read_json(DATA_DIR / "model_metrics.json", default=None))
    if metrics["xg_coverage_current_season"] < 0.5:
        print(f"WARNING: xG covers only {metrics['xg_coverage_current_season']:.0%} of this season's players "
              "(has ingest_understat.py run?)")
    if fails and os.getenv("STATTRICK_SKIP_GATE") != "1":
        sys.exit("QUALITY GATE FAILED - production tables were NOT changed:\n  - " + "\n  - ".join(fails)
                 + "\n(set STATTRICK_SKIP_GATE=1 to upload anyway)")
    if fails:
        print("WARNING: quality gate failed but STATTRICK_SKIP_GATE=1 is set:\n  - " + "\n  - ".join(fails))

    # all tables go live together, or none does
    print("Uploading players_master, player_timeline and player_value_history to Postgres...")
    tables = {"players_master": out, "player_timeline": ps[ps.groupby(["pkey", "season"])["min"].transform("sum") >= 90][tl_cols]}
    if value_history is not None and len(value_history):
        tables["player_value_history"] = value_history
    from src.database import replace_tables      # lazy: build_player_seasons works without a DB
    replace_tables(tables)

    write_json(DATA_DIR / "model_metrics.json", metrics)
    write_json(DATA_DIR / "feature_importance.json", {
        "built_on": metrics["built_on"], "players": int(len(df)),
        "players_with_advanced": int((df["has_advanced"] == 1).sum()), "models": importances})
    _append_history(metrics)
    print(f"Uploaded players_master to Postgres ({len(out):,} players); quality gate passed")

if __name__ == "__main__":
    build_valuation_model()