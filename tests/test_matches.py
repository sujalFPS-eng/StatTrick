"""1v1 matches: the clock, the points, what each player may see, and getting back in. The clock is moved by hand."""
import os
import threading
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ["STATTRICK_PRELOAD"] = "0"

from api import accounts, game, matches
from api.main import app
from src import build_game as bg
from src import database
from tests.test_accounts import join as sign_up
from tests.test_game import player

T = lambda kind, value, label=None: {"kind": kind, "value": value, "label": label or f"{kind} {value}"}          # noqa: E731
PAIR = {"kind": "value", "question": "Who is worth more right now?", "a": {"id": 1, "name": "Ann", "club": "X", "shirt": 9, "legend": False, "value": 50.0}, "b": {"id": 2, "name": "Bea", "club": "Y", "shirt": 7, "legend": False, "value": 20.0}}
FOUR = {"players": [[i, f"P{i}"] for i in range(16)], "groups": [{**T("club", f"C{g}"), "ids": list(range(g * 4, g * 4 + 4)), "also": [4] if g == 0 else []} for g in range(4)]}
SHEET = {"rows": [T("club", f"R{i}") for i in range(3)], "cols": [T("club", f"K{i}") for i in range(3)], "could": [[7, ["A", "B"]]] * 9}
DEALT = {"duel": [PAIR] * 10, "curler": [player(1), player(2), player(3)], "four": [FOUR], "sheet": [SHEET]}


@pytest.fixture()
def clock(monkeypatch):
    at = [1_800_000_000.0]
    monkeypatch.setattr(matches, "_now", lambda: at[0])
    return at


@pytest.fixture()
def c(tmp_path, monkeypatch):
    url = os.getenv("TEST_ACCOUNTS_URL")
    engine = create_engine(url) if url else create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    accounts.meta.drop_all(engine)
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(accounts, "_tries", {})
    monkeypatch.setattr(accounts, "_ready", set())
    monkeypatch.setattr(matches, "_live", {})
    monkeypatch.setattr(matches, "_made", {})
    monkeypatch.setattr(matches, "deal", lambda which, n=None, skip=(): DEALT[which] if n in (None, len(DEALT[which])) else [player(50 + i) for i in range(n)])
    monkeypatch.setattr(matches, "PLAYERS", tmp_path / "players.json.gz")
    people = {str(i): {"name": f"Test Player{i}", "dob": "1990-05-05", "group": "FWD", "country": "Country1", "clubs": [f"R{i // 3}", f"K{i % 3}"], "also": [], "points": [], "won": [], "unsure": []} for i in range(9)}
    bg.write_gz(matches.PLAYERS, people)
    with TestClient(app) as client:
        yield client


def post(c, path, status=200, headers=None, **body):
    r = c.post(f"/game/match/{path}", json=body, headers=headers or {})
    assert r.status_code == status, r.text
    return r.json()


def two(c, which):
    """A match with both players looking at it."""
    a = post(c, "new", game=which, name="Sam")
    b = post(c, "join", id=a["id"], name="Alex")
    see(c, a)
    see(c, b)
    return a, b


see = lambda c, who, **kw: post(c, "state", **who, **kw)                                                        # noqa: E731
move = lambda c, who, n, guess, t, status=200, **kw: post(c, "move", status, **who, round=n, guess=guess, t=t, **kw)            # noqa: E731


