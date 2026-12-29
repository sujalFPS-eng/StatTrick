"""In-memory copy of the tables the API serves, plus the two engines built on them.

The pipeline rewrites the tables (daily stats, weekly values). Every STAMP_CHECK seconds the API
asks Neon when the pipeline last published; after a new run it pulls the newer data files
(api/live_data.py) and reloads everything in the background, so every tab moves to the new stats without a restart
and nobody waits for it.
It also reloads after CACHE_TTL seconds regardless. Everything here is
plain pandas with no Streamlit, so tests can build a store from synthetic frames
(DataStore(players_raw=...)) without a database.
"""
from __future__ import annotations

import logging
import re
import threading
import time

import numpy as np
import pandas as pd

from api import guard
from src import team_style
from src.similarity_engine import SHOWN
from src.common import DATA_DIR, FORECASTS_ON, PROFILE_SEASONS, SURE_MATCHES, bare_club, canon_club, canon_label, name_key, read_json

log = logging.getLogger("stattrick.api")

CACHE_TTL = 6 * 3600
STAMP_CHECK = 5 * 60            # how often to ask Neon whether a pipeline run has published

# Stats from the event feed, which covers only some seasons (goals prevented: since 2024-25).
DETAILED_STATS = [f"{s}_per90" for s in ("prgc", "prgp", "tkl", "int", "clr", "blk", "psxg_net")]
DEFENDING = ["tkl_per90", "int_per90", "clr_per90", "blk_per90"]
DETAIL_MIN = 450               # five full games: one clearance in a minute on the pitch is 90 per 90
MAX_GOALS_PREVENTED = 0.6      # per 90; a real season rarely passes 0.4, so anything beyond is a data error

# Letters that don't decompose into a base letter plus an accent, so name_key() would turn them into spaces.
_LETTERS = str.maketrans({"ø": "o", "Ø": "o", "ı": "i", "đ": "d", "Đ": "d", "ð": "d", "Ð": "d", "ł": "l", "Ł": "l", "ß": "ss",
                          "æ": "ae", "Æ": "ae", "œ": "oe", "Œ": "oe", "þ": "th", "Þ": "th", "’": "", "‘": "", "ʼ": "", "`": "", "´": ""})

# What fans type -> the player's name; used only when that player is in the data.
NICKNAMES = {"vini jr": "Vinicius Júnior", "vini": "Vinicius Júnior", "vinicius jr": "Vinicius Júnior", "kdb": "Kevin De Bruyne",
             "trent": "Trent Alexander-Arnold", "taa": "Trent Alexander-Arnold", "lewy": "Robert Lewandowski", "lewa": "Robert Lewandowski",
             "kvara": "Khvicha Kvaratskhelia", "vvd": "Virgil van Dijk", "auba": "Pierre-Emerick Aubameyang", "szobo": "Dominik Szoboszlai",
             "big gabi": "Gabriel Magalhães", "jude": "Jude Bellingham"}


MAX_PRICE_DRIFT = 0.25           # how far a price may move before last June's forecast no longer applies

# Transfermarkt writes club names out in full: "1. Fußballclub Heidenheim 1846", "Società Sportiva Lazio S.p.A."
_CLUB_FORMS = re.compile(r"^(1\. ?(FC|Fußballclub)|Fußballclub|Associazione Sportiva|Società Sportiva|Olympique|Deportivo|S\. A\. F\.|VfL|[A-Z]{2,4}) "
                         r"| (Saudi Football Club|Football Club|Sporting Club|Club|Calcio|Balompié|Alsace|S\.p\.A\.|[A-Z]{2,3}|\d{2,4})(?= |$)")
# Only what FotMob never writes: "PSV", "LA" or "Racing Club" are the name itself, and PSV without PSV is another club.
_LONG_FORMS = re.compile(r"^(1\. ?Fußballclub|Fußballclub|Associazione Sportiva|Società Sportiva|S\. A\. F\.) "
                         r"| (Saudi Football Club|Football Club|S\.p\.A\.|\d{4})(?= |$)")
_RESERVES = re.compile(r" (II|III|B|C|U\d\d)$")             # "Bayern München II", "Lyon B", "Chelsea U21"
_CLUB_SHORT = {"Stade Brestois": "Brest", "Espanyol Barcelona": "Espanyol", "1899 Hoffenheim": "Hoffenheim", "Ajax Amsterdam": "Ajax", "Feyenoord Rotterdam": "Feyenoord",
               "Beşiktaş Jimnastik Kulübü": "Beşiktaş", "Athlitiki Enosi Kifisias": "Kifisia"}


