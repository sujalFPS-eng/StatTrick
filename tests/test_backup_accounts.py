"""The daily copy of accounts and scores (src/backup_accounts.py). TEST_ACCOUNTS_URL runs it on Postgres."""
import os

os.environ.setdefault("DATABASE_URL", "sqlite://")

from sqlalchemy import delete, func, select

from api import accounts
from src import backup_accounts as ba
from src import database
from tests.test_accounts import TODAY, c, join, send  # noqa: F401


def count(t):
    with database.engine.connect() as db:
        return db.execute(select(func.count()).select_from(t)).scalar()


def days():
    with database.engine.connect() as db:
        return sorted(db.execute(select(accounts.backups.c.day).distinct()).scalars())


def test_what_is_lost_comes_back_and_nothing_else_changes(c):  # noqa: F811
    sam, code = join(c, "Sam")
    alex, _ = join(c, "Alex")
    day = TODAY.isoformat()
    send(c, sam, {day: {"marks": "xg", "daily": True}})
    c.post("/game/friends", headers=alex, json={"code": code})
    before = c.get(f"/game/friends?today={day}", headers=sam).json()["rows"]
    assert ba.back_up("2026-12-28") > 4
    assert ba.back_up("2026-12-28") == 0 and count(accounts.backups) > 4          # the first copy of a day stands

    with accounts._begin() as db:
        for t in (accounts.friends, accounts.scores, accounts.points, accounts.sessions, accounts.users):
            db.execute(delete(t))
    zoe, _ = join(c, "Zoe")
    back = ba.restore("2026-12-28")
    assert back["game_scores"] == back["game_friends"] == 1
    assert ba.restore("2026-12-28") == {}
    sam = {"X-Curler-Token": c.post("/game/login", json={"name": "Sam", "password": "correct horse"}).json().get("token", "")}
    if back["game_users"] == 2:                             # on SQLite Zoe got the number Sam had
        assert c.get(f"/game/friends?today={day}", headers=sam).json()["rows"] == before
    assert c.get(f"/game/friends?today={day}", headers=zoe).status_code == 200
    join(c, "Kim")                                          # gets a number of its own


def test_two_weeks_are_kept_and_an_empty_day_removes_nothing(c):  # noqa: F811
    join(c, "Sam")
    for i in range(1, 18):
        ba.back_up(f"2026-12-{i:02}")
    assert days() == [f"2026-12-{i:02}" for i in range(4, 18)]
    with accounts._begin() as db:
        for t in (accounts.sessions, accounts.users):
            db.execute(delete(t))
    assert ba.back_up("2026-12-18") == 0 and len(days()) == 14


def test_a_closed_account_leaves_the_copies_too(c):  # noqa: F811
    sam, code = join(c, "Sam")
    alex, _ = join(c, "Alex")
    c.post("/game/friends", headers=alex, json={"code": code})
    ba.back_up("2026-12-28")
    assert c.post("/game/close-account", headers=sam, json={"password": "correct horse"}).status_code == 200
    assert ba.restore("2026-12-28") == {} and count(accounts.users) == 1 and count(accounts.friends) == 0
    with database.engine.connect() as db:
        assert "Sam" not in "".join(db.execute(select(accounts.backups.c.row)).scalars())
