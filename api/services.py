"""The logic behind each API endpoint, ported from the Streamlit tabs in frontend/appsujal.py.

Each function takes a DataStore and plain arguments and returns JSON-ready dicts, so the
front end only has to draw. Filters and rankings match the Streamlit app, so the two show
the same players while both are live.
"""
from __future__ import annotations

from difflib import get_close_matches
from functools import lru_cache
from html import unescape

import numpy as np
import pandas as pd

from src.common import DATA_DIR, FORECASTS_ON, SURE_MATCHES, canon_club, club_aliases, name_key, read_json
from src import team_style
from src.similarity_engine import DEAD_STATS, KEY_STATS, SHOWN
from api.llm import available as llm_available
from api.store import DETAIL_MIN, DataStore, search_key, to_records

RADAR_TEMPLATES = {
    "ST": ["gls_per90", "xg_per90", "sh_per90", "box_per90", "xag_per90"],
    "WINGER": ["xg_per90", "xag_per90", "drb_per90", "press_per90", "sh_per90"],
    "CAM": ["ast_per90", "xag_per90", "pass_per90", "drb_per90", "sh_per90"],
    "CM": ["pass_per90", "rec_per90", "tkl_per90", "int_per90", "xag_per90"],
    "CDM": ["tkl_per90", "int_per90", "rec_per90", "pass_per90", "blk_per90"],
    "FULLBACK": ["tkl_per90", "int_per90", "drb_per90", "pass_per90", "xag_per90"],
    "CB": ["clr_per90", "blk_per90", "int_per90", "aer_won_per90", "pass_per90"],
    "GK": ["saves_per90", "psxg_net_per90", "clr_per90", "pass_per90", "long_per90"],
}
RADAR_FALLBACKS = ["xg_per90", "xag_per90", "tkl_per90", "int_per90", "clr_per90", "sh_per90", "gls_per90"]
# Nobody has recorded these since 2024-25: they stay in the seasons they belong to, and out of what a player is judged on
STOPPED = {f"{s}_per90" for s in DEAD_STATS}

# Only keepers record these; an outfielder's 0.00 would otherwise rank as "100th percentile".
KEEPER_STATS = {"saves_per90", "psxg_net_per90"}
# All a keeper is ranked on. Nearly every keeper has 0.00 goals, which would also rank as "99th percentile".
GK_RANKED = RADAR_TEMPLATES["GK"]

MIN_SQUAD = 11                 # below this we know a few of a club's players, not its squad
FEW_MINUTES = 1500             # under this a player is a newcomer: shown, but not part of the yardstick others are ranked by
MIN_CONFIDENCE = 30.0          # lookalikes resting on less shared data than this are guesses

UNIT_TO_GROUP = {"GK": "GK", "DEF": "DEF", "MID": "MID", "ATT": "ATT"}

PROFILE_COLS = ["player", "squad", "league", "pos_clean", "age_clean", "min", "contract_years_left",
                "last_season", "active_now", "actual_value_m", "predicted_value_m", "pred_value_low_m",
                "pred_value_high_m", "predicted_mean_m", "surplus_value_m", "surplus_pct", "status_premium_m",
                "edge_z", "outside_band", "forecast_value_m", "forecast_change_pct", "forecast_low_m",
                "forecast_high_m", "forecast_base_value_m", "forecast_base_date", "forecast_for", "match_method", "has_advanced", "priced_at", "left_club",
                "transfermarkt_value_m", "transfermarkt_value_date"]


class NotFound(LookupError):
    """Raised for an unknown player or club; the API turns it into a 404."""


def _num(s) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")


def _pct_str(s: pd.Series) -> pd.Series:
    """'95.5%' -> 95.5 (the similarity engine returns display strings)."""
    return pd.to_numeric(s.astype(str).str.rstrip("%"), errors="coerce")


def _require(store: DataStore, player: str) -> pd.Series:
    row = store.row(player)
    if row is None:
        raise NotFound(f"Unknown player: {player}")
    return row


def _cols(df: pd.DataFrame, cols: list[str]) -> list[str]:
    return [c for c in cols if c in df.columns]


# -- meta & search ---------------------------------------------------------------------------
def meta(store: DataStore) -> dict:
    df = store.players
    return {
        "players": int(len(df)),
        "current_season": store.current_season,
        "built_on": store.metrics.get("built_on"),
        "leagues": store.leagues,
        "positions": sorted(df["pos_clean"].dropna().unique().tolist()),
        "clubs": store.clubs,
        "club_aliases": club_aliases(),                    # how else people write them, for the search
        "profiled_clubs": store.profiled_clubs(),
        "stat_columns": sorted(c for c in df.columns if c.endswith("_per90")),
        "llm": llm_available(),
        "stats_rounds": stats_rounds(store),
        "stats_since": str(store.timeline["season"].min()) if "season" in store.timeline.columns and len(store.timeline) else None,
        "values_as_of": values_as_of(store),
        "forecast_for": (lambda d: str(d.mode().iloc[0]) if len(d) else None)(df["forecast_for"].dropna()) if "forecast_for" in df.columns else None,
        "contracts_as_of": values_as_of(store),            # both come from the same FotMob pages
    }


def stats_rounds(store: DataStore) -> int | None:
    """How many games the season stats cover (the busiest player's), or None without a race table."""
    if store.race is None or "games" not in store.race.columns:
        return None
    top = _num(store.race["games"]).max()
    return None if pd.isna(top) else int(top)


