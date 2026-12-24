"""Curler, the daily guess-the-player game. Serves the files src/build_game.py writes.

Stateless: the browser keeps the player's turns and sends the turn number with each guess. The answer only
leaves the server when the game is over (right guess, or the last turn used).
"""
from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone

from api import store as store_mod
from api.services import NotFound
from src.build_game import EXTRA, LAUNCH, PLAYERS, PUZZLES, read_gz

TURNS = 6
POINTS = (100, 80, 60, 40, 20, 10)          # found at 15', 30'… 90'. web/src/lib/curler.ts has the same list
KEY = r"^(\d{4}-\d{2}-\d{2}|x-[0-9a-f]{8})$"     # a day, or an extra puzzle
_lock = threading.Lock()
_cache: dict = {}


def _load(path) -> dict:
    """The file's content, read again whenever a pipeline run has replaced it."""
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return {}
    with _lock:
        if _cache.get(path, (None,))[0] != stamp:
            _cache[path] = (stamp, read_gz(path, {}))
        return _cache[path][1]


def last_day() -> str:
    """The furthest day that has begun anywhere (UTC+14). Later puzzles aren't handed out."""
    return (datetime.now(timezone.utc) + timedelta(hours=14)).date().isoformat()


def _get(day: str) -> dict:
    if day.startswith("x-"):
        if (extra := _load(EXTRA).get(day)) is None:
            raise NotFound("That extra puzzle is gone")
        return extra
    p = _load(PUZZLES).get(day)
    if p is None or day > last_day():
        raise NotFound(f"No puzzle for {day}")
    return p


def exists(key: str) -> bool:
    try:
        return bool(_get(key))
    except NotFound:
        return False


def points(marks: str) -> int:
    """marks: one letter per turn, g = found."""
    return POINTS[len(marks) - 1] if marks.endswith("g") else 0


def number(day: str) -> int | None:
    """None for an extra puzzle. 1 on launch day; 0, -1, -2… before it (pre-season)."""
    if day.startswith("x-"):
        return None
    return (datetime.strptime(day, "%Y-%m-%d").date() - LAUNCH).days + 1


def clues(p: dict) -> list[dict]:
    """The six clues, vaguest first. A fact we don't have is null and the page leaves it out."""
    path = [s["club"] for s in p["stints"]]
    early = [] if p.get("legend") else p.get("early")          # before the line starts; None = not known
    # a legend has no market values: the career is drawn from years, games and goals
    spells = [{k: s[k] for k in ("from", "to", "games", "goals")} for s in p["stints"]] if p.get("legend") else None
    season = p["season"] or dict.fromkeys(("season", "games", "minutes", "goals", "assists"))
    return [
        {"kind": "line", "points": p["points"], "moves": [s["from"] for s in p["stints"]], "position": p["position"], "group": p["group"], "spells": spells},
        {"kind": "honours", "country": p["country"], "trophies": p.get("trophies")},
        {"kind": "path", "clubs": [None if c == p["hidden"] else c for c in path],
         "early": early and [None if c == p["hidden"] else c for c in early]},
        {"kind": "season", **season, "caps": p["caps"], "intl_goals": p["goals"], "foot": p["foot"], "height": p["height"]},
        {"kind": "mates", "teammates": p.get("teammates") or [], "clubs": path, "early": early},
        {"kind": "initials", "initials": p["initials"], "shirt": p.get("shirt")},
    ]


def guessable() -> list[list]:
    """[id, name, club, birth year], best known first."""
    return [[int(i), p["name"], p["club"], int(p["dob"][:4])] for i, p in _load(PLAYERS).items()]


def calendar() -> dict:
    """The days that can be played. No names. extra: puzzles to play after today's, easiest first."""
    last = last_day()
    return {"launch": LAUNCH.isoformat(), "days": [d for d in _load(PUZZLES) if d <= last], "extra": list(_load(EXTRA))}


def puzzle(day: str) -> dict:
    first = clues(_get(day))[0]                 # refuses a day that doesn't exist
    return {"date": day, "number": number(day), "turns": TURNS, "clue": first}


def _page(pid: int, name: str) -> str | None:
    """The name of their player page, if they have one. Never waits for the database."""
    if pid < 0:                                 # a legend; someone playing now may have the same name
        return None
    s = store_mod._store
    return s.find(name) if s is not None else None


def _chips(p: dict, g: dict) -> dict:
    """What a wrong guess teaches. age: where the mystery player stands against the guess. None = we don't know."""
    a, b = p["dob"], g["dob"]
    return {"age": "same" if a[:4] == b[:4] else "older" if a < b else "younger",
            "position": None if not g["group"] else g["group"] == p["group"], "group": g["group"],
            "country": None if not g["country"] else g["country"] == p["country"], "country_name": g["country"],
            "club": bool(set(g["clubs"]) & ({s["club"] for s in p["stints"]} | set(p.get("early") or [])))}


def turn(day: str, n: int, guess: int | None) -> dict:
    p = _get(day)
    right = guess == p["id"]
    out: dict = {"correct": right, "guess": None, "clue": None, "answer": None}
    if guess is not None and not right:
        g = _load(PLAYERS).get(str(guess))
        if g is None:
            raise NotFound("Unknown player in the game's list")
        out["guess"] = {"id": guess, "name": g["name"], "page": _page(guess, g["name"]), "points": g["points"], "chips": _chips(p, g)}
    if right or n >= TURNS:
        out["answer"] = {"id": p["id"], "name": p["name"], "page": _page(p["id"], p["name"]), "clues": clues(p)}
    else:
        out["clue"] = clues(p)[n]
    return out
