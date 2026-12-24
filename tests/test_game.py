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
    late = [p["tier"] for d, p in cal.items() if date.fromisoformat(d).weekday() in (4, 5) and d > "2027-01-01"]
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


@pytest.fixture()
def client(tmp_path, monkeypatch):
    day = date.today().isoformat()
    cal = {day: player(1), (date.today() + timedelta(days=3)).isoformat(): player(2)}
    everyone = {i: {"name": f"Test Player{i}", "club": "X", "dob": f"{1980 + i}-01-01", "group": "FWD" if i % 2 else None, "country": "Country1", "points": [["2020-01-01", 5.0]],
                    "clubs": ["Old1"] if i == 5 else []} for i in (1, 2, 5, 14)}
    monkeypatch.setattr(game, "PUZZLES", tmp_path / "p.json.gz")
    monkeypatch.setattr(game, "PLAYERS", tmp_path / "g.json.gz")
    bg.write_gz(game.PUZZLES, cal)
    bg.write_gz(game.PLAYERS, everyone)
    return TestClient(app), day


def test_nothing_gives_the_answer_away_before_the_end(client):
    c, day = client
    seen = [c.get("/game/puzzle", params={"date": day}).json()] + [c.post("/game/turn", json={"date": day, "turn": t, "guess": None}).json() for t in range(1, 6)]
    assert "Player1" not in json.dumps(seen) and all(r["answer"] is None for r in seen[1:])
    assert [seen[0]["clue"]["kind"]] + [r["clue"]["kind"] for r in seen[1:]] == ["line", "build", "path", "season", "full_path", "initials"]
    assert "New1" not in json.dumps(seen[:4])                                            # the hidden club stays hidden until turn 5
    assert seen[2]["clue"]["foot" if "foot" in seen[2]["clue"] else "clubs"] == ["Old1", None]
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


def test_the_published_calendar_is_playable():
    """The real file: every day has six complete clues and its player can be found in the guess list."""
    cal, everyone = bg.read_gz(bg.PUZZLES, {}), bg.read_gz(bg.PLAYERS, {})
    assert len(cal) > 300
    for day, p in cal.items():
        assert str(p["id"]) in everyone, day
        assert len(p["stints"]) >= 2 and p["hidden"] in {s["club"] for s in p["stints"]} and all(s["club"] for s in p["stints"]), day
        assert p["country"] and p["foot"] and p["height"] > 150 and p["season"]["games"] > 0 and len(p["points"]) >= 15, day