def search_key(text) -> str:
    """name_key() for typed names: "Ødegaard" -> "odegaard". pkeys keep name_key(), so stored keys don't change."""
    return name_key(str(text).translate(_LETTERS)) if text is not None else ""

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


def short_club(name: str, ours: dict[str, str]) -> str:
    """A full Transfermarkt club name as a fan says it, spelled like ours when we have the club (`ours`: search key -> label)."""
    second = _RESERVES.search(name)
    if second:                                    # a second team is not the first team
        return short_club(name[:second.start()], ours) + second.group()
    bare = _CLUB_FORMS.sub("", name)
    bare = _CLUB_SHORT.get(bare, bare)
    for n in (name, bare):
        hit = ours.get(search_key(n)) or ours.get(search_key(canon_club(n)))
        if hit:
            return hit
    return canon_club(bare if bare in _CLUB_SHORT.values() else _LONG_FORMS.sub("", name))


def settle_clubs(df: pd.DataFrame) -> pd.DataFrame:
    """Put players who have moved on at the club they play for now.

    Stats only cover the top five leagues, so `squad` is the last club we saw a player at. FotMob's own page
    (`tm_club`) is where he is today: Salah's last stats are Liverpool's, but he plays for Trabzonspor and is priced
    there. For them `squad` becomes today's club, `league` its league if it is one of ours and "" if not, and
    `left_club` the club the stats are from. The exception is a page that still shows a club he had before the one he
    is playing for this season: that page is behind, so `squad` stands and the price is from before the move
    (priced_at). Settled rows no longer count as a mismatch, so running this twice changes nothing."""
    if not {"tm_club_mismatch", "tm_club", "squad", "league", "last_season"} <= set(df.columns):
        return df
    df = df.copy()
    now = df["last_season"].astype(str) == str(df["last_season"].dropna().astype(str).max())
    ours = {search_key(c): c for c in df["squad"].dropna().astype(str).map(canon_club).unique()}
    leagues = df[now].groupby(df["squad"].astype(str).map(canon_club))["league"].agg(lambda s: s.mode().iloc[0]).to_dict()
    if "left_club" not in df.columns:
        df["left_club"] = None
    df["left_club"] = df["left_club"].astype(object)
    for i in df.index[(df["tm_club_mismatch"] == 1) & df["tm_club"].map(lambda c: isinstance(c, str) and bool(c))]:
        old, new = canon_club(str(df.at[i, "squad"])), short_club(df.at[i, "tm_club"], ours)
        past = [canon_club(c) for c in str(df.at[i, "past_clubs"] or "").split("|") if c] if "past_clubs" in df.columns else []
        if now[i] and new in past:
            continue
        if _RESERVES.sub("", new) == old:              # their own club's second team: they haven't gone anywhere
            df.at[i, "tm_club_mismatch"] = 0
            continue
        df.at[i, "squad"], df.at[i, "league"], df.at[i, "left_club"] = new, leagues.get(new, ""), old
        df.at[i, "tm_club_mismatch"] = 0
        if "past_clubs" in df.columns:
            df.at[i, "past_clubs"] = "|".join(dict.fromkeys(c for c in (*past, old) if c != new))
    return df


def with_shown_stats(df: pd.DataFrame) -> pd.DataFrame:
    """The playing-style stats under the names the app shows. The engines read the raw table, so they don't count them twice."""
    df = df.copy()
    for raw, name in SHOWN.items():
        if raw in df.columns:
            df[name] = pd.to_numeric(df[raw], errors="coerce")
    return df


