"""A copy of the games' accounts, scores and friends for every day, kept for two weeks in the table game_backups.

Neon's free plan can only go back six hours. The player data can always be rebuilt from this repository; what people
have played cannot. The pipeline runs this once a day.

    python -m src.backup_accounts                         make today's copy
    python -m src.backup_accounts --restore 2026-12-28    put back what is missing now but was there on that day

Restoring only adds rows, it never changes or removes one. It is also in GitHub: Actions > Restore accounts.
Not copied: logins (people log in again) and 1v1 matches (gone after two weeks anyway). Closing an account removes it
from the copies too (api/accounts.py), so a restore never brings it back.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import DateTime, delete, func, insert, select, text
from sqlalchemy.exc import IntegrityError

from api import accounts

KEEP = 14                                                 # copies
WHOSE = {"game_users": ("id",), "game_friends": ("a", "b")}         # the columns that say whose row it is; user_id everywhere else
SKIP = {"game_sessions", "game_matches", "game_backups", "site_counts"}


def _tables():
    return [t for t in accounts.meta.sorted_tables if t.name not in SKIP]        # users first: the others point at them


def back_up(day: str | None = None) -> int:
    """Rows copied; 0 when that day has its copy already, so a later run can't replace a good copy with a damaged one."""
    day, copies, n = day or datetime.now(timezone.utc).date().isoformat(), accounts.backups, 0
    with accounts._begin() as c:
        if c.execute(select(copies.c.n).where(copies.c.day == day).limit(1)).first():
            return 0
        for t in _tables():
            who = WHOSE.get(t.name, ("user_id",))
            rows = [r._mapping for r in c.execute(select(t))]
            if rows:
                c.execute(insert(copies), [{"day": day, "name": t.name, "n": i, "a": r[who[0]], "b": r[who[-1]], "row": json.dumps(dict(r), default=lambda v: v.isoformat())} for i, r in enumerate(rows)])
            n += len(rows)
        if n:                                                # nothing to copy = something is wrong: keep every old copy
            old = c.execute(select(copies.c.day).distinct().order_by(copies.c.day.desc()).offset(KEEP)).scalars().all()
            c.execute(delete(copies).where(copies.c.day.in_(old)))
    return n


def restore(day: str) -> dict[str, int]:
    """How many rows came back, by table."""
    copies, back = accounts.backups, {}
    with accounts._begin() as c:
        for t in _tables():
            times = [x.name for x in t.columns if isinstance(x.type, DateTime)]
            for raw in c.execute(select(copies.c.row).where(copies.c.day == day, copies.c.name == t.name).order_by(copies.c.n)).scalars().all():
                row = json.loads(raw)
                row.update({k: datetime.fromisoformat(row[k]) for k in times})
                try:
                    with c.begin_nested():
                        c.execute(insert(t).values(**row))
                    back[t.name] = back.get(t.name, 0) + 1
                except IntegrityError:                       # still there, or their name was taken since
                    pass
        if c.dialect.name == "postgresql":                   # new accounts must not be given a restored number
            top = c.execute(select(func.max(accounts.users.c.id))).scalar()
            if top:
                c.execute(text("SELECT setval(pg_get_serial_sequence('game_users', 'id'), GREATEST(:top, nextval(pg_get_serial_sequence('game_users', 'id'))))"), {"top": top})
    return back


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--restore", type=date.fromisoformat, metavar="DAY")
    day = ap.parse_args().restore
    accounts.SLOWEST = 120
    print(f"Put back: {restore(day.isoformat()) or 'nothing, it is all there or that day has no copy'}" if day else f"Copied {back_up()} rows")