def values_as_of(store: DataStore) -> str | None:
    vh = store.value_history
    top = pd.to_datetime(vh["date"], errors="coerce").max() if vh is not None and len(vh) and "date" in vh.columns else None
    return None if top is None or pd.isna(top) else top.strftime("%Y-%m-%d")


def search_players(store: DataStore, q: str = "", limit: int = 20, active_only: bool = False) -> list[dict]:
    """Accent- and case-insensitive substring search ('fermin' finds Fermín López, 'hojlund' Rasmus Højlund),
    most valuable first. Nothing found: the closest spellings."""
    df = store.players
    if active_only:
        df = df[df["active_now"].astype(bool)]
    key = search_key(q)
    if key:
        hit = df["player"].map(lambda p: any(key in k for k in store.names[p]))
        if not hit.any():                      # "o reilly" for O'Reilly, "ndicka" for N'Dicka
            hit = df["player"].map(lambda p: any(key.replace(" ", "") in k.replace(" ", "") for k in store.names[p]))
        if not hit.any() and " " in key:       # "Kang In Lee" for Lee Kang-in: each typed word starts one of the name's, in any order
            hit = df["player"].map(lambda p: any(all(any(w.startswith(t) for w in k.split()) for t in key.split()) for k in store.names[p]))
        if not hit.any() and len(key) > 3:
            words = {w for p in df["player"] for k in store.names[p] for w in (k, *k.split())}
            close = set(get_close_matches(key, words, n=5, cutoff=0.8))
            hit = df["player"].map(lambda p: any(close & {k, *k.split()} for k in store.names[p]))
        df = df[hit]
    df = df.sort_values("actual_value_m", ascending=False, na_position="last") if "actual_value_m" in df.columns else df
    return to_records(df[_cols(df, ["player", "squad", "league", "pos_clean", "age_clean", "actual_value_m", "active_now"])].head(limit))


# -- player ------------------------------------------------------------------------------------
def percentile(df: pd.DataFrame, col: str, value, position: str | None = None):
    """Percentile within the position pool (all players if under 15 share it); None when unrecorded."""
    if value is None or pd.isna(value) or col not in df.columns or df[col].isnull().all():
        return None
    if "min" in df.columns:                    # newcomers swing too much to rank the others by
        df = df[_num(df["min"]) >= FEW_MINUTES]
    pool = df
    if position and "pos_clean" in df.columns:
        pool = df[df["pos_clean"] == position]
        if len(pool) < 15:
            pool = df
    series = _num(pool[col]).dropna()
    if series.empty:
        return None
    pct = int(np.round((series <= float(value)).mean() * 100))
    return min(pct, 50) if value == 0 and series.min() >= 0 else pct      # sharing last place with half the pool isn't a strength


def stat_percentile(df: pd.DataFrame, stat: str, row: pd.Series, basis: str | None = None):
    """The player's percentile among `basis` (default: their own position). Keepers are ranked only
    among keepers and only on GK_RANKED, outfield players never on keeper stats."""
    own = str(row.get("pos_clean", "CM"))
    basis = basis or own
    if (own == "GK") != (basis == "GK") or (stat not in GK_RANKED if own == "GK" else stat in KEEPER_STATS):
        return None
    return percentile(df, stat, row.get(stat), basis)


def team_explains(store: DataStore, stat: str, row: pd.Series) -> bool:
    """Is a low number for a defending stat his team's doing? A centre-back whose side has the ball all day has little to tackle.
    True when he does clearly better against players in teams that play the same way."""
    fair = store.fair_defending
    low = stat_percentile(store.players, stat, row)
    if stat not in fair.columns or low is None or low >= 35:
        return False
    here = store.players["pos_clean"] == row.get("pos_clean")
    return percentile(fair[here], stat, fair.at[row.name, stat]) - low >= 10


def why_price(row: pd.Series) -> dict | None:
    """The model's log contributions; expm1 of their sum is predicted_value_m. None unless all are there."""
    parts = ["base", "age", "output", "experience", "league", "position", "coverage"]
    vals = {k: row.get(f"why_{k}") for k in parts}
    return None if any(v is None or pd.isna(v) for v in vals.values()) else {k: float(v) for k, v in vals.items()}


def radar_metrics(position: str, available) -> list[str]:
    valid = [m for m in RADAR_TEMPLATES.get(position, RADAR_TEMPLATES["CM"]) if m in available]
    for f in [] if position == "GK" else RADAR_FALLBACKS:
        if len(valid) >= 5:
            break
        if f in available and f not in valid:
            valid.append(f)
    return valid[:5]


def range_share(df: pd.DataFrame, price) -> float | None:
    """Of the players whose market price is in the same fifth as this one, the share inside our fair range. It is 7 in 10
    overall, but lower for the dearest: the market pays extra for fame, which our estimate leaves out."""
    if price is None or pd.isna(price) or not {"actual_value_m", "pred_value_low_m", "pred_value_high_m"} <= set(df.columns):
        return None
    real, low, high = (_num(df[c]) for c in ("actual_value_m", "pred_value_low_m", "pred_value_high_m"))
    known = low.notna() & high.notna() & real.notna()
    if known.sum() < 100:
        return None
    ends = real[known].quantile([0.2, 0.4, 0.6, 0.8]).to_numpy()
    same = known & (np.searchsorted(ends, real) == np.searchsorted(ends, price))
    return float(((real >= low) & (real <= high))[same].mean())


