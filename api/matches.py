"""1v1 matches: two people, the same questions, points for being right and for being quick.

A match is a list of rounds. The questions, the clock and the points are kept here; the browser never gets an answer
before the round is over. There are two ways to play, and nobody has to choose one:
  live    both have the match open, so it starts for both at once and they move from round to round together
  apart   someone plays their side alone. The other plays theirs later, against a recording: every answer of the
          first one shows up at the second it was given

Points are the same in every game: 100 for a right answer and up to 50 more for speed, so quick guessing never beats
knowing. The last round counts double when there is more than one.

Matches being played live in memory, touched only by the event loop, so nothing here needs a lock. The database gets a
copy when a round ends, which is what a restart of the server goes on from. Browsers ask for the state and the answer
waits until there is something new (wait()), so a match costs a few requests per round.

A clock is {"seats", "n", "start"}: round n starts at `start` (seconds since 1970). Until then the round before is
shown with its answer. n = number of rounds: finished. A live match has one clock for both, else each side has its own.
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
import secrets
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, delete, insert, or_, select, update
from starlette.concurrency import run_in_threadpool

from api import accounts, daily, game, guard
from api.accounts import Refused
from src import build_daily_games as bdg
from src import game_people as gp
from src.build_game import EXTRA, PLAYERS, PUZZLES

log = logging.getLogger("stattrick.api")

ROUNDS = {"duel": 10, "curler": 3, "four": 1, "sheet": 1}
LENGTHS = {"curler": (3, 5, 10)}   # where the one who makes the match picks how many rounds
LEGEND_IN = 10                     # Curler: one legend in about so many rounds, never two in a match
HOUSEHOLD = 0.7                    # Curler: this share of the others are household names (tier A), the rest tier B
AWAY = 60                          # Curler: nobody who is the daily player within so many days
SECONDS = {"duel": 10, "curler": 60, "four": 180, "sheet": 180}        # per round
RIGHT, FAST = 100, 50
CLUE_EVERY = 10                    # Curler: a new clue after this many seconds
PENALTY = 5                        # seconds without a guess after a wrong one, in Curler and Clean Sheet
MISTAKES = 4                       # Back Four
COUNTDOWN, REVEAL = 5, 4           # seconds before the first round, and with the answer on screen
EARLY = 1.0                        # the next question leaves this long before its round: in time on a slow line, too late to think it over
GRACE = 1.0                        # what the internet may take: an answer counts from when it was tapped, but at most this much earlier than it got here
HERE = 15                          # seconds without a new request before someone counts as gone; must stay well above WAIT
WAIT = 10                          # longest time a request is kept waiting
OPEN_DAYS, KEEP_DAYS = 7, 14       # to play the other side; to look back at a match
IDLE, MOST = 30 * 60, 2000         # matches in memory

_live: dict[str, "Match"] = {}
_made: dict[str, list[float]] = {}
_swept = _purged = 0.0


def _now() -> float:
    return time.time()


def worth(t: float, limit: float, double: bool) -> int:
    return (RIGHT + round(FAST * max(0.0, 1 - t / limit))) * (2 if double else 1)


# ---------------------------------------------------------------------------- the questions
def _curler(rng: random.Random, n: int, skip: set[int]) -> list[dict]:
    """Players most people know. skip: those of the match before."""
    now = datetime.now(timezone.utc)
    before, after = ((now + d).date().isoformat() for d in (timedelta(hours=-12), timedelta(days=AWAY)))     # it is still today somewhere: never today's player
    days = game._load(PUZZLES)
    soon = {p["id"] for d, p in days.items() if before <= d <= after}
    all_ = {p["id"]: p for p in [*game._load(EXTRA).values(), *days.values()] if p["id"] not in soon and p["id"] not in skip}
    tier = {t: [p for p in all_.values() if p["tier"] == t] for t in "ABL"}
    stars = rng.sample(tier["L"], int(bool(tier["L"]) and rng.random() < n / LEGEND_IN))
    others = n - len(stars)
    top = min(sum(rng.random() < HOUSEHOLD for _ in range(others)), len(tier["A"]))
    out = [*stars, *rng.sample(tier["A"], top), *rng.sample(tier["B"], min(others - top, len(tier["B"])))]
    if len(out) < n:                                      # a small file: anyone will do
        rest = [p for p in all_.values() if p["id"] not in {o["id"] for o in out}]
        out += rng.sample(rest, n - len(out))
    rng.shuffle(out)
    return out


def deal(which: str, n: int | None = None, skip: set[int] = frozenset()) -> list[dict]:
    """The rounds of a new match, answers included."""
    rng = random.SystemRandom()
    pool = game._load(bdg.MATCH)
    if which == "curler":
        return _curler(rng, n or ROUNDS["curler"], skip)
    if which == "duel":
        return bdg.deal_duel(rng, pool["duel"])["pairs"]
    return [rng.choice(pool[which])]


def _hidden(side: dict) -> dict:
    return {k: v for k, v in side.items() if k != "value"}


def question(which: str, q: dict, t: float) -> dict:
    """What a player may see t seconds into the round."""
    if which == "duel":
        return {"kind": q["kind"], "question": q["question"], "a": _hidden(q["a"]), "b": _hidden(q["b"])}
    if which == "curler":
        return {"clues": game.clues(q)[:1 + int(max(t, 0) // CLUE_EVERY)]}
    return {"players": q["players"]} if which == "four" else {"rows": q["rows"], "cols": q["cols"]}


def answer(which: str, q: dict) -> dict:
    if which == "duel":
        return q
    if which == "curler":
        return {"id": q["id"], "name": q["name"], "page": game._page(q["id"], q["name"]), "clues": game.clues(q)}
    return {"players": q["players"], "groups": q["groups"]} if which == "four" else {k: q[k] for k in ("rows", "cols", "could")}


def judge(which: str, q: dict, moves: list[dict], guess, square: int | None) -> dict:
    """{ok, ...what to tell them}. ok: True, False, or None for a guess that costs nothing."""
    if which == "duel":
        if guess not in ("a", "b"):
            raise Refused("Pick one of the two.")
        a, b = q["a"]["value"], q["b"]["value"]
        return {"ok": guess == ("a" if (a < b if q["kind"] == "age" else a > b) else "b")}
    if which == "four":
        if not isinstance(guess, list) or len(set(guess)) != 4 or not set(guess) <= {i for i, _ in q["players"]}:
            raise Refused("Pick four players.")
        four = set(guess)
        if any(set(m["g"]) == four for m in moves):
            raise Refused("You've already tried these four.")
        found = {i for m in moves if m["ok"] for i in m["g"]}
        if four & found:
            raise Refused("One of these is already in a group.")
        close = max(len(four & set(g["ids"])) for g in q["groups"])
        if close == 4:
            return {"ok": True, "label": next(g["label"] for g in q["groups"] if set(g["ids"]) == four)}
        if any(four <= {*g["ids"], *g.get("also", [])} for g in q["groups"]):        # they do belong together, but not in the way that uses all 16
            return {"ok": None}
        return {"ok": False, "close": close == 3}
    if not isinstance(guess, int):
        raise Refused("Pick a player.")
    p = game._load(PLAYERS).get(str(guess))
    if p is None:
        raise Refused("We don't know that player.")
    if which == "curler":
        if any(m["g"] == guess for m in moves):
            raise Refused("You've already tried that player.")
        return {"ok": True, "name": p["name"]} if guess == q["id"] else {"ok": False, "name": p["name"], "chips": game._chips(q, p)}
    if square is None or any(m["ok"] and m["square"] == square for m in moves):
        raise Refused("Pick an empty square.")
    if any(m["ok"] and m["g"] == guess for m in moves):
        raise Refused("Nobody plays twice. Pick someone else.")
    sides = (q["rows"][square // 3], q["cols"][square % 3])
    has = [gp.fits(p, t["kind"], t["value"]) for t in sides]
    return {"ok": False if False in has else None if None in has else True, "square": square, "name": p["name"],
            "misses": [t["label"] for t, h in zip(sides, has) if h is False]}


def _finished(which: str, moves: list[dict]) -> bool:
    good, bad = sum(m["ok"] is True for m in moves), sum(m["ok"] is False for m in moves)
    return {"duel": bool(moves), "curler": good == 1, "four": good == 4 or bad == MISTAKES, "sheet": good == 9}[which]


# ---------------------------------------------------------------------------- one match
def _seat(name: str, uid: int | None, key: str | None, rounds: int) -> dict:
    return {"name": name, "uid": uid, "keys": [key] if key else [], "points": None, "runs": [{"moves": [], "done": None} for _ in range(rounds)]}


class Match:
    def __init__(self, d: dict, saved: bool = False):
        self.d, self.saved, self.gone = d, saved, False
        self.v = int(_now() * 1000)                       # never a number a browser still has from before a restart
        self.news, self.writing = asyncio.Event(), asyncio.Lock()
        self.seen, self.used, self.dirty = [0.0, 0.0], _now(), False

    # -- small questions
    @property
    def of(self) -> int:
        return len(self.d["rounds"])

    @property
    def limit(self) -> int:
        return SECONDS[self.d["game"]]

    def clock(self, seat: int) -> dict | None:
        return next((c for c in self.d["clocks"] if seat in c["seats"]), None)

    def here(self, seat: int, now: float) -> bool:
        return now - self.seen[seat] < HERE

    def seat_of(self, key: str | None) -> int | None:
        k = accounts._token(key or "")
        return next((i for i, s in enumerate(self.d["seats"]) if s and k in s["keys"]), None)

    def double(self, n: int) -> bool:
        return self.of > 1 and n == self.of - 1

    def bump(self, save: bool = False) -> None:
        self.v += 1
        self.dirty = self.dirty or save
        self.news.set()
        self.news = asyncio.Event()

    def touch(self, seat: int, now: float, away: bool) -> None:
        """They are looking at the page, or (away) have it in the background."""
        was, self.used = self.here(seat, now), now
        if not away:
            self.seen[seat] = now
        elif not self.d["clocks"]:                        # don't start without them; once playing, a glance elsewhere is fine
            self.seen[seat] = 0.0
        if was != self.here(seat, now):
            self.bump()

    # -- time
    def tick(self, now: float) -> None:
        """Everything that has happened by itself up to now."""
        d = self.d
        if not d["clocks"] and all(s and s["keys"] for s in d["seats"]) and self.here(0, now) and self.here(1, now):
            d["clocks"].append({"seats": [0, 1], "n": 0, "start": now + COUNTDOWN})
            self.bump(save=True)
        for c in d["clocks"]:
            while c["n"] < self.of and now >= c["start"]:
                done = [d["seats"][s]["runs"][c["n"]]["done"] is not None for s in c["seats"]]
                end = c["start"] + self.limit + GRACE
                # nobody waits for someone who has left
                if all(done) or (any(done) and all(ok or not self.here(s, now) for s, ok in zip(c["seats"], done))):
                    end = min(now, end)
                elif now < end:
                    break
                c["n"], c["start"] = c["n"] + 1, end + REVEAL
                if c["n"] == self.of:
                    for s in c["seats"]:
                        d["seats"][s]["points"] = sum(m["pts"] for r in d["seats"][s]["runs"] for m in r["moves"])
                self.bump(save=True)

    def next_change(self, seat: int, after: float) -> float | None:
        """The first moment after `after` at which this player's view changes without anyone doing anything."""
        c, other, at = self.clock(seat), 1 - seat, []
        if self.seen[other]:
            at.append(self.seen[other] + HERE)
        if c:
            at.append(c["start"])
            if c["n"] < self.of:
                at.append(c["start"] - EARLY)
                at.append(c["start"] + self.limit + GRACE)
                if self.d["game"] == "curler":
                    at += [c["start"] + CLUE_EVERY * i for i in range(1, game.TURNS)]
                if other not in c["seats"] and self.d["seats"][other]:
                    run = self.d["seats"][other]["runs"][c["n"]]
                    at += [c["start"] + t for t in (*(m["t"] for m in run["moves"]), run["done"]) if t is not None]
        return min((t for t in at if t > after), default=None)

    # -- what people do
    def start(self, seat: int, now: float) -> None:
        """Play this side now, whether the other is here or not."""
        self.tick(now)
        if self.clock(seat) is None:
            self.d["clocks"].append({"seats": [seat], "n": 0, "start": now + COUNTDOWN})
            self.bump(save=True)

    def move(self, seat: int, n: int, guess, square: int | None, t: float, now: float) -> None:
        self.tick(now)
        c, which = self.clock(seat), self.d["game"]
        if c is None or c["n"] != n or n >= self.of or now < c["start"]:
            raise Refused("That round is over.", 409)
        run, real = self.d["seats"][seat]["runs"][n], now - c["start"]
        t = round(min(max(t, real - GRACE, 0.0), real), 2)
        if run["done"] is not None or t > self.limit:
            raise Refused("That round is over.", 409)
        if guess == "pass":
            run["done"] = t
        else:
            wrong = [m["t"] for m in run["moves"] if m["ok"] is False]
            if which in ("curler", "sheet") and wrong and t < wrong[-1] + PENALTY - 0.3:
                raise Refused("Wait a moment before the next guess.", 409)
            r = judge(which, self.d["rounds"][n], run["moves"], guess, square)
            run["moves"].append({"t": t, "g": guess, "pts": worth(t, self.limit, self.double(n)) if r["ok"] else 0, **r})
            if _finished(which, run["moves"]) or len(run["moves"]) >= 100:
                run["done"] = t
        self.bump()
        self.tick(now)

    # -- what people see
    def _run(self, seat: int, n: int, until: float | None, secret: bool) -> dict | None:
        """One side of a round up to a moment; None = that side hasn't played it. secret: the other's side of a round still going on."""
        c = self.clock(seat)
        if c is None or c["n"] < n:
            return None
        run = self.d["seats"][seat]["runs"][n]
        moves = [m for m in run["moves"] if until is None or m["t"] <= until]
        done = run["done"] is not None and (until is None or run["done"] <= until)
        if not secret:
            return {"moves": moves, "done": done, "points": sum(m["pts"] for m in moves)}
        if self.d["game"] == "duel":                      # that they answered, not what
            return {"done": done, "marks": "", "points": 0}
        return {"done": done, "marks": "".join("g" if m["ok"] else "x" for m in moves if m["ok"] is not None), "points": sum(m["pts"] for m in moves),
                "squares": [m["square"] for m in moves if m["ok"]] if self.d["game"] == "sheet" else None}

    def _round(self, seat: int, n: int) -> dict:
        """A finished round, with the answer and both sides."""
        rival = self.clock(1 - seat)
        return {"n": n, "double": self.double(n), "answer": answer(self.d["game"], self.d["rounds"][n]), "mine": self._run(seat, n, None, False),
                "theirs": self._run(1 - seat, n, None, False) if rival and rival["n"] > n else None}

    def card(self) -> dict:
        """For someone who isn't in it yet."""
        a, b = self.d["seats"]
        return {"id": self.d["id"], "game": self.d["game"], "of": self.of, "phase": "card", "host": a["name"], "full": bool(b and b["keys"]), "only": b["name"] if b and not b["keys"] else None,
                "played": self.clock(0) is not None, "closed": self.closed()}

    def closed(self) -> bool:
        return _now() - self.d["made"] > OPEN_DAYS * 86400

    def view(self, seat: int, now: float) -> dict:
        d, c, which = self.d, self.clock(seat), self.d["game"]
        rival, rc = d["seats"][1 - seat], self.clock(1 - seat)
        n, t = (c["n"], now - c["start"]) if c else (0, 0.0)
        going = c is not None and n < self.of and t >= 0
        phase = "lobby" if c is None else "round" if going else ("reveal" if n else "countdown") if t < 0 else "over" if rival and rival["points"] is not None else "waiting"
        played = [self._round(seat, i) for i in range(n)] if phase in ("over", "waiting") else []
        ahead = {"n": n, "start": c["start"], "limit": self.limit, "double": self.double(n), "question": question(which, d["rounds"][n], t) if t >= -EARLY else None} if c and n < self.of else None
        now_mine = self._run(seat, n, None, False) if going else None
        if now_mine and which == "duel":                  # right or wrong comes when both have answered
            now_mine = {**now_mine, "moves": [{"t": m["t"], "g": m["g"]} for m in now_mine["moves"]], "points": 0}
        now_theirs = self._run(1 - seat, n, None if rc is c else t, True) if going and rival else None
        total = lambda s, extra: sum(m["pts"] for r in d["seats"][s]["runs"][:min(n, self.clock(s)["n"])] for m in r["moves"]) + (extra["points"] if extra else 0) if self.clock(s) else None       # noqa: E731
        return {"id": d["id"], "game": which, "v": self.v, "now": now, "phase": phase, "of": self.of, "mode": None if c is None else "live" if len(c["seats"]) == 2 else "apart",
                "me": {"name": d["seats"][seat]["name"], "guest": d["seats"][seat]["uid"] is None, "total": total(seat, now_mine) or 0},
                "rival": rival and {"name": rival["name"], "guest": rival["uid"] is None, "joined": bool(rival["keys"]), "here": self.here(1 - seat, now), "total": total(1 - seat, now_theirs),
                                    "started": rc is not None, "final": rival["points"]},
                # `ahead` tells when the next round starts; its question follows just before that, so both see it at the same moment
                "round": {**ahead, "mine": now_mine, "theirs": now_theirs} if going else None, "ahead": None if going else ahead,
                "last": self._round(seat, n - 1) if phase == "reveal" else None, "played": played, "next": d.get("next"), "closed": self.closed()}