def merge_twins(df: pd.DataFrame, timeline: pd.DataFrame, values: pd.DataFrame):
    """One row per person. The pipeline keys people on their spelling, so a player whose name changed between
    sources ("Andrew" / "Andy Robertson") arrives twice, with the detailed stats on one row and this season on
    the other. Same Transfermarkt name and birth date = same person: the active row with most minutes stays and
    takes over what only the other one recorded. Returns (players, timeline, values, {dropped name: kept name})."""
    if not {"tm_match_name", "dob", "pkey"} <= set(df.columns):
        return df, timeline, values, {}
    known = df["tm_match_name"].notna() & df["dob"].notna()
    dup = df[known & df[known].duplicated(["tm_match_name", "dob"], keep=False).reindex(df.index, fill_value=False)]
    names, pkeys, drop = {}, {}, []
    per90 = [c for c in df.columns if c.endswith("_per90")]
    for _, g in dup.groupby(["tm_match_name", "dob"]):
        order = g.assign(_exact=g.get("match_method", pd.Series(index=g.index, dtype=object)).isin(SURE_MATCHES)).sort_values(["active_now", "min", "_exact"], ascending=False).index
        i, rest = order[0], list(order[1:])
        for j in rest:
            fill = [c for c in per90 if pd.isna(df.at[i, c]) and pd.notna(df.at[j, c])]
            for c in fill:
                df.at[i, c] = df.at[j, c]
            if "adv_minutes_share" in df.columns and any(c in DETAILED_STATS for c in fill):
                df.at[i, "adv_minutes_share"] = min(1.0, df.at[j, "adv_minutes_share"] * df.at[j, "min"] / max(df.at[i, "min"], 1))
                if "has_advanced" in df.columns:
                    df.at[i, "has_advanced"] = df.at[j, "has_advanced"]
            names[df.at[j, "player"]], pkeys[df.at[j, "pkey"]] = df.at[i, "player"], df.at[i, "pkey"]
        drop += rest
    if not drop:
        return df, timeline, values, {}
    log.info("Merged %d duplicate players: %s", len(drop), ", ".join(f"{a} -> {b}" for a, b in names.items()))

    def rekey(t, by):
        """The kept player's rows first, their blanks filled from the duplicate's."""
        if t.empty or not {"pkey", *by} <= set(t.columns):
            return t
        t = t.assign(_dup=t["pkey"].isin(pkeys), pkey=t["pkey"].replace(pkeys)).sort_values("_dup", kind="stable")
        mine = t["pkey"].isin(set(pkeys.values()))
        return pd.concat([t[~mine], t[mine].groupby(["pkey", *by], as_index=False, sort=False).first()]).drop(columns="_dup")

    return df.drop(index=drop).reset_index(drop=True), rekey(timeline, ["season", "squad"]), rekey(values, ["date"]), names


def profile_seasons(timeline: pd.DataFrame) -> pd.DataFrame:
    """The seasons a player's overall numbers are built from; the timeline itself goes further back."""
    if "season" not in timeline.columns or timeline.empty:
        return timeline
    start = pd.to_numeric(timeline["season"].astype(str).str[:4], errors="coerce")
    return timeline[start > start.max() - PROFILE_SEASONS]


def blank_thin_stats(df: pd.DataFrame, timeline: pd.DataFrame) -> pd.DataFrame:
    """Detailed stats resting on less than DETAIL_MIN recorded minutes become blank, for everything the API shows
    (the engines keep the raw table and shrink small samples themselves). The seasons say how many minutes are
    behind each stat; without them, adv_minutes_share does."""
    if "min" not in df.columns:
        return df
    minutes = pd.to_numeric(df["min"], errors="coerce")
    share = pd.to_numeric(df["adv_minutes_share"], errors="coerce").fillna(0.0) if "adv_minutes_share" in df.columns else 1.0
    df["detail_minutes"] = (minutes * share).round()
    seasons = {"pkey", "min"} <= set(timeline.columns) and "pkey" in df.columns
    for c in (c for c in DETAILED_STATS if c in df.columns):
        behind = df["detail_minutes"]
        if seasons and c in timeline.columns:
            recorded = timeline[timeline[c].notna()].groupby("pkey")["min"].sum()
            behind = df["pkey"].map(recorded).fillna(0.0).where(df["pkey"].isin(timeline["pkey"]), behind)
        df[c] = pd.to_numeric(df[c], errors="coerce").where(behind >= DETAIL_MIN)
    if "psxg_net_per90" in df.columns:
        df["psxg_net_per90"] = df["psxg_net_per90"].where(df["psxg_net_per90"].abs() <= MAX_GOALS_PREVENTED)
    return df