def player_detail(store: DataStore, player: str) -> dict:
    row = _require(store, player)
    df = store.players
    pos = str(row.get("pos_clean", "CM"))
    key = {SHOWN.get(s, s) for s in KEY_STATS.get(pos, [])}
    stats = sorted(c for c in df.columns if c.endswith("_per90") and c not in STOPPED)
    return {
        "profile": to_records(pd.DataFrame([row[_cols(df, PROFILE_COLS)]]))[0],
        "stats": [{"stat": s, "value": None if pd.isna(row.get(s)) else float(row.get(s)),
                   "percentile": stat_percentile(df, s, row), "key": s in key, "team": team_explains(store, s, row)} for s in stats],
        "radar": [{"stat": s, "percentile": stat_percentile(df, s, row)} for s in radar_metrics(pos, df.columns)],
        "why": why_price(row),
        "range_share": range_share(df, row.get("actual_value_m")),
        "detail_minutes": None if pd.isna(row.get("detail_minutes")) else float(row["detail_minutes"]),
        "detail_min_required": DETAIL_MIN,
        "few_minutes": bool(row.get("min", FEW_MINUTES) < FEW_MINUTES),
        "contracts_as_of": values_as_of(store),
        "current_season": store.current_season,
        "this_season": this_season(store, row),
        "last_transfer": last_transfer(row),
    }


@lru_cache(maxsize=2)
def _transfers(stamp: float) -> pd.DataFrame:
    df = pd.read_csv(DATA_DIR / "fotmob_transfers.csv")
    return df.assign(date=pd.to_datetime(df["date"], errors="coerce")).dropna(subset=["fotmob_id", "date"]).sort_values("date")


NEW_MOVE = 14                   # days until a new club shows on the page


def _same_club(a, b) -> bool:
    """One name can be the short form of the other: "Inter" and "Inter Milan"."""
    a, b = (set(name_key(canon_club(str(c))).split()) for c in (a, b))
    return bool(a and b) and (a <= b or b <= a)


def last_transfer(row: pd.Series) -> dict | None:
    """The newest move we know of and what was paid for it: about the last 12 months, longer as the file grows."""
    path = DATA_DIR / "fotmob_transfers.csv"
    if pd.isna(row.get("fotmob_id")) or not path.exists():
        return None
    df = _transfers(path.stat().st_mtime)
    mine = df[(df["fotmob_id"] == float(row["fotmob_id"])) & (df["date"] <= pd.Timestamp.now())]
    if mine.empty:
        return None
    m = mine.iloc[-1]
    settled = pd.Timestamp.now() - m["date"] > pd.Timedelta(days=NEW_MOVE)
    if settled and not _same_club(m["to_club"], row.get("squad")):        # signed elsewhere since, or back from a loan: we don't know that move
        return None
    return {"date": m["date"].strftime("%Y-%m-%d"), "from_club": m["from_club"], "to_club": m["to_club"], "kind": m["kind"],
            "fee_m": float(m["fee_eur"]) / 1e6 if m["kind"] == "fee" and pd.notna(m["fee_eur"]) else None}


def this_season(store: DataStore, row: pd.Series) -> dict | None:
    """League games, goals and assists of the season under way (a goalkeeper's saves and clean sheets too), or None
    for a player without a game in it. Two clubs in one season are added up."""
    from api import lists
    season = next(iter(lists.season_files()), None)
    df = lists.season_totals(season) if season and season == (store.current_season or season) else None
    if df is None:
        return None
    if pd.notna(row.get("fotmob_id")):
        mine = df[_num(df["fotmob_id"]) == float(row["fotmob_id"])]
    else:                                      # by name, when only one player has it
        keys = set(store.names.get(row["player"], [search_key(row["player"])]))
        mine = df[df["player_name"].map(search_key).isin(keys)]
        if mine["fotmob_id"].nunique() > 1:
            mine = mine[mine["team_title"].astype(str).map(canon_club) == row.get("squad")]
        mine = mine if mine["fotmob_id"].nunique() == 1 else mine.iloc[:0]
    total = lambda c: float(_num(mine[c]).sum()) if c in mine.columns and _num(mine[c]).notna().any() else None      # noqa: E731
    if not total("games"):
        return None
    keeper = ["saves", "clean_sheets"] if str(row.get("pos_clean")) == "GK" else []
    return {"season": season, "clubs": int(mine["team_title"].nunique()), **{c: None if (v := total(c)) is None else round(v) for c in ("games", "goals", "assists", *keeper)}}