def test_live_match_from_link_to_result(c, clock):
    a = post(c, "new", game="duel", name="Sam")
    assert see(c, {"id": a["id"]}) == {"id": a["id"], "game": "duel", "of": 10, "phase": "card", "host": "Sam", "full": False, "only": None, "played": False, "closed": False}
    assert see(c, a)["phase"] == "lobby"
    b = post(c, "join", id=a["id"].lower(), name="Alex")
    assert see(c, b)["phase"] == "countdown" and see(c, a)["rival"]["name"] == "Alex"
    clock[0] += matches.COUNTDOWN + 1
    v = see(c, a)
    assert v["phase"] == "round" and v["mode"] == "live" and "50.0" not in str(v["round"])                        # no answers in it
    v = move(c, a, 0, "a", 1.0)
    assert v["me"]["total"] == 0 and v["phase"] == "round" and "ok" not in v["round"]["mine"]["moves"][0]                # not even one's own result yet
    assert see(c, b)["round"]["theirs"] == {"done": True, "marks": "", "points": 0} and see(c, b)["rival"]["total"] == 0            # not which one, nor whether it was right
    move(c, a, 0, "b", 1.0, status=409)
    v = move(c, b, 0, "b", 1.0)
    assert v["phase"] == "reveal" and v["me"]["total"] == 0 and v["rival"]["total"] == 145 and v["last"]["answer"]["a"]["value"] == 50
    assert v["ahead"]["n"] == 1 and v["ahead"]["question"] is None
    for n in range(1, 10):
        clock[0] += matches.REVEAL
        assert see(c, a)["round"]["double"] is (n == 9)
        move(c, a, n, "a", 0)
        move(c, b, n, "a", 0)
    clock[0] += matches.REVEAL
    va, vb = see(c, a), see(c, b)
    assert va["phase"] == vb["phase"] == "over" and va["me"]["total"] == 145 + 8 * 150 + 300 == vb["rival"]["final"] and vb["me"]["total"] == 8 * 150 + 300
    assert len(va["played"]) == 10


def test_the_question_leaves_just_before_the_round(c, clock):
    a, b = two(c, "duel")
    v = see(c, a)
    assert v["ahead"]["question"] is None and "Ann" not in str(v)
    clock[0] += matches.COUNTDOWN - matches.EARLY + 0.01
    v = see(c, a, after=v["v"], at=v["now"])                # answers at once, though nobody did anything
    assert v["phase"] == "countdown" and v["ahead"]["question"]["a"]["name"] == "Ann" and "50.0" not in str(v)


def test_a_closed_page_counts_from_the_last_request(c, clock, monkeypatch):
    a, b = two(c, "curler")
    clock[0] += matches.COUNTDOWN + 1
    m, real = matches._live[a["id"]], matches.asyncio.wait_for

    async def later(news, _):                               # Alex's request waits for as long as it may, and nobody reads the answer
        news.close()
        clock[0] += matches.WAIT
        raise TimeoutError
    v = see(c, b)
    monkeypatch.setattr(matches.asyncio, "wait_for", later)
    see(c, b, after=v["v"], at=v["now"])
    monkeypatch.setattr(matches.asyncio, "wait_for", real)
    assert m.here(1, clock[0])
    clock[0] += matches.HERE - matches.WAIT + 0.01
    assert see(c, a)["rival"]["here"] is False


def test_speed_is_measured_where_you_are_but_not_taken_on_trust(c, clock):
    a, b = two(c, "duel")
    clock[0] += matches.COUNTDOWN + 6
    move(c, a, 0, "a", 0.0)                                 # says 0 seconds; 6 have passed, one may be the internet's
    v = move(c, b, 0, "a", 5.5)
    assert v["rival"]["total"] == matches.worth(5, 10, False) and v["me"]["total"] == matches.worth(5.5, 10, False)


def test_time_runs_out_and_leaving_does_not_hold_the_other_up(c, clock):
    a, b = two(c, "duel")
    clock[0] += matches.COUNTDOWN + matches.SECONDS["duel"] + matches.GRACE
    assert see(c, a)["phase"] == "reveal"
    clock[0] += matches.REVEAL + 1                          # Alex has now been away for longer than HERE
    assert move(c, a, 1, "a", 1.0)["phase"] == "reveal"
    clock[0] += 1000
    v = see(c, a)
    assert v["phase"] == "over" and v["me"]["total"] == 145 and v["rival"]["final"] == 0


