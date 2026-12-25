"""Curler tests: a fair calendar that never changes under a player, and no spoilers. Synthetic data only."""
import json
import os
from collections import Counter
from datetime import date, timedelta

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ["STATTRICK_PRELOAD"] = "0"

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api import game
from api.main import app
from src import build_game as bg
from src import game_people as gp

NAMES = {1: "Alpha", 2: "Beta", 3: "Gamma", 9: None}


def hist(rows):
    return pd.DataFrame(rows, columns=["date", "value", "team_id"])


def player(i, tier="A", **kw):
    return {"id": i, "tier": tier, "name": f"Test Player{i}", "dob": f"{1990 + i % 12}-05-0{1 + i % 9}", "position": "Centre-Forward", "group": "FWD",
            "country": f"Country{i % 7}", "foot": "right", "height": 180, "caps": 20, "goals": 5,
            "season": {"season": "2024-2025", "games": 30, "minutes": 2500, "goals": 12, "assists": 4},
            "points": [["2015-06-30", 1.0], ["2020-06-30", 60.0]], "stints": [{"club": f"Old{i}", "from": "2015-06-30"}, {"club": f"New{i % 11}", "from": "2016-06-30"}],
            "hidden": f"New{i % 11}", "initials": "T. P.", **kw}


def test_career_skips_youth_sides_and_merges_a_return():
    c = bg.career(hist([("2015-01-01", 1e6, 9), ("2015-06-01", 1e6, 1), ("2016-01-01", 2e6, 1), ("2016-06-01", 2e6, 2), ("2017-01-01", 2e6, 1)]), NAMES, "Gamma")
    assert [s["club"] for s in c["stints"]] == ["Alpha", "Beta", "Alpha", "Gamma"] and c["known"]
    assert not bg.career(hist([("2015-01-01", 1e6, 77)]), NAMES, None)["known"]          # a club we can't name


def test_spikes_go_but_real_peaks_stay():
    assert bg.drop_spikes([("a", 10), ("b", 30), ("c", 11)]) == [("a", 10), ("c", 11)]
    assert len(bg.drop_spikes([("a", 10), ("b", 30), ("c", 29)])) == 3


def test_the_longest_stay_is_the_hidden_club():
    stints = [{"club": "A", "from": "2015-01-01"}, {"club": "B", "from": "2016-01-01"}, {"club": "A", "from": "2017-01-01"}, {"club": "C", "from": "2017-06-01"}]
    assert bg.hidden_stint(stints, "2018-01-01") == "A"                                  # two spells count together


def test_twins_are_never_answers():
    seasons = pd.DataFrame([{"k": bg.name_key(f"Test Player{i}"), "season": "2024-2025", "games": 30, "time": 6000, "goals": 9, "assists": 1} for i in (1, 2, 3)])
    pts = [[f"20{y}-0{m}-01", 60.0] for y in range(15, 27) for m in (1, 6)]
    people = {i: player(i, points=pts, known=True, country="Same", stints=[{"club": "A", "from": "2015-01-01"}, {"club": "B" if i < 3 else "C", "from": "2016-01-01"}]) for i in (1, 2, 3)}
    assert set(bg.build_pool(people, seasons, set())) == {3}
    assert bg.build_pool(people, seasons, {3}) == {}