def date_forecasts(df: pd.DataFrame) -> pd.DataFrame:
    """Forecasts are made each June for the June after, but prices now update monthly. The change is counted from
    today's price, so it agrees with the price next to it, and a forecast made on a price that has since moved by
    more than MAX_PRICE_DRIFT is dropped: it answers a question nobody is asking any more.
    While FORECASTS_ON is off, tables built before the switch lose their forecasts here."""
    if not FORECASTS_ON:
        return df.drop(columns=[c for c in df.columns if c.startswith("forecast_")])
    if not {"forecast_value_m", "forecast_base_value_m", "actual_value_m"} <= set(df.columns):
        return df
    price, base = pd.to_numeric(df["actual_value_m"], errors="coerce"), pd.to_numeric(df["forecast_base_value_m"], errors="coerce")
    stale = (price / base - 1).abs() > MAX_PRICE_DRIFT
    if "forecast_base_date" in df.columns:
        made = pd.to_datetime(df["forecast_base_date"], errors="coerce")
        df["forecast_for"] = (made + pd.DateOffset(years=1)).dt.strftime("%Y-%m-%d").where(made.notna(), None)
    df["forecast_change_pct"] = 100 * (pd.to_numeric(df["forecast_value_m"], errors="coerce") / price - 1)
    df.loc[stale, [c for c in df.columns if c.startswith("forecast_")]] = None
    return df


# FotMob's position names (as fotmob_values.csv stores them) -> pos_clean
FOTMOB_POSITIONS = {
    "Goalkeeper": "GK", "Centre-Back": "CB", "Left-Back": "FULLBACK", "Right-Back": "FULLBACK", "Defensive Midfield": "CDM",
    "Central Midfield": "CM", "Attacking Midfield": "CAM", "Left Winger": "WINGER", "Right Winger": "WINGER",
    "Left Midfield": "WINGER", "Right Midfield": "WINGER", "Centre-Forward": "ST", "Second Striker": "ST"}


def add_fotmob_bio(race: pd.DataFrame, season: pd.DataFrame, bios: pd.DataFrame, today: pd.Timestamp | None = None) -> pd.DataFrame:
    """Age and position from FotMob for everyone in the race, so an under-21 or strikers list isn't limited to the
    players StatTrick prices. `season` (fotmob_YYZZ.csv) links names to ids, `bios` (fotmob_values.csv) ids to bios."""
    ids = season[["player_name", "team_title", "fotmob_id"]].drop_duplicates(["player_name", "team_title"], keep=False)
    bio = bios.drop_duplicates("fotmob_id").assign(
        fotmob_age=lambda d: ((today or pd.Timestamp.now()) - pd.to_datetime(d["date_of_birth"], errors="coerce")).dt.days / 365.25,
        fotmob_position=lambda d: d["sub_position"].map(FOTMOB_POSITIONS))
    out = race.merge(ids, on=["player_name", "team_title"], how="left", suffixes=("_old", ""))
    return out.merge(bio[["fotmob_id", "fotmob_age", "fotmob_position"]], on="fotmob_id", how="left")


