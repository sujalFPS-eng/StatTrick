"""The daily videos: no script says a number the data didn't give, and nothing is posted faster than the plan allows."""
import json
import random
import re
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from video.daily import find, matches, post
from video.daily.words import Word, joined, judge, spoken

DAY = date(2026, 12, 26)
at = lambda h, m=0, day=DAY: datetime(day.year, day.month, day.day, h, m, tzinfo=post.NY)


def sources():
    """The repository's data, with a made-up Transfermarkt price for everyone: videos may use no other."""
    src = find.Sources(DAY)
    src.prices = {int(i): float(round(src.value(i) * 1.3) + 1) for i in src.players if src.value(i)}
    src.price_lines = {p["id"]: [[d, round(v * 1.3 + 1, 2)] for d, v in p["points"]] for p in src.extra.values() if not p.get("legend")}
    return src


def script(text="Raphinha has 24 goals. Liverpool have 23. " + "Come on then, tell me what you think of that one. " * 4, nums=("24", "23")):
    return find.story("towers", "x", ["Raphinha"], "T", [find.beat("hook", text), find.cta("Look.")], {"name": "Raphinha"}, list(nums), "p", ["a"], 50)


def test_a_number_from_nowhere_stops_the_video():
    assert find.check(script()) == []
    assert any("23" in x for x in find.check(script(nums=("24",))))


def test_every_video_says_where_the_app_is():
    s = script(); s["beats"] = s["beats"][:1]
    assert "does not say where the app is" in find.check(s)


@pytest.mark.parametrize("name", ["settle", "ranking", "guess", "higher", "shots", "lie", "missing"])
def test_formats_make_clean_scripts_from_the_repo_data(name):
    src = sources()
    got = find.FORMATS[name](src, random.Random(1))
    good = [s for s in got if not find.check(s)]
    assert got and len(good) >= .8 * len(got)
    if name == "settle":                      # the script names the man who really won; a close one is open until the last round
        for s in good:
            d, won = s["data"], [a > b for _, a, b in s["data"]["rounds"]]
            top = sum(won) > 2
            last = next(b["text"] for b in s["beats"] if b["id"] == "r5")
            assert d["a" if top else "b"]["name"] in last and d["b" if top else "a"]["name"] not in last
            assert max(sum(won), 5 - sum(won)) > 3 or sum(won[:4]) == 2
        assert .3 < sum(sum(a > b for _, a, b in s["data"]["rounds"]) > 2 for s in good) / len(good) < .7      # the first name is not always the winner
    if name == "ranking":
        assert all(s["data"]["size"] == sorted(s["data"]["size"], reverse=True) for s in good)
    if name == "higher":
        for s in good:
            v = [float(c["price"][1:-1]) for c in s["data"]["cards"]]
            assert s["data"]["up"] == [v[i + 1] > v[i] for i in range(3)]


def test_a_missing_piece_passes_every_test():
    """The counts fall with each test, two or three are left, and the winner really is one a club could get."""
    src = sources()
    men = {pos: find.candidates(src, pos) for pos in find.SPOT}
    for s in find.missing(src, random.Random(1)):
        d = s["data"]
        assert all(a > b for a, b in zip(d["counts"], d["counts"][1:])) and d["counts"][-1] in (2, 3) and d["counts"][-1] == len(d["finalists"]) == sum(not m["out"] for m in d["men"]) and d["counts"][0] == len(d["men"])
        assert [sum(not m["out"] or m["out"] > i for m in d["men"]) for i in range(7)] == d["counts"]
        t = men[next(p for p, x in find.SPOT.items() if x[1] == d["slot"])]
        w = t[t.name == s["players"][0]].iloc[0]
        assert w.minutes >= 750 and w.age < 26 and find.READY <= w.tm <= find.TOP_PRICE and not w.moved and find.short(w.club) != d["club"]
        assert d["men"][d["star"]]["out"] and d["finalists"][-1]["name"] == s["players"][0]


