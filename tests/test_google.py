"""Sign in with Google (api/google.py), with a stand-in for Google's own server."""
import base64
import json
import os
import time

os.environ.setdefault("DATABASE_URL", "sqlite://")

import pytest
import requests
from sqlalchemy import select

from api import accounts, google
from src import database
from tests.test_accounts import TODAY, c, join  # noqa: F401

SITE, NONCE = {"Origin": "http://localhost:5173"}, "n" * 43
CLIENT = "123.apps.googleusercontent.com"


class Answer:
    def __init__(self, status, body):
        self.status_code, self.body = status, body

    def json(self):
        return self.body


@pytest.fixture()
def at_google(monkeypatch):
    """Google knows one-time codes; each is an ID token's claims. Records what it was sent."""
    monkeypatch.setenv("GOOGLE_CLIENT_ID", CLIENT)
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "hush")
    monkeypatch.setattr(google, "_all", {})
    codes, sent = {}, []

    def post(url, data, timeout):
        sent.append((url, data))
        if data["code"] not in codes:
            return Answer(400, {"error": "invalid_grant"})
        part = base64.urlsafe_b64encode(json.dumps(codes.pop(data["code"])).encode()).decode().rstrip("=")
        return Answer(200, {"id_token": f"head.{part}.sign"})
    monkeypatch.setattr(google.requests, "post", post)

    def give(code, sub, **other):
        codes[code] = {"iss": "https://accounts.google.com", "aud": CLIENT, "exp": time.time() + 600, "nonce": NONCE, "sub": sub, "name": "Real Name"} | other
        return {"code": code, "verifier": "v" * 43, "nonce": NONCE}
    give.sent = sent
    return give


def new(c, at_google, name, sub):  # noqa: F811
    t = c.post("/game/google", headers=SITE, json=at_google(f"code {name}", sub)).json()["ticket"]
    r = c.post("/game/google/name", json={"ticket": t, "name": name})
    assert r.status_code == 200, r.text
    return {"X-Curler-Token": r.json()["token"]}


def test_no_button_and_no_way_in_without_the_keys(c, monkeypatch):  # noqa: F811
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "hush")
    assert c.get("/game/google").json() == {"client_id": None}
    assert c.post("/game/google", headers=SITE, json={"code": "x", "verifier": "v" * 43, "nonce": NONCE}).status_code == 503


def test_a_new_person_picks_a_name_and_is_known_next_time(c, at_google):  # noqa: F811
    assert c.get("/game/google").json() == {"client_id": CLIENT}
    join(c, "Taken")
    t = c.post("/game/google", headers=SITE, json=at_google("one", "77")).json()
    assert list(t) == ["ticket"]
    url, sent = at_google.sent[0]
    assert url == "https://oauth2.googleapis.com/token" and sent["redirect_uri"] == "http://localhost:5173/play/google" and sent["code_verifier"] == "v" * 43
    assert [c.post("/game/google/name", json={**t, "name": n}).status_code for n in ("taken", "a b", "Sam")] == [409, 400, 200]
    assert c.post("/game/google/name", json={**t, "name": "Other"}).json()["name"] == "Sam"                         # one account per person
    back = c.post("/game/google", headers=SITE, json=at_google("two", "77")).json()
    assert back["name"] == "Sam" and c.get("/game/friends", headers={"X-Curler-Token": back["token"]}, params={"today": TODAY.isoformat()}).json()["google"] is True
    with database.engine.begin() as conn:
        kept = str([conn.execute(select(t)).all() for t in accounts.meta.sorted_tables])
    assert "Real Name" not in kept and "'77'" not in kept


def test_answers_that_are_not_for_us_are_refused(c, at_google):  # noqa: F811
    ask = lambda body, site=SITE: c.post("/game/google", headers=site, json=body).status_code                       # noqa: E731
    for i, wrong in enumerate(({"aud": "someone else"}, {"iss": "https://evil.example"}, {"exp": time.time() - 5}, {"nonce": "m" * 43}, {"sub": ""}, {"nonce": None})):
        assert ask(at_google(f"w{i}", **({"sub": "77"} | wrong))) == 401, wrong
    good = at_google("once", "77")
    assert ask(good, {"Origin": "https://evil.example"}) == 403 and ask(good, {}) == 403
    assert [ask(good), ask(good)] == [200, 401]                                                                       # a code works once


def test_a_ticket_cannot_be_made_up_or_kept(c, at_google, monkeypatch):  # noqa: F811
    t = google.ticket("a" * 64)
    make = lambda t: c.post("/game/google/name", json={"ticket": t, "name": "Sam"}).status_code                      # noqa: E731
    assert [make(x) for x in ("b" + t[1:], t[:-1] + ("0" if t[-1] != "0" else "1"), "x", "a.b.é")] == [401] * 4
    monkeypatch.setattr(google, "TICKET_SECONDS", -1)
    assert make(google.ticket("a" * 64)) == 401 and make(t) == 200


def test_google_down_is_said_plainly(c, at_google, monkeypatch):  # noqa: F811
    def down(*_, **__):
        raise requests.ConnectionError("secret hush")
    monkeypatch.setattr(google.requests, "post", down)
    r = c.post("/game/google", headers=SITE, json={"code": "x", "verifier": "v" * 43, "nonce": NONCE})
    assert r.status_code == 503 and "hush" not in r.text


def test_no_password_opens_a_google_account(c, at_google):  # noqa: F811
    me = new(c, at_google, "Sam", "77")
    for p in ("", "x", "Sam"):
        assert c.post("/game/login", json={"name": "Sam", "password": p}).status_code == 401
    assert c.post("/game/close-account", headers=me, json={"password": "wrong"}).status_code == 403
    assert c.post("/game/close-account", headers=me, json={"password": "sam"}).status_code == 200
    assert "ticket" in c.post("/game/google", headers=SITE, json=at_google("again", "77")).json()                      # nothing is left of them


def test_connecting_google_to_an_account_with_a_password(c, at_google):  # noqa: F811
    sam, _ = join(c, "Sam")
    new(c, at_google, "Kim", "88")
    link = lambda who, body: c.post("/game/google/connect", headers={**SITE, **who}, json=body).status_code          # noqa: E731
    assert link({}, at_google("a", "77")) == 401 and link(sam, at_google("b", "88")) == 409                            # nobody logged in; someone else's
    assert link(sam, at_google("c", "77")) == 200 and link(sam, at_google("d", "77")) == 200 and link(sam, at_google("e", "99")) == 409
    assert c.post("/game/google", headers=SITE, json=at_google("f", "77")).json()["name"] == "Sam"
    assert c.post("/game/login", json={"name": "Sam", "password": "correct horse"}).status_code == 200
    ways = c.get("/game/friends", headers=sam, params={"today": TODAY.isoformat()}).json()
    assert ways["password"] is True and ways["google"] is True