def load_race() -> tuple[pd.DataFrame | None, pd.DataFrame | None]:
    """The Ballon d'Or race, computed from the FotMob or Understat files in data/ (cheap: a few ms), plus
    the weekly history the pipeline appends to. Missing files leave the race empty."""
    from src.ballon_dor import HISTORY_PATH, compute_race, load_inputs
    try:
        race = compute_race(*load_inputs())
        files = sorted(DATA_DIR.glob("fotmob_[0-9][0-9][0-9][0-9].csv"))
        if files and (DATA_DIR / "fotmob_values.csv").exists():
            race = add_fotmob_bio(race, pd.read_csv(files[-1]), pd.read_csv(DATA_DIR / "fotmob_values.csv"))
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
        timeline = timeline if timeline is not None else pd.DataFrame()
        values = value_history if value_history is not None else pd.DataFrame(columns=["pkey", "date", "value_m"])
        merged, self.timeline, self.value_history, self.merged_names = merge_twins(
            with_shown_stats(settle_clubs(clean_players(players_raw))), with_shown_stats(timeline), values)
        self.players = date_forecasts(blank_thin_stats(merged, profile_seasons(self.timeline)))
        self.current_season = (str(self.players["last_season"].max())
                               if "last_season" in self.players.columns and len(self.players) else None)
        self.sim_engine = sim_engine
        self.fit_engine = fit_engine
        self.metrics = metrics or {}
        self.race = race if race is not None else pd.DataFrame()
        self.race_history = race_history if race_history is not None else pd.DataFrame()
        self.race_backtest = read_json(DATA_DIR / "ballon_dor_backtest.json")
        self.loaded_at = self.checked_at = time.time()
        self.published_at = None          # the pipeline run this store reflects (api/live_data.py)
        self.fair_defending = self._fair_defending()
        self._units: dict[bool, pd.DataFrame] = {}
        self._styles: pd.DataFrame | None = None
        self._by_name = {p: i for i, p in enumerate(self.players["player"])}
        self.names = self._known_names()
        self._by_key: dict[str, list[str]] = {}
        for p, keys in self.names.items():
            for k in keys:
                self._by_key.setdefault(k, []).append(p)
        here = self.players if "league" not in self.players.columns else self.players[self.players["league"] != ""]
        self.leagues = sorted(here["league"].dropna().unique()) if "league" in here.columns else []
        self.clubs = sorted(here.get("squad", pd.Series(dtype=str)).dropna().unique())       # clubs of our leagues only
        self._clubs = {search_key(c): c for c in self.clubs}
        self.players["priced_at"] = self._priced_at()
        if "left_club" not in self.players.columns:
            self.players["left_club"] = None
        # changed clubs since the price or the stats, so the two don't belong together: never call these a bargain
        self.players["moved"] = self.players["left_club"].notna() | (
            self.players["tm_club_mismatch"] == 1 if "tm_club_mismatch" in self.players.columns else False)

    def _fair_defending(self) -> pd.DataFrame:
        """The defending stats with all of what a player's teams add to them taken out (see LearnedDistance), and his minutes."""
        model, df = getattr(self.sim_engine, "learned", None), self.players
        cols = [c for c in DEFENDING if c in df.columns]
        if not model or "pos_clean" not in df.columns or not cols:
            return pd.DataFrame(index=df.index)
        return model.without_team(df[cols].astype(float), df, share=1.0).assign(min=df["min"])

    def _priced_at(self) -> pd.Series:
        """The club a player had when their price was set, for those who have moved since; None for everyone else,
        also when FotMob's page names no club, as it does for a player between two clubs.
        Only pages that have not caught up with a move are left here, see settle_clubs."""
        df = self.players
        if "tm_club_mismatch" not in df.columns:
            return pd.Series(None, index=df.index, dtype=object)
        old = df["tm_club"] if "tm_club" in df.columns else pd.Series(None, index=df.index, dtype=object)
        return pd.Series([self._short_club(c) if m == 1 and isinstance(c, str) and c else None
                          for m, c in zip(df["tm_club_mismatch"], old)], index=df.index, dtype=object)

    def _known_names(self) -> dict[str, list[str]]:
        """Every spelling a player answers to, as search keys: own name first, then known-as, duplicates, nicknames."""
        df = self.players
        known_as = df["tm_match_name"] if "tm_match_name" in df.columns else [None] * len(df)
        out = {p: [re.sub(r" \(.*", "", p), p, a] for p, a in zip(df["player"], known_as)}
        for dropped, kept in self.merged_names.items():
            out[kept].append(dropped)
        for p, a in zip(df["player"], known_as):             # "Cucho", FotMob's "Juan Hernández": fans type "Cucho Hernández"
            if isinstance(a, str) and " " not in p and " " in a:
                out[p].append(f"{p} {a.split()[-1]}")
        for nick, p in NICKNAMES.items():
            if p in out:
                out[p].append(nick)
        return {p: list(dict.fromkeys(filter(None, (search_key(n) for n in names if isinstance(n, str))))) for p, names in out.items()}

    def _short_club(self, name: str) -> str:
        return short_club(name, self._clubs)

    # -- construction ----------------------------------------------------------------
    @classmethod
    def from_database(cls) -> "DataStore":
        # Imported here: src.database needs DATABASE_URL at import time, and tests have none.
        from src.database import read_table
        from src.similarity_engine import PlayerSimilarityEngine
        from src.system_fit import SystemFitEngine

        def named(df):                         # tables written before a club was renamed
            df.columns = [c.lower() for c in df.columns]
            return df.assign(player=df["player"].map(canon_label, na_action="ignore")) if "player" in df.columns else df

        raw = settle_clubs(named(read_table("players_master")))

        try:
            tl = read_table("player_timeline",
                            columns=lambda c: c.lower() in TIMELINE_COLS or c.lower().endswith("_per90"))
            tl = named(tl)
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
    def find(self, player: str) -> str | None:
        """The player's name as we show it: exact, a merged duplicate's, or any spelling only one player has."""
        player = canon_label(player)
        if player in self._by_name:
            return player
        if player in self.merged_names:
            return self.merged_names[player]
        hits = self._by_key.get(search_key(player), [])
        own = [p for p in hits if self.names[p][0] == search_key(player)]
        if not hits:                           # "Kang In Lee" for Lee Kang-in
            hits = self.any_order(player)
        return hits[0] if len(hits) == 1 else own[0] if len(own) == 1 else None

    def any_order(self, text: str) -> list[str]:
        """Players with exactly these words in their name, in any order."""
        words = sorted(search_key(text).split())
        return [p for p, keys in self.names.items() if any(sorted(k.split()) == words for k in keys)] if len(words) > 1 else []

    def row(self, player: str) -> pd.Series | None:
        i = self._by_name.get(self.find(player))
        return None if i is None else self.players.iloc[i]

    def club(self, name: str) -> str | None:
        """The club's label in the data for any casing or common spelling, None if we have nobody there."""
        key = search_key(name)
        return next((c for k in (key, bare_club(key)) if (c := self._clubs.get(k) or self._clubs.get(search_key(canon_club(k))))), None)

    def club_units(self, active_only: bool = True) -> pd.DataFrame:
        """Every club's position units (src/gap_analysis.py), kept: they are the same whichever club is asked about."""
        if active_only not in self._units:
            from src.gap_analysis import unit_profiles
            self._units[active_only] = unit_profiles(self.players[self.players["active_now"].astype(bool)] if active_only else self.players)
        return self._units[active_only]

    def styles(self) -> pd.DataFrame:
        """How the clubs play this season against each other (src/team_style.py), read once."""
        if self._styles is None:
            z = team_style.now(team_style.scores(team_style.load()))
            z.index = [self._short_club(c) for c in z.index]
            self._styles = z
        return self._styles

    def recruitable(self, active_only: bool = True) -> set:
        df = self.players
        return set(df.loc[df["active_now"].astype(bool), "player"]) if active_only else set(df["player"])

    def profiled_clubs(self) -> list[str]:
        if self.fit_engine is None or "squad" not in getattr(self.fit_engine, "club_profiles", pd.DataFrame()).columns:
            return []
        named = set(self.fit_engine.club_profiles["squad"].dropna().astype(str))
        return sorted(named & set(self.fit_engine.club_fit.squads))          # clubs with players this season


