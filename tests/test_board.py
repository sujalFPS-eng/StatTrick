"""The public leaderboard. Accounts and the throwaway database come from test_accounts."""
import os
import re
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import insert, select, update

os.environ.setdefault("DATABASE_URL", "sqlite://")

from api import accounts, board
from src import database
from tests.test_accounts import TODAY, c, join, send  # noqa: F401  (c is a fixture)

DAY = TODAY.isoformat()


@pytest.fixture(autouse=True)
def fresh():
    board.forget()


def look(c, who=None, today=DAY, **q):
    return c.get("/game/board", headers=who or {}, params={"today": today, **q}).json()


def enter(c, name, country, marks="g"):
    who, _ = join(c, name)
    send(c, who, {DAY: {"marks": marks, "daily": True}})
    assert c.post("/game/board/join", headers=who, json={"country": country}).status_code == 200
    return who


def places(b):
    return [(r["place"], r["name"], r["points"]) for r in b["rows"]]


def test_nobody_is_on_it_without_joining(c):
    sam, _ = join(c, "Sam")
    send(c, sam, {DAY: {"marks": "g", "daily": True}})
    assert look(c) == {"rows": [], "players": 0, "me": None} == look(c, sam)
    assert c.post("/game/board/join", json={"country": "NO"}).status_code == 401
    assert c.post("/game/board/join", headers=sam, json={"country": "GB"}).status_code == 400
    c.post("/game/board/join", headers=sam, json={"country": "NO"})
    assert look(c)["rows"] == [{"place": 1, "name": "Sam", "country": "NO", "points": 100, "me": False}]        # with what they had before
    c.post("/game/board/leave", headers=sam)
    assert look(c)["rows"] == [] and look(c, sam)["me"] is None


def test_joining_while_signing_up(c):
    new = lambda name, **k: {"X-Curler-Token": c.post("/game/signup", json={"name": name, "password": "correct horse", **k}).json()["token"]}          # noqa: E731
    for who in (sam := new("Sam", board=True), new("Kim"), new("sh1t", board=True)):                         # the last one still gets an account
        assert send(c, who, {DAY: {"marks": "g", "daily": True}}).status_code == 200
    assert look(c)["rows"] == [{"place": 1, "name": "Sam", "country": "", "points": 100, "me": False}]
    assert look(c, sam)["me"] == {"country": "", "place": 1, "points": 100} and look(c, country="NO")["rows"] == []
    c.post("/game/board/join", headers=sam, json={"country": "NO"})
    assert places(look(c, country="NO")) == [(1, "Sam", 100)]


def test_world_and_country(c):
    sam, kim, _ = enter(c, "Sam", "NO", "xg"), enter(c, "Kim", "IN", "g"), enter(c, "Lee", "IN", "xg")
    zero = enter(c, "Zoe", "IN", "xxxxxx")
    assert places(look(c, kim)) == [(1, "Kim", 100), (2, "Lee", 80), (2, "Sam", 80)]                         # equal points, equal place
    assert places(look(c, country="IN")) == [(1, "Kim", 100), (2, "Lee", 80)]
    assert places(look(c, country="NO")) == [(1, "Sam", 80)] and look(c, country="SE")["rows"] == []
    assert look(c, sam)["me"] == {"country": "NO", "place": 2, "points": 80} and look(c, sam)["players"] == 3
    assert [r["name"] for r in look(c, sam)["rows"] if r["me"]] == ["Sam"]
    assert look(c, sam, country="IN")["me"] == {"country": "NO", "place": None, "points": 0}
    assert look(c, zero)["me"] == {"country": "IN", "place": None, "points": 0}
    c.post("/game/board/join", headers=sam, json={"country": "IN"})                                          # moved
    assert look(c, country="NO")["rows"] == [] and look(c, country="IN")["players"] == 3
    assert c.get("/game/board", params={"today": DAY, "country": "XX"}).status_code == 400


def test_my_place_below_the_ones_shown(c, monkeypatch):
    monkeypatch.setattr(board, "TOP", 2)
    enter(c, "Sam", "NO", "g"), enter(c, "Kim", "NO", "xg")
    lee = enter(c, "Lee", "NO", "xxg")
    b = look(c, lee)
    assert len(b["rows"]) == 2 and b["players"] == 3 and b["me"]["place"] == 3


def test_only_daily_results_that_arrive_in_time_count(c):
    sam = enter(c, "Sam", "NO")
    old = {(TODAY - timedelta(days=i)).isoformat(): {"marks": "g", "daily": True} for i in range(4, 20)}
    send(c, sam, old | {"x-0000000a": {"marks": "g", "daily": True}, (TODAY - timedelta(days=1)).isoformat(): {"marks": "g", "daily": False}},
         {f"duel:{DAY}": {"marks": "gggggggggg", "daily": True}, f"duel:{(TODAY - timedelta(days=9)).isoformat()}": {"marks": "g" * 10, "daily": True}})
    assert places(look(c, sam, period="all")) == [(1, "Sam", 200)]


def age(**ago):
    """Every account is this old."""
    with database.engine.begin() as conn:
        conn.execute(update(accounts.users).values(created_at=accounts._now() - timedelta(**ago)))
    board.forget()