def test_trophy_cabinet_counts_what_fans_count():
    won = [["Paris", "Coupe de France", ["2019/2020", "2020/2021"]], ["Paris", "Ligue 1", ["2017/2018"]], ["Monaco", "Ligue 1", ["2016/2017"]], ["France", "FIFA World Cup", ["2018 Russia"]],
           ["France U19", "UEFA U19 Championship", ["2016 Germany"]], ["Chelsea", "Florida Cup", ["2023"]], ["Chelsea", "Premier League Summer Series", ["2023"]]]
    assert bg.cabinet(won) == [["FIFA World Cup", 1], ["Ligue 1", 2], ["Coupe de France", 2]]
    same_name = [["Bayern München", "Super Cup", ["2020/2021"]], ["Salzburg", "Bundesliga", ["2018/2019"]], ["Bayern München", "Bundesliga", ["2020/2021"]], ["Somewhere", "Super Cup", ["2015"]],
                 ["Manchester United", "Premier League Asia Trophy", ["2019"]], ["River Plate", "Trofeo de Campeones", ["2021"]], ["Brazil U23", "Summer Olympics", ["2020 Tokyo"]], ["Empoli", "Serie B", ["2020/2021"]]]
    assert dict(map(tuple, bg.cabinet(same_name))) == {"Bundesliga": 1, "Austrian Bundesliga": 1, "German Super Cup": 1, "Super Cup": 1, "Trofeo de Campeones": 1, "Olympic gold": 1, "Serie B": 1}
    assert bg.titles(["2016  USA", "2016 USA", "2015 Chile"]) == 2 and bg.titles(["2006", "2006 Apertura", "2006 Clausura"]) == 2 and bg.titles(["2023", "2023 - 1st Phase", "2023 Liga"]) == 1
    assert bg.cabinet([]) == [] and bg.cabinet(None) is None


def test_teammates_overlapped_at_a_club_for_a_season():
    def p(name, value, *stints):
        return {"name": name, "known": True, "points": [["2015-01-01", value], ["2022-01-01", value]], "stints": [{"club": c, "from": f} for c, f in stints]}
    people = {1: p("Me", 50, ("A", "2015-01-01"), ("B", "2018-01-01")), 2: p("Star", 90, ("A", "2015-01-01"), ("C", "2017-01-01")), 3: p("Passing", 99, ("C", "2015-01-01"), ("B", "2021-10-01")),
              4: p("Before", 95, ("B", "2015-01-01"), ("C", "2018-01-01")), 5: p("Second", 80, ("A", "2015-01-01")), 6: p("Later", 10, ("B", "2019-01-01"))}
    pool = {1: dict(people[1])}
    bg.add_teammates(pool, people)
    assert pool[1]["teammates"] == ["Star", "Second", "Later"]


def test_a_frozen_day_gains_new_kinds_of_fact_only(pool):
    old = bg.schedule(pool, {}, bg.LAUNCH)
    richer = {i: {**p, "caps": 99, "trophies": [["Cup", 1]]} for i, p in pool.items()}
    day = bg.LAUNCH.isoformat()
    now = bg.schedule(richer, old, bg.LAUNCH)[day]
    assert now["trophies"] == [["Cup", 1]] and now["caps"] == 20
    fixed = bg.schedule({i: {**p, "trophies": [["Austrian Cup", 1]]} for i, p in richer.items()}, {day: now}, bg.LAUNCH)[day]
    assert fixed["trophies"] == [["Austrian Cup", 1]] and fixed["caps"] == 20


@pytest.fixture(scope="module")
def pool():
    return {i: player(i, tier="ABC"[i % 3]) for i in range(1, 451)}


def test_calendar_repeats_nobody_within_a_year_and_varies(pool):
    cal = bg.schedule(pool, {}, bg.LAUNCH)
    assert max(Counter(p["id"] for p in list(cal.values())[:365]).values()) == 1
    days = list(cal)
    assert days[0] == (bg.LAUNCH - timedelta(days=bg.PRESEASON)).isoformat() and days[-1] >= (bg.LAUNCH + timedelta(days=365)).isoformat()
    assert all(cal[a]["country"] != cal[b]["country"] for a, b in zip(days, days[1:]))
    assert all(cal[(bg.LAUNCH + timedelta(days=i))
               .isoformat()]["tier"] == "A" for i in range(7))
    late = [p["tier"] for d, p in cal.items() if date.fromisoformat(d).weekday() == 5 and d > "2027-01-01"]
    assert late.count("C") > 0.8 * len(late)


def test_a_refresh_never_changes_a_published_day(pool):
    cal, today = bg.schedule(pool, {}, bg.LAUNCH), bg.LAUNCH + timedelta(days=30)
    gone = {i: {**p, "caps": 99} for i, p in pool.items() if i not in {cal[(today + timedelta(days=k)).isoformat()]["id"] for k in (3, 20)}}
    new = bg.schedule(gone, cal, today)
    for d, p in cal.items():
        if d <= (today + timedelta(days=bg.FREEZE_DAYS)).isoformat():
            assert new[d] == p
        elif p["id"] in gone:
            assert new[d]["id"] == p["id"] and new[d]["caps"] == 99                      # same player, fresh facts
        else:
            assert new[d]["id"] in gone
    soon = (today + timedelta(days=3)).isoformat()
    assert bg.schedule(gone, cal, today, {cal[soon]["id"]})[soon]["id"] in gone          # a reported mistake goes before its day