# ---------------------------------------------------------------------------- the database
def _row(d: dict) -> dict:
    a, b = d["seats"]
    return {"game": d["game"], "a_id": a["uid"], "a_name": a["name"], "a_points": a["points"], "b_id": b and b["uid"], "b_name": b and b["name"], "b_points": b and b["points"],
            "state": json.dumps(d, ensure_ascii=False, separators=(",", ":"))}


def _write(mid: str, row: dict, new: bool, made: float) -> None:
    t = accounts.matches
    with accounts._begin() as c:
        if new:
            c.execute(insert(t).values(id=mid, created_at=datetime.fromtimestamp(made, timezone.utc), **row))
        else:
            c.execute(update(t).where(t.c.id == mid).values(**row))


async def save(m: Match) -> None:
    """Keeps a copy if anything worth keeping changed. The match goes on when the database is out."""
    async with m.writing:
        if not m.dirty or m.gone:
            return
        m.dirty = False
        try:
            await run_in_threadpool(_write, m.d["id"], _row(m.d), not m.saved, m.d["made"])
            m.saved = True
        except Exception as e:                                            # noqa: BLE001
            m.dirty = True
            log.warning("1v1: couldn't save a match (%s)", type(e).__name__)


def _read(mid: str) -> str | None:
    with accounts._begin() as c:
        return c.execute(select(accounts.matches.c.state).where(accounts.matches.c.id == mid)).scalar()


