"""Curler, the daily guess-the-player game: which player on which day, and the six clues.

A career is drawn as one line, the player's market value over the years. The clues come from data we
already hold: FotMob's value history (its team ids give the clubs), Transfermarkt's June 2026 snapshot
(country, height, foot, caps), Understat's season files (goals, assists, games), FotMob's trophy lists and
shirt numbers, and the same value history again for famous teammates (two careers at one club at one time).

A legend's career (src/build_legends.py, from Wikidata) has no market values: it is drawn as spells at clubs with
games and goals. The first Sunday of a month belongs to one, and so does every eighth extra puzzle.

Outputs
  data/game_puzzles.json.gz   {date: puzzle}, a year ahead. A puzzle is frozen from FREEZE_DAYS before its
                              day, so a data refresh never changes one that people are playing.
  data/game_extra.json.gz     {key: puzzle}, players with no day in the calendar, for people who want to play on.
                              Easiest first. The key doesn't say who it is.
  data/game_players.json.gz   everyone who can be guessed, legends too: name, clubs, age, position, country, value line

Hand-kept inputs
  data/game_early_clubs.json  FotMob id -> clubs a player had a first-team match for before the value history starts, in order.
                              An empty list means there were none. A possible answer who isn't in the file is printed by
                              the run and gets no new day until somebody looks them up (FotMob's player page, "Senior career").
  data/game_clubs.json        FotMob team id -> club name; null = youth or reserve side (left out of careers).
                              FotMob gives ids only. Names come from matching its history to Transfermarkt's by
                              player and date. A player with a club id that isn't here can't be an answer.
  data/game_blocklist.json    FotMob player ids that must never be an answer. Holds players whose clubs
                              differ between FotMob and Transfermarkt; add any mistake a visitor reports.

Usage:  python src/build_game.py            # after src/ingest_fotmob_values.py
        python src/build_game.py --replan   # once, by hand, after making the rules below easier: days harder than they now ask for get a new player
"""
from __future__ import annotations

import gzip
import hashlib
import json
import random
import re
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from src import game_people as gp
from src.common import DATA_DIR, current_season_start, name_key, read_json, today as pipeline_today

PUZZLES = DATA_DIR / "game_puzzles.json.gz"
EXTRA = DATA_DIR / "game_extra.json.gz"
PLAYERS = DATA_DIR / "game_players.json.gz"
LEGENDS = DATA_DIR / "game_legends.json.gz"      # written by src/build_legends.py, by hand
EARLY = DATA_DIR / "game_early_clubs.json"       # kept by hand

LAUNCH = date(2026, 12, 23)        # puzzle 1
PRESEASON = 14                     # earlier puzzles, so the archive isn't empty on day one
HORIZON = 365                      # days ahead that always have a puzzle
FREEZE_DAYS = 7
NO_REPEAT = 365

MIN_POINTS = 24                    # value points (half-yearly at first, monthly later)
MAX_STINTS = 12
SPIKE = 1.15                       # a point this far above both neighbours is an estimate glitch
OPENING_DAYS = 7                   # the first week is all household names
TIER_OF_WEEKDAY = "AABBBCB"        # Monday to Sunday: household names first, one hard day (tier() says who is what)
LEGEND_DAY = 6                     # the first Sunday of the month
LEGEND_EXTRA = 8                   # every so many extra puzzles
KNOWN_SINCE = 2004                 # a legend most people remember won a big title and played until this year or later

TOGETHER_DAYS = 300                # teammates: at the same club for at least this long
TEAMMATES = 3
# Pre-season tournaments and youth titles aren't trophies a fan would count
MINOR = re.compile(r"Summer Series|Florida Cup|World Challenge|Audi Cup|Emirates Cup|Champions Cup \(ICC\)|International Champions Cup|Friendl"
                   r"|Trofeo (?!de Campeones)|Trofeu|\bU-?\d\d\b|Youth|Primavera|Reserve|Premier League 2|Toulon|Maurice Revello"
                   r"|Asia Trophy|All-Star|Queensland|Algarve|Atlantic Cup|China Cup|King's Cup|Club Challenge|Premier League International Cup|Catalunya|Ib[eé]rica"
                   r"|Euroamericana|Torneo de Verano|Tipsport|Arena Cup|Cuadrangular|Preseason|Mobile Mini|Presidents Cup|Reg\. Cup|Senior Cup|Play-off|Qualif"
                   r"|Juvenil|J[uú]nior|Gambardella|NextGen|Futures|Development League|MLS Next|Jeugd|Jugend|K19|Mladinska|Copa Sudamericana Championship", re.I)