def test_missing_pieces_differ_from_club_to_club():
    """Another man wins when the usual one has just won a video, and the scripts don't all open the same way."""
    src = sources()
    first = find.missing(src, random.Random(1))
    src.won = {find.name_key(s["players"][0]) for s in first if s["data"]["slot"] == "striker"}
    again = [s for s in find.missing(src, random.Random(1)) if s["data"]["slot"] == "striker"]
    assert sum(find.name_key(s["players"][0]) in src.won for s in again) < len(again)
    assert len({s["beats"][0]["text"].replace(s["data"]["club"], "").split()[0] for s in first}) > 1


def test_the_suspects_add_up():
    """What the four parts cost is the whole gap in goals to an ordinary team, and the script only clears those who did their job."""
    src = sources()
    ids = {47: "Premier League", 87: "La Liga", 55: "Serie A", 54: "Bundesliga", 53: "Ligue 1"}

    def results(comp):                                                           # FotMob's pages, made from our own matches; every club sits at the bottom so that each one is a story
        g = src.games[src.games.league == ids[comp]]
        names = dict(zip(g.team_id.astype(int), g.team))
        return [(m, *map(int, q.team_id.unique()), 0, 0) for m, q in g.groupby("match_id")], names, {n: (15, 9) for n in names.values()}
    src.results = results
    got = find.blame(src, random.Random(1))
    assert len(got) > 5 and not any(find.check(s) for s in got)
    for s in got:
        d, text = s["data"], {b["id"]: b["text"] for b in s["beats"]}
        assert [text[f"s{i}"].endswith("Guilty.") for i in range(1, 5)] == d["guilty"] == [c >= 3 for c in d["cost"]] or 3 in d["cost"]
        assert abs(d["cost"][1] - (d["xg"] - d["goals"])) <= 1 and abs(d["cost"][3] - (d["let"] - d["xgot"])) <= 1 and abs(d["cost"][2] - (d["xga"] - d["ordinary"])) <= 1
    late = results(47)[0][-1]
    src.results = lambda comp: (lambda r: (r[0] + [(1, late[1], late[2], 0, 0)] * (comp == 47), *r[1:]))(results(comp))      # last night's match isn't in our data yet: those two clubs wait
    names = results(47)[1]
    assert not {find.short(names[i]) for i in late[1:3]} & {s["data"]["club"] for s in find.blame(src, random.Random(1))}


def test_a_price_in_a_video_is_transfermarkts():
    src, rng = sources(), random.Random(1)
    ids = {(p["name"], p.get("club")): i for i, p in src.players.items()}
    for s in find.higher(src, rng):
        assert [c["price"] for c in s["data"]["cards"]] == [find.tag(src.price(ids[c["full"], c["club"]])) for c in s["data"]["cards"]]
    assert all(s["data"]["points"] in src.price_lines.values() for s in find.guess(src, rng))
    src.api = lambda path: ([{"player": "Star (A)", "squad": "A", "pos_clean": "CM", "active_now": True, "actual_value_m": 90, "transfermarkt_value_m": 120.0}] if "clones" not in path else
                            [{"player": n, "squad": "B", "age_clean": 24, "similarity": 80 - i, "confidence": 80, "priced_at": None, "actual_value_m": 5, "transfermarkt_value_m": v} for i, (n, v) in enumerate([("No Price", None), ("Cheap One", 12.5)])])
    twin, = find.twin(src, rng)
    assert (twin["data"]["a"]["price"], twin["data"]["b"]["full"], twin["data"]["b"]["price"]) == ("€120M", "Cheap One", "€12.5M") and find.check(twin) == []
    src.prices = src.price_lines = {}                                            # the file is missing: no price at all, rather than another site's
    assert not find.higher(src, rng) + find.guess(src, rng) + find.twin(src, rng)
    assert not any("€" in str(s) or "million" in str(s) for f in ("settle", "ranking") for s in find.FORMATS[f](src, rng))