def _resume(d: dict, now: float) -> None:
    """The server restarted in the middle of a round: play that round again."""
    for c in d["clocks"]:
        if c["n"] < len(d["rounds"]) and now - c["start"] < 600:
            c["start"] = now + COUNTDOWN
            for s in c["seats"]:
                d["seats"][s]["runs"][c["n"]] = {"moves": [], "done": None}


async def find(mid: str) -> Match:
    mid = mid.upper()
    if (m := _live.get(mid)) is None:
        state = await run_in_threadpool(_read, mid)
        if (m := _live.get(mid)) is None:                 # someone else may have fetched it meanwhile
            if not state:
                raise Refused("We can't find that match. Matches are kept for two weeks.", 404)
            d = json.loads(state)
            _resume(d, _now())
            m = _live[mid] = Match(d, saved=True)
    m.used = _now()
    return m


async def sweep() -> None:
    """Forget matches nobody has looked at for a while; the database keeps them."""
    global _swept, _purged
    now = _now()
    if now - _swept < 60 and len(_live) < MOST:
        return
    _swept = now
    old = sorted(_live.values(), key=lambda m: m.used)
    for i, m in enumerate(old):
        if now - m.used > IDLE or len(old) - i >= MOST:
            m.tick(now)
            await save(m)
            if now - m.used > IDLE or len(_live) >= MOST:
                _live.pop(m.d["id"], None)
    if now - _purged > 3600:
        _purged = now
        try:
            await run_in_threadpool(_purge)
        except Exception as e:                                            # noqa: BLE001
            log.warning("1v1: couldn't clear old matches (%s)", type(e).__name__)