# FotMob gives many countries' trophies the same bare name. The club that won it says which one is meant.
HOME = {club: nation for nation, clubs in {
    "German": "Bayern München|Borussia Dortmund|Bayer Leverkusen|RB Leipzig|Wolfsburg", "Austrian": "Salzburg|Sturm Graz|LASK",
    "Belgian": "Club Brugge|Union St.Gilloise|Genk|Royal Antwerp|Anderlecht|Gent|Standard Liège", "Dutch": "PSV Eindhoven|Feyenoord|Ajax|AZ Alkmaar",
    "Portuguese": "FC Porto|Benfica|Sporting CP|Braga", "Scottish": "Celtic|Rangers|Ross County|St. Mirren|Heart of Midlothian|Hibernian",
    "Swiss": "Young Boys|Basel|FC Zürich|Thun", "Greek": "Olympiacos|PAOK Thessaloniki|AEK Athens", "Turkish": "Beşiktaş|Galatasaray|Fenerbahçe|Trabzonspor|Konyaspor",
    "Ukrainian": "Shakhtar Donetsk|Dynamo Kyiv", "Russian": "Zenit St. Petersburg|CSKA Moscow", "Croatian": "Dinamo Zagreb|Rijeka",
    "Serbian": "FK Crvena Zvezda|Partizan Beograd", "Czech": "Slavia Prague|Sparta Prague|Viktoria Plzeň", "Slovak": "Žilina|Slovan Bratislava|Trenčín|FC VSS Košice",
    "Polish": "Legia Warszawa|Lech Poznań", "Bulgarian": "Ludogorets Razgrad", "Hungarian": "Újpest", "Norwegian": "Rosenborg", "Swedish": "Helsingborg",
    "Georgian": "Dinamo Tbilisi|Iberia 1999|Torpedo Kutaisi", "Cypriot": "APOEL Nicosia|AEK Larnaca", "Israeli": "Maccabi Tel Aviv", "Armenian": "Pyunik",
    "Bosnian": "Zrinjski Mostar|FK Sarajevo", "Kosovan": "Ballkani", "Estonian": "Flora Tallinn", "Egyptian": "Al Ahly SC|Zamalek SC", "Saudi": "Al Ahli|Al Hilal",
    "UAE": "Al-Ain|Al-Jazeera|Shabab Al-Ahli Dubai FC", "Ivorian": "ASEC Mimosas", "Congolese": "TP Mazembe", "Ecuadorian": "Independiente del Valle",
    "Japanese": "Sanfrecce Hiroshima|Kawasaki Frontale|Yokohama F.Marinos|Urawa Red Diamonds|Kashima Antlers|Gamba Osaka", "Chinese": "Wuhan Three Towns|Guangzhou FC|Dalian Yingbo",
    "Chilean": "Colo Colo|Universidad Católica|Universidad de Chile", "Uruguayan": "Nacional|Danubio|Club Atletico Peñarol|Defensor Sporting",
    "Colombian": "Atlético Nacional|Junior FC|Santa Fe", "Northern Irish": "Linfield",
}.items() for club in clubs.split("|")}
BARE = {"Super Cup": "Super Cup", "Cup": "Cup", "League Cup": "League Cup", "Premiership": "Premiership", "Super League": "Super League", "Super League 1": "Super League",
        "Super Liga": "SuperLiga", "Superliga": "Superliga", "1. Liga": "league title", "1. liga": "league title", "First Division A": "Pro League",
        "Primera División": "league title", "Primera Division": "league title"}
# These bare names mean the big league, unless a club from elsewhere won it
BIG = {"Bundesliga": "German", "Premier League": None, "Serie A": None, "Ligue 1": None, "Championship": None}
RENAME = {"Summer Olympics": "Olympic gold", "Supercoppa": "Supercoppa Italiana", "UEFA Nations League A": "UEFA Nations League", "Série A": "Brazilian Série A", "FIFA Club World Cup": "Club World Cup",
          "FIFA Intercontinental Cup": "Intercontinental Cup", "Copa America": "Copa América"}