def test_players_are_compared_within_their_role_and_rivals_go_first():
    src, rng = sources(), random.Random(1)
    role = {p["name"]: src.role(i) for i, p in sorted(src.players.items(), key=lambda x: src.value(x[0]) or 0)}
    assert (role["Vinícius Júnior"], role["Alexander Isak"]) == ("winger", "striker")
    duels = find.settle(src, rng)
    assert all(role[s["players"][0]] == role[s["players"][1]] for s in duels)
    known = {frozenset(q) for pairs in find.RIVALS.values() for q in pairs}
    best = sorted(duels, key=lambda s: -s["strength"])
    assert all(frozenset(s["players"]) in known for s in best[:15])
    assert set(best[0]["players"]) == {"Kylian Mbappé", "Erling Haaland"}
    for s in find.higher(src, rng):
        assert len({role[c["full"]] for c in s["data"]["cards"]}) == 1
    names = [n for pairs in find.RIVALS.values() for q in pairs for n in q]
    assert all(len({r for r, pairs in find.RIVALS.items() if any(n in q for q in pairs)}) == 1 for n in names)      # nobody has two roles


def test_a_table_without_one_mans_goals():
    games = [(1, 10, 20, 2, 1), (2, 20, 30, 1, 0), (3, 30, 10, 0, 1)]
    assert matches.table(games) == {10: (1, 6, 2), 20: (2, 3, 1), 30: (3, 0, 0)}
    assert matches.table(games, less={(1, 10): 2, (3, 10): 1}) == {20: (1, 6, 2), 10: (2, 1, 0), 30: (3, 1, 0)}
    assert matches.table(games, {10: -4})[10] == (2, 2, 2)


def test_deleting_goals_only_with_every_match_there():
    src = sources()

    def results(comp, drop=0):
        g = src.games[src.games.league == find.LEAGUES[comp]]
        club = dict(zip(g.team_id, g.team))
        t = g.groupby(["match_id", "home"]).agg(team=("team_id", "first"), goals=("goals", "sum")).unstack()
        done = [(int(m), int(r["team", 1]), int(r["team", 0]), int(r["goals", 1]), int(r["goals", 0])) for m, r in t.iterrows()] + [(-1, *list(club)[:2], 1, 0)] * drop
        return done, club, {club[c]: (v[0], v[1]) for c, v in matches.table(done).items()}
    src.results = results
    got = find.erase(src, random.Random(1))
    assert got and not [find.check(s) for s in got if find.check(s)]
    for s in got:
        d = s["data"]
        assert dict(map(tuple, d["before"]))[d["side"]] == d["had"] and d["after"][d["now"] - 1] == [d["side"], d["has"]] and d["before"][d["was"] - 1][0] == d["side"]
        assert ("still top" in str(s["beats"])) == (d["now"] == d["was"])
    src.results = lambda comp: results(comp, 1)
    assert find.erase(src, random.Random(1)) == []


def test_the_lie_is_a_lie_and_the_truths_are_true():
    src = sources()
    true, false = find.claims(src)
    for c in true:
        n = c["nums"]
        if c["kind"] in ("keeper", "defender"):
            who, other = (src.men[src.men.full == x].iloc[0] for x in c["full"])
            col = "passes" if c["kind"] == "keeper" else "goals"
            assert who[col] == n[0] > n[1] == other[col]
        if c["kind"] in ("offsides", "dispossessed", "fouls_won"):
            p = src.men[src.men.full == c["full"][0]].iloc[0]
            assert p[c["kind"]] == src.men[(src.men.league == p.league) & (src.men.minutes >= 700) & (src.men.leagues == 1)][c["kind"]].max()
    assert all(c["nums"][0] > c["nums"][1] for c in false)
    for s in find.lie(src, random.Random(1)):
        d = s["data"]
        assert sorted([*d["order"], d["lie"]]) == [0, 1, 2]
        last = next(b["text"] for b in s["beats"] if b["id"] == "lie")
        assert f"number {['one', 'two', 'three'][d['lie']]} is the lie" in last and any(c["proof"] in last for c in false)


def test_a_man_who_cannot_score_meets_one_of_his_role():
    src = sources()
    for s in find.shots(src, random.Random(1)):
        a, b = (src.men[src.men.full == n].iloc[0] for n in s["players"])
        assert a.role == b.role and b.shots <= a.shots and b.goals > a.goals and a.xg > a.goals + 1