def legend(i, name="Star Legend", stints=None, **kw):
    return {f"Q{i}": {"name": name, "dob": "1970-05-05", "group": "MID", "country": f"Country{i}", "also": [], "caps": 50, "goals": 9, "height": 180, "star": True, "fotmob_id": None, "won": ["World Cup"], "unsure": [],
                      "stints": stints or [{"club": f"A{i}", "from": "1990", "to": "1992", "games": 50, "goals": 5}, {"club": "Big", "from": "1992", "to": "2005-06", "games": 300, "goals": 40}], **kw}}


def test_only_legends_with_a_whole_career_can_be_answers():
    split = [{"club": "A", "from": "1990", "to": "1991", "games": 10, "goals": 1}, {"club": "A", "from": "1991", "to": "1993", "games": 20, "goals": 2}, {"club": "B", "from": "1993", "to": "1994", "games": 5, "goals": 0}]
    gap = [{"club": "A", "from": "1990", "to": "1991", "games": None, "goals": 1}, split[2]]
    got = bg.legend_pool({**legend(1), **legend(2, "Other One", won=[]), **legend(3, stints=split), **legend(4, stints=gap), **legend(5, star=False), **legend(6, fotmob_id=99), **legend(7)}, {-7})
    assert set(got) == {-1, -2, -3}
    assert got[-1]["hidden"] == "Big" and "Other One" in got[-1]["teammates"] and got[-1]["position"] == "Midfielder"
    assert got[-2]["trophies"] is None                                                      # not known is not "none"
    assert [(s["club"], s["games"]) for s in got[-3]["stints"]] == [("A", 30), ("B", 5)]    # two contracts, one spell


def test_the_first_sunday_and_every_eighth_extra_belong_to_legends(pool):
    stars = bg.legend_pool({k: v for i in range(1, 80) for k, v in legend(i, f"Star Legend{i}").items()}, set())
    cal, today = bg.schedule(pool, {}, bg.LAUNCH), bg.LAUNCH + timedelta(days=30)
    new = bg.schedule(pool, cal, today, legends=stars)
    for d, p in new.items():
        if date.fromisoformat(d) <= today + timedelta(days=bg.FREEZE_DAYS):
            assert p == cal[d]
        else:
            assert (p["id"] < 0) == (date.fromisoformat(d).weekday() == bg.LEGEND_DAY and int(d[-2:]) <= 7)
    assert bg.schedule(pool, new, today + timedelta(days=1), legends=stars) == new
    assert [p["id"] < 0 for p in bg.extras(pool, new, stars).values()][:16] == ([False] * 7 + [True]) * 2


def test_replanning_only_replaces_days_that_are_too_hard():
    pool = {i: player(i, tier="ABC"[i % 3]) for i in range(1, 901)}
    today = bg.LAUNCH + timedelta(days=30)
    hard = {i: {**p, "tier": "D" if i % 15 == 0 else p["tier"]} for i, p in pool.items()}
    cal = bg.schedule(pool, {}, bg.LAUNCH)
    new = bg.schedule(hard, cal, today, replan=True)
    for d, p in cal.items():
        day = date.fromisoformat(d)
        if day <= today + timedelta(days=bg.FREEZE_DAYS):
            assert new[d]["id"] == p["id"]
        elif hard[p["id"]]["tier"] <= bg.wanted(day):
            assert new[d]["id"] == p["id"]
        else:
            assert new[d]["tier"] <= bg.wanted(day)
    assert bg.schedule(hard, new, today + timedelta(days=1)) == new                         # the daily run leaves it alone