# What fans count first; anything else follows, most won first
PRESTIGE = [r"^(FIFA )?World Cup$", r"^(UEFA )?Champions League$", r"^(UEFA )?(EURO|Euro|European Championship)\b", r"^(CONMEBOL )?Copa Am[eé]rica", r"Africa(n)? Cup of Nations", r"^Olympic gold$",
            r"^Premier League$", r"^La ?Liga$", r"^Serie A$", r"^Bundesliga$", r"^Ligue 1$", r"^(UEFA )?Europa League$", r"Copa Libertadores", r"^(UEFA )?(Europa )?Conference League$",
            r"^(?!.*(Super|Shield|Troph[ée]e|Recopa|League Cup|EFL|Second|2|Championship$|Club World|Intercontinental|Finalissima))"]   # leagues and main cups before one-off matches

YOUTH = re.compile(r"\bU-?\d\d\b|\bYouth\b|Primavera|\bJong\b|Castilla|Atl[eè]tic$|Futures|NXT|Next Gen|Futuro|\bB\b| II$|Reserves|Academy")
GROUP = {"Goalkeeper": "GK", "Centre-Back": "DEF", "Left-Back": "DEF", "Right-Back": "DEF",
         "Defensive Midfield": "MID", "Central Midfield": "MID", "Attacking Midfield": "MID",
         "Left Midfield": "MID", "Right Midfield": "MID",
         "Left Winger": "FWD", "Right Winger": "FWD", "Centre-Forward": "FWD", "Second Striker": "FWD"}


def read_gz(path: Path, default):
    try:
        return json.loads(gzip.decompress(path.read_bytes()))
    except (OSError, ValueError):
        return default


def write_gz(path: Path, payload) -> None:
    # mtime=0: the same content gives the same file, so git only sees real changes
    path.write_bytes(gzip.compress(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0))


# ---------------------------------------------------------------------------- one career
def early_clubs(known: dict, pid: int) -> list[str] | None:
    """Clubs from before the value history starts. None = nobody has looked them up. Age is no guide: Haaland had one."""
    return known.get(str(pid), {}).get("clubs")


def club_names(values: pd.DataFrame) -> dict[int, str | None]:
    """Team id -> name, None for youth and reserve sides. The hand-kept file wins over FotMob's current clubs,
    which name clubs a player joined after that file was made."""
    cur = values.dropna(subset=["current_club_id", "current_club_name"]).drop_duplicates("current_club_id")
    names = {int(i): None if YOUTH.search(n) else n for i, n in zip(cur["current_club_id"], cur["current_club_name"])}
    names.update({int(k): v for k, v in (read_json(DATA_DIR / "game_clubs.json") or {}).items()})
    names[-1] = None
    return names


def drop_spikes(points: list[tuple]) -> list[tuple]:
    """Points far above both neighbours are glitches of the estimate, not something that happened to the player."""
    return [p for i, p in enumerate(points)
            if not (0 < i < len(points) - 1 and p[1] > SPIKE * max(points[i - 1][1], points[i + 1][1]))]


def career(history: pd.DataFrame, names: dict[int, str | None], club_now: str | None) -> dict:
    """One player's value line and senior clubs. `known` is False when a club can't be named."""
    rows = history.dropna(subset=["value"]).sort_values("date")
    known, stints, last = True, [], None
    for d, t in zip(rows["date"], rows["team_id"]):
        if pd.isna(t):
            continue
        if int(t) not in names:
            known, last = False, None
            continue
        club = names[int(t)]
        if club and club != last:
            stints.append({"club": club, "from": d})
            last = club
    if club_now and club_now != last and not YOUTH.search(club_now):      # moved since the last value point
        stints.append({"club": club_now, "from": rows["date"].iloc[-1] if len(rows) else None})
    pts = drop_spikes([(d, round(v / 1e6, 2)) for d, v in zip(rows["date"], rows["value"])])
    return {"points": pts, "stints": stints, "known": known}


def hidden_stint(stints: list[dict], end: str) -> str:
    """The club with the longest stay, the one that gives a player away."""
    days: Counter = Counter()
    for a, b in zip(stints, [*[s["from"] for s in stints[1:]], end]):
        days[a["club"]] += (pd.Timestamp(b) - pd.Timestamp(a["from"])).days
    return max(days, key=lambda c: (days[c], c))