def _purge() -> None:
    """Old matches go, except the score between two accounts, which is their record against each other."""
    t, old = accounts.matches, accounts._now() - timedelta(days=KEEP_DAYS)
    counts = and_(t.c.a_id.is_not(None), t.c.b_id.is_not(None), t.c.a_points.is_not(None), t.c.b_points.is_not(None))
    with accounts._begin() as c:
        c.execute(delete(t).where(t.c.created_at < old, ~counts))
        c.execute(update(t).where(t.c.created_at < old, t.c.state != "").values(state=""))


def forget(uid: int) -> None:
    """Their account is closed."""
    for mid, m in list(_live.items()):
        if any(s and s["uid"] == uid for s in m.d["seats"]):
            m.gone = True
            del _live[mid]


# ---------------------------------------------------------------------------- the calls
def _who(token: str | None) -> tuple[int, str] | None:
    if not token:
        return None
    with accounts._begin() as c:
        me = accounts._me(c, token)
        return me.id, me.name


def _guest(name: str | None) -> str:
    name = (name or "").strip()
    if not accounts.NAME.match(name):
        raise Refused("A name is 3 to 20 letters, numbers or underscores.")
    return name


def _known(token: str | None, name: str) -> tuple[int, str]:
    """A friend, or someone they've played before."""
    u, f, t = accounts.users, accounts.friends, accounts.matches
    with accounts._begin() as c:
        me = accounts._me(c, token)
        other = c.execute(select(u.c.id, u.c.name).where(u.c.name_key == name.strip().lower())).first()
        if other and other.id != me.id:
            a, b = sorted((me.id, other.id))
            if c.execute(select(f.c.a).where(f.c.a == a, f.c.b == b)).first() or c.execute(select(t.c.id).where(or_(and_(t.c.a_id == a, t.c.b_id == b), and_(t.c.a_id == b, t.c.b_id == a))).limit(1)).first():
                return other.id, other.name
    raise Refused("You can only challenge your friends. Send anyone else a link.", 404)


