"""Higher or Lower, Back Four and Clean Sheet: puzzles with one answer that never change under a player."""
import json
import os
import random
from datetime import timedelta

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ["STATTRICK_PRELOAD"] = "0"

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api import daily, game
from api.main import app
from src import build_daily_games as bdg
from src import build_game as bg
from src import build_legends as bl
from src import game_people as gp


def someone(name="A", **kw):
    return {"name": name, "dob": "1995-01-01", "group": "FWD", "country": "Spain", "also": [], "height": 180, "caps": 20, "goals": 5, "shirt": 9, "club": "Betis", "clubs": ["Betis"],
            "won": [], "unsure": [], "legend": False, "star": False, **kw}


def test_fits_says_when_it_does_not_know():
    p = someone(also=["Argentina"], unsure=["Serie A"], won=["World Cup"], caps=95)
    assert [gp.fits(p, "country", c) for c in ("Spain", "Argentina", "France")] == [True, None, False]
    assert [gp.fits(p, "trophy", t) for t in ("World Cup", "Serie A", "LaLiga")] == [True, None, False]
    assert gp.fits(p, "caps", 100) is None and gp.fits({**p, "legend": True}, "caps", 100) is False          # a legend's count is final
    assert gp.fits(p, "club", "Betis") and not gp.fits(p, "club", "Sevilla")


