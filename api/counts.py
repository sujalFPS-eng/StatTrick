"""How often the app is used: totals per day, for Sujal's private page /numbers.

Only a name and a number are kept ("chart", 12, on a day): no address, no account, no id for a browser. Vercel counts
page views and where they came from; its free plan doesn't count anything else, so charts, saved pictures and
finished games are counted here. Counts wait in memory and are written once an hour and when the server stops,
because every write wakes Neon, whose free plan has a limited number of hours a month.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import threading
from datetime import datetime, timezone

from sqlalchemy import Column, Integer, String, Table, insert, select, update
from sqlalchemy.exc import SQLAlchemyError

from api import accounts

log = logging.getLogger("stattrick.counts")
# web/src/lib/count.ts sends these. A visit is one browser tab, by where it came from
SOURCES = ("instagram", "tiktok", "youtube", "x", "google", "reddit", "linkedin", "chat", "other", "direct")
GAMES = ("curler", "duel", "four", "sheet", "1v1")
NAMES = frozenset([*(f"visit:{s}" for s in SOURCES), "chart", "picture", "clip", *(f"game:{g}" for g in GAMES)])
SAVE_EVERY = 60 * 60
# The key itself is only in the link Sujal has. This is its SHA-256, which is no use for finding it.
KEY = "31032c6b841c3098b70f908e9b275c386bb2ce776d3a96420e89eb6f80a641e3"

table = Table("site_counts", accounts.meta, Column("day", String(10), primary_key=True), Column("name", String(30), primary_key=True), Column("n", Integer, nullable=False))
_waiting: dict[tuple[str, str], int] = {}
_lock = threading.Lock()
_saving = threading.Lock()


def add(name: str) -> None:
    day = datetime.now(timezone.utc).date().isoformat()
    with _lock:
        _waiting[day, name] = _waiting.get((day, name), 0) + 1


def save() -> None:
    """Writes what is waiting. If the database doesn't answer, it waits for the next time."""
    with _saving:
        with _lock:
            now = dict(_waiting)
        if not now:
            return
        try:
            with accounts._begin() as c:
                for (day, name), n in now.items():
                    here = (table.c.day == day) & (table.c.name == name)
                    if not c.execute(update(table).where(here).values(n=table.c.n + n)).rowcount:
                        c.execute(insert(table).values(day=day, name=name, n=n))
        except SQLAlchemyError:
            log.exception("Counts not saved")
            return
        with _lock:
            for k, n in now.items():
                _waiting[k] -= n
                if not _waiting[k]:
                    del _waiting[k]


def keep_saving(stop: threading.Event) -> None:
    while not stop.wait(SAVE_EVERY):
        save()


def may_see(key: str) -> bool:
    return hmac.compare_digest(hashlib.sha256(key.encode()).hexdigest(), KEY)


def totals() -> dict:
    """{days: [{day, counts: {name: n}}]}, newest first, with what isn't written yet."""
    save()
    with accounts._begin() as c:
        rows = c.execute(select(table).order_by(table.c.day.desc())).all()
    days: dict[str, dict[str, int]] = {}
    for r in rows:
        days.setdefault(r.day, {})[r.name] = r.n
    return {"days": [{"day": d, "counts": n} for d, n in days.items()]}