def test_each_in_their_own_time(c, clock):
    a = post(c, "new", game="duel", name="Sam")
    post(c, "start", **a)
    clock[0] += matches.COUNTDOWN
    for n in range(10):
        clock[0] += 3
        move(c, a, n, "a", 3.0)
        clock[0] += matches.REVEAL
    assert see(c, a)["phase"] == "waiting" and see(c, {"id": a["id"]})["played"]
    clock[0] += 3600
    b = post(c, "join", id=a["id"], name="Alex")
    v = see(c, b)
    assert v["phase"] == "lobby" and v["rival"]["started"]
    see(c, a)
    assert see(c, b)["phase"] == "lobby"                    # Sam is here, but has already played
    post(c, "start", **b)
    clock[0] += matches.COUNTDOWN + 2
    assert see(c, b)["round"]["theirs"]["done"] is False
    clock[0] += 1.1
    v = see(c, b)
    assert v["round"]["theirs"]["done"] is True and v["rival"]["total"] == 0                                      # answered after 3 seconds, as recorded
    v = move(c, b, 0, "b", 3.0)
    assert v["last"]["theirs"]["points"] == 135 and v["rival"]["total"] == 135
    clock[0] += 1000
    assert see(c, b)["phase"] == see(c, a)["phase"] == "over"


def test_curler(c, clock):
    a, b = two(c, "curler")
    clock[0] += matches.COUNTDOWN
    v = see(c, a)
    assert len(v["round"]["question"]["clues"]) == 1 and "Test Player1" not in str(v)
    clock[0] += 21
    assert len(see(c, a)["round"]["question"]["clues"]) == 3
    v = move(c, a, 0, 5, 21)
    assert v["round"]["mine"]["moves"][0]["ok"] is False and v["round"]["mine"]["moves"][0]["chips"]["position"] is True
    move(c, a, 0, 1, 21, status=409)                        # five seconds without a guess
    clock[0] += 5
    see(c, b)
    v = move(c, a, 0, 1, 26)
    assert v["round"]["mine"]["done"] and v["me"]["total"] == matches.worth(26, 60, False)
    assert see(c, b)["round"]["theirs"]["marks"] == "xg"
    v = move(c, b, 0, "pass", 26)
    assert v["phase"] == "reveal" and v["last"]["answer"]["name"] == "Test Player1"


def test_back_four(c, clock):
    a, _ = two(c, "four")
    clock[0] += matches.COUNTDOWN
    moves = lambda v: v["round"]["mine"]["moves"]                                                               # noqa: E731
    assert moves(move(c, a, 0, [1, 2, 3, 4], 0))[-1]["ok"] is None                                                # they do share a club
    assert moves(move(c, a, 0, [5, 6, 7, 8], 0))[-1] == {"t": 0, "g": [5, 6, 7, 8], "pts": 0, "ok": False, "close": True}
    move(c, a, 0, [8, 7, 6, 5], 0, status=400)
    v = move(c, a, 0, [0, 1, 2, 3], 0)
    assert moves(v)[-1]["label"] == "club C0" and v["me"]["total"] == 150 and "C1" not in str(v)
    move(c, a, 0, [0, 4, 5, 6], 0, status=400)
    for four in ([4, 5, 6, 8], [4, 5, 6, 9], [4, 5, 6, 10]):
        v = move(c, a, 0, four, 0)
    assert v["round"]["mine"]["done"]                       # four mistakes
    move(c, a, 0, [4, 5, 6, 7], 0, status=409)


def test_clean_sheet(c, clock):
    a, b = two(c, "sheet")
    clock[0] += matches.COUNTDOWN
    assert "could" not in see(c, a)["round"]["question"]
    assert move(c, a, 0, 4, 0, square=4)["me"]["total"] == 150
    move(c, a, 0, 4, 0, square=5, status=400)               # nobody plays twice
    move(c, a, 0, 5, 0, square=4, status=400)               # the square is taken
    assert see(c, b)["round"]["theirs"]["squares"] == [4]
    v = move(c, a, 0, 8, 0, square=0)
    assert v["round"]["mine"]["moves"][-1]["misses"] == ["club R0", "club K0"]
    move(c, a, 0, 0, 1, square=0, status=409)