def test_choice_mixes_formats_and_rests_players():
    src = sources(); src.fresh = True
    rng = random.Random(1)
    pool = [s for f in ("settle", "ranking", "guess", "higher") for s in find.FORMATS[f](src, rng)]
    first, ideas = find.choose(src, pool, [], {}, rng)
    assert len({s["format"] for s in first}) == len(first) == find.PER_DAY + find.SPARE
    done = [{"key": s["key"], "players": s["players"], "format": s["format"], "day": "2026-12-25", "views": None} for s in first]
    again, _ = find.choose(src, pool, done, {}, rng)
    before = {find.name_key(p) for s in first for p in s["players"]}
    assert not before & {find.name_key(p) for s in again for p in s["players"]}
    old = [d | {"day": "2026-12-23", "key": "x"} for d in done if d["format"] == "settle"]          # a star of the big debates is back after a day off
    theirs = [s for s in pool if s["format"] == "settle" and old and set(s["players"]) & set(old[0]["players"])]
    assert old and {find.name_key(p) for d in old for p in d["players"]} & {find.name_key(p) for s in find.choose(src, theirs, old, {}, rng)[0] for p in s["players"]}
    src.fresh = False
    assert not {s["format"] for s in find.choose(src, pool, [], {}, rng)[0]} & find.SEASON_FORMATS


def test_one_uncommon_video_a_day_next_to_the_debates_and_games():
    src = sources(); src.fresh = True
    rng = random.Random(1)
    pool = [s for f in ("settle", "ranking", "guess", "higher", "shots", "lie") for s in find.FORMATS[f](src, rng)]
    pool += [s | {"format": "erase", "key": "erase:x", "players": ["Somebody Else"], "strength": 200} for s in pool[:1]]
    kinds = [s["format"] for s in find.choose(src, pool, [], {}, rng)[0]]
    assert sum(k in find.UNCOMMON for k in kinds) == 1 and len(set(kinds)) == 3
    assert set(find.FORMATS) == set(post.COVER)


def test_the_format_people_watch_most_gets_a_place_every_day():
    src = sources(); src.fresh = True
    rng = random.Random(1)
    pool = [s for f in ("settle", "ranking", "guess", "higher", "shots", "lie") for s in find.FORMATS[f](src, rng)]
    pool += [s | {"format": f, "key": f, "players": [f], "strength": 300} for f, s in zip(("erase", "missing", "towers"), pool)]
    log = [{"key": f"{f}{i}", "players": [f"{f} {i}"], "format": f, "day": "2026-12-01", "views": v} for f, v in (("guess", 1500), ("settle", 300)) for i in range(4)]
    picks = find.choose(src, pool, log, {}, rng)[0]
    assert picks[1]["format"] == "guess" and picks[0]["format"] == "missing"
    assert "guess" not in [s["format"] for s in find.choose(src, pool, [], {}, rng)[0][:find.PER_DAY]]


def test_what_a_club_needs_goes_first():
    src = sources(); src.fresh = True
    rng = random.Random(1)
    pool = [s for f in ("settle", "guess", "higher") for s in find.FORMATS[f](src, rng)]
    pool += [pool[0] | {"format": "missing", "key": "m", "players": ["New Man"], "strength": 1}]
    log = [{"key": f"{f}{i}", "players": [f"{f} {i}"], "format": f, "day": "2026-12-01", "views": v} for f, v in (("guess", 1500), ("settle", 300)) for i in range(4)]
    for done in ([], log):
        assert find.choose(src, pool, done, {}, rng)[0][0]["format"] == "missing"


def test_no_video_opens_with_its_rules():
    src = sources()
    for f in ("settle", "rest", "erase"):
        for s in find.FORMATS[f](src, random.Random(1)):
            opening = " ".join(b["text"] for b in s["beats"][:3])
            assert not re.search(r"games count|score as well as|went back through", opening)


def test_posting_times():
    assert [t.strftime("%H:%M") for t in post.times(DAY, at(2), 2)] == post.SLOTS
    assert post.times(DAY, at(12), 2) == [at(12, 20), at(18, 20)]
    late = post.times(DAY, at(15), 2)
    assert len(late) == 2 and late[0] == at(15, 20) and late[-1] <= at(23)
    assert all(b - a >= timedelta(minutes=90) for a, b in zip(late, late[1:]))
    assert post.times(DAY, at(23, 30), 2) == []


