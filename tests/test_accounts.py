"""Curler accounts and friends, on a throwaway database. TEST_ACCOUNTS_URL runs them on Postgres instead."""
import hashlib
import os
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_URL", "sqlite://")

from api import accounts, daily, game
from api.main import app
from src import build_daily_games as bdg
from src import build_game as bg
from src import database
from tests.test_game import player

TODAY = max(date.today(), bg.LAUNCH)


@pytest.fixture()
def c(tmp_path, monkeypatch):
    url = os.getenv("TEST_ACCOUNTS_URL")
    engine = create_engine(url) if url else create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    accounts.meta.drop_all(engine)
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(accounts, "_tries", {})
    monkeypatch.setattr(accounts, "_ready", set())
    for name, value in (("PUZZLES", {(TODAY + timedelta(days=i)).isoformat(): player(i + 40) for i in range(-30, 5)}), ("EXTRA", {"x-0000000a": player(5)})):
        monkeypatch.setattr(game, name, tmp_path / f"{name}.json.gz")
        bg.write_gz(getattr(game, name), value)
    monkeypatch.setattr(bdg, "DAILY", tmp_path / "daily.json.gz")
    bg.write_gz(bdg.DAILY, {g: {(TODAY + timedelta(days=i)).isoformat(): {} for i in range(-30, 5)} for g in daily.GAMES})
    return TestClient(app)


def join(c, name, password="correct horse"):
    r = c.post("/game/signup", json={"name": name, "password": password})
    assert r.status_code == 200, r.text
    return {"X-Curler-Token": r.json()["token"]}, r.json()["code"]


def send(c, who, results, plays=None):
    return c.post("/game/results", headers=who, json={"results": results, "plays": plays or {}})


def test_sign_up_log_in_log_out(c):
    me, code = join(c, "Sam_9")
    assert c.post("/game/signup", json={"name": "sam_9", "password": "another one"}).status_code == 409          # names differ by more than capitals
    for bad in ({"name": "a b", "password": "long enough"}, {"name": "Bob", "password": "short"}, {"name": "Bobby123", "password": "bobby123"}):
        assert c.post("/game/signup", json=bad).status_code == 400
    assert c.post("/game/login", json={"name": "Sam_9", "password": "wrong horse"}).status_code == 401
    assert c.post("/game/login", json={"name": "Nobody", "password": "wrong horse"}).json() == c.post("/game/login", json={"name": "Sam_9", "password": "wrong horse"}).json()
    again = c.post("/game/login", json={"name": "SAM_9", "password": "correct horse"}).json()
    assert again["name"] == "Sam_9" and again["code"] == code
    c.post("/game/logout", headers=me)
    assert send(c, me, {}).status_code == 401 and send(c, {"X-Curler-Token": again["token"]}, {}).status_code == 200


def test_nothing_secret_is_stored_as_typed(c):
    me, _ = join(c, "Sam")
    with database.engine.begin() as conn:
        rows = str(conn.execute(select(accounts.users)).all()) + str(conn.execute(select(accounts.sessions)).all())
    assert "correct horse" not in rows and me["X-Curler-Token"] not in rows


def test_an_old_password_still_opens_the_account_and_is_hashed_anew(c):
    join(c, "Sam")
    salt = b"0123456789abcdef"
    old = f"{salt.hex()}${hashlib.scrypt(b'correct horse', salt=salt, n=2**14, r=8, p=1).hex()}"

    def stored():
        with database.engine.connect() as db:
            return db.execute(select(accounts.users.c.password)).scalar()

    assert stored().startswith("$argon2id$v=19$m=19456,t=2,p=1$")
    with database.engine.begin() as db:
        db.execute(accounts.users.update().values(password=old))
    login = lambda password: c.post("/game/login", json={"name": "Sam", "password": password}).status_code          # noqa: E731
    assert login("wrong horse") == 401 and stored() == old
    assert login("correct horse") == 200 and stored().startswith("$argon2id$")
    now = stored()
    assert login("correct horse") == 200 and stored() == now and login("wrong horse") == 401