def test_only_two_can_play_and_a_name_must_be_a_name(c, clock):
    a = post(c, "new", game="four", name="Sam")
    post(c, "new", 400, game="four", name="S")
    post(c, "new", 422, game="chess", name="Sam")
    post(c, "join", 400, id=a["id"], name="sam")
    b = post(c, "join", id=a["id"], name="Alex")
    post(c, "join", 409, id=a["id"], name="Third")
    post(c, "start", 403, id=a["id"], key="x" * 20)
    post(c, "state", 404, id="AAAAAAAA")
    assert post(c, "join", **b)["key"] == b["key"]
    clock[0] += 8 * 86400
    late = post(c, "new", game="four", name="Sam")
    clock[0] += 8 * 86400
    post(c, "join", 410, id=late["id"], name="Alex")


def test_a_restart_plays_the_round_again(c, clock):
    a, b = two(c, "duel")
    clock[0] += matches.COUNTDOWN
    move(c, a, 0, "a", 0)
    move(c, b, 0, "a", 0)
    clock[0] += matches.REVEAL
    move(c, a, 1, "a", 0)
    matches._live.clear()
    clock[0] += 60
    v = see(c, a)
    assert v["phase"] == "reveal" and v["ahead"]["n"] == 1 and v["me"]["total"] == 150 and see(c, b)["me"]["total"] == 150
    clock[0] += matches.COUNTDOWN
    move(c, a, 1, "a", 0)
    assert move(c, b, 1, "b", 0)["rival"]["total"] == 300


def test_rematch(c, clock):
    a, b = two(c, "four")
    clock[0] += 1000
    assert see(c, a)["phase"] == "over"
    n = post(c, "again", **a)
    assert post(c, "again", **b)["id"] == n["id"] == see(c, b)["next"] != a["id"]
    see(c, n)
    assert see(c, {"id": n["id"], "key": b["key"]})["phase"] == "countdown"


def test_friends_records_and_accounts(c, clock):
    clock[0] = time.time()
    (sam, _), (alex, code), (kim, _) = sign_up(c, "Sam_1"), sign_up(c, "Alex_1"), sign_up(c, "Kim_1")
    post(c, "new", 404, sam, game="four", friend="Alex_1")
    c.post("/game/friends", json={"code": code}, headers=sam)
    a = post(c, "new", headers=sam, game="four", friend="alex_1")
    mine = lambda who: c.get("/game/matches", headers=who).json()                                               # noqa: E731
    assert mine(alex)["open"][0]["rival"] == "Sam_1" and mine(sam)["open"][0]["mine"] is None
    post(c, "join", 403, kim, id=a["id"])
    b = post(c, "join", headers=alex, id=a["id"])
    second = post(c, "join", headers=alex, id=a["id"])      # another device: both keep working
    assert second["key"] != b["key"] and see(c, b)["me"]["name"] == see(c, second)["me"]["name"] == "Alex_1"
    see(c, a)
    clock[0] += matches.COUNTDOWN
    move(c, a, 0, [0, 1, 2, 3], 0)
    clock[0] += 500
    see(c, a)
    assert mine(sam)["rivals"] == [{"name": "Alex_1", "friend": True, "won": 1, "drew": 0, "lost": 0}]
    assert mine(alex)["rivals"][0]["lost"] == 1 and mine(alex)["recent"][0]["theirs"] == 150 and not mine(alex)["open"]
    # a guest who signs up afterwards keeps the match
    g = post(c, "new", game="four", name="Guest")
    h = post(c, "join", headers=sam, id=g["id"])
    post(c, "join", headers=kim, **g)
    assert see(c, h)["rival"]["name"] == "Kim_1"
    # closing an account takes its matches along, in memory too
    assert c.post("/game/close-account", json={"password": "correct horse"}, headers=alex).json() == {"ok": True}
    post(c, "state", 404, **a)
    assert mine(sam)["rivals"] == [] and mine(kim)["open"]
    with database.engine.connect() as con:
        assert [r.id for r in con.execute(select(accounts.matches.c.id))] == [g["id"]]


