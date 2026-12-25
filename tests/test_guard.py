"""Rate limits, body size and who counts as one visitor (api/guard.py), plus the limits built on them."""
import os

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ["STATTRICK_PRELOAD"] = "0"

import pytest
from fastapi.testclient import TestClient

from api import guard, llm, news
from api.main import app
from tests.test_accounts import c, join  # noqa: F401


def test_one_visitor_is_one_address(monkeypatch):
    made_up = {"cf-connecting-ip": "203.0.113.9", "x-forwarded-for": "1.2.3.4, 203.0.113.9"}
    monkeypatch.delenv("RENDER", raising=False)
    assert guard.visitor(made_up, "10.0.0.1") == "10.0.0.1"                 # anyone can send these headers
    monkeypatch.setenv("RENDER", "true")
    assert guard.visitor(made_up, "10.0.0.1") == "203.0.113.9"              # behind Render's proxy
    assert guard.visitor({}, "10.0.0.1") == "10.0.0.1" and guard.visitor({}, None) == "?"
    a, b, other = (guard.visitor({"cf-connecting-ip": ip}, None) for ip in ("2001:db8:1:2::1", "2001:db8:1:2:ffff::9", "2001:db8:1:3::1"))
    assert a == b != other


def test_too_many_requests_are_refused_but_the_health_check_never(monkeypatch):
    monkeypatch.setattr(guard, "PER_MINUTE", 3)
    monkeypatch.setattr(guard, "READS", 1)
    monkeypatch.setenv("RENDER", "true")
    site, api = {"Origin": "http://localhost:5173"}, TestClient(app)
    asked = [api.get("/game/calendar", headers={**site, "CF-Connecting-IP": "198.51.100.1"}) for _ in range(4)]
    assert [r.status_code for r in asked] == [200, 200, 200, 429]
    assert asked[3].headers["access-control-allow-origin"] == site["Origin"]          # so the page can show the reason
    assert api.get("/game/calendar", headers={"CF-Connecting-IP": "198.51.100.2"}).status_code == 200
    assert all(api.get("/health").status_code == 200 for _ in range(6))


def test_a_huge_request_is_refused():
    api, big = TestClient(app), b"x" * (guard.MAX_BODY + 1)
    assert api.post("/studio/parse", content=big).status_code == 413
    assert api.post("/studio/parse", content=iter([big[:600_000], big[600_000:]])).status_code == 413          # no length given


def test_answers_carry_no_password_back_and_are_not_kept(c):  # noqa: F811
    r = c.post("/game/signup", json={"name": "Sam", "password": "s3cret" * 40})
    assert r.status_code == 422 and "s3cret" not in r.text
    me, _ = join(c, "Sam_9")
    r = c.get("/game/friends?today=2026-12-25", headers=me)
    assert r.headers["cache-control"] == "no-store" and r.headers["x-content-type-options"] == "nosniff"
    assert c.get("/game/friends?today=9999-12-31", headers=me).status_code == 422


def test_guessing_passwords(c, monkeypatch):  # noqa: F811
    for easy in ("password", "Football", "aaaaaaaaaa"):
        assert c.post("/game/signup", json={"name": "Easy", "password": easy}).status_code == 400
    monkeypatch.setenv("RENDER", "true")
    join(c, "Target")
    log = lambda name, ip: c.post("/game/login", json={"name": name, "password": "not the one"}, headers={"CF-Connecting-IP": ip}).status_code      # noqa: E731
    assert [log(f"name{i}", "198.51.100.1") for i in range(31)] == [401] * 30 + [429]                  # one visitor, many names
    assert [log("Target", f"198.51.100.{i + 10}") for i in range(51)] == [401] * 50 + [429]            # many visitors, one name


def test_gemini_calls_run_out(monkeypatch):
    monkeypatch.setattr(llm, "PER_DAY", 2)
    monkeypatch.setattr(llm, "_used", {"day": 0, "calls": 0})
    llm._count(), llm._count()
    with pytest.raises(RuntimeError):
        llm._count()


def test_a_failed_roundup_is_not_tried_again_at_once(monkeypatch):
    calls = []
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "generate_json", lambda prompt, **_: calls.append(1) or {})
    cache = news.NewsCache(fetch=lambda url: "")
    items = [{"title": "A signs for B", "link": "https://x.example", "source": "S", "published": None}]
    assert cache.roundup(items) == cache.roundup(items) and len(calls) == 1


def test_news_searches_are_shared_out(monkeypatch):
    monkeypatch.setattr(news, "SEARCHES", 2)
    cache = news.NewsCache(fetch=lambda url: "")
    cache.player("Ann One"), cache.player("Bob Two"), cache.player("Ann One")          # the third is still in memory
    with pytest.raises(news.Busy):
        cache.player("Cat Three")


def test_news_in_memory_has_a_ceiling(monkeypatch):
    monkeypatch.setattr(news, "MAX_FEEDS", 3)
    cache = news.NewsCache(fetch=lambda url: "")
    for i in range(6):
        cache._get(f"p{i}", "https://x.example", None)
    assert list(cache._feeds) == ["p3", "p4", "p5"]