def similar(store: DataStore, player: str, top_n: int, same_position: bool = False, active_only: bool = False,
            stability: bool = True) -> pd.DataFrame:
    """The engine's closest matches as player, similarity, confidence, coverage, stability (numbers), without the
    ones that rest on too little shared data. The engine still lists merged duplicates as two people: each
    person is looked up, and returned, under the spelling with the better-supported match."""
    eng, kept = store.sim_engine, store.merged_names
    found = []
    for name in [player, *(d for d, k in kept.items() if k == player)]:
        res = eng.find_similar_players(name, top_n=len(store.players) if active_only else top_n + len(kept), same_position=same_position,
                                       with_stability=stability)
        if isinstance(res, pd.DataFrame) and not res.empty:
            found.append(res.assign(_as=name, _match=res["Player"]))
    if not found:
        return pd.DataFrame(columns=["player", "similarity", "confidence"])
    cols = {"Similarity Score": "similarity", "Confidence": "confidence", "Data Coverage": "coverage", "Stability": "stability"}
    found = [r.assign(**{new: _pct_str(r[old]) for old, new in cols.items() if old in r.columns}) for r in found]
    best = max(found, key=lambda r: r["confidence"].head(20).mean() if "confidence" in r.columns else 0)
    best = best.assign(player=best["Player"].replace(kept))
    if same_position:                          # past the last player in the position the engine goes on with the others
        best = best[best["player"].isin(store.players.loc[store.players["pos_clean"] == store.row(player)["pos_clean"], "player"])]
    if "confidence" in best.columns:
        best = best[best["confidence"] >= MIN_CONFIDENCE].sort_values("confidence", ascending=False, kind="stable")
    best = best[(best["player"] != player) & best["player"].isin(store.recruitable(active_only))].drop_duplicates("player")
    return best[[c for c in ["player", *cols.values(), "_as", "_match"] if c in best.columns]].sort_values("similarity", ascending=False).head(top_n)


def clones(store: DataStore, player: str, top_k: int = 5, same_position: bool = False,
           active_only: bool = True) -> list[dict]:
    player = _require(store, player)["player"]
    res = similar(store, player, top_k, same_position, active_only)
    if res.empty:
        return []
    eng = store.sim_engine
    show = _cols(store.players, ["player", "squad", "pos_clean", "age_clean", "actual_value_m", "predicted_value_m", "surplus_value_m", "priced_at",
                                  "transfermarkt_value_m", "transfermarkt_value_date"])
    res = res.merge(store.players[show], on="player", how="left")
    out = to_records(res)
    for r in out:
        why = eng.explain(r.pop("_as"), r.pop("_match")) if hasattr(eng, "explain") else None
        r["alike"] = [{"stat": s, "target": a, "clone": b} for s, a, b in (why or {}).get("alike", [])]
        r["differ"] = [{"stat": s, "target": a, "clone": b} for s, a, b in (why or {}).get("differ", [])]
    return out


def fit(store: DataStore, player: str, club: str) -> dict:
    player = _require(store, player)["player"]
    out = to_records(pd.DataFrame([store.fit_engine.calculate_system_fit(player, club)]))[0]
    return {**out, "play": how_they_play(store, str(store.row(player)["squad"]), store.club(club) or club)}


def how_they_play(store: DataStore, home: str, club: str) -> dict | None:
    """Two teams' ways of playing side by side, and how close they are: 80 means closer to `home` than 80 of 100 clubs. It is told
    next to club fit and not added to it: on 1,371 past moves it said next to nothing about who signs whom (src/validate_fit.py)."""
    z = store.styles()
    if home == club or home not in z.index or club not in z.index:
        return None
    return {"home": home, "club": club, "close": round(float(team_style.closeness(z, home)[club])),
            "home_words": team_style.words(z.loc[home]), "club_words": team_style.words(z.loc[club]),
            "facts": [{"key": c, "home": float(z.at[home, c]), "club": float(z.at[club, c])} for c in team_style.HOW]}


def season_rollup(history: pd.DataFrame) -> pd.DataFrame:
    """One row per season; a mid-season move's stints are combined weighted by minutes."""
    if history.empty:
        return history
    per90 = [c for c in history.columns if c.endswith("_per90")]
    rows = []
    for season, g in history.groupby("season", sort=True):
        mins = _num(g["min"]).fillna(0.0)
        row = {"season": season, "min": float(mins.sum()),
               "squad": " / ".join(dict.fromkeys(g.sort_values("min", ascending=False)["squad"].astype(str)))}
        for c in per90:
            v = _num(g[c])
            w = mins[v.notna()]
            row[c] = float((v.dropna() * w).sum() / w.sum()) if w.sum() > 0 else np.nan
        rows.append(row)
    return pd.DataFrame(rows)


def form(store: DataStore, player: str) -> list[dict]:
    """Season-by-season per-90s, joined on identity (pkey) rather than display name when possible."""
    row = _require(store, player)
    tl = store.timeline
    if tl.empty or "season" not in tl.columns:
        return []
    pkey = row.get("pkey")
    if "pkey" in tl.columns and pd.notna(pkey):
        hist = tl[tl["pkey"] == pkey]
    else:
        hist = tl[tl["player"].astype(str).str.lower() == row["player"].lower()]
    return to_records(season_rollup(hist.copy()))


def value_history(store: DataStore, player: str) -> dict:
    row = _require(store, player)
    vh = store.value_history
    pts = vh[vh["pkey"] == row.get("pkey")].sort_values("date") if len(vh) and "pkey" in vh.columns else vh.iloc[0:0]
    forecast = {k: row.get(k) for k in ["forecast_value_m", "forecast_low_m", "forecast_high_m",
                                         "forecast_change_pct", "forecast_base_value_m", "forecast_base_date"]}
    return {"points": to_records(pts[_cols(pts, ["date", "value_m"])]),
            "forecast": to_records(pd.DataFrame([forecast]))[0]}


