"""In-memory copy of the tables the API serves, plus the two engines built on them.

The pipeline rewrites the tables once a week, so the API loads them once and reloads them
after CACHE_TTL seconds, the same 6 hours the Streamlit app caches for. Everything here is
plain pandas with no Streamlit, so tests can build a store from synthetic frames
(DataStore(players_raw=...)) without a database.
"""
from __future__ import annotations

import threading
import time

import numpy as np
import pandas as pd

from src.common import DATA_DIR, canon_club, read_json

CACHE_TTL = 6 * 3600

# Columns the Fit & form view needs from the (very wide) player_timeline table.
TIMELINE_COLS = {"pkey", "player", "season", "squad", "min"}


def clean_players(df: pd.DataFrame) -> pd.DataFrame:
    """players_master tidied the same way the Streamlit app's load_data() does it."""
    df = df.copy()
    df.columns = [c.lower() for c in df.columns]
    df = df.loc[:, ~df.columns.duplicated()].copy()

    if "pos_clean" not in df.columns:
        pos_cols = [c for c in df.columns if c.startswith("pos_clean_")]
        df["pos_clean"] = (df[pos_cols].idxmax(axis=1).str.replace("pos_clean_", "") if pos_cols else "MF")
    if "league" not in df.columns:
        league_cols = [c for c in df.columns if c.startswith("league_")]
        df["league"] = (df[league_cols].idxmax(axis=1).str.replace("league_", "") if league_cols else "Unknown")
    if "player" not in df.columns and "fb_name" in df.columns:
        df["player"] = df["fb_name"]

    df["pos_clean"] = df["pos_clean"].astype(str).str.upper()
    df["squad"] = df["squad"].astype(str).map(canon_club)
    df["league"] = df["league"].astype(str).str.strip()
    df = df.dropna(subset=["player"]).drop_duplicates(subset=["player"]).reset_index(drop=True)

    current = str(df["last_season"].max()) if "last_season" in df.columns and len(df) else None
    df["active_now"] = (df["last_season"].astype(str) == current) if current else True
    return df


def load_race() -> tuple[pd.DataFrame | None, pd.DataFrame | None]:
    """The Ballon d'Or race, computed from the FotMob or Understat files in data/ (cheap: a few ms), plus
    the weekly history the pipeline appends to. Missing files leave the race empty."""
    from src.ballon_dor import HISTORY_PATH, compute_race, load_inputs
    try:
        race = compute_race(*load_inputs())
    except (FileNotFoundError, KeyError, ValueError):
        race = None
    history = pd.read_csv(HISTORY_PATH) if HISTORY_PATH.exists() else None
    return race, history


class DataStore:
    """Everything one request needs. Build with DataStore.from_database() in production."""

    def __init__(self, players_raw: pd.DataFrame, timeline: pd.DataFrame | None = None,
                 value_history: pd.DataFrame | None = None, sim_engine=None, fit_engine=None,
                 metrics: dict | None = None, race: pd.DataFrame | None = None,
                 race_history: pd.DataFrame | None = None):
        self.players = clean_players(players_raw)
        self.current_season = (str(self.players["last_season"].max())
                               if "last_season" in self.players.columns and len(self.players) else None)
        self.timeline = timeline if timeline is not None else pd.DataFrame()
        self.value_history = (value_history if value_history is not None
                              else pd.DataFrame(columns=["pkey", "date", "value_m"]))
        self.sim_engine = sim_engine
        self.fit_engine = fit_engine
        self.metrics = metrics or {}
        self.race = race if race is not None else pd.DataFrame()
        self.race_history = race_history if race_history is not None else pd.DataFrame()
        self.race_backtest = read_json(DATA_DIR / "ballon_dor_backtest.json")
        self.loaded_at = time.time()
        self._by_name = {p: i for i, p in enumerate(self.players["player"])}

    # -- construction ----------------------------------------------------------------
    @classmethod
    def from_database(cls) -> "DataStore":
        # Imported here: src.database needs DATABASE_URL at import time, and tests have none.
        from src.database import read_table
        from src.similarity_engine import PlayerSimilarityEngine
        from src.system_fit import SystemFitEngine

        raw = read_table("players_master")

        try:
            tl = read_table("player_timeline",
                            columns=lambda c: c.lower() in TIMELINE_COLS or c.lower().endswith("_per90"))
            tl.columns = [c.lower() for c in tl.columns]
            if "squad" in tl.columns:
                tl["squad"] = tl["squad"].astype(str).map(canon_club)
        except ValueError:
            tl = pd.DataFrame()

        try:
            vh = read_table("player_value_history")
            vh["date"] = pd.to_datetime(vh["date"], errors="coerce")
            vh = vh.dropna(subset=["date"])
        except Exception:                      # table not built yet
            vh = None

        fit = SystemFitEngine(df=raw)
        if "squad" in fit.club_profiles.columns:
            fit.club_profiles["squad"] = fit.club_profiles["squad"].map(canon_club)

        race, race_history = load_race()
        return cls(players_raw=raw, timeline=tl, value_history=vh,
                   sim_engine=PlayerSimilarityEngine(df=raw), fit_engine=fit,
                   metrics=read_json(DATA_DIR / "model_metrics.json", default={}),
                   race=race, race_history=race_history)

    # -- lookups -----------------------------------------------------------------------
    def row(self, player: str) -> pd.Series | None:
        i = self._by_name.get(player)
        return None if i is None else self.players.iloc[i]

    def recruitable(self, active_only: bool = True) -> set:
        df = self.players
        return set(df.loc[df["active_now"].astype(bool), "player"]) if active_only else set(df["player"])

    def profiled_clubs(self) -> list[str]:
        if self.fit_engine is None or "squad" not in getattr(self.fit_engine, "club_profiles", pd.DataFrame()).columns:
            return []
        return sorted(self.fit_engine.club_profiles["squad"].dropna().astype(str).unique().tolist())


_lock = threading.Lock()
_store: DataStore | None = None


def get_store() -> DataStore:
    """The shared store, (re)loaded from Neon when missing or older than CACHE_TTL."""
    global _store
    with _lock:
        if _store is None or time.time() - _store.loaded_at > CACHE_TTL:
            _store = DataStore.from_database()
        return _store


def set_store(store: DataStore | None) -> None:
    """Swap the shared store (tests, or a forced refresh)."""
    global _store
    with _lock:
        _store = store


def to_records(df: pd.DataFrame) -> list[dict]:
    """JSON-safe rows: NaN/inf become null, numpy scalars become Python numbers."""
    if df is None or df.empty:
        return []
    out = df.replace([np.inf, -np.inf], np.nan).astype(object).where(lambda d: d.notna(), None)
    return [{k: _py(v) for k, v in r.items()} for r in out.to_dict(orient="records")]


def _py(v):
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return None if not np.isfinite(v) else float(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, float) and not np.isfinite(v):
        return None
    return v