def initials(name: str) -> str:
    return " ".join(f"{w[0].upper()}." for w in re.split(r"[\s-]+", name) if w)


def competition(name: str, team: str | None) -> str:
    """The name a fan would use: 'Super Cup' won with Bayern München is the 'German Super Cup'."""
    nation = HOME.get(team or "")
    if name in BARE:
        return f"{nation} {BARE[name]}" if nation else name
    if name in BIG and nation and nation != BIG[name]:
        return f"{nation} {name}"
    return RENAME.get(name, name)


def titles(seasons: list[str]) -> int:
    """How many times it was won. FotMob can list one win twice: '2016  USA' and '2016 USA', or '2021' and '2021 Liga'."""
    names = {" ".join(s.split()) for s in seasons if "Phase" not in s}
    return sum(not any(o.startswith(f"{n} ") for o in names) for n in names) or 1


def cabinet(trophies: list | None) -> list[list] | None:
    """[[competition, times won], ...], the biggest first. None = we don't know; [] = nothing won yet."""
    if trophies is None:
        return None
    won: Counter = Counter()
    for team, name, seasons in trophies:
        if not MINOR.search(name) and (name == "Summer Olympics" or not YOUTH.search(team or "")):   # Olympic sides are under-23s
            won[competition(name, team)] += titles(seasons)
    rank = lambda n: next((i for i, p in enumerate(PRESTIGE) if re.search(p, n)), len(PRESTIGE))               # noqa: E731
    return [[n, k] for n, k in sorted(won.items(), key=lambda x: (rank(x[0]), -x[1], x[0]))]


def spells(p: dict) -> list[tuple]:
    """(club, first day, last day) as ordinals."""
    ends = [*[s["from"] for s in p["stints"][1:]], p["points"][-1][0]]
    return [(s["club"], date.fromisoformat(s["from"][:10]).toordinal(), date.fromisoformat(e[:10]).toordinal()) for s, e in zip(p["stints"], ends)]


def add_teammates(pool: dict[int, dict], players: dict[int, dict]) -> None:
    """The most valuable players each answer shared a club with, one per club first so they don't all point the same way."""
    at: dict[str, list] = {}
    for i, p in players.items():
        if p["known"]:
            for club, a, b in spells(p):
                at.setdefault(club, []).append((i, a, b))
    peak = {i: max(v for _, v in p["points"]) for i, p in players.items()}
    for i, p in pool.items():
        days: Counter = Counter()
        for club, a, b in spells(p):
            for j, c, d in at.get(club, []):
                if j != i and min(b, d) > max(a, c):
                    days[(j, club)] += min(b, d) - max(a, c)
        mates = sorted((k for k, n in days.items() if n >= TOGETHER_DAYS), key=lambda k: (-peak[k[0]], k))
        picked: list[tuple] = []
        for spread in (True, False):
            for j, club in mates:
                if len(picked) < TEAMMATES and j not in {x for x, _ in picked} and not (spread and club in {c for _, c in picked}):
                    picked.append((j, club))
        p["teammates"] = [players[j]["name"] for j, _ in sorted(picked, key=lambda k: -peak[k[0]])]


# ---------------------------------------------------------------------------- bios and seasons
def link_bios(values: pd.DataFrame, tm: pd.DataFrame) -> pd.DataFrame:
    """Transfermarkt's bio columns per fotmob_id: same name and birth date, else the only player born that day
    who shares a name ("Vitinha" / "Vítor Ferreira" stays unmatched rather than guessed)."""
    v = values[["fotmob_id", "name", "date_of_birth"]].assign(k=lambda d: d["name"].map(name_key))
    tm = tm.assign(k=tm["name"].map(name_key), dob=tm["date_of_birth"].astype(str).str[:10])
    exact = tm.drop_duplicates(["k", "dob"], keep=False).set_index(["k", "dob"]).index
    pos = {key: i for key, i in zip(exact, tm.drop_duplicates(["k", "dob"], keep=False).index)}
    born: dict[str, list] = {}
    wanted = set(v["date_of_birth"].dropna())
    for i, k, d in zip(tm.index, tm["k"], tm["dob"]):
        if d in wanted:
            born.setdefault(d, []).append((i, {w for w in k.split() if len(w) > 2}))
    rows = {}
    for pid, k, d in zip(v["fotmob_id"], v["k"], v["date_of_birth"]):
        i = pos.get((k, d))
        if i is None:
            near = [j for j, words in born.get(d, []) if words & {w for w in k.split() if len(w) > 2}]
            i = near[0] if len(near) == 1 else None
        if i is not None:
            rows[int(pid)] = i
    cols = ["country_of_citizenship", "foot", "height_in_cm", "international_caps", "international_goals"]
    return tm.loc[list(rows.values()), cols].set_axis(list(rows), axis=0)