# -- screener / replace / compare -----------------------------------------------------------------
def screener(store: DataStore, rank_by: str = "edge_z", max_age: float = 24, min_score: float | None = None,
             min_minutes: float = 1500, positions: list[str] | None = None, leagues: list[str] | None = None,
             max_value: float | None = None, min_contract: float = 0.0, only_outside_band: bool = True,
             only_exact: bool = True, only_rising: bool = False, active_only: bool = True, limit: int = 100, stayed: bool = True) -> dict:
    """stayed: leave out players who have changed clubs since their price or their stats: the two don't belong together."""
    df = store.players
    if rank_by not in ("edge_z", "surplus_pct", "surplus_value_m") or rank_by not in df.columns:
        rank_by = "surplus_pct" if "surplus_pct" in df.columns else "surplus_value_m"
    if min_score is None:
        min_score = {"edge_z": 1.0, "surplus_pct": 20.0, "surplus_value_m": 5.0}[rank_by]

    out = df[(_num(df["age_clean"]) <= max_age) & (_num(df[rank_by]) >= min_score) & (_num(df["min"]) >= min_minutes)]
    if only_outside_band and "outside_band" in out.columns:
        out = out[out["outside_band"] == 1]
    if only_exact and "match_method" in out.columns:
        out = out[out["match_method"].isin(SURE_MATCHES)]
    out = out[out["player"].isin(store.recruitable(active_only))]
    if positions:
        out = out[out["pos_clean"].isin(positions)]
    if leagues:
        out = out[out["league"].isin(leagues)]
    if max_value is not None:
        out = out[_num(out["actual_value_m"]) <= max_value]
    if min_contract > 0 and "contract_years_left" in out.columns:
        out = out[_num(out["contract_years_left"]) >= min_contract]
    if only_rising and "forecast_change_pct" in out.columns:
        out = out[_num(out["forecast_change_pct"]) > 0]
    moved = int(out["moved"].sum())
    if stayed:
        out = out[~out["moved"]]
    out = out.sort_values(rank_by, ascending=False)

    # euro totals use the mean estimate; summing medians understates the pool
    if "predicted_mean_m" in out.columns:
        pool_surplus = _num(out["predicted_mean_m"]) - _num(out["actual_value_m"])
    else:
        pool_surplus = _num(out.get("surplus_value_m", pd.Series(dtype=float)))
    cols = ["player", "squad", "league", "pos_clean", "age_clean", "contract_years_left", "actual_value_m",
            "pred_value_low_m", "predicted_value_m", "edge_z", "surplus_value_m", "surplus_pct", "forecast_change_pct", "priced_at"]
    age = _num(out["age_clean"])
    return {
        "rank_by": rank_by,
        "matched": int(len(out)),
        "moved": moved,                        # how many of the matches have changed clubs, shown or not
        "combined_edge_m": float(pool_surplus.sum()) if len(out) else 0.0,
        "median_age": float(age.median()) if age.notna().any() else None,
        "rows": to_records(out[_cols(out, cols)].head(limit)),
    }


def replace(store: DataStore, player: str, club: str | None = None, max_value: float | None = None,
            max_age: float = 28, same_position: bool = True, rank_by: str = "blend",
            active_only: bool = True, limit: int = 15) -> dict:
    row = _require(store, player)
    player, club = row["player"], store.club(club or "") or club or str(row.get("squad", ""))
    if max_value is None:
        v = _num(pd.Series([row.get("actual_value_m")])).iloc[0]
        max_value = float(min(200, max(1, round(v)))) if pd.notna(v) else 20.0

    pool = similar(store, player, 400, same_position, active_only, stability=False)
    empty = {"club": club, "max_value": max_value, "thin": pool.empty, "rows": []}
    if pool.empty:
        return empty
    df = store.players
    keep = _cols(df, ["player", "squad", "league", "pos_clean", "age_clean", "contract_years_left", "actual_value_m",
                      "predicted_value_m", "edge_z", "outside_band", "forecast_change_pct", "match_method", "priced_at"])
    cand = pool[["player", "similarity", *_cols(pool, ["confidence"])]].merge(df[keep], on="player", how="inner")
    cand = cand[(cand["squad"].str.lower() != club.lower())
                & (_num(cand["actual_value_m"]) <= max_value)
                & (_num(cand["age_clean"]) <= max_age)]
    if "match_method" in cand.columns:
        cand = cand[cand["match_method"].isin(SURE_MATCHES)]
    cand = cand.head(40).copy()
    if cand.empty:
        return empty

    cand["fit"] = store.fit_engine.fit_scores(cand["player"], club)
    z = lambda s: (s - s.mean()) / (s.std() if s.std() and s.std() > 0 else 1.0)      # noqa: E731
    fit_num = _num(cand["fit"])
    edge = _num(cand["edge_z"]) if "edge_z" in cand.columns else pd.Series(0.0, index=cand.index)
    cand["blend"] = (0.5 * z(cand["similarity"]) + 0.25 * z(edge.fillna(edge.median())).clip(-2.5, 2.5)
                     + 0.25 * z(fit_num.fillna(fit_num.median() if fit_num.notna().any() else 50.0)))
    sort_col = {"blend": "blend", "similarity": "similarity", "edge": "edge_z", "fit": "fit"}.get(rank_by, "blend")
    if sort_col not in cand.columns:
        sort_col = "similarity"
    cand = cand.sort_values(sort_col, ascending=False, na_position="last").head(limit)
    return {**empty, "rank_by": sort_col,
            "rows": to_records(cand.drop(columns=_cols(cand, ["match_method", "outside_band"])))}


def comparable(rows) -> bool:
    """A keeper and an outfield player do different jobs, so there is no winner between them."""
    return len({str(r.get("pos_clean")) == "GK" for r in rows}) <= 1