def test_how_well_known():
    assert [bg.tier(*x) for x in ((60, 9000, 40), (60, 9000, 3), (28, 9000, 140), (32, 9000, 20), (27, 9000, 20), (22, 9000, 20), (15, 9000, 90))] == ["A", "B", "B", "B", "C", "D", None]
    got = bg.legend_pool({**legend(1, stints=[{"club": "A", "from": "1998", "to": "2001", "games": 5, "goals": 1}, {"club": "B", "from": "2001", "to": "2009", "games": 5, "goals": 1}]), **legend(2, "Older One", stints=[{"club": "A", "from": "1980", "to": "1984", "games": 5, "goals": 1}, {"club": "B", "from": "1984", "to": "1995", "games": 5, "goals": 1}]), **legend(3, "No Title", won=[])}, set())
    assert [got[-i]["tier"] for i in (1, 2, 3)] == ["L", "M", "M"]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    day = date.today().isoformat()
    cal = {day: player(1), (date.today() + timedelta(days=3)).isoformat(): player(2)}
    everyone = {i: {"name": f"Test Player{i}", "club": "X", "dob": f"{1980 + i}-01-01", "group": "FWD" if i % 2 else None, "country": "Country1", "points": [["2020-01-01", 5.0]],
                    "clubs": ["Old1"] if i == 5 else []} for i in (1, 2, 5, 14)}
    monkeypatch.setattr(game, "PUZZLES", tmp_path / "p.json.gz")
    monkeypatch.setattr(game, "PLAYERS", tmp_path / "g.json.gz")
    monkeypatch.setattr(game, "EXTRA", tmp_path / "x.json.gz")
    bg.write_gz(game.PUZZLES, cal)
    bg.write_gz(game.EXTRA, {"x-0000000a": player(5)})
    bg.write_gz(game.PLAYERS, everyone)
    return TestClient(app), day


def test_nothing_gives_the_answer_away_before_the_end(client):
    c, day = client
    seen = [c.get("/game/puzzle", params={"date": day}).json()] + [c.post("/game/turn", json={"date": day, "turn": t, "guess": None}).json() for t in range(1, 6)]
    assert "Player1" not in json.dumps(seen) and all(r["answer"] is None for r in seen[1:])
    assert [seen[0]["clue"]["kind"]] + [r["clue"]["kind"] for r in seen[1:]] == ["line", "honours", "path", "season", "mates", "initials"]
    assert "New1" not in json.dumps(seen[:4])                                            # the hidden club stays hidden until turn 5
    assert seen[2]["clue"]["clubs"] == ["Old1", None] and seen[1]["clue"]["trophies"] is None          # not known: null, never "none"
    end = c.post("/game/turn", json={"date": day, "turn": 6, "guess": None}).json()
    assert end["answer"]["name"] == "Test Player1" and not end["correct"] and end["clue"] is None


def test_guesses(client):
    c, day = client
    won = c.post("/game/turn", json={"date": day, "turn": 2, "guess": 1}).json()
    assert won["correct"] and len(won["answer"]["clues"]) == 6
    g = c.post("/game/turn", json={"date": day, "turn": 1, "guess": 5}).json()["guess"]
    assert g["chips"] == {"age": "younger", "position": True, "group": "FWD", "country": True, "country_name": "Country1", "club": True}
    assert c.post("/game/turn", json={"date": day, "turn": 1, "guess": 2}).json()["guess"]["chips"]["position"] is None      # unknown, not wrong
    assert c.post("/game/turn", json={"date": day, "turn": 1, "guess": 999}).status_code == 404


def test_tomorrows_puzzle_stays_shut(client):
    c, day = client
    later = (date.today() + timedelta(days=3)).isoformat()
    assert c.get("/game/puzzle", params={"date": later}).status_code == 404
    assert c.post("/game/turn", json={"date": later, "turn": 6, "guess": None}).status_code == 404
    assert c.get("/game/calendar").json()["days"] == [day]
    assert c.post("/game/turn", json={"date": day, "turn": 7, "guess": None}).status_code == 422