def test_guessing_passwords_is_slowed(c):
    join(c, "Sam")
    codes = [c.post("/game/login", json={"name": "Sam", "password": f"guess number {i}"}).status_code for i in range(11)]
    assert codes == [401] * 10 + [429]


def test_results_follow_the_account_and_the_first_one_stays(c):
    me, _ = join(c, "Sam")
    day = TODAY.isoformat()
    got = send(c, me, {day: {"marks": "xg", "daily": True}, "x-0000000a": {"marks": "g", "daily": True}, "2020-01-01": {"marks": "g", "daily": True}}).json()["results"]
    assert got == {day: {"marks": "xg", "daily": True}, "x-0000000a": {"marks": "g", "daily": False}}             # an extra puzzle is never the daily one
    assert send(c, me, {day: {"marks": "g", "daily": True}}).json()["results"][day]["marks"] == "xg"
    assert send(c, me, {day: {"marks": "xgx", "daily": True}}).status_code == 422
    assert send(c, me, {(TODAY + timedelta(days=4)).isoformat(): {"marks": "g", "daily": True}}).json()["results"].keys() == got.keys()     # not open yet


def test_friends_see_each_other_until_one_leaves(c):
    (sam, code), (kim, _), (lee, _) = join(c, "Sam"), join(c, "Kim"), join(c, "Lee")
    monday = TODAY - timedelta(days=TODAY.weekday())
    send(c, sam, {TODAY.isoformat(): {"marks": "xg", "daily": True}, "x-0000000a": {"marks": "g", "daily": False}})
    assert c.post("/game/friends", headers=kim, json={"code": f" {code[:4].lower()}-{code[4:]} "}).json() == {"name": "Sam"}
    assert c.post("/game/friends", headers=kim, json={"code": code}).status_code == 200                           # twice is fine
    assert c.post("/game/friends", headers=sam, json={"code": code}).status_code == 400 and c.post("/game/friends", headers=kim, json={"code": "WRONG"}).status_code == 404
    table = lambda who, day=TODAY: c.get("/game/friends", headers=who, params={"today": day.isoformat()}).json()["rows"]
    assert table(kim) == [{"name": "Sam", "me": False, "today": 80, "games": 1, "week": 80, "total": 180, "run": 0, "by": {"curler": [80, 80, 180]}},
                          {"name": "Kim", "me": True, "today": 0, "games": 0, "week": 0, "total": 0, "run": 0, "by": {}}]
    known = lambda who, invite: c.get("/game/friends", headers=who, params={"today": TODAY.isoformat(), "invite": invite}).json()["invited"]
    assert known(kim, code) is True and known(lee, code) is False and known(kim, "WRONG") is False
    assert [r["name"] for r in table(sam)] == ["Sam", "Kim"] and [r["name"] for r in table(lee)] == ["Lee"]
    assert table(sam, monday + timedelta(days=7))[0]["week"] == 0                                                 # a new week starts at nought
    new = c.post("/game/friends/code", headers=sam).json()["code"]
    assert new != code and c.post("/game/friends", headers=lee, json={"code": code}).status_code == 404
    c.post("/game/friends/remove", headers=sam, json={"name": "kim"})
    assert [r["name"] for r in table(kim)] == ["Kim"]


def test_the_other_games_count_too(c):
    me, _ = join(c, "Sam")
    day, before = TODAY.isoformat(), (daily.LAUNCH - timedelta(days=1)).isoformat()
    plays = {f"duel:{day}": {"marks": "gggggggxxx", "daily": True}, f"four:{day}": {"marks": "gxggg", "daily": True}, f"sheet:{before}": {"marks": "ggggggggg", "daily": True},
             f"four:{before}": {"marks": "ggggg", "daily": True}, f"sheet:{day}": {"marks": "gggg", "daily": True}}           # the last two can't be real results
    got = send(c, me, {day: {"marks": "g", "daily": True}}, plays).json()["plays"]
    assert got == {f"duel:{day}": plays[f"duel:{day}"], f"four:{day}": plays[f"four:{day}"], f"sheet:{before}": {"marks": "ggggggggg", "daily": False}}
    assert send(c, me, {}, {f"duel:{day}": {"marks": "g" * 10, "daily": True}}).json()["plays"] == got                       # the first result stays
    assert send(c, me, {}, {"chess:2027-01-01": {"marks": "gggg", "daily": True}}).status_code == 422
    row = c.get("/game/friends", headers=me, params={"today": day}).json()["rows"][0]
    assert (row["today"], row["games"], row["total"]) == (100 + 70 + 80, 3, 350)
    assert row["by"] == {"curler": [100, 100, 100], "duel": [70, 70, 70], "four": [80, 80, 80], "sheet": [None, 0, 100]}