def test_ways_counts_solutions():
    one = [[i // 4 == g for i in range(16)] for g in range(4)]
    assert bdg.ways(one) == 1
    swap = [r[:] for r in one]
    swap[0][4] = swap[1][0] = True                          # players 0 and 4 could change places
    assert bdg.ways(swap) == 2
    herring = [r[:] for r in one]
    herring[0][4] = True                                    # 4 fits group 0 as well, but group 1 needs him
    assert bdg.ways(herring) == 1


def GOALS(seasons):                                    # by FotMob id, as season_goals() reads them
    return dict(zip(seasons["id"], seasons["goals"]))


@pytest.fixture(scope="module")
def world():
    """600 made-up players of today, 100 legends, and their games."""
    rng, clubs, lands = random.Random(1), [f"Club {i}" for i in range(34)], [f"Land {i}" for i in range(20) for _ in range(1 + 5 * (i < 4))]
    some = lambda n: {*rng.sample(clubs[:12], rng.randint(1, 2)), *rng.sample(clubs[12:], n)}                      # twelve big clubs
    trophies = lambda: [[t, 1] for t in gp.TROPHIES if t != "Ballon d'Or" and rng.random() < 0.12]              # noqa: E731
    today = {i: {"name": f"Player {chr(65 + i // 26)}{chr(65 + i % 26)}", "club": "Club 1", "dob": f"{rng.randint(1988, 2005)}-05-05", "position": "Winger", "group": rng.choice(["DEF", "MID", "FWD"]),
                 "country": rng.choice(lands), "foot": "left", "height": rng.randint(168, 199), "caps": rng.randint(1, 130), "goals": rng.randint(0, 50), "shirt": rng.randint(1, 12),
                 "trophies": trophies(), "known": True, "points": [["2020-01-01", 45.0], ["2026-12-01", rng.uniform(5, 150)]],
                 "stints": [{"club": c, "from": "2020-01-01"} for c in sorted(some(2))]} for i in range(1, 601)}
    legends = {f"Q{i}": {"name": f"Legend {i}", "dob": f"{rng.randint(1940, 1985)}-05-05", "group": "MID", "country": rng.choice(lands), "also": [], "caps": rng.randint(20, 130), "goals": rng.randint(5, 60),
                         "height": 180, "stints": [{"club": c, "from": "1990", "to": "1995", "games": 9, "goals": 1} for c in sorted(some(1))], "won": [t for t in gp.EVERYONE if rng.random() < 0.15],
                         "unsure": [], "star": True, "fotmob_id": None} for i in range(1, 101)}
    seasons = pd.DataFrame([{"id": i, "k": bg.name_key(p["name"]), "season": "2025-2026", "time": 9000, "games": 30, "goals": rng.randint(0, 25), "assists": 3} for i, p in today.items()])
    with pytest.MonkeyPatch.context() as m:
        m.setattr(bdg, "MATCH_FOURS", 8)
        m.setattr(bdg, "MATCH_SHEETS", 8)
        yield today, legends, seasons, bdg.build(today, legends, seasons, {}, bdg.LAUNCH, goals=GOALS(seasons))


def test_the_pool_for_matches(world):
    today, legends, seasons, out = world
    people, pool = gp.everyone(today, legends), json.loads(json.dumps(out["match"]))              # as the server reads it
    assert all(bdg.sound(p["groups"], people) for p in pool["four"]) and len(pool["four"]) == len(pool["sheet"]) == 8
    assert all(len(p["could"]) == 9 and all(n >= 6 and len(names) == 2 for n, names in p["could"]) for p in pool["sheet"])
    for n in range(20):
        pairs = bdg.deal_duel(random.Random(n), pool["duel"])["pairs"]
        assert [p["kind"] for p in pairs] == bdg.ORDER and len({p[s]["id"] for p in pairs for s in "ab"}) == 20
        assert all(p["a"]["value"] != p["b"]["value"] and p["a"]["name"] for p in pairs)
    assert bdg.build(today, legends, seasons, out, bdg.LAUNCH, goals=GOALS(seasons))["match"] == out["match"]          # nothing new, nothing changes


def test_every_day_has_three_sound_puzzles(world):
    today, legends, _, out = world
    people = gp.everyone(today, legends)
    assert len(out["duel"]) == len(out["four"]) == len(out["sheet"]) == bdg.PRESEASON + bdg.HORIZON + 1
    for p in out["four"].values():
        assert bdg.sound(p["groups"], people) and len({i for i, _ in p["players"]}) == 16
    for p in out["sheet"].values():
        assert all(len(bdg.answers(people, (r["kind"], r["value"]), (c["kind"], c["value"]))) >= 6 for r in p["rows"] for c in p["cols"])
    for p in out["duel"].values():
        assert len(p["pairs"]) == 10 and all(x["a"]["value"] != x["b"]["value"] for x in p["pairs"])
        assert len({x[s]["id"] for x in p["pairs"] for s in "ab"}) == 20
        assert not any(x[s]["legend"] for x in p["pairs"] for s in "ab" if x["kind"] == "value")
    assert any(i < 0 for p in out["four"].values() for i, _ in p["players"])


def test_days_near_now_never_change(world):
    today, legends, seasons, out = world
    richer = {i: {**p, "points": [["2020-01-01", 45.0], ["2027-01-01", p["points"][-1][1] * 1.5]]} for i, p in today.items()}
    later = bdg.build(richer, legends, seasons, out, bdg.LAUNCH + timedelta(days=1), goals=GOALS(seasons))
    near = [d for d in out["duel"] if d <= (bdg.LAUNCH + timedelta(days=1 + bdg.FREEZE_DAYS)).isoformat()]
    assert all(later[g][d] == out[g][d] for g in ("duel", "four", "sheet") for d in near)


def test_legend_years():
    s = lambda a, b, club="Milan": {"club": club, "from": a, "to": b}                                          # noqa: E731
    assert [bl.in_squad(s(*x), 2003) for x in (("2001", "2006"), ("2003", "2006"), ("2003-07", "2006"), ("1999", "2003-06"), ("2004", None))] == [True, None, False, True, False]
    assert bl.european_cups([s("2001", "2006")]) and bl.european_cups([s("2004", "2006")]) is False
    assert bl.european_cups([s("2001", "2006"), s("2002-08", "2003-06", "Monza")]) is None                    # out on loan


@pytest.fixture()
def c(world, tmp_path, monkeypatch):
    today, legends, _, out = world
    monkeypatch.setattr(bdg, "DAILY", tmp_path / "daily.json.gz")
    monkeypatch.setattr(daily, "PLAYERS", tmp_path / "players.json.gz")
    bg.write_gz(bdg.DAILY, out)
    bg.write_gz(daily.PLAYERS, bg.guess_list(today, legends))
    return TestClient(app)


def test_api(c, world, monkeypatch):
    day = bdg.LAUNCH.isoformat()
    monkeypatch.setattr(game, "last_day", lambda: day)
    assert c.get("/game/daily/four", params={"date": day}).json()["number"] == 1
    assert c.get("/game/daily/four", params={"date": (bdg.LAUNCH + timedelta(days=1)).isoformat()}).status_code == 404            # not open yet
    assert c.get("/game/daily/calendar").json()["days"][-1] == day and len(c.get("/game/daily/deck").json()) == 300
    solved = c.get("/game/daily/sheet/solutions", params={"date": day}).json()
    assert len(solved) == 9 and all(x["count"] >= 6 and x["names"] for x in solved)
    people, sheet = gp.everyone(*world[:2]), world[3]["sheet"][day]
    fit = bdg.answers(people, *[(t["kind"], t["value"]) for t in (sheet["rows"][1], sheet["cols"][2])])
    ask = lambda i: c.get("/game/daily/sheet/check", params={"date": day, "square": 5, "guess": i}).json()                         # noqa: E731
    assert ask(fit[0])["ok"] is True
    wrong = ask(next(i for i, p in people.items() if not gp.fits(p, sheet["cols"][2]["kind"], sheet["cols"][2]["value"])))
    assert wrong["ok"] is False and wrong["misses"] and wrong["clubs"]
    assert c.get("/game/daily/sheet/check", params={"date": day, "square": 5, "guess": 10**8}).status_code == 404


def test_points():
    assert [daily.points("four", m) for m in ("gggg", "xggxgg", "ggxxxx")] == [100, 60, 20]
    assert [daily.points("sheet", m) for m in ("g" * 9, "gggggggxx")] == [100, 70] and daily.points("duel", "ggggggxxxx") == 60
    assert [daily.finished("four", m) for m in ("gggg", "gggxxxg", "xxxx", "ggg", "ggggx", "xxxxg", "ggggxxxx")] == [True, True, True, False, False, False, False]


def test_a_true_link_that_isnt_the_group_is_listed(world):
    today, legends, _, out = world
    people = gp.everyone(today, legends)
    for p in out["four"].values():
        for g in p["groups"]:
            fit = {i for i, _ in p["players"] if gp.fits(people[i], g["kind"], g["value"])}
            assert set(g["ids"]) | set(g["also"]) == fit and not set(g["ids"]) & set(g["also"])


def test_a_wrong_count_is_put_right_but_an_answer_never_flips():
    duel = {"pairs": [{"kind": "goals", "question": bdg.ask("goals", "2025-2026"), "a": {"id": 1, "value": 5}, "b": {"id": 2, "value": 13}}]}
    assert bdg.corrected(duel, {2: 12}, "2025-2026")["pairs"][0]["b"]["value"] == 12
    assert bdg.corrected(duel, {2: 4}, "2025-2026") == duel and bdg.corrected(duel, {2: 12}, "2026-2027") == duel