def test_tiktok_gets_the_best_one_a_day(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(post, "Buffer", lambda: type("B", (), {"upload": lambda self, f: "x", "post": lambda self, where, asset, v, when, draft: sent.append((where, v["id"])) or "id"})())
    monkeypatch.setattr(post, "times", lambda day, now, n: [at(12 + 2 * i) for i in range(n)])
    day = {"day": DAY.isoformat(), "ideas": [], "notes": [], "videos": [{k: "x" for k in ("key", "title", "why")} | {"id": f"v{i}", "format": f, "players": [], "score": 1} for i, f in enumerate(("missing", "guess", "lie", "shots"))]}
    (tmp_path / "day.json").write_text(json.dumps(day))
    for v in day["videos"]:
        (tmp_path / f"{v['id']}.mp4").write_text("")
    args = lambda log: type("A", (), {"day": str(tmp_path / "day.json"), "log": str(tmp_path / log), "videos": str(tmp_path), "draft": False})
    post.send(args("a.json"))
    assert [i for w, i in sent if w == "tiktok"] == ["v0"] and sum(w == "instagram" for w, _ in sent) == 2
    sent.clear(); (tmp_path / "b.json").write_text(json.dumps([{"day": "x", "title": "", "format": "", "why": "", "at": {"tiktok": at(13).isoformat()}}]))
    post.send(args("b.json"))
    assert not [w for w, _ in sent if w == "tiktok"] and sum(w == "instagram" for w, _ in sent) == 2


def test_videos_made_by_hand_count_toward_the_two_a_day(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(post, "Buffer", lambda: type("B", (), {"upload": lambda self, f: "x", "post": lambda self, where, asset, v, when, draft: sent.append((where, v["id"], when)) or "id"})())
    monkeypatch.setattr(post, "datetime", type("D", (post.datetime,), {"now": classmethod(lambda cls, tz=None: at(9))}))
    day = {"day": DAY.isoformat(), "ideas": [], "notes": [], "videos": [{k: "x" for k in ("key", "title", "why")} | {"id": f"v{i}", "format": f, "players": [], "score": 1} for i, f in enumerate(("missing", "guess"))]}
    (tmp_path / "day.json").write_text(json.dumps(day))
    for v in day["videos"]:
        (tmp_path / f"{v['id']}.mp4").write_text("")
    hand = {"day": "x", "title": "", "format": "", "why": "", "at": {"instagram": at(10).isoformat(), "tiktok": at(10).isoformat()}}
    other_day = hand | {"at": {"instagram": at(10, 0, DAY + timedelta(days=1)).isoformat()}}
    assert [find.room(log, DAY) for log in ([], [other_day], [hand], [hand] * 2, [hand] * 3)] == [2, 2, 1, 0, 0]
    args = lambda log: type("A", (), {"day": str(tmp_path / "day.json"), "log": str(tmp_path / log), "videos": str(tmp_path), "draft": False})
    (tmp_path / "one.json").write_text(json.dumps([hand]))
    post.send(args("one.json"))
    assert [s for s in sent if s[0] != "youtube"] == [("instagram", "v0", at(17, 30))]
    sent.clear(); (tmp_path / "two.json").write_text(json.dumps([hand, hand]))
    post.send(args("two.json"))                                                     # nothing to send is not a failed run
    assert not sent and json.loads((tmp_path / "today.json").read_text())["day"] == DAY.isoformat()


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
    duel = [{"id": "r5", "text": "Bellingham wins it five nil."}, {"id": "cta", "text": "Compare any two players yourself."}]
    assert judge(duel, heard("Bellingham wins it 5-0. Compare any to players yourself."), {"bellingham"})[0] > .9
    assert judge(duel, heard("Bellingham wins it 5-0. Compare any players yourself."), {"bellingham"})[0] == 0
    last = [{"id": "c5", "text": "Last chance. His initials are E F. Three, two, one."}, {"id": "reveal", "text": "Enzo Fernández."}]
    assert judge(last, heard("Last chance. His initials are EF321. Enzo Fernandez."), {"enzo", "fernandez"})[0] > .7
    assert judge(last, heard("Last chance. His initials are E.F. 3, 2, 1. Enzo Fernandez."), {"enzo", "fernandez"})[0] > .8
    assert [w.word.strip() for w in heard("6 to 3. To all.")] == ["6", "to", "3.", "two", "all."]


def test_the_rest_of_the_season_is_played_fairly():
    """Every place is taken once in every season, points only go up, and the club that wins everything stays first."""
    done = [(m, h, a, 3 if h == 0 else 1, 0 if h == 0 else 3 if a == 0 else 1) for m, (h, a) in enumerate([(h, a) for h in range(4) for a in range(4) if h != a] * 2)]
    games = pd.DataFrame([{"match_id": m, "team_id": t, "xg": float(x)} for m, h, a, p, q in done for t, x in ((h, p), (a, q))])
    points, left = {0: 36, 1: 12, 2: 12, 3: 12}, [(0, 1), (2, 3), (3, 0), (1, 2)]
    ids, place, pts, out = find.rest_of(games, done, left, points, 1, 2000)
    assert ids == [0, 1, 2, 3] and (np.sort(place, axis=1) == [1, 2, 3, 4]).all() and out.shape == (2000, 4)
    assert (pts >= [points[c] for c in ids]).all() and (pts <= [points[c] + 6 for c in ids]).all() and (place[:, 0] == 1).all()
    assert (out[:, 0] == 1).mean() > .7                                          # they beat the others at home far more often than not
    assert (find.rest_of(games, done, left, points, 1, 2000)[1] == place).all()  # the same day always gives the same numbers


def test_the_rest_of_the_season_says_what_was_played():
    src = sources()
    ids = {47: "Premier League", 87: "La Liga", 55: "Serie A", 54: "Bundesliga", 53: "Ligue 1"}

    def results(comp):                                                           # FotMob's pages, made from our own matches
        g = src.games[src.games.league == ids[comp]]
        names = dict(zip(g.team_id.astype(int), g.team))
        done = [(m, *(int(x) for x in q.team_id.unique()), *(int(q.goals[q.team_id == t].sum()) for t in q.team_id.unique())) for m, q in g.groupby("match_id")]
        table = matches.table(done)
        return done, names, {names[c]: (table[c][0], table[c][1]) for c in names}
    src.results = results
    src.left = lambda comp: [(h, a, "2027-03-01") for h in results(comp)[1] for a in results(comp)[1] if h < a]
    got = find.rest(src, random.Random(1))
    assert got and not any(find.check(s) for s in got)
    for s in got:
        d = s["data"]
        reach = {"down": d["share"][-3:], "title": d["share"][:1], "four": d["share"][:4]}[d["goal"]]
        assert abs(100 * sum(reach) - d["of"]) <= .51 and d["best"] <= d["often"] <= d["worst"] and d["size"] == len(d["share"])
        assert (d["key"]["win"] < d["key"]["lose"]) == (d["goal"] == "down") and not (d["goal"] == "down" and d["size"] == 18)
    src.left = lambda comp: [(h, a, "2026-12-27") for h in results(comp)[1] for a in results(comp)[1] if h < a]
    assert find.rest(src, random.Random(1)) == []                                # everybody plays tomorrow: the numbers would be old before people see them


def test_clubs_with_more_fans_come_first():
    of = lambda club, f="blame", key="side": find.crowd({"format": f, "data": {key: club}})
    assert of("Manchester United") == of("Man United", "missing", "club") > of("Tottenham Hotspur") > of("Augsburg", "erase") and find.crowd({"format": "lie", "data": {}}) == 1


def test_big_numbers_and_places_are_read_out_right():
    assert spoken("10,000 seasons, 1st, 2nd, 12th, 20th, 21st and 4th") == "ten thousand seasons, first, second, twelfth, twentieth, twenty first and fourth"
    assert spoken("0.4 and 112, then 1,250") == "zero point four and one hundred and twelve, then one thousand two hundred and fifty"