def load_seasons() -> pd.DataFrame:
    """Finished league seasons since 2021-22 from Understat, one row per player and season."""
    frames = []
    for path in sorted(DATA_DIR.glob("understat_[0-9][0-9][0-9][0-9].csv")):
        if int(path.stem[-4:-2]) < current_season_start() % 100:
            frames.append(pd.read_csv(path, usecols=["id", "player_name", "games", "time", "goals", "assists", "season"]))
    df = pd.concat(frames, ignore_index=True)
    df["k"] = df["player_name"].map(name_key)
    clash = df.groupby("k")["id"].nunique()
    return df[~df["k"].isin(clash[clash > 1].index)]                 # two people, one name: neither can be linked


def best_season(rows: pd.DataFrame, group: str) -> dict:
    """Most goals and assists; for goalkeepers and defenders the season with most minutes."""
    r = rows.assign(ga=rows["goals"] + rows["assists"])
    r = r.sort_values(["time"] if group in ("GK", "DEF") else ["ga", "time"], ascending=False).iloc[0]
    return {"season": r["season"], "games": int(r["games"]), "minutes": int(r["time"]), "goals": int(r["goals"]), "assists": int(r["assists"])}


# ---------------------------------------------------------------------------- everyone, then the answers
def settled(trophies: list[list] | None, doubt: list[str]) -> list[list] | None:
    return trophies and [t for t in trophies if t[0] not in doubt]


def build_players(values: pd.DataFrame, history: pd.DataFrame, bios: pd.DataFrame, facts: dict[str, dict] | None = None, doubts: dict[int, list[str]] | None = None) -> dict[int, dict]:
    """doubts: titles nobody could settle (src/build_legends.py). Curler leaves them out, as the other games call them "not sure"."""
    names, out, early = club_names(values), {}, read_json(EARLY) or {}
    groups = dict(tuple(history.groupby("fotmob_id")))
    for r in values.itertuples():
        if r.fotmob_id not in groups or not isinstance(r.name, str) or not isinstance(r.date_of_birth, str):
            continue
        now = r.current_club_name if isinstance(r.current_club_name, str) else None
        cid = None if pd.isna(r.current_club_id) else int(r.current_club_id)
        c = career(groups[r.fotmob_id], names, names.get(cid, now) if cid else None)
        if not c["points"]:
            continue
        b = bios.loc[r.fotmob_id] if r.fotmob_id in bios.index else None
        text = lambda col: b[col] if b is not None and isinstance(b[col], str) and b[col].strip() else None      # noqa: E731
        num = lambda col: int(b[col]) if b is not None and pd.notna(b[col]) else None                              # noqa: E731
        out[int(r.fotmob_id)] = {
            "name": r.name, "club": now, "dob": r.date_of_birth, "position": r.sub_position if isinstance(r.sub_position, str) else None,
            "group": GROUP.get(r.sub_position), "country": text("country_of_citizenship"), "foot": text("foot"),
            "height": num("height_in_cm"), "caps": num("international_caps"), "goals": num("international_goals"),
            "shirt": (extra := (facts or {}).get(str(int(r.fotmob_id)), {})).get("shirt"), "trophies": settled(cabinet(extra.get("trophies")), (doubts or {}).get(int(r.fotmob_id), [])),
            "early": early_clubs(early, int(r.fotmob_id)), **c}
    return out


def tier(peak: float, minutes: float, caps: int) -> str | None:
    """How well known they are: A household name, B regular viewers know them, C hard, D only when nobody else is left."""
    if not ((peak >= 30 and minutes >= 3000) or (peak >= 20 and minutes >= 5000)):
        return None
    if peak >= 50 and minutes >= 5000 and caps >= 10:
        return "A"
    # 100 caps: Modrić and Giroud were past their highest price when the value line starts
    return "B" if (peak >= 30 and caps >= 5) or peak >= 40 or caps >= 100 else "C" if peak >= 25 else "D"