def compare(store: DataStore, players: list[str]) -> dict:
    """Head-to-head: profiles plus radar percentiles on the first player's position basis."""
    rows = [_require(store, p) for p in players]
    players = [r["player"] for r in rows]
    df = store.players
    pos = str(rows[0].get("pos_clean", "CM")) if rows else "CM"
    stats = radar_metrics(pos, df.columns)
    pcts = {p: [stat_percentile(df, s, r, pos) for s in stats] for p, r in zip(players, rows)}
    keep = [i for i in range(len(stats)) if all(v[i] is not None for v in pcts.values())]
    per90 = sorted(c for c in df.columns if c.endswith("_per90") and c not in STOPPED)
    return {
        "basis_position": pos,
        "comparable": comparable(rows),
        "players": to_records(pd.DataFrame([r[_cols(df, PROFILE_COLS + per90)] for r in rows])),
        "radar": {"stats": [stats[i] for i in keep],
                  "percentiles": {p: [v[i] for i in keep] for p, v in pcts.items()},
                  "dropped": [stats[i] for i in range(len(stats)) if i not in keep]},
        "percentiles_all": {p: {s: stat_percentile(df, s, r, pos) for s in per90} for p, r in zip(players, rows)},
    }


# -- clubs -----------------------------------------------------------------------------------------
FEE_ROOM = 1.25                 # a club can go this far above the most it has paid
RIVAL_LEVEL = 0.8               # a club whose squad costs this share of ours, or more, is as big
NEIGHBOUR_LEVEL = 0.5           # in the same league, already this share is enough to keep them
STARS_KEPT = 8
JUST_SIGNED = 200               # days


def within_reach(df: pd.DataFrame, club: str) -> set[str]:
    """Players a club could really get. The most it can pay: its dearest signing of the last year plus a quarter, or its
    third most expensive player. Clubs as big keep their stars, and in the same league they sell it nobody; clubs half as big
    there keep theirs too. Nor is anyone
    listed who has just left it, or who moved in the last half year."""
    d = df.assign(v=_num(df["actual_value_m"]), here=df["squad"] == club)
    worth = d[d["active_now"].astype(bool)].groupby("squad")["v"].sum()
    mine = d.loc[d["here"], "v"].dropna().nlargest(3)
    if mine.empty or "league" not in d.columns:
        return set(d["player"])
    path = DATA_DIR / "fotmob_transfers.csv"
    fees = _transfers(path.stat().st_mtime) if path.exists() else pd.DataFrame(columns=["fotmob_id", "from_club", "to_club", "fee_eur"])
    left = set(fees.loc[fees["from_club"].map(canon_club) == club, "fotmob_id"]) if "fotmob_id" in d.columns else set()
    paid = _num(fees.loc[fees["to_club"].map(canon_club) == club, "fee_eur"]).max() / 1e6
    most = max(mine.iloc[-1], FEE_ROOM * paid if pd.notna(paid) else 0.0)
    own = worth.get(club, 0.0)
    big = set(worth[worth >= RIVAL_LEVEL * own].index) - {club}
    near = d["squad"].isin(set(worth[worth >= NEIGHBOUR_LEVEL * own].index) - {club})
    rival = d["squad"].isin(big)
    star = d.groupby("squad")["v"].rank(ascending=False, method="first") <= STARS_KEPT
    league = d.loc[d["here"], "league"].mode()
    neighbour = d["league"] == league.iloc[0] if len(league) else False
    if "fotmob_id" in d.columns and len(fees):                # nobody sells a player he has just signed
        left |= set(fees.loc[fees["date"] >= pd.Timestamp.now() - pd.Timedelta(days=JUST_SIGNED), "fotmob_id"])
    sold = _num(d["fotmob_id"]).isin(left) if left else False
    return set(d.loc[(d["v"] <= most) & ~(rival & (star | neighbour)) & ~(near & neighbour & star) & ~pd.Series(sold, index=d.index), "player"])


def gaps(store: DataStore, club: str, unit: str | None = None, max_age: float = 28,
         only_below_band: bool = False, active_only: bool = True) -> dict:
    from src.gap_analysis import GROUP_NAMES, find_gaps, pick_gaps, rank_candidates
    from src.system_fit import ARCHETYPE_PROFILES

    name = store.club(club)
    if name is None:
        raise NotFound(f"Unknown club: {club}")
    club = name
    # judge the players the club has now, not the ones who have left the data
    pool = store.players[store.players["active_now"].astype(bool)] if active_only else store.players
    n = int((pool["squad"] == club).sum())
    base = {"club": club, "players": n, "thin": n < MIN_SQUAD, "basis_note": f"The players {club} have now, each on their recent seasons, including at other clubs."}
    if n < MIN_SQUAD:
        return {**base, "status": "thin", "gaps": [], "metrics": []}
    groups = [UNIT_TO_GROUP[unit]] if unit in UNIT_TO_GROUP else None
    all_gaps = find_gaps(pool, club, groups, club_profiles=store.fit_engine.club_profiles,
                         archetype_profiles=ARCHETYPE_PROFILES, units=store.club_units(active_only))
    if all_gaps.empty:
        return {**base, "status": "no_profile", "gaps": [], "metrics": []}
    metrics = to_records(all_gaps.drop(columns="archetype"))
    shown = pick_gaps(all_gaps, per_group=1 if groups is None else 3, limit=4)
    if shown.empty:
        best = all_gaps.iloc[0]
        return {**base, "status": "no_gaps", "gaps": [], "metrics": metrics,
                "smallest_surplus": {"pos_group": best["pos_group"], "metric": best["metric"], "sd": float(-best["gap"])}}

    out = []
    recruitable = store.recruitable(active_only) & within_reach(store.players, club)
    for _, g in shown.iterrows():
        cands = rank_candidates(store.players, g["metric"], g["pos_group"], club, max_age=max_age,
                                only_below_band=only_below_band, recruitable=recruitable, n=5,
                                fit=lambda names: store.fit_engine.fit_scores(names, club))
        cols = ["player", "squad", "pos_clean", "age_clean", g["metric"], "fit", "actual_value_m", "pred_value_low_m",
                "predicted_value_m", "edge_z", "surplus_pct", "outside_band", "priced_at"]
        out.append({**to_records(pd.DataFrame([g]))[0], "unit": GROUP_NAMES.get(g["pos_group"], g["pos_group"]),
                    "candidates": to_records(cands[_cols(cands, cols)]) if not cands.empty else []})
    return {**base, "status": "ok", "gaps": out, "metrics": metrics, "plays": team_style.words(store.styles().loc[club]) if club in store.styles().index else []}


