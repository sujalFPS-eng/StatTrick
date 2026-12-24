"""Higher or Lower, Back Four and Clean Sheet: the daily games next to Curler. Serves what src/build_daily_games.py writes.

Higher or Lower and Back Four are played in the browser with the whole puzzle. Clean Sheet asks here whether a
player fits a square, because any of thousands might. Marks, the letters a result is kept as:
  duel   ten letters, one per pair: g right, x wrong
  four   one letter per try: g a group found, x a mistake; over at four of either
  sheet  nine letters, one per square: g filled, x empty
"""
from __future__ import annotations

from api import game
from api.services import NotFound
from src import build_daily_games as bdg
from src import game_people as gp
from src.build_game import PLAYERS

LAUNCH = bdg.LAUNCH
GAMES = ("duel", "four", "sheet")
DAY = r"^\d{4}-\d{2}-\d{2}$"
KEY = r"^(duel|four|sheet):\d{4}-\d{2}-\d{2}$"
MARKS = r"^[gx]{4,10}$"
FOUR = (100, 80, 60, 40)          # all four groups with 0, 1, 2 or 3 mistakes. web/src/lib/games.ts has the same rules


def points(which: str, marks: str) -> int:
    n = marks.count("g")
    if which == "four":
        return FOUR[marks.count("x")] if n == 4 else 10 * n
    return 10 * n + (10 if which == "sheet" and n == 9 else 0)


def _all() -> dict:
    return game._load(bdg.DAILY)


def puzzle(which: str, day: str) -> dict:
    p = _all().get(which, {}).get(day)
    if p is None or day > game.last_day():
        raise NotFound(f"No puzzle for {day}")
    return {"date": day, "number": (game.datetime.strptime(day, "%Y-%m-%d").date() - LAUNCH).days + 1, **p}


def finished(which: str, marks: str) -> bool:
    """Could these marks be the end of a game?"""
    if which == "four":
        return 4 in (marks.count("g"), marks.count("x")) and marks.count(marks[-1]) == 4 and marks[:-1].count("g") < 4 and marks[:-1].count("x") < 4
    return len(marks) == {"duel": 10, "sheet": 9}[which]


def valid(which: str, day: str, marks: str) -> bool:
    return finished(which, marks) and day <= game.last_day() and day in _all().get(which, {})


def calendar() -> dict:
    last = game.last_day()
    return {"launch": LAUNCH.isoformat(), "days": [d for d in _all().get("four", {}) if d <= last]}


def deck() -> list:
    """Well-known players with their price, for Higher or Lower without an end."""
    return _all().get("deck", [])


# ---------------------------------------------------------------------------- Clean Sheet
def _square(day: str, square: int) -> tuple[dict, dict]:
    p = puzzle("sheet", day)
    return p["rows"][square // 3], p["cols"][square % 3]


def check(day: str, square: int, guess: int) -> dict:
    """ok: True, False, or None when we don't know enough about the player to say. why: what we do know."""
    p = game._load(PLAYERS).get(str(guess))
    if p is None:
        raise NotFound("Unknown player in the game's list")
    has = [gp.fits(p, t["kind"], t["value"]) for t in _square(day, square)]
    ok = False if False in has else None if None in has else True
    return {"ok": ok, "id": guess, "name": p["name"], "clubs": p["clubs"], "country": p["country"], "misses": [t["label"] for t, h in zip(_square(day, square), has) if h is False]}


def solutions(day: str) -> list[dict]:
    """For each square, how many players fit and the best known of them."""
    players, out = game._load(PLAYERS), []
    for i in range(9):
        row, col = _square(day, i)
        ok = [p["name"] for p in players.values() if gp.fits(p, row["kind"], row["value"]) and gp.fits(p, col["kind"], col["value"])]
        out.append({"count": len(ok), "names": ok[:5]})
    return out
