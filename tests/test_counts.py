"""Counting what is used: daily totals, a private page, nothing about anyone."""
import hashlib

from sqlalchemy import select

from api import accounts, counts
from tests.test_accounts import c  # noqa: F401


def _key(monkeypatch):
    monkeypatch.setattr(counts, "KEY", hashlib.sha256(b"right").hexdigest())
    monkeypatch.setattr(counts, "_waiting", {})


def test_counts_add_up_and_need_the_key(c, monkeypatch):      # noqa: F811
    _key(monkeypatch)
    for what in ("chart", "chart", "visit:tiktok", "made up"):
        assert c.post("/count", json={"what": what}).status_code == 200
    assert c.get("/counts").status_code == c.get("/counts", headers={"X-Numbers-Key": "wrong"}).status_code == 404
    r = c.get("/counts", headers={"X-Numbers-Key": "right"})
    assert r.json()["days"][0]["counts"] == {"chart": 2, "visit:tiktok": 1} and "CDN-Cache-Control" not in r.headers
    c.post("/count", json={"what": "chart"})
    assert c.get("/counts", headers={"X-Numbers-Key": "right"}).json()["days"][0]["counts"]["chart"] == 3
    with accounts._begin() as db:
        assert set(db.execute(select(counts.table)).mappings().first()) == {"day", "name", "n"}


def test_one_visitor_cant_run_the_numbers_up(c, monkeypatch):      # noqa: F811
    _key(monkeypatch)
    monkeypatch.setattr("api.main._counted", {})
    for _ in range(80):
        c.post("/count", json={"what": "chart"})
    assert c.get("/counts", headers={"X-Numbers-Key": "right"}).json()["days"][0]["counts"]["chart"] == 60


def test_a_database_that_is_away_loses_nothing(c, monkeypatch):      # noqa: F811
    from sqlalchemy.exc import OperationalError
    _key(monkeypatch)
    counts.add("clip")

    def away():
        raise OperationalError("", {}, Exception())
    with monkeypatch.context() as m:
        m.setattr(accounts, "_begin", away)
        counts.save()
    assert sum(counts._waiting.values()) == 1
    counts.save()
    assert not counts._waiting