def test_the_longest_run_follows_the_account(c):
    me, code = join(c, "Sam")
    kim, _ = join(c, "Kim")
    run = lambda n: c.post("/game/results", headers=me, json={"results": {}, "best": n}).json()["best"]             # noqa: E731
    assert [run(n) for n in (0, 7, 3, 12)] == [0, 7, 7, 12]
    c.post("/game/friends", headers=kim, json={"code": code})
    assert {r["name"]: r["run"] for r in c.get("/game/friends", headers=kim, params={"today": TODAY.isoformat()}).json()["rows"]} == {"Sam": 12, "Kim": 0}


def test_closing_an_account_leaves_nothing(c):
    (sam, code), (kim, _) = join(c, "Sam"), join(c, "Kim")
    send(c, sam, {TODAY.isoformat(): {"marks": "g", "daily": True}}, {f"duel:{TODAY.isoformat()}": {"marks": "g" * 10, "daily": True}})
    c.post("/game/friends", headers=kim, json={"code": code})
    assert c.post("/game/close-account", headers=sam, json={"password": "not this one"}).status_code == 403
    assert c.post("/game/close-account", headers=sam, json={"password": "correct horse"}).status_code == 200
    with database.engine.begin() as conn:
        assert [len(conn.execute(select(t)).all()) for t in (accounts.users, accounts.sessions, accounts.scores, accounts.plays, accounts.friends)] == [1, 1, 0, 0, 0]


def test_no_account_no_table(c):
    assert c.get("/game/friends", params={"today": TODAY.isoformat()}).status_code == 401
    assert c.get("/game/friends", params={"today": "soon"}).status_code == 422


def test_the_login_survives_a_browser_that_forgets_it(c):
    """The page's copy is gone, the cookie isn't."""
    who, code = join(c, "Sam")
    r = c.get("/game/session", headers=who)
    kept = r.headers["set-cookie"].lower()
    assert all(x in kept for x in ("httponly", "secure", "samesite=strict", "path=/session", "max-age=15552000")) and r.headers["cache-control"] == "no-store"
    token = who["X-Curler-Token"]
    assert c.get("/game/session", headers={"Cookie": f"curler={token}"}).json() == {"account": {"token": token, "name": "Sam", "code": code}}
    assert c.get("/game/session").json() == {"account": None}
    r = c.get("/game/session", headers={"Cookie": "curler=made-up"})
    assert r.json() == {"account": None} and "max-age=0" in r.headers["set-cookie"].lower()


def test_logging_out_ends_the_cookie_too(c):
    who, _ = join(c, "Sam")
    cookie = {"Cookie": f"curler={who['X-Curler-Token']}"}
    r = c.post("/game/session/end", headers=cookie)
    assert "max-age=0" in r.headers["set-cookie"].lower()
    assert c.get("/game/session", headers=cookie).json() == {"account": None} and send(c, who, {}).status_code == 401
    assert c.post("/game/session/end").status_code == 200


def test_coming_back_starts_the_half_year_again(c):
    who, _ = join(c, "Sam")

    def ends():
        with database.engine.begin() as db:
            return db.execute(select(accounts.sessions.c.expires_at)).scalar().replace(tzinfo=None)

    first = ends()
    c.get("/game/session", headers=who)
    assert ends() == first                                    # not written on every visit
    with database.engine.begin() as db:
        db.execute(accounts.sessions.update().values(expires_at=first - timedelta(days=100)))
    c.get("/game/session", headers=who)
    assert ends() >= first