PRICE_LEVEL_CLUBS = 10


def usual_estimate(df: pd.DataFrame, club: str) -> dict | None:
    """What our estimates add up to, as a share of the market price, at the clubs that cost about as much.

    Estimates run low for expensive players, so nearly every big club looks overpriced against its own
    price. Against clubs at its own price level the difference says something about the club."""
    d = df.assign(a=_num(df["actual_value_m"]), p=_num(df["predicted_value_m"])).dropna(subset=["a", "p"])
    g = d.groupby("squad").agg(a=("a", "sum"), p=("p", "sum"), n=("a", "size"))
    g = g[(g["n"] >= MIN_SQUAD) & (g["a"] > 0)]
    if club not in g.index or len(g) <= PRICE_LEVEL_CLUBS:
        return None
    level = np.log(g["a"])
    near = g.loc[(level.drop(club) - level[club]).abs().nsmallest(PRICE_LEVEL_CLUBS).index]
    usual, own = float((near["p"] / near["a"]).median()), float(g.at[club, "p"] / g.at[club, "a"])
    return {"clubs": PRICE_LEVEL_CLUBS, "usual_share": usual, "share": own, "difference_m": float((own - usual) * g.at[club, "a"])}


def team(store: DataStore, club: str, active_only: bool = True) -> dict:
    df = store.players
    name = store.club(club)
    if name is None:
        raise NotFound(f"Unknown club: {club}")
    club, all_ = name, df[df["squad"] == name]
    tv = all_[all_["active_now"].astype(bool)] if active_only else all_
    mv, pv = _num(tv["actual_value_m"]), _num(tv["predicted_value_m"])
    cyl = _num(tv["contract_years_left"]) if "contract_years_left" in tv.columns else pd.Series(dtype=float)
    band = tv["outside_band"] if "outside_band" in tv.columns else pd.Series(0, index=tv.index)
    cols = ["player", "pos_clean", "tm_sub_position", "age_clean", "min", "contract_years_left", "actual_value_m", "predicted_value_m",
            "status_premium_m", "edge_z", "outside_band", "forecast_value_m", "forecast_change_pct", "priced_at"]
    return {
        "club": club,
        "thin": len(tv) < MIN_SQUAD,
        "contracts_as_of": values_as_of(store),
        "summary": {
            "players": int(len(tv)), "players_in_db": int(len(all_)),
            "market_value_m": float(mv.sum()), "performance_value_m": float(pv.sum()),
            "median_age": float(_num(tv["age_clean"]).median()) if len(tv) else None,
            "contracts_ending_within_year": int((cyl <= 1.0).sum()), "contracts_unknown": int(cyl.isna().sum()),
            "above_band": int((band == -1).sum()), "below_band": int((band == 1).sum()),
            "unpriced": int(pv.isna().sum()),
            "price_level": usual_estimate(df[df["active_now"].astype(bool)] if active_only else df, club),
        },
        "rows": to_records(tv.sort_values("actual_value_m", ascending=False)[_cols(tv, cols)]),
    }


def methodology() -> dict:
    metrics = read_json(DATA_DIR / "model_metrics.json", default={})
    if not FORECASTS_ON:
        metrics.pop("forecast", None)
    return {
        "model_metrics": metrics,
        "feature_importance": read_json(DATA_DIR / "feature_importance.json", default={}),
        "clone_validation": read_json(DATA_DIR / "clone_validation.json", default={}),
        "fit_validation": read_json(DATA_DIR / "fit_validation.json", default={}),
    }


# -- Ballon d'Or race --------------------------------------------------------------------------------
def _race_fields() -> list[str]:
    from src.ballon_dor import ASPECTS, PART_ASPECT

    return ["rank", "player_name", "team_title", "league", "league_weight", "position", "games", "time", "goals",
            "assists", "xG", "npxG", "xA", "rating", "yellow_cards", "red_cards", "g_plus_a", "g_plus_a_per90",
            "ucl_goals", "ucl_assists", "ucl_g_plus_a", "ucl_club", "ucl_stage",
            "nt_tournament", "nt_nation", "nt_stage", "nt_goals", "nt_assists",
            *[f"part_{k}" for k in PART_ASPECT], *[f"points_{k}" for k in PART_ASPECT],
            *ASPECTS, "race_score", "why", "held_back", "stattrick_player", "previous_rank"]