def _put(which: str, rounds: list[dict], seats: list) -> Match:
    mid = "".join(secrets.choice(accounts.CODE_LETTERS) for _ in range(8))
    m = _live[mid] = Match({"id": mid, "game": which, "made": _now(), "rounds": rounds, "seats": seats, "clocks": []})
    m.dirty = True
    return m


async def new(token: str | None, which: str, name: str | None, friend: str | None, visitor: str, length: int | None = None) -> dict:
    if length is not None and length not in LENGTHS.get(which, ()):
        raise Refused("This game can't be played with that many rounds.")
    if guard.too_many(_made, visitor, 40, 600):
        raise Refused("That's a lot of matches. Take a breather and try again in ten minutes.", 429)
    me = await run_in_threadpool(_who, token)
    other = await run_in_threadpool(_known, token, friend) if friend else None
    who = me or (None, _guest(name))
    await sweep()
    rounds, key = await run_in_threadpool(deal, which, length), secrets.token_urlsafe(18)
    m = _put(which, rounds, [_seat(who[1], who[0], accounts._token(key), len(rounds)), _seat(other[1], other[0], None, len(rounds)) if other else None])
    await save(m)
    return {"id": m.d["id"], "key": key}


async def join(token: str | None, mid: str, name: str | None, key: str | None) -> dict:
    """Take the free seat, get back into one's own, or put an account on a seat taken as a guest."""
    m, me = await find(mid), await run_in_threadpool(_who, token)
    seats, seat = m.d["seats"], m.seat_of(key)
    if seat is not None:
        s, other = seats[seat], seats[1 - seat]
        if me and s["uid"] is None and not (other and other["uid"] == me[0]):
            s["uid"], s["name"] = me
            m.bump(save=True)
            await save(m)
        return {"id": m.d["id"], "key": key}
    key = secrets.token_urlsafe(18)
    mine = next((s for s in seats if me and s and s["uid"] == me[0]), None)
    if mine is None:
        if m.closed():
            raise Refused("This match is closed: a challenge stays open for seven days.", 410)
        if seats[1] and seats[1]["keys"]:
            raise Refused("This match already has its two players.", 409)
        if seats[1]:
            raise Refused(f"This match is for {seats[1]['name']}. Log in as {seats[1]['name']} to play it.", 403)
        who = me or (None, _guest(name))
        if who[1].lower() == seats[0]["name"].lower():
            raise Refused("Your friend has that name. Pick another one.")
        mine = seats[1] = _seat(who[1], who[0], None, m.of)
    mine["keys"] = [*mine["keys"], accounts._token(key)][-6:]          # one per device
    m.bump(save=True)
    await save(m)
    return {"id": m.d["id"], "key": key}


