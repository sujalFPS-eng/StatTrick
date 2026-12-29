"""What happens when something we depend on is down: nobody waits long, and it is asked again by itself."""
import os

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ["STATTRICK_PRELOAD"] = "0"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from api import accounts, guard, news, store
from api.main import app
from src import database
from tests.test_accounts import c, join  # noqa: F401


@pytest.fixture()
def clock(monkeypatch):
    now = [1_000_000.0]
    monkeypatch.setattr(guard.time, "time", lambda: now[0])
    return now


def test_a_breaker_opens_rests_and_lets_one_try(clock):
    b = guard.Breaker(fails=2, rest=60)
    assert b.closed()
    b.failed()
    assert b.closed()
    b.failed()
    assert not b.closed()
    clock[0] += 61
    assert b.closed() and not b.closed()                    # one tries, the next doesn't
    b.failed()
    assert not b.closed()
    clock[0] += 61
    assert b.closed()
    b.worked()
    assert b.closed() and b.closed()


def test_a_database_that_is_out_is_not_asked_by_everyone(c, monkeypatch):  # noqa: F811
    who, _ = join(c, "Sam")
    asked, there = [], database.engine

    class Out:
        dialect = there.dialect

        def connect(self):
            asked.append(1)
            raise OperationalError("", {}, Exception("no route"))

    out = Out()
    monkeypatch.setattr(accounts, "_database", guard.Breaker(fails=3, rest=20))
    monkeypatch.setattr(accounts, "_ready", {id(out), id(there)})
    monkeypatch.setattr(database, "engine", out)
    codes = [c.get("/game/friends?today=2026-12-29", headers=who).status_code for _ in range(8)]
    assert codes == [503] * 8 and len(asked) == 3
    monkeypatch.setattr(database, "engine", there)
    monkeypatch.setattr(accounts._database, "_until", 0.0)
    assert c.get("/game/friends?today=2026-12-29", headers=who).status_code == 200


def test_a_question_to_the_database_has_a_time_limit(c, monkeypatch):  # noqa: F811
    if database.engine.dialect.name != "postgresql":
        pytest.skip("needs Postgres: TEST_ACCOUNTS_URL")
    monkeypatch.setattr(accounts, "SLOWEST", 1)
    with pytest.raises(OperationalError):
        with accounts._begin() as db:
            db.execute(text("SELECT pg_sleep(5)"))
    with accounts._begin() as db:                           # and the next question is fine
        assert db.execute(text("SELECT 1")).scalar() == 1


def test_players_when_nothing_could_be_loaded(monkeypatch):
    tries = []

    def out():
        tries.append(1)
        raise OperationalError("", {}, Exception("no route"))

    monkeypatch.setattr(store, "_store", None)
    monkeypatch.setattr(store, "_reload", out)
    monkeypatch.setattr(store, "_loading", guard.Breaker(fails=1, rest=10))
    api = TestClient(app, raise_server_exceptions=False)
    assert api.get("/meta").status_code == 500
    assert [api.get("/meta").status_code for _ in range(3)] == [503] * 3 and len(tries) == 1


def test_news_that_fails_is_tried_again_soon_and_not_by_everyone(clock):
    asked, down = [], [True]
    feed = "<rss><channel><item><title>Bukayo Saka scores in the Premier League</title><link>https://x.com/a</link></item></channel></rss>"

    def fetch(url):
        asked.append(url)
        if down[0]:
            raise TimeoutError
        return feed

    n = news.NewsCache(fetch=fetch)
    assert [n.player(p) for p in ("Bukayo Saka", "Phil Foden", "Lamine Yamal", "Kai Havertz")] == [[]] * 4
    assert len(asked) == 3                                  # the fourth didn't wait for Google
    down[0] = False
    clock[0] += news.RETRY_S + 1
    assert len(n.player("Bukayo Saka")) == 1                # not half an hour later
    assert len(asked) == 4