def build_pool(players: dict[int, dict], seasons: pd.DataFrame, blocked: set[int]) -> dict[int, dict]:
    """Players who can be an answer, each with their six clues. Anyone with a missing or doubtful fact is left out."""
    by_key = dict(tuple(seasons.groupby("k")))
    same_name = Counter(name_key(p["name"]) for p in players.values())
    pool = {}
    for pid, p in players.items():
        k = name_key(p["name"])
        clubs = [s["club"] for s in p["stints"]]
        # friendly caps don't matter here, but an unknown count does: the clue would say "0 caps" about a regular
        facts = (p["group"], p["foot"], p["height"], p["country"], p["caps"], p["goals"])
        if pid in blocked or any(f is None for f in facts) or same_name[k] > 1 or k not in by_key or not p["known"]:
            continue
        if len(p["points"]) < MIN_POINTS or len(set(clubs)) < 2 or len(clubs) > MAX_STINTS:
            continue
        t = tier(max(v for _, v in p["points"]), by_key[k]["time"].sum(), p["caps"])
        if t:
            pool[pid] = {"id": pid, "tier": t, "name": p["name"], "dob": p["dob"], "position": p["position"], "group": p["group"],
                         "country": p["country"], "foot": p["foot"], "height": p["height"], "caps": p["caps"], "goals": p["goals"],
                         "season": best_season(by_key[k], p["group"]), "points": p["points"], "stints": p["stints"],
                         "hidden": hidden_stint(p["stints"], p["points"][-1][0]), "initials": initials(p["name"]),
                         "shirt": p.get("shirt"), "trophies": p.get("trophies"), "early": p.get("early", [])}
    # the clubs, position and country of two players match: the clues can't tell them apart
    twins = Counter((tuple(s["club"] for s in p["stints"]), p["position"], p["country"]) for p in pool.values())
    return {i: p for i, p in pool.items() if twins[(tuple(s["club"] for s in p["stints"]), p["position"], p["country"])] == 1}


def thin(points: list[tuple]) -> list[tuple]:
    """Enough of a guessed player's line to draw it faintly: every half-year, the peak and both ends."""
    peak = max(points, key=lambda p: p[1])
    return [p for i, p in enumerate(points) if i in (0, len(points) - 1) or p is peak or p[0][5:7] in ("06", "12")]


def moment(when: str) -> float:
    """"2002-07" or "2002" as a number of years. A year alone stands for its middle, when most moves happen."""
    return int(when[:4]) + ((int(when[5:7]) - 1) / 12 if len(when) > 4 else 0.5)


def legend_pool(legends: dict[str, dict], blocked: set[int]) -> dict[int, dict]:
    """Legends who can be an answer: the well-known ones whose whole career we have. Tier L: most people remember them; M: the rest."""
    full = {}
    for q, p in legends.items():
        spells_: list[dict] = []
        for s in p["stints"]:
            if spells_ and spells_[-1]["club"] == s["club"] and None not in (spells_[-1]["games"], s["games"], spells_[-1]["goals"], s["goals"]):
                was = spells_[-1]                                            # a loan made permanent, or a new contract
                spells_[-1] = {**was, "to": s["to"], "games": was["games"] + s["games"], "goals": was["goals"] + s["goals"]}
            else:
                spells_.append(s)
        full[-int(q[1:])] = {**p, "stints": spells_}
    peers = {i: p for i, p in full.items() if p["star"]}
    pool = {}
    for i, p in peers.items():
        facts = [p[k] for k in ("group", "country", "height", "caps", "goals")] + [s[k] for s in p["stints"] for k in ("from", "to", "games", "goals")]
        clubs = [s["club"] for s in p["stints"]]
        # those still playing have a value line of their own
        if p["fotmob_id"] or i in blocked or any(f is None for f in facts) or len(set(clubs)) < 2 or len(clubs) > MAX_STINTS:
            continue
        stay: Counter = Counter()
        for s in p["stints"]:
            stay[s["club"]] += moment(s["to"]) - moment(s["from"]) + 0.1
        mates: Counter = Counter()
        for j, o in peers.items():
            for a in p["stints"]:
                for b in o["stints"]:
                    if j != i and a["club"] == b["club"] and b["from"] and b["to"]:
                        mates[j] += max(0, min(moment(a["to"]), moment(b["to"])) - max(moment(a["from"]), moment(b["from"])))
        together = sorted((j for j, years in mates.items() if years >= 1), key=lambda j: (-mates[j], j))[:TEAMMATES]
        pool[i] = {"id": i, "tier": "L" if p["won"] and moment(p["stints"][-1]["to"]) >= KNOWN_SINCE else "M", "legend": True, "name": p["name"], "dob": p["dob"], "position": gp.GROUP_NAMES[p["group"]], "group": p["group"], "country": p["country"],
                   "foot": None, "height": p["height"], "caps": p["caps"], "goals": p["goals"], "season": None, "points": [], "stints": p["stints"],
                   "hidden": max(stay, key=lambda c: (stay[c], c)), "initials": initials(p["name"]), "shirt": None,
                   # only the biggest titles are known for legends: an empty list means "not known", not "none"
                   "trophies": [[t, 1] for t in p["won"]] or None, "teammates": [peers[j]["name"] for j in together]}
    return pool