_lock = threading.Lock()
_store: DataStore | None = None


class NotReady(Exception):
    """Nothing is loaded yet and the last try just failed. The next one is a few seconds away."""


_loading = guard.Breaker(fails=1, rest=10)      # everyone waits on _lock, so they mustn't each try a database that is out


def _reload() -> DataStore:
    from api import live_data
    stamp = live_data.refresh()                  # newer data files from Neon, when serving
    store = DataStore.from_database()
    store.published_at, store.checked_at = stamp, time.time()
    return store


def warm(store: DataStore) -> None:
    """Work out the stories ahead of time: they are the slowest answer, and the home page asks for them."""
    try:
        from api import stories
        stories.stories(store)
    except Exception:                                                     # noqa: BLE001
        log.exception("Preparing the stories failed")


_refresher: threading.Thread | None = None


def _refresh(old: DataStore) -> None:
    """Swap in new data if there is any. Visitors keep getting the old store until the new one is ready."""
    global _store
    from api import live_data
    try:
        if time.time() - old.loaded_at <= CACHE_TTL:
            stamp = live_data.published_stamp()
            if stamp is None or stamp == getattr(old, "published_at", None):
                return
            log.info("Pipeline published new data; reloading")
        new = _reload()
        warm(new)
    except Exception:                            # keep serving the old data; the next check tries again
        log.exception("Reloading data failed")
        return
    with _lock:
        if _store is old:
            _store = new


def get_store() -> DataStore:
    """The shared store. Only the very first caller waits for it to load. After that a check every STAMP_CHECK
    seconds reloads it in the background, when it is older than CACHE_TTL or the pipeline has published a run."""
    global _store, _refresher
    with _lock:
        if _store is None:
            if not _loading.closed():
                raise NotReady
            try:
                _store = _reload()
            except Exception:
                _loading.failed()
                raise
            _loading.worked()
        elif time.time() - getattr(_store, "checked_at", 0) > STAMP_CHECK and not (_refresher and _refresher.is_alive()):
            _store.checked_at = time.time()
            _refresher = threading.Thread(target=_refresh, args=(_store,), daemon=True)
            _refresher.start()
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