async def _mine(mid: str, key: str | None) -> tuple[Match, int]:
    m = await find(mid)
    if (seat := m.seat_of(key)) is None:
        raise Refused("This device isn't in that match.", 403)
    return m, seat


async def state(mid: str, key: str | None, after: int = 0, at: float = 0, away: bool = False) -> dict:
    """The match as this player sees it. With what they already have (after: its number, at: its time) the answer waits for something new."""
    m = await find(mid)
    seat = m.seat_of(key)
    if seat is None:
        return m.card()
    until = _now() + WAIT
    m.touch(seat, _now(), away)                            # only now, not when the answer leaves: by then they may have closed the page
    while True:
        now = _now()
        m.tick(now)
        due = m.next_change(seat, at)
        if m.v != after or now >= until or (due is not None and due <= now):
            break
        try:
            await asyncio.wait_for(m.news.wait(), max(0.01, min(until, due or until) - now + 0.01))
        except TimeoutError:
            pass
    await save(m)
    return m.view(seat, _now())


async def start(mid: str, key: str) -> dict:
    m, seat = await _mine(mid, key)
    if m.closed():
        raise Refused("This match is closed: a challenge stays open for seven days.", 410)
    m.start(seat, _now())
    await save(m)
    return m.view(seat, _now())


async def move(mid: str, key: str, n: int, guess, square: int | None, t: float) -> dict:
    m, seat = await _mine(mid, key)
    m.touch(seat, _now(), False)
    m.move(seat, n, guess, square, t, _now())
    await save(m)
    return m.view(seat, _now())


