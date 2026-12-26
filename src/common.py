"""Shared helpers: one place for name / club / league / season normalisation.

Every stage (valuation, similarity, system fit, app) imports from here so the
same club or player can never end up under two different labels again.
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
import unicodedata
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
# STATTRICK_DATA_DIR: the API server reads from data/.live, kept current from Neon (api/live_data.py)
DATA_DIR = Path(os.getenv("STATTRICK_DATA_DIR") or ROOT / "data")


# The 12-month price forecast is off, everywhere. FotMob changed how it prices players on 1 January 2026 (62% of
# players moved more than 25% that month) and the model learned from both sides of that jump: on 2026 prices it
# misses by about twice as much as guessing no change. Retrain it on prices from one method (12 clean months exist
# from 2027) before turning this back on, together with FORECASTS_ON in web/src/lib/flags.ts.
FORECASTS_ON = False


# --------------------------------------------------------------------------- dates
def today() -> date:
    """Pipeline 'today'. Override with STATTRICK_TODAY=YYYY-MM-DD for reproducible runs."""
    override = os.getenv("STATTRICK_TODAY")
    return datetime.strptime(override, "%Y-%m-%d").date() if override else date.today()


def current_season_start() -> int:
    """Start year of the season in progress (Jul-Dec 2026 -> 2026, Jan-Jun 2027 -> 2026)."""
    t = today()
    return t.year if t.month >= 7 else t.year - 1


def infer_live_season_start(max_minutes) -> int:
    """Which season does FBref's un-dated 'current' table belong to?

    The calendar says a new season starts on 1 July, but FBref keeps showing the finished season
    until the new one kicks off. In July/August, a table where someone already has more than ten
    matches of minutes is therefore still LAST season - labelling it as the new one would file a
    whole finished season under the wrong year."""
    cur = current_season_start()
    try:
        played = float(max_minutes)
    except (TypeError, ValueError):
        return cur
    if today().month in (7, 8) and played > 900:
        return cur - 1
    return cur


def season_label(start: int) -> str:
    return f"{start}-{start + 1}"


def canon_season(value) -> str | None:
    """'2023-24' / '2023-2024' / 2023 -> '2023-2024'."""
    m = re.match(r"\s*(\d{4})", str(value))
    if not m:
        return None
    y = int(m.group(1))
    return f"{y}-{y + 1}"


def season_start(season: str) -> int:
    return int(str(season)[:4])


# Recency weights by "seasons ago" (0 = season in progress). Same shape as the
# original hand-written dict, but derived from the calendar so it never goes stale.
PROFILE_SEASONS = 6            # a player's numbers cover this many seasons, the one in progress included
_WEIGHTS = {0: 1.00, 1: 0.85, 2: 0.65, 3: 0.45, 4: 0.25, 5: 0.10}


def season_weight(season: str, now: int | None = None) -> float:
    """now: start year of the season to look back from (default: the one in progress)."""
    ago = (current_season_start() if now is None else now) - season_start(season)
    return _WEIGHTS.get(ago, 0.05 if ago > 5 else 1.0)


# --------------------------------------------------------------------------- names
def strip_accents(text) -> str:
    if text is None or (isinstance(text, float) and np.isnan(text)):
        return ""
    return "".join(
        c for c in unicodedata.normalize("NFKD", str(text)) if unicodedata.category(c) != "Mn"
    )


# How a player was matched to a market value: by FotMob's player id, or by exact name. The rest are guesses.
SURE_MATCHES = ("fotmob_id", "exact")


def name_key(text) -> str:
    """Accent-stripped, lower-case, punctuation-free key used for matching people."""
    if text is None or (isinstance(text, float) and np.isnan(text)):
        return ""
    return _name_key(str(text))


@lru_cache(maxsize=32768)                      # loading asks for the same names many times over
def _name_key(text: str) -> str:
    s = strip_accents(text).lower().replace("-", " ").replace("'", "")
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def make_pkey(name: pd.Series, born: pd.Series) -> pd.Series:
    """Player identity = accent-free name + birth year (so two 'Aaron Ramsey's stay two people)."""
    b = pd.to_numeric(born, errors="coerce").astype("Int64").astype(str).replace("<NA>", "na")
    return name.map(name_key) + "|" + b


# --------------------------------------------------------------------------- clubs
# The one list of club names: pages, charts, videos and the search all read it. The label is the name a fan
# writes, never a source's abbreviation; keys are name_key() of every other way to write it.
_CLUB_ALIASES = {
    "newcastle": "Newcastle United", "newcastle united": "Newcastle United",
    "manchester united": "Manchester United", "man utd": "Manchester United",
    "man city": "Manchester City",
    "paris sg": "Paris Saint-Germain", "paris s g": "Paris Saint-Germain", "paris saint germain": "Paris Saint-Germain", "psg": "Paris Saint-Germain",
    "west ham united": "West Ham", "tottenham hotspur": "Tottenham", "spurs": "Tottenham",
    "nottingham": "Nottingham Forest", "nottingham forest": "Nottingham Forest", "nottham forest": "Nottingham Forest",
    "eintracht frankfurt": "Eintracht Frankfurt", "frankfurt": "Eintracht Frankfurt",
    "stade rennais fc": "Rennes", "stade rennais": "Rennes",
    # Understat spellings
    "alaves": "Alavés", "borussia m gladbach": "Borussia Mönchengladbach", "m gladbach": "Borussia Mönchengladbach", "west brom": "West Bromwich Albion", "fc cologne": "Köln",
    "fc heidenheim": "Heidenheim", "parma calcio 1913": "Parma", "rasenballsport leipzig": "RB Leipzig",
    "real oviedo": "Real Oviedo", "verona": "Hellas Verona", "vfb stuttgart": "Stuttgart",
    "coventry": "Coventry City", "deportivo la coruna": "Deportivo A Coruña", "hull": "Hull City",
    "ipswich": "Ipswich Town", "malaga": "Málaga", "paderborn": "Paderborn",
    "racing santander": "Racing Santander",
    "real betis": "Real Betis", "sheffield united": "Sheffield United",
    "st pauli": "St. Pauli", "fc st pauli": "St. Pauli",
    "brighton and hove albion": "Brighton", "brighton hove albion": "Brighton",
    "wolverhampton wanderers": "Wolves", "leeds": "Leeds United",
    "ac milan": "Milan", "inter milan": "Inter", "internazionale": "Inter",
    "borussia monchengladbach": "Borussia Mönchengladbach", "monchengladbach": "Borussia Mönchengladbach",
    "bayern munchen": "Bayern Munich", "fc bayern munchen": "Bayern Munich", "afc bournemouth": "Bournemouth",
    "borussia dortmund": "Borussia Dortmund", "bayer leverkusen": "Bayer Leverkusen",
    "atletico de madrid": "Atlético Madrid", "atletico madrid": "Atlético Madrid",
    "athletic bilbao": "Athletic Club", "celta de vigo": "Celta Vigo",
    "1 fc koln": "Köln", "fc koln": "Köln", "koln": "Köln",
    "olympique lyonnais": "Lyon", "olympique de marseille": "Marseille", "as monaco": "Monaco",
    # FotMob's spellings up to 2025-26
    "fc augsburg": "Augsburg", "bayer 04 leverkusen": "Bayer Leverkusen", "1 fc union berlin": "Union Berlin",
    "1 fsv mainz 05": "Mainz 05", "dsc arminia bielefeld": "Arminia Bielefeld", "arminia bielefeld": "Arminia Bielefeld", "fc schalke 04": "Schalke 04",
    "sv werder bremen": "Werder Bremen", "sport club freiburg": "Freiburg", "sc freiburg": "Freiburg",
    "tsg 1899 hoffenheim": "Hoffenheim", "tsg hoffenheim": "Hoffenheim", "vfl wolfsburg": "Wolfsburg", "vfl bochum 1848": "Bochum",
    "vfl bochum": "Bochum", "1 fc heidenheim 1846": "Heidenheim", "sv darmstadt 98": "Darmstadt", "darmstadt": "Darmstadt",
    "spvgg greuther furth": "Greuther Fürth", "1 fc nurnberg": "Nürnberg", "hannover 96": "Hannover 96",
    "granada cf": "Granada", "real valladolid": "Real Valladolid", "st etienne": "Saint-Étienne", "deportivo alaves": "Alavés",
    "deportivo a coruna": "Deportivo A Coruña", "racing de santander": "Racing Santander", "valencia cf": "Valencia",
    "ingolstadt": "Ingolstadt", "sc paderborn 07": "Paderborn",
    # FBref's and older labels of ours: still in the database, in shared links and in saved files
    "newcastle utd": "Newcastle United", "sheffield utd": "Sheffield United", "eint frankfurt": "Eintracht Frankfurt", "dep a coruna": "Deportivo A Coruña",
    "racing sant": "Racing Santander", "betis": "Real Betis", "gladbach": "Borussia Mönchengladbach", "dortmund": "Borussia Dortmund", "bvb": "Borussia Dortmund",
    "leverkusen": "Bayer Leverkusen", "arminia": "Arminia Bielefeld", "oviedo": "Real Oviedo", "valladolid": "Real Valladolid", "fc ingolstadt 04": "Ingolstadt",
    "darmstadt 98": "Darmstadt", "paderborn 07": "Paderborn",
    # As fans type them
    "manchester utd": "Manchester United", "man united": "Manchester United", "man u": "Manchester United", "nottm forest": "Nottingham Forest", "notts forest": "Nottingham Forest",
    "paris st germain": "Paris Saint-Germain", "bayern": "Bayern Munich", "borussia moenchengladbach": "Borussia Mönchengladbach", "cologne": "Köln",
    "atleti": "Atlético Madrid", "atletico": "Atlético Madrid", "bilbao": "Athletic Club", "barca": "Barcelona", "fc barcelona": "Barcelona",
    "deportivo de la coruna": "Deportivo A Coruña", "la coruna": "Deportivo A Coruña", "juve": "Juventus", "as roma": "Roma", "ssc napoli": "Napoli", "inter milano": "Inter",
    "villa": "Aston Villa", "paris": "Paris Saint-Germain", "koeln": "Köln", "olympique marseille": "Marseille", "olympique lyon": "Lyon", "leeds utd": "Leeds United",
    "west ham utd": "West Ham", "wolverhampton": "Wolves", "brighton and hove": "Brighton", "athletic club bilbao": "Athletic Club", "real betis balompie": "Real Betis",
    "mufc": "Manchester United", "mcfc": "Manchester City", "lfc": "Liverpool", "cfc": "Chelsea", "thfc": "Tottenham", "nufc": "Newcastle United", "avfc": "Aston Villa",
    "nffc": "Nottingham Forest", "whufc": "West Ham", "lufc": "Leeds United", "hsv": "Hamburger SV", "hamburg": "Hamburger SV", "sge": "Eintracht Frankfurt", "losc": "Lille",
    "losc lille": "Lille", "om": "Marseille", "ol": "Lyon", "stade brestois 29": "Brest", "stade brestois": "Brest", "rc strasbourg alsace": "Strasbourg", "acm": "Milan",
}
_CANON_BY_KEY = {name_key(v): v for v in _CLUB_ALIASES.values()}


def canon_club(name) -> str:
    if name is None or (isinstance(name, float) and np.isnan(name)):
        return ""
    raw = str(name).strip()
    k = name_key(raw)
    return _CLUB_ALIASES.get(k) or _CANON_BY_KEY.get(k) or raw


_CLUB_FORMS = {"fc", "cf", "afc"}


def bare_club(key: str) -> str:
    """A name_key() without the FC people add to a club: "liverpool fc" -> "liverpool". Try the whole name first: Paris FC isn't Paris."""
    words = key.split()
    while len(words) > 1 and words[-1] in _CLUB_FORMS:
        words.pop()
    while len(words) > 1 and words[0] in _CLUB_FORMS:
        words.pop(0)
    return " ".join(words)