def test_old_matches_go_but_records_stay(c, clock):
    clock[0] = time.time() - 20 * 86400
    (sam, _), (alex, code) = sign_up(c, "Sam_1"), sign_up(c, "Alex_1")
    a = post(c, "new", headers=sam, game="four")
    b = post(c, "join", headers=alex, id=a["id"])
    see(c, a), see(c, b)
    post(c, "new", game="four", name="Guest")
    clock[0] += 3600
    see(c, a)
    clock[0], matches._swept, matches._purged = time.time(), 0, 0
    post(c, "new", game="four", name="Later")
    with database.engine.connect() as con:
        left = {r.id: r.state for r in con.execute(select(accounts.matches))}
    assert len(left) == 2 and left[a["id"]] == ""
    assert c.get("/game/matches", headers=sam).json()["rivals"][0]["drew"] == 1
    post(c, "state", 404, **a)


def test_a_waiting_request_is_answered_when_something_happens(c):
    a = post(c, "new", game="duel", name="Sam")
    v, got = see(c, a), {}
    def wait():
        t = time.monotonic()
        got["v"] = see(c, a, after=v["v"], at=v["now"])
        got["took"] = time.monotonic() - t
    th = threading.Thread(target=wait)
    th.start()
    time.sleep(0.4)
    assert th.is_alive()
    post(c, "join", id=a["id"], name="Alex")
    th.join(3)
    assert got["v"]["rival"]["name"] == "Alex" and 0.3 < got["took"] < 2


def test_the_length_of_a_curler_match(c, clock):
    a = post(c, "new", game="curler", name="Sam", rounds=5)
    assert see(c, {"id": a["id"]})["of"] == 5
    b = post(c, "join", id=a["id"], name="Alex")
    see(c, a), see(c, b)
    clock[0] += 3600
    v = see(c, a)
    assert v["phase"] == "over" and v["of"] == len(v["played"]) == 5 and [r["double"] for r in v["played"]] == [False] * 4 + [True]
    assert see(c, post(c, "again", **a))["of"] == 5                 # a rematch is as long
    assert see(c, post(c, "new", game="curler", name="Sam"))["of"] == 3
    post(c, "new", 400, game="curler", name="Sam", rounds=4)
    post(c, "new", 400, game="duel", name="Sam", rounds=5)


def test_curler_deals_people_you_know():
    seen, legends = [], 0
    for n in matches.LENGTHS["curler"]:
        for _ in range(100):
            got = matches.deal("curler", n)
            assert len({p["id"] for p in got}) == n and {p["tier"] for p in got} <= set("ABL") and sum(p["tier"] == "L" for p in got) <= 1
            legends += sum(p["tier"] == "L" for p in got)
            seen += got
    assert 0.05 < legends / len(seen) < 0.16 and sum(p["tier"] == "A" for p in seen) > sum(p["tier"] == "B" for p in seen)
    first = {p["id"] for p in matches.deal("curler", 10)}
    assert not any(first & {p["id"] for p in matches.deal("curler", 10, first)} for _ in range(50))


def test_dealing(monkeypatch):
    """With the real files: every game can be dealt, and Curler never gives away a player of the next weeks."""
    for which, n in matches.ROUNDS.items():
        rounds = matches.deal(which)
        assert len(rounds) == n
        assert matches.question(which, rounds[0], 0) and matches.answer(which, rounds[0])
    days = game._load(matches.PUZZLES)
    on = lambda ahead: time.strftime("%Y-%m-%d", time.gmtime(time.time() + ahead * 86400))                      # noqa: E731
    soon = {p["id"] for d, p in days.items() if on(0) <= d <= on(matches.AWAY - 1)}
    assert len(soon) > 50 and not {p["id"] for _ in range(50) for p in matches.deal("curler", 10)} & soon
