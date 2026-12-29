"""Accounts, saved results and friends for the games. Playing as a guest never touches this module.

An account is a name with a password, a Google login (api/google.py) or both: no email, so there is nothing personal
to keep and no way to reset a password. The browser holds a random token and the database only its hash, like the password. Friends are made
with a code: whoever is given yours can add you, and either side can undo it.

Results are taken as the browser reports them. The answers are in a public repository, so a server-side check
would stop nobody: this is a game between friends. The public leaderboard (api/board.py) is stricter about what counts.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import (BigInteger, Boolean, Column, DateTime, ForeignKey, Integer, MetaData, String, Table, Text, and_, delete, func,
                        insert, inspect, literal, or_, select, text, update)
from sqlalchemy.exc import IntegrityError, OperationalError

from api import daily, game, guard

NAME = re.compile(r"^[A-Za-z0-9_]{3,20}$")
MARKS = re.compile(r"^([xs]{0,5}g|[xs]{6})$")
# the first things anyone tries, of those long enough to be allowed
EASY = {"password", "password1", "password123", "passw0rd", "12345678", "123456789", "1234567890", "87654321", "11111111", "00000000",
        "qwertyui", "qwertyuiop", "qwerty123", "1q2w3e4r", "abcd1234", "iloveyou", "football", "football1", "liverpool", "arsenal1",
        "chelsea1", "barcelona", "realmadrid", "ronaldo7", "stattrick"}
MIN_PASSWORD, SESSION_DAYS, MAX_FRIENDS = 8, 180, 100
CODE_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"          # nothing that reads as something else

meta = MetaData()
_id = BigInteger().with_variant(Integer, "sqlite")
users = Table("game_users", meta,
              Column("id", _id, primary_key=True, autoincrement=True), Column("name", String(20), nullable=False),
              Column("name_key", String(20), nullable=False, unique=True), Column("password", String(200), nullable=False),
              Column("code", String(8), nullable=False, unique=True), Column("created_at", DateTime(timezone=True), nullable=False))
_owner = lambda name: Column(name, _id, ForeignKey("game_users.id", ondelete="CASCADE"), primary_key=True)      # noqa: E731
sessions = Table("game_sessions", meta,
                 Column("token", String(64), primary_key=True), Column("user_id", _id, ForeignKey("game_users.id", ondelete="CASCADE"), nullable=False, index=True),
                 Column("expires_at", DateTime(timezone=True), nullable=False))
scores = Table("game_scores", meta, _owner("user_id"), Column("puzzle", String(10), primary_key=True),
               Column("marks", String(6), nullable=False), Column("daily", Boolean, nullable=False), Column("points", Integer, nullable=False))
# the other daily games (api/daily.py); Curler keeps its own table
plays = Table("game_plays", meta, _owner("user_id"), Column("game", String(12), primary_key=True), Column("day", String(10), primary_key=True),
              Column("marks", String(16), nullable=False), Column("daily", Boolean, nullable=False), Column("points", Integer, nullable=False))
# the longest run in Higher or Lower without an end; a place for any other record
records = Table("game_records", meta, _owner("user_id"), Column("game", String(12), primary_key=True), Column("best", Integer, nullable=False))
# who can log in with Google. person: a scrambled form of Google's number for them
google = Table("game_google", meta, Column("person", String(64), primary_key=True), Column("user_id", _id, ForeignKey("game_users.id", ondelete="CASCADE"), nullable=False, unique=True))
# the public leaderboard (api/board.py): who joined it, and the points that count there, for everyone, joined or not
members = Table("game_board_members", meta, _owner("user_id"), Column("country", String(3), nullable=False, index=True),
                Column("shown", Boolean, nullable=False), Column("banned", Boolean, nullable=False))
points = Table("game_board_points", meta, _owner("user_id"), Column("day", String(10), primary_key=True, index=True), Column("game", String(12), primary_key=True),
               Column("points", Integer, nullable=False))
# one row per friendship, the lower id first
friends = Table("game_friends", meta, _owner("a"), _owner("b"))

# 1v1 matches (api/matches.py), here so that closing an account takes them along. a made it, b joined; no id = a guest.
# points: empty until that side has played. state: the whole match as JSON, emptied when it is old
matches = Table("game_matches", meta,
                Column("id", String(12), primary_key=True), Column("game", String(12), nullable=False),
                Column("a_id", _id, ForeignKey("game_users.id", ondelete="CASCADE"), index=True), Column("b_id", _id, ForeignKey("game_users.id", ondelete="CASCADE"), index=True),
                Column("a_name", String(20), nullable=False), Column("b_name", String(20)), Column("a_points", Integer), Column("b_points", Integer),
                Column("created_at", DateTime(timezone=True), nullable=False, index=True), Column("state", Text, nullable=False))

# a copy for every day (src/backup_accounts.py). a, b: whose row it is
backups = Table("game_backups", meta, Column("day", String(10), primary_key=True), Column("name", String(40), primary_key=True), Column("n", Integer, primary_key=True),
                Column("a", _id, nullable=False, index=True), Column("b", _id, nullable=False, index=True), Column("row", Text, nullable=False))


class Refused(Exception):
    """Something the person can put right. status: the HTTP code to answer with."""
    def __init__(self, text: str, status: int = 400):
        super().__init__(text)
        self.status = status


_ready: set = set()
_lock = threading.Lock()


_database = guard.Breaker(fails=3, rest=20)
SLOWEST = 10                                      # seconds a question to the database may take, waiting for a lock included


@contextmanager
def _begin():
    """A transaction on the app's database; the tables are made on first use. When the database can't be reached, only
    the first few callers wait to find out: the others are told at once, so the rest of the app stays quick."""
    from src.database import engine
    if not _database.closed():
        raise OperationalError("", {}, ConnectionError("the database isn't answering; not asked again yet"))
    try:
        _make_tables(engine)
        connection = engine.connect()
    except BaseException:
        _database.failed()
        raise
    _database.worked()
    with connection, connection.begin():
        if engine.dialect.name == "postgresql":
            connection.execute(text(f"SET LOCAL statement_timeout = '{SLOWEST}s'"))
        yield connection


def _make_tables(engine) -> None:
    with _lock:
        if id(engine) not in _ready:
            with engine.begin() as c:
                new = not inspect(c).has_table(points.name)
                meta.create_all(c)
                if new:                                        # daily results from before there was a leaderboard
                    for t, day, which in ((scores, scores.c.puzzle, literal("curler")), (plays, plays.c.day, plays.c.game)):
                        c.execute(insert(points).from_select(["user_id", "day", "game", "points"], select(t.c.user_id, day, which, t.c.points).where(t.c.daily.is_(True))))
            _ready.add(id(engine))


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------- passwords and sessions
_hashing = threading.BoundedSemaphore(2)          # each hash takes 19 MB: forty at once would be more than Render's free server has
_argon = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)         # argon2id, the least OWASP advises; more would be slow on a tenth of a CPU


def _slow(job, *args, **kwargs):
    """Hashing is slow on purpose, so never call this with a transaction open."""
    if not _hashing.acquire(timeout=10):
        raise Refused("We're very busy right now. Try again in a minute.", 503)
    try:
        return job(*args, **kwargs)
    finally:
        _hashing.release()


def _hash(password: str) -> str:
    return _slow(_argon.hash, password)


def _matches(password: str, stored: str) -> bool:
    if not stored:                                             # made with Google: no password opens it
        return _matches(password, _NOBODY) and False
    if _is_old(stored):
        salt, want = stored.split("$")
        got = _slow(hashlib.scrypt, password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()
        return hmac.compare_digest(got, want)
    try:
        return _slow(_argon.verify, stored, password)
    except VerifyMismatchError:
        return False


def _is_old(stored: str) -> bool:
    """From before 29 December 2026: scrypt, as salt$hash. Replaced when the person next logs in (log_in)."""
    return not stored.startswith("$argon2id$")


_NOBODY = _hash(secrets.token_hex(8))
_tries: dict[str, list[float]] = {}


def _slow_down(key: str, most: int) -> None:
    if guard.too_many(_tries, key, most, 300):
        raise Refused("Too many tries. Wait five minutes and try again.", 429)


def _token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _open_session(c, user_id: int) -> str:
    raw = secrets.token_urlsafe(32)
    c.execute(delete(sessions).where(sessions.c.expires_at < _now()))
    c.execute(insert(sessions).values(token=_token(raw), user_id=user_id, expires_at=_now() + timedelta(days=SESSION_DAYS)))
    return raw


def sign_up(name: str, password: str, visitor: str) -> dict:
    if not NAME.match(name):
        raise Refused("A name is 3 to 20 letters, numbers or underscores.")
    if len(password) < MIN_PASSWORD:
        raise Refused(f"A password needs at least {MIN_PASSWORD} characters.")
    if password.lower() == name.lower():
        raise Refused("Your password can't be your name.")
    if password.lower() in EASY or len(set(password)) < 3:
        raise Refused("That password is too easy to guess. Pick another one.")
    _slow_down(f"new {visitor}", 10)
    return _create(name, _hash(password))


def _create(name: str, password: str, person: str | None = None) -> dict:
    """A new account, logged in. password: hashed, or "" for one that opens with Google (person)."""
    row = {"name": name, "name_key": name.lower(), "password": password, "created_at": _now()}
    try:
        with _begin() as c:
            if c.execute(select(users.c.id).where(users.c.name_key == name.lower())).first():
                raise Refused("That name is taken.", 409)
            code = "".join(secrets.choice(CODE_LETTERS) for _ in range(8))
            uid = c.execute(insert(users).values(**row, code=code)).inserted_primary_key[0]
            if person:
                c.execute(insert(google).values(person=person, user_id=uid))
            return {"token": _open_session(c, uid), "name": name, "code": code}
    except IntegrityError:                                     # the same name, asked for at the same moment
        raise Refused("That name is taken.", 409) from None


def log_in(name: str, password: str, visitor: str) -> dict:
    _slow_down(f"in {visitor}", 30)                             # one visitor trying many names
    _slow_down(f"in {visitor} {name.lower()}", 10)
    _slow_down(f"to {name.lower()}", 50)                        # many visitors trying one name
    find = select(users).where(users.c.name_key == name.lower())
    with _begin() as c:
        u = c.execute(find).first()
    ok = _matches(password, u.password if u else _NOBODY)       # as slow for a name that doesn't exist
    better = _hash(password) if ok and u and (_is_old(u.password) or _argon.check_needs_rehash(u.password)) else None
    with _begin() as c:
        if not ok or u is None or c.execute(find.where(users.c.id == u.id)).first() is None:        # or closed this very moment
            raise Refused("That name and password don't match.", 401)
        if better:
            c.execute(update(users).where(users.c.id == u.id, users.c.password == u.password).values(password=better))
        return {"token": _open_session(c, u.id), "name": u.name, "code": u.code}


def _me(c, token: str | None):
    u = c.execute(select(users).join(sessions, sessions.c.user_id == users.c.id)
                  .where(sessions.c.token == _token(token or ""), sessions.c.expires_at > _now())).first()
    if u is None:
        raise Refused("You're logged out. Log in again.", 401)
    return u


def keep_session(token: str | None) -> dict:
    """Who is logged in with this token. Coming back starts the 180 days again, written at most once every ten days."""
    with _begin() as c:
        me, until = _me(c, token), _now() + timedelta(days=SESSION_DAYS)
        c.execute(update(sessions).where(sessions.c.token == _token(token or ""), sessions.c.expires_at < until - timedelta(days=10)).values(expires_at=until))
        return {"token": token, "name": me.name, "code": me.code}


def log_out(token: str | None) -> None:
    with _begin() as c:
        c.execute(delete(sessions).where(sessions.c.token == _token(token or "")))


def close_account(token: str | None, password: str) -> int:
    """password: theirs, or the player name for an account that has none. Returns the id that is gone."""
    with _begin() as c:
        me = _me(c, token)
    _slow_down(f"close {me.id}", 10)
    if not me.password:
        if password.strip().lower() != me.name_key:
            raise Refused("That isn't your player name.", 403)
    elif not _matches(password, me.password):
        raise Refused("That isn't your password.", 403)
    with _begin() as c:
        c.execute(delete(friends).where(or_(friends.c.a == me.id, friends.c.b == me.id)))        # by hand too: SQLite ignores ON DELETE
        c.execute(delete(matches).where(or_(matches.c.a_id == me.id, matches.c.b_id == me.id)))
        for t in (scores, plays, records, google, sessions, members, points):
            c.execute(delete(t).where(t.c.user_id == me.id))
        c.execute(delete(backups).where(or_(backups.c.a == me.id, backups.c.b == me.id)))
        c.execute(delete(users).where(users.c.id == me.id))
    return me.id


# ---------------------------------------------------------------------------- results
def sync(token: str | None, results: dict[str, dict], others: dict[str, dict] | None = None, best: int = 0) -> dict:
    """Adds the results the account doesn't have yet and returns all of them. The first result of a puzzle stays.
    results: Curler's, by puzzle. others: the other games', by "game:day". best: the longest Higher or Lower run; the longer one stays."""
    last, first = game.last_day(), game.LAUNCH.isoformat()
    lately = (_now() - timedelta(hours=36)).date().isoformat()          # yesterday, where the day begins last
    with _begin() as c:
        me = _me(c, token)
        c.execute(select(users.c.id).where(users.c.id == me.id).with_for_update())            # two tabs at once: one after the other
        have = {r.puzzle: {"marks": r.marks, "daily": r.daily} for r in c.execute(select(scores).where(scores.c.user_id == me.id))}
        new = {k: {"marks": r["marks"], "daily": bool(r["daily"]) and first <= k <= last} for k, r in results.items()
               if k not in have and MARKS.match(r["marks"]) and game.exists(k)}
        if new:
            c.execute(insert(scores), [{"user_id": me.id, "puzzle": k, **r, "points": game.points(r["marks"])} for k, r in new.items()])
        done = {f"{r.game}:{r.day}": {"marks": r.marks, "daily": r.daily} for r in c.execute(select(plays).where(plays.c.user_id == me.id))}
        more = {k: {"marks": r["marks"], "daily": bool(r["daily"]) and daily.LAUNCH.isoformat() <= k.split(":")[1] <= last} for k, r in (others or {}).items()
                if k not in done and daily.valid(*k.split(":"), r["marks"])}
        if more:
            c.execute(insert(plays), [{"user_id": me.id, "game": k.split(":")[0], "day": k.split(":")[1], **r, "points": daily.points(k.split(":")[0], r["marks"])} for k, r in more.items()])
        ranked = [(k, "curler", r, game.points(r["marks"])) for k, r in new.items()] + [(k.split(":")[1], k.split(":")[0], r, daily.points(k.split(":")[0], r["marks"])) for k, r in more.items()]
        if ranked := [{"user_id": me.id, "day": d, "game": g, "points": n} for d, g, r, n in ranked if r["daily"] and d >= lately]:
            c.execute(insert(points), ranked)
        duel = and_(records.c.user_id == me.id, records.c.game == "duel")
        had = c.execute(select(records.c.best).where(duel)).scalar()
        if had is None and best:
            c.execute(insert(records).values(user_id=me.id, game="duel", best=best))
        elif had is not None and best > had:
            c.execute(update(records).where(duel).values(best=best))
    return {"name": me.name, "code": me.code, "results": have | new, "plays": done | more, "best": max(best, had or 0)}


# ---------------------------------------------------------------------------- friends
def add_friend(token: str | None, code: str) -> dict:
    code = re.sub(r"[^A-Z0-9]", "", code.upper())
    with _begin() as c:
        me = _me(c, token)
        _slow_down(f"friend {me.id}", 20)
        other = c.execute(select(users).where(users.c.code == code)).first()
        if other is None:
            raise Refused("No one has that code. Check it with your friend.", 404)
        if other.id == me.id:
            raise Refused("That's your own code. Send it to a friend.")
        a, b = sorted((me.id, other.id))
        if not c.execute(select(friends).where(friends.c.a == a, friends.c.b == b)).first():
            for uid, text in ((me.id, "Your friends list is full."), (other.id, "Their friends list is full.")):
                if c.execute(select(func.count()).select_from(friends).where(or_(friends.c.a == uid, friends.c.b == uid))).scalar() >= MAX_FRIENDS:
                    raise Refused(text)
            try:
                with c.begin_nested():
                    c.execute(insert(friends).values(a=a, b=b))
            except IntegrityError:                                         # they added me at the same moment
                pass
        return {"name": other.name}


def remove_friend(token: str | None, name: str) -> None:
    with _begin() as c:
        me = _me(c, token)
        other = c.execute(select(users.c.id).where(users.c.name_key == name.lower())).scalar()
        if other is not None:
            a, b = sorted((me.id, other))
            c.execute(delete(friends).where(friends.c.a == a, friends.c.b == b))


def new_code(token: str | None) -> dict:
    """A fresh code: the old one stops working, friends stay."""
    with _begin() as c:
        me = _me(c, token)
        code = "".join(secrets.choice(CODE_LETTERS) for _ in range(8))
        c.execute(update(users).where(users.c.id == me.id).values(code=code))
        return {"code": code}


def table(token: str | None, today: str, invite: str | None = None) -> dict:
    """Me and my friends: today's games, this week (Monday to Sunday, daily puzzles) and all points. Most this week first.
    by: the same for each game, as [today, or None if not played; this week; all]. run: the longest Higher or Lower run.
    invited: whether the friend code in `invite` belongs to someone already here."""
    d = date.fromisoformat(today)
    monday, sunday = (d - timedelta(days=d.weekday())).isoformat(), (d + timedelta(days=6 - d.weekday())).isoformat()
    with _begin() as c:
        me = _me(c, token)
        mine = or_(and_(friends.c.a == me.id, friends.c.b == users.c.id), and_(friends.c.b == me.id, friends.c.a == users.c.id))
        people = {me.id: me.name} | {r.id: r.name for r in c.execute(select(users.c.id, users.c.name).join(friends, mine))}
        rows = {i: {"name": n, "me": i == me.id, "today": 0, "games": 0, "week": 0, "total": 0, "run": 0, "by": {}} for i, n in people.items()}
        for uid, run in c.execute(select(records.c.user_id, records.c.best).where(records.c.user_id.in_(people), records.c.game == "duel")):
            rows[uid]["run"] = run
        for t, day, which in ((scores, scores.c.puzzle, literal("curler")), (plays, plays.c.day, plays.c.game)):
            for uid, key, played, is_daily, points in c.execute(select(t.c.user_id, day, which, t.c.daily, t.c.points).where(t.c.user_id.in_(people))):
                r = rows[uid]
                one = r["by"].setdefault(played, [None, 0, 0])
                r["total"] += points
                one[2] += points
                if is_daily and monday <= key <= sunday:
                    r["week"] += points
                    one[1] += points
                if is_daily and key == today:
                    r["today"] += points
                    r["games"] += 1
                    one[0] = points
        invited = bool(invite) and c.execute(select(users.c.id).where(users.c.code == invite)).scalar() in people
        has_google = c.execute(select(google.c.person).where(google.c.user_id == me.id)).first() is not None
    return {"code": me.code, "password": bool(me.password), "google": has_google, "invited": invited, "rows": sorted(rows.values(), key=lambda r: (-r["week"], -r["total"], r["name"].lower()))}