async def again(mid: str, key: str, visitor: str) -> dict:
    """The same two, the same game and length, new questions. Both keep their key."""
    m, _ = await _mine(mid, key)
    if not m.d.get("next"):
        if not m.d["seats"][1] or not all(s["keys"] for s in m.d["seats"]):
            raise Refused("There's nobody to play again yet.")
        if guard.too_many(_made, visitor, 40, 600):
            raise Refused("That's a lot of matches. Take a breather and try again in ten minutes.", 429)
        curler = m.d["game"] == "curler"
        rounds = await run_in_threadpool(deal, m.d["game"], m.of if curler else None, {p["id"] for p in m.d["rounds"]} if curler else set())
        if not m.d.get("next"):                            # both may press it at once
            n = _put(m.d["game"], rounds, [{**_seat(s["name"], s["uid"], None, len(rounds)), "keys": list(s["keys"])} for s in m.d["seats"]])
            m.d["next"] = n.d["id"]
            m.bump(save=True)
            await save(n)
            await save(m)
    return {"id": m.d["next"], "key": key}


def mine(token: str | None) -> dict:
    """Someone's friends with the record against each, the matches still open and the last results."""
    u, f, t = accounts.users, accounts.friends, accounts.matches
    with accounts._begin() as c:
        me = accounts._me(c, token)
        pals = [r.name for r in c.execute(select(u.c.name).join(f, or_(and_(f.c.a == me.id, f.c.b == u.c.id), and_(f.c.b == me.id, f.c.a == u.c.id))))]
        rows = c.execute(select(t.c.id, t.c.game, t.c.a_id, t.c.b_id, t.c.a_name, t.c.b_name, t.c.a_points, t.c.b_points, t.c.created_at)
                         .where(or_(t.c.a_id == me.id, t.c.b_id == me.id)).order_by(t.c.created_at.desc()).limit(5000)).all()
    record = {n: {"name": n, "friend": True, "won": 0, "drew": 0, "lost": 0} for n in pals}
    still, recent, since = [], [], datetime.now(timezone.utc) - timedelta(days=OPEN_DAYS)
    for r in rows:
        first = r.a_id == me.id
        name, ours, theirs = (r.b_name, r.a_points, r.b_points) if first else (r.a_name, r.b_points, r.a_points)
        at = r.created_at if r.created_at.tzinfo else r.created_at.replace(tzinfo=timezone.utc)        # SQLite drops the zone
        one = {"id": r.id, "game": r.game, "rival": name, "mine": ours, "theirs": theirs, "at": at.isoformat()}
        if ours is not None and theirs is not None:
            if (r.b_id if first else r.a_id) is not None:
                record.setdefault(name, {"name": name, "friend": False, "won": 0, "drew": 0, "lost": 0})["won" if ours > theirs else "lost" if ours < theirs else "drew"] += 1
            if len(recent) < 8 and at > accounts._now() - timedelta(days=KEEP_DAYS):
                recent.append(one)
        elif at > since and (name or ours is not None):    # a link nobody used and nobody played isn't worth showing
            still.append(one)
    return {"rivals": sorted(record.values(), key=lambda r: (-(r["won"] + r["drew"] + r["lost"]), r["name"].lower())), "open": still[:20], "recent": recent}