def test_clubs_from_before_2015(client, pool):
    known = {"7": {"name": "Old Hand", "clubs": ["First", "Hidden"]}}
    assert bg.early_clubs(known, 7) == ["First", "Hidden"]
    assert bg.early_clubs(known, 8) is None                         # not looked up is not "none"
    path, mates = (next(c for c in game.clues({**player(1), "hidden": "Hidden", "early": ["First", "Hidden"]}) if c["kind"] == k) for k in ("path", "mates"))
    assert path["early"] == ["First", None] and mates["early"] == ["First", "Hidden"]
    day = (bg.LAUNCH + timedelta(days=1)).isoformat()
    old = bg.schedule(pool, {}, bg.LAUNCH)
    fixed = bg.schedule({i: {**p, "early": ["First"]} for i, p in pool.items()}, old, bg.LAUNCH)
    assert fixed[day]["early"] == ["First"] and fixed[day]["id"] == old[day]["id"]                      # reaches a frozen day


def test_a_title_nobody_could_settle_is_left_out_in_every_game():
    """FotMob gives Lukaku the 2012 Champions League; the legends' list says "not sure"."""
    p = {**player(1), "club": "New1", "early": [], "shirt": None, "trophies": [["Champions League", 1], ["FA Cup", 1]]}
    assert bg.settled(p["trophies"], ["Champions League"]) == [["FA Cup", 1]] and bg.settled(None, ["Champions League"]) is None
    who = gp.person(p, {"stints": [], "also": [], "unsure": ["Champions League"]})
    assert gp.fits(who, "trophy", "Champions League") is None and gp.fits(who, "trophy", "FA Cup") is True


def test_a_date_that_is_no_date_is_refused(client):
    c, _ = client
    assert c.get("/game/puzzle", params={"date": "garbage"}).status_code == 422
    assert c.get("/game/puzzle", params={"date": "2026-99-99"}).status_code == 404


def test_extra_puzzles(client, pool):
    c, day = client
    assert c.get("/game/calendar").json()["extra"] == ["x-0000000a"]
    p = c.get("/game/puzzle", params={"date": "x-0000000a"}).json()
    assert p["number"] is None and p["clue"]["kind"] == "line"
    assert c.post("/game/turn", json={"date": "x-0000000a", "turn": 1, "guess": 5}).json()["correct"]
    assert c.get("/game/puzzle", params={"date": "x-0000000b"}).status_code == 404
    days = bg.schedule(pool, {}, bg.LAUNCH)
    more = bg.extras(pool, days)
    assert not {p["id"] for p in more.values()} & {p["id"] for p in days.values()} and [p["tier"] for p in more.values()] == sorted(p["tier"] for p in more.values())


def test_the_published_calendar_is_playable():
    """The real file: every day has six complete clues and its player can be found in the guess list."""
    cal, everyone = bg.read_gz(bg.PUZZLES, {}), bg.read_gz(bg.PLAYERS, {})
    more = bg.read_gz(bg.EXTRA, {})
    assert len(cal) > 300 and len(more) > 50
    for day, p in [*cal.items(), *more.items()]:
        assert str(p["id"]) in everyone, day
        assert p.get("legend") or p["early"] is not None, f"{p['name']}: look up their first clubs for game_early_clubs.json"
        assert len(p["stints"]) >= 2 and p["hidden"] in {s["club"] for s in p["stints"]} and all(s["club"] for s in p["stints"]), day
        assert p["country"] and p["height"] > 150, day
        if p.get("legend"):
            assert all(s["games"] is not None and s["goals"] is not None and s["from"] and s["to"] for s in p["stints"]) and p["season"] is None, day
            continue
        assert p["foot"] and p["season"]["games"] > 0 and len(p["points"]) >= 15, day


def test_a_legend_is_drawn_from_games_and_goals(client):
    client, _ = client
    star = bg.legend_pool(legend(9), set())[-9]
    bg.write_gz(game.EXTRA, {"x-0000000b": star})
    clue = client.get("/game/puzzle", params={"date": "x-0000000b"}).json()["clue"]
    assert clue["points"] == [] and clue["spells"][1] == {"from": "1992", "to": "2005-06", "games": 300, "goals": 40}
    assert "Big" not in json.dumps(clue)
    end = client.post("/game/turn", json={"date": "x-0000000b", "turn": 1, "guess": -9}).json()
    assert end["correct"] and end["answer"]["page"] is None and end["answer"]["clues"][3]["season"] is None