# ---------------------------------------------------------------------------- the calendar
def club_now(p: dict) -> str:
    return p["stints"][-1]["club"]


def wanted(d: date) -> str:
    """The hardest tier a day may have."""
    return "A" if 0 <= (d - LAUNCH).days < OPENING_DAYS else TIER_OF_WEEKDAY[d.weekday()]


def schedule(pool: dict[int, dict], old: dict[str, dict], today: date, blocked: set[int] = frozenset(), legends: dict[int, dict] | None = None, replan: bool = False) -> dict[str, dict]:
    """Every day from pre-season to a year ahead. Days up to FREEZE_DAYS from now keep their puzzle as it was
    published; later days keep their player if still in the pool, with fresh data. A player blocked since then
    is replaced on every day that nobody has played yet. The first Sunday of a month is for a legend.
    replan: later days keep their player only if that player isn't harder than the day asks for."""
    legends = {i: p for i, p in (legends or {}).items() if p["tier"] == "L"}
    pools = lambda d: legends if legends and d.weekday() == LEGEND_DAY and d.day <= 7 else pool                                 # noqa: E731
    both = {**pool, **legends}
    first, frozen = LAUNCH - timedelta(days=PRESEASON), today + timedelta(days=FREEZE_DAYS)
    # the calendar grows a month at a time, so a daily run doesn't rewrite the file every day
    end = (pd.Timestamp(today + timedelta(days=HORIZON)) + pd.offsets.MonthEnd(0)).date()
    days = [first + timedelta(days=i) for i in range((end - first).days + 1)]
    out: dict[str, dict] = {}
    for d in days:
        was = old.get(d.isoformat())
        if was and d > today + timedelta(days=1) and was["id"] in blocked:        # tomorrow has already begun in New Zealand
            continue
        if was and (d <= frozen or (was["id"] in pools(d) and not (replan and was["id"] in pool and pool[was["id"]]["tier"] > wanted(d)))):
            # a player who grew out of a tier keeps the day: difficulty is a guide, a calendar that jumps isn't
            # a frozen puzzle keeps every fact it has, and gains only kinds of fact it was built without;
            # trophies and early clubs are plain lists that no other clue depends on, so corrections to them always go in
            fresh = {k: v for k, v in both.get(was["id"], {}).items() if was.get(k) is None or (k in ("trophies", "early") and v is not None)}
            out[d.isoformat()] = {**was, **fresh} if d <= frozen else both[was["id"]]
    used: dict[int, list[date]] = {}
    for iso, p in out.items():
        used.setdefault(p["id"], []).append(date.fromisoformat(iso))
    for d in days:
        if d.isoformat() in out:
            continue
        pool_ = pools(d)
        rng = random.Random(f"curler {d.isoformat()}")
        near = [out[x] for x in ((d - timedelta(days=1)).isoformat(), (d + timedelta(days=1)).isoformat()) if x in out]
        gap = lambda i: min((abs((d - u).days) for u in used.get(i, [])), default=10_000)                       # noqa: E731
        fresh = [i for i in sorted(pool_) if gap(i) > NO_REPEAT]
        varied = [i for i in fresh if all(pool_[i]["country"] != n["country"] and club_now(pool_[i]) != club_now(n) for n in near)]
        choice = ([i for i in varied if pool_[i]["tier"] == wanted(d)] or [i for i in varied if pool_[i]["tier"] < wanted(d)] or varied or fresh
                  or sorted(pool_, key=lambda i: (-gap(i), i))[:1])      # a pool too small for a year: the one seen longest ago
        pick = rng.choice(choice)
        out[d.isoformat()] = pool_[pick]
        used.setdefault(pick, []).append(d)
    return dict(sorted(out.items()))