def perfect(*days):
    keys = [(TODAY + timedelta(days=i)).isoformat() for i in days]
    return {k: {"marks": "g", "daily": True} for k in keys}, {f"{g}:{k}": {"marks": m, "daily": True} for k in keys for g, m in (("duel", "g" * 10), ("four", "gggg"), ("sheet", "g" * 9))}


def test_a_new_account_starts_with_one_day(c):
    sam, _ = join(c, "Sam")
    send(c, sam, *perfect(-1, 0, 1))
    c.post("/game/board/join", headers=sam, json={"country": "NO"})
    points = lambda: [look(c, sam, (TODAY + timedelta(days=i)).isoformat(), period="all")["me"]["points"] for i in (0, 1)]        # noqa: E731
    assert max(points()) == 400
    age(hours=25)
    assert max(points()) == 800


def test_playing_offline_and_syncing_the_next_day_still_counts(c):
    sam, _ = join(c, "Sam")
    c.post("/game/board/join", headers=sam, json={"country": "NO"})
    age(days=3)
    send(c, sam, *perfect(-1, 0))
    assert look(c, sam, period="all")["me"]["points"] == 800


def test_a_day_held_back_shows_later(c):
    """Signed up just before midnight and played on both sides of it."""
    sam, _ = join(c, "Sam")
    c.post("/game/board/join", headers=sam, json={"country": "NO"})
    send(c, sam, *perfect(-1)), send(c, sam, *perfect(0))
    assert look(c, sam, period="all")["me"]["points"] == 400
    age(hours=24, minutes=1)
    assert look(c, sam, period="all")["me"]["points"] == 800


def test_a_week_ends(c):
    sam = enter(c, "Sam", "NO")
    age(days=9)
    with database.engine.begin() as conn:
        uid = conn.execute(select(accounts.users.c.id)).scalar()
        conn.execute(insert(accounts.points).values(user_id=uid, day=(TODAY - timedelta(days=TODAY.weekday() + 1)).isoformat(), game="four", points=60))      # last Sunday
    assert (look(c, sam)["me"]["points"], look(c, sam, period="all")["me"]["points"]) == (100, 160)


def test_results_from_before_the_leaderboard_are_taken_over(c, monkeypatch):
    sam, _ = join(c, "Sam")
    send(c, sam, {DAY: {"marks": "xg", "daily": True}, "x-0000000a": {"marks": "g", "daily": False}}, {f"four:{DAY}": {"marks": "gggg", "daily": True}})
    accounts.points.drop(database.engine)
    monkeypatch.setattr(accounts, "_ready", set())
    c.post("/game/board/join", headers=sam, json={"country": "NO"})
    assert places(look(c)) == [(1, "Sam", 180)]


def test_names_for_everyone_to_read():
    for ok in ("Arsenal_fan", "Dickson", "Scunthorpe9", "Cassandra", "Hancock", "Peacock7", "Sussex", "Essex_1", "Tottenham", "Kane10", "Cockburn", "Shitake", "Pakistan_1", "Grape", "CumbriaLad", "Titsworth", "Scunthorpe_Utd", "Cockburn", "Cassano", "Pakistan", "Dicker", "Hitchcock", "J_Cole", "R_v_N", "K_D_B_17", "Vardy_9", "Niger_fan", "Swansea", "Rashford10", "Nazionale", "Raphinha", "Shittu"):
        assert board.showable(ok), ok
    for bad in ("FuckYou", "f_u_c_k", "big_dick9", "BigDick", "sh1t", "N1gger", "Nazi", "StatTrick", "stattrick_1", "Admin", "SHIT", "cunts", "wankers", "bitches", "dickhead", "c_u_n_t", "S_h_i_t", "FvckYou", "fcuk", "stattrickhq", "StatTrickOfficial", "Stat_Trick", "the_s_h_i_t_9", "shiiiit", "bigwanker", "Dicks", "Nazis", "shithead", "my_cunt"):
        assert not board.showable(bad), bad


def test_an_unfit_name_and_a_banned_player_stay_off(c):
    bad, _ = join(c, "sh1t")
    assert c.post("/game/board/join", headers=bad, json={"country": "NO"}).status_code == 400
    sam = enter(c, "Sam", "NO")
    with database.engine.begin() as conn:
        conn.execute(update(accounts.members).values(banned=True))
    board.forget()
    assert look(c)["rows"] == [] and look(c, sam)["me"] is None
    c.post("/game/board/leave", headers=sam)
    assert c.post("/game/board/join", headers=sam, json={"country": "NO"}).status_code == 403


def test_closing_an_account_takes_it_off_at_once(c):
    sam = enter(c, "Sam", "NO")
    assert len(look(c)["rows"]) == 1
    c.post("/game/close-account", headers=sam, json={"password": "correct horse"})
    assert look(c)["rows"] == []
    with database.engine.begin() as conn:
        assert not conn.execute(select(accounts.members)).all() and not conn.execute(select(accounts.points)).all()


def test_the_site_offers_the_same_countries():
    text = (Path(__file__).parents[1] / "web/src/lib/countries.ts").read_text(encoding="utf-8")
    assert set(re.search(r'CODES = "([^"]+)"', text)[1].split()) == board.COUNTRIES
