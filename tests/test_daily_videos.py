"""The daily videos: no script says a number the data didn't give, and nothing is posted faster than the plan allows."""
import random
from datetime import date, datetime, timedelta

import pytest

from video.daily import find, post
from video.daily.words import Word, joined, judge, stops

DAY = date(2026, 12, 26)
at = lambda h, m=0, day=DAY: datetime(day.year, day.month, day.day, h, m, tzinfo=post.NY)


def script(text="Raphinha has 24 goals. Liverpool have 23. " + "Come on then, tell me what you think of that one. " * 4, nums=("24", "23")):
    return find.story("towers", "x", ["Raphinha"], "T", [find.beat("hook", text), find.cta("Look.")], {"name": "Raphinha"}, list(nums), "p", ["a"], 50)


def test_a_number_from_nowhere_stops_the_video():
    assert find.check(script()) == []
    assert any("23" in x for x in find.check(script(nums=("24",))))


def test_every_video_says_where_the_app_is():
    s = script(); s["beats"] = s["beats"][:1]
    assert "does not say where the app is" in find.check(s)


@pytest.mark.parametrize("name", ["settle", "ranking", "guess", "higher"])
def test_formats_make_clean_scripts_from_the_repo_data(name):
    src = find.Sources(DAY)
    got = find.FORMATS[name](src, random.Random(1))
    good = [s for s in got if not find.check(s)]
    assert got and len(good) >= .8 * len(got)
    if name == "settle":                      # the winner really wins three rounds, and it is open until the last
        for s in good[:40]:
            won = [a > b for _, a, b in s["data"]["rounds"]]
            assert sum(won) == 3 and sum(won[:4]) == 2
    if name == "ranking":
        assert all(s["data"]["size"] == sorted(s["data"]["size"], reverse=True) for s in good)
    if name == "higher":
        for s in good:
            v = [float(c["price"][1:-1]) for c in s["data"]["cards"]]
            assert s["data"]["up"] == [v[i + 1] > v[i] for i in range(3)]


def test_choice_mixes_formats_and_rests_players():
    src = find.Sources(DAY); src.fresh = True
    rng = random.Random(1)
    pool = [s for f in ("settle", "ranking", "guess", "higher") for s in find.FORMATS[f](src, rng)]
    first, ideas = find.choose(src, pool, [], {}, rng)
    assert len({s["format"] for s in first}) == 4 and len(first) == 5
    done = [{"key": s["key"], "players": s["players"], "format": s["format"], "day": "2026-12-25", "views": None} for s in first]
    again, _ = find.choose(src, pool, done, {}, rng)
    before = {find.name_key(p) for s in first for p in s["players"]}
    assert not before & {find.name_key(p) for s in again for p in s["players"]}
    src.fresh = False
    assert not {s["format"] for s in find.choose(src, pool, [], {}, rng)[0]} & find.SEASON_FORMATS


def test_posting_times():
    assert [t.strftime("%H:%M") for t in post.times(DAY, at(2), 4)] == post.SLOTS
    late = post.times(DAY, at(15), 4)
    assert len(late) == 4 and late[0] == at(15, 20) and late[-1] <= at(23)
    assert all(b - a >= timedelta(minutes=90) for a, b in zip(late, late[1:]))
    assert post.times(DAY, at(23, 30), 4) == []


def test_youtube_gets_one_in_24_hours():
    log = [{"at": {"youtube": at(12, 30, DAY - timedelta(days=1)).isoformat()}}]
    assert post.yt_time(DAY, at(2), []) == at(11, 30)
    assert post.yt_time(DAY, at(2), log) == at(12, 40)
    log = [{"at": {"youtube": at(23, 55, DAY - timedelta(days=1)).isoformat()}}]
    assert post.yt_time(DAY, at(2), log) is None


def test_captions():
    v = {"title": "A title", "post": "Words.", "format": "settle", "day": "2026-12-26", "tags": ["Vinícius", "Real Madrid", "x", "y"]}
    for where in post.CHANNELS:
        text = post.caption(v, where)
        assert "stattrick.vercel.app" in text and "#vinicius" in text and "25 December" in text
    assert post.caption(v, "instagram").count("#") <= 5
    assert len(post.yt_title("word " * 30)) < 60


def heard(text):
    return joined(Word(w, i, i + 1) for i, w in enumerate(text.split()))


def test_the_voice_check():
    group = [{"id": "a", "text": "Dribbles, per game. 4.5 against 0.8. Diomande wins it."}, {"id": "b", "text": "Saliba costs 112 million euros."}]
    names = {"diomande", "saliba"}
    score, cuts, _ = judge(group, heard("Dribbles per game, 4 .5 against 0 .8. Dio Monde wins it. Celeba costs \u20ac112 million."), names)
    assert score > .85 and cuts[0][1] == cuts[1][0] and cuts[1][0] in (10, 11)
    assert judge(group, heard("Dribbles per game, 4 .5 against 0 .3. Diomande wins it. Saliba costs 112 million."), names)[0] == 0
    assert judge(group, heard("Dribbles per game, 4 .5 against 0 .8. Diomande wins it. Saliba costs 120 million."), names)[0] == 0
    last = [{"id": "c5", "text": "Last chance. His initials are E F. Three, two, one."}, {"id": "reveal", "text": "Enzo Fernández."}]
    assert judge(last, heard("Last chance. His initials are EF321. Enzo Fernandez."), {"enzo", "fernandez"})[0] > .7
    assert judge(last, heard("Last chance. His initials are E.F. 3, 2, 1. Enzo Fernandez."), {"enzo", "fernandez"})[0] > .8


def test_the_voice_rests_where_it_should():
    group = [{"id": "hook", "text": "Saka or Doku? Pick one now."}, {"id": "r1", "text": "Goals. 2 against 1. Saka wins it."}]
    heard = [Word(w, i * .3, i * .3 + .3) for i, w in enumerate("Saka or Doku? Pick one now. Goals. Two against one. Saka wins it.".split())]
    rests = dict(stops(group, heard))
    assert list(rests) == [2, 5, 6, 9]                               # Doku, now, Goals, one: every full stop but the last
    assert rests[5] > rests[9] > rests[2]                            # the hook sinks in longest, then a number
    assert [w.word.strip() for w in joined(Word(w, 0, 0) for w in "6 to 3. To all.".split())] == ["6", "to", "3.", "two", "all."]