def extras(pool: dict[int, dict], days: dict[str, dict], legends: dict[int, dict] | None = None) -> dict[str, dict]:
    """Puzzles to play after today's: every possible answer who has no day in the calendar, best known first.
    Every eighth is a legend, the ones most people remember first."""
    taken = {p["id"] for p in days.values()}
    key = lambda i: "x-" + hashlib.sha1(f"curler extra {i}".encode()).hexdigest()[:8]                           # noqa: E731
    line = lambda who: [(k, p) for _, k, p in sorted((p["tier"], key(i), p) for i, p in who.items() if i not in taken)]          # noqa: E731
    now, then, out = line(pool), line(legends or {}), []
    while now or then:
        out += [*now[:LEGEND_EXTRA - 1], *then[:1]]
        now, then = now[LEGEND_EXTRA - 1:], then[1:]
    return dict(out)


def guess_list(players: dict[int, dict], legends: dict[str, dict]) -> dict[int, dict]:
    """Everyone who can be typed into a game, legends too. Best known first: search keeps this order."""
    fame = {i: max(v for _, v in p["points"]) for i, p in players.items()}
    everyone = gp.everyone(players, legends)
    keys = ("name", "club", "dob", "group", "country", "also", "clubs", "won", "unsure", "legend")
    return {i: {k: p[k] for k in keys} | {"points": thin(players[i]["points"]) if i in players else []}
            for i, p in sorted(everyone.items(), key=lambda x: -fame.get(x[0], 90 if x[1]["star"] else 30))}


def main() -> int:
    values = pd.read_csv(DATA_DIR / "fotmob_values.csv").drop_duplicates("fotmob_id")
    history = pd.read_csv(DATA_DIR / "fotmob_value_history.csv.gz")
    tm = pd.read_csv(DATA_DIR / "transfermarkt_players.csv", low_memory=False)
    facts = read_gz(DATA_DIR / "game_facts.json.gz", {})
    everyone = read_gz(LEGENDS, {})
    players = build_players(values, history, link_bios(values, tm), facts, {p["fotmob_id"]: p["unsure"] for p in everyone.values() if p["fotmob_id"]})
    blocked = set(read_json(DATA_DIR / "game_blocklist.json") or [])
    pool = build_pool(players, load_seasons(), blocked)
    add_teammates(pool, players)
    sizes = Counter(p["tier"] for p in pool.values())
    print(f"{len(players):,} players to guess, {len(pool)} possible answers: " + ", ".join(f"{t} {sizes[t]}" for t in "ABCD"))
    print(f"Trophies known for {sum(p['trophies'] is not None for p in pool.values())}, teammates for {sum(bool(p['teammates']) for p in pool.values())}")
    if gaps := [f"{p['name']} ({i})" for i, p in pool.items() if p["early"] is None]:
        print(f"Left out until their first clubs are in {EARLY.name}: " + ", ".join(gaps))
        pool = {i: p for i, p in pool.items() if p["early"] is not None}
    if len(pool) < 100:
        print("Too few possible answers: keeping the calendar as it is.")
        return 1
    legends = legend_pool(everyone, blocked)
    old = read_gz(PUZZLES, {})
    puzzles = schedule(pool, old, pipeline_today(), blocked, legends, "--replan" in sys.argv)
    write_gz(PUZZLES, puzzles)
    more = extras(pool, puzzles, legends)
    write_gz(EXTRA, more)
    write_gz(PLAYERS, guess_list(players, everyone))
    print(f"{len(puzzles)} days, {min(puzzles)} to {max(puzzles)}, and {len(more)} extra puzzles. {len(legends)} legends can be an answer")
    return 0


if __name__ == "__main__":
    sys.exit(main())