def canon_label(name) -> str:
    """A name that ends in its club, as two namesakes are told apart: "Vitinha (Paris S-G)" -> "Vitinha (Paris Saint-Germain)"."""
    return re.sub(r" \((.+)\)$", lambda m: f" ({canon_club(m.group(1))})", str(name))


def club_aliases() -> dict[str, list[str]]:
    """{label: the other ways to write it}, for searches."""
    out: dict[str, list[str]] = {}
    for key, label in _CLUB_ALIASES.items():
        if key != name_key(label):
            out.setdefault(label, []).append(key)
    return out


# --------------------------------------------------------------------------- leagues
_LEAGUES = {
    "premier league": "Premier League", "la liga": "La Liga", "serie a": "Serie A",
    "bundesliga": "Bundesliga", "ligue 1": "Ligue 1",
}


def canon_league(value) -> str:
    """'eng Premier League' / 'Premier League' / 'de Bundesliga' -> 'Premier League' / 'Bundesliga'."""
    s = re.sub(r"^[a-z]{2,3}\s+", "", str(value).strip())
    return _LEAGUES.get(s.lower(), s)


# --------------------------------------------------------------------------- positions
POS_GROUP = {
    "GK": "GK", "CB": "DEF", "FULLBACK": "DEF",
    "CDM": "MID", "CM": "MID", "CAM": "MID", "WINGER": "ATT", "ST": "ATT",
}


def fbref_pos_group(pos) -> str:
    first = str(pos).upper().replace(" ", "").split(",")[0][:2]
    return {"GK": "GK", "DF": "DEF", "MF": "MID", "FW": "ATT"}.get(first, "MID")


# --------------------------------------------------------------------------- misc
def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str))


def read_json(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except Exception:
        return default