def _race_model(race) -> dict:
    """What the page needs to explain the score: parts with their points, aspect weights, league weights."""
    from src.ballon_dor import (LEAGUE_WEIGHTS, NATIONAL_TROPHIES, NATIONAL_WEIGHTS, PART_WEIGHTS, WEIGHTS, available_parts,
                                season_tournaments)

    parts = available_parts(race)
    if "rating" not in race.columns or race["rating"].isna().all():       # the score then falls back to xG chain
        for p in (p for p in parts if p["key"] == "allround"):
            p.update(label="Build-up involvement", note="xG chain: the expected goals of every attack the player had a touch in, "
                     "this season's total, adjusted for league strength. Used because we have no match ratings yet")
    season = str(race["season"].iloc[0]) if "season" in race.columns and len(race) else ""
    counted = set(race["nt_tournament"].dropna()) if "nt_tournament" in race.columns else set()
    this_season = [{"name": t["tournament"], "starts": t["starts"], "ends": t["ends"], "counted": t["tournament"] in counted}
                   for _, t in season_tournaments(int(season[:4])).iterrows()] if season[:4].isdigit() else []
    return {"weights": WEIGHTS, "parts": parts, "league_weights": LEAGUE_WEIGHTS,
            "national": {"trophies": NATIONAL_TROPHIES, "points": round(100 * sum(NATIONAL_WEIGHTS.values())),
                         "this_season": this_season},
            "points_known": round(sum(100 * PART_WEIGHTS[p["key"]] for p in parts if p["has_data"] and not p["national"]))}


def _name_linker(names, spellings: dict | None = None) -> callable:
    """Understat name -> StatTrick name. Exact key first, then a unique player whose name starts the same
    way ("Kylian Mbappe-Lottin" -> "Kylian Mbappé"): the shorter full name must be a prefix of the longer.
    spellings: other names each player goes by (store.names)."""
    also = [(k, p) for p, ks in (spellings or {}).items() for k in ks[1:]]
    seen = pd.Series([k for k, _ in also], dtype=str).value_counts()
    keys = {k: p for k, p in also if seen[k] == 1}
    keys.update({search_key(p): p for p in names})
    by_start: dict[tuple, list[list[str]]] = {}
    for k in keys:
        w = k.split()
        if len(w) >= 2:
            by_start.setdefault(tuple(w[:2]), []).append(w)

    def link(name: str) -> str | None:
        k = search_key(name)
        if k in keys:
            return keys[k]
        w = k.split()
        hits = [c for c in by_start.get(tuple(w[:2]), []) if c[:len(w)] == w[:len(c)]] if len(w) >= 2 else []
        return keys[" ".join(hits[0])] if len(hits) == 1 else None
    return link


def clubs_now(store: DataStore, link: pd.Series, teams: pd.Series) -> pd.Series:
    """Where each race player plays now. Understat lists a mid-season mover's clubs in no reliable order ("Paris
    Saint Germain,Rennes" for a Rennes striker), so the linked player's own club wins; without one, all are shown."""
    squad = dict(zip(store.players["player"], store.players["squad"]))
    return pd.Series([squad[p] if isinstance(p, str) else " / ".join(store.club(c.strip()) or c.strip() for c in str(t).split(","))
                      for p, t in zip(link, teams)], index=teams.index, dtype=object)


def ballon_dor(store: DataStore, limit: int = 30, trend_top: int = 10) -> dict:
    race = store.race
    if race is None or race.empty:
        return {"season": None, "team_data": False, "ucl_data": False, "rows": [], "history": [],
                "track_record": store.race_backtest, **_race_model(pd.DataFrame())}
    top = race.head(limit).copy()

    # link to StatTrick player pages where the names match (Understat and FBref spell some differently)
    top["player_name"] = top["player_name"].map(unescape)                 # Understat writes O&#039;Reilly
    top["stattrick_player"] = top["player_name"].map(_name_linker(store.players["player"], store.names))
    if "team_title" in top.columns:
        top["team_title"] = clubs_now(store, top["stattrick_player"], top["team_title"])

    history = []
    h = store.race_history
    if h is not None and not h.empty:
        season = str(race["season"].iloc[0]) if "season" in race.columns else None
        if season and "season" in h.columns:
            h = h[h["season"].astype(str) == season]
        for name in top["player_name"].head(trend_top):
            pts = h[h["player_name"] == name].sort_values("date")
            history.append({"player": name, "points": to_records(pts[["date", "rank", "race_score"]])})

    # movement since the previous snapshot
    prev_rank = {}
    if h is not None and not h.empty and h["date"].nunique() >= 2:
        prev_date = sorted(h["date"].unique())[-2]
        prev = h[h["date"] == prev_date]
        prev_rank = dict(zip(prev["player_name"], prev["rank"]))
    top["previous_rank"] = top["player_name"].map(prev_rank)

    return {
        "season": str(race["season"].iloc[0]) if "season" in race.columns else None,
        "team_data": bool(race["team"].notna().any()),
        "contenders": int(len(race)),
        "lead": float(_num(race["race_score"]).nlargest(2).diff().abs().iloc[-1]) if len(race) > 1 else None,
        "ucl_data": bool("part_ucl_output" in race.columns and race["part_ucl_output"].notna().any()),
        "track_record": store.race_backtest, **_race_model(race),
        "rows": to_records(top[[c for c in _race_fields() if c in top.columns]]),
        "history": history,
    }
