"""The daily games next to Curler: Higher or Lower, Back Four and Clean Sheet. One puzzle a day each.

  duel   Higher or Lower: ten pairs of players, one question per pair (worth more, scored more, older...)
  four   Back Four: 16 players, four groups of four. Exactly one way to sort them, checked here.
  sheet  Clean Sheet: a 3 by 3 grid. Each square wants a player who fits its row and its column.

Legends play in all three. Who fits where is decided in src/game_people.py, so the games never disagree.

Output  data/game_daily.json.gz   {"duel": {date: ...}, "four": {date: ...}, "sheet": {date: ...}, "deck": [...]}
        A day is frozen from FREEZE_DAYS before it, so a data refresh never changes a puzzle people are playing.
        deck: well-known players with their price, for Higher or Lower without an end.
        data/game_match.json.gz   what the 1v1 matches draw from (api/matches.py): the facts to deal pairs from,
        and Back Four and Clean Sheet puzzles that are never a daily one.

Usage:  python src/build_daily_games.py        # after src/build_game.py's inputs are fresh
"""
from __future__ import annotations

import itertools
import random
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from src import build_game as bg
from src.game_people import CAPS_STALE, EVERYONE, TROPHIES, everyone, fits, label
from src.common import DATA_DIR, name_key, read_json, today as pipeline_today
from src.transfermarkt_prices import average

DAILY = DATA_DIR / "game_daily.json.gz"
MATCH = DATA_DIR / "game_match.json.gz"
MATCH_FOURS, MATCH_SHEETS = 120, 80                    # enough for two friends to play for weeks without seeing one twice
LAUNCH = date(2026, 12, 24)
PRESEASON = 14                     # earlier puzzles to play on with
HORIZON = 60                       # days ahead: enough to outlast a broken pipeline
FREEZE_DAYS = 7

FAMOUS_PEAK, FAMOUS_MINUTES = 40, 4000                 # EUR m at their best, league minutes since 2021-22
KNOWN_PEAK, KNOWN_MINUTES = 25, 3000                   # enough for a square of the grid to have a fair answer
DECK = 300


# ---------------------------------------------------------------------------- Back Four
SPECIAL = [("caps", 100), ("tall", 194), ("born", 1992)]


def topics(famous: dict[int, dict]) -> dict[str, list[tuple]]:
    """Every group that could be asked for, by kind, if enough well-known players fit it."""
    clubs = Counter(c for p in famous.values() for c in p["clubs"])
    lands = Counter(p["country"] for p in famous.values())
    shirts = Counter(p["shirt"] for p in famous.values() if p["shirt"])
    all_ = {"club": [("club", c) for c, _ in clubs.most_common()], "country": [("country", c) for c, _ in lands.most_common()],
            "trophy": [("trophy", t) for t in TROPHIES], "other": [("shirt", s) for s in sorted(shirts)] + SPECIAL}
    return {k: [t for t in ts if sum(fits(p, *t) is True for p in famous.values()) >= (12 if k == "club" else 8)] for k, ts in all_.items()}


def ways(member: list[list[bool]]) -> int:
    """In how many ways 16 players can fill four groups of four. member[g][i]: player i fits group g. Stops at 2."""
    sets = [[i for i, ok in enumerate(row) if ok] for row in member]
    order = sorted(range(4), key=lambda g: len(sets[g]))

    def fill(k: int, used: frozenset) -> int:
        if k == 4:
            return 1
        n = 0
        for four in itertools.combinations([i for i in sets[order[k]] if i not in used], 4):
            n += fill(k + 1, used | set(four))
            if n > 1:
                break
        return n
    return fill(0, frozenset())


def sound(groups: list[dict], famous: dict[int, dict]) -> bool:
    """One solution, every fact known, some players who could go in two groups, and no fifth club or country with four."""
    ids = [i for g in groups for i in g["ids"]]
    if len(set(ids)) != 16 or any(i not in famous for i in ids):
        return False
    ps = [famous[i] for i in ids]
    member = [[fits(p, g["kind"], g["value"]) for p in ps] for g in groups]
    if any(m is None for row in member for m in row) or not all(member[g][g * 4 + k] for g in range(4) for k in range(4)):
        return False
    if not 2 <= sum(sum(col) > 1 for col in zip(*member)) <= 8 or ways(member) != 1:
        return False
    asked = {(g["kind"], g["value"]) for g in groups}
    others = Counter(("club", c) for p in ps for c in p["clubs"]) + Counter(("country", p["country"]) for p in ps)
    return all(n < 4 or t in asked for t, n in others.items())


def with_also(group: dict, players: list, people: dict[int, dict]) -> dict:
    """also: the others of the sixteen who fit the group too. Picking them isn't a mistake, only not the way that uses all 16."""
    return {**group, "also": [i for i, _ in players if i not in group["ids"] and i in people and fits(people[i], group["kind"], group["value"]) is not False]}


def make_four(rng: random.Random, famous: dict[int, dict], by: dict[str, list[tuple]], avoid: set, resting: set[int]) -> dict:
    """Four groups, the easiest kind first. avoid: groups asked in the last days; resting: players seen in the last days."""
    order = {"country": 0, "club": 1, "trophy": 2}
    pool = {i: p for i, p in famous.items() if i not in resting}
    for _ in range(20_000):
        kinds = rng.choice([("country", "club", "club", "trophy"), ("country", "club", "club", "other"), ("country", "club", "trophy", "other"), ("club", "club", "trophy", "other")])
        picked = [rng.choice([t for t in by[k] if t not in avoid] or by[k]) for k in kinds]
        if len(set(picked)) < 4:
            continue
        groups, used = [], set()
        for kind, value in picked:
            can = [i for i, p in pool.items() if i not in used and fits(p, kind, value)]
            if len(can) < 4:
                break
            four = rng.sample(can, 4)
            used |= set(four)
            groups.append({"kind": kind, "value": value, "label": label(kind, value), "ids": four})
        if len(groups) == 4 and sound(groups, famous):
            groups.sort(key=lambda g: order.get(g["kind"], 3))
            mixed = [i for g in groups for i in g["ids"]]
            rng.shuffle(mixed)
            return {"players": [[i, famous[i]["name"]] for i in mixed], "groups": groups}
    raise RuntimeError("No Back Four puzzle found")


# ---------------------------------------------------------------------------- Clean Sheet
def grid_topics(players: dict[int, dict], known: set[int]) -> tuple[list[tuple], list[tuple]]:
    clubs = Counter(c for i in known for c in players[i]["clubs"])
    lands = Counter(players[i]["country"] for i in known if players[i]["country"])
    big = [("club", c) for c, _ in clubs.most_common(24)]
    side = [("country", c) for c, _ in lands.most_common(9)] + [("trophy", t) for t in EVERYONE] + [("position", g) for g in ("DEF", "MID", "FWD")]
    return big, side


def answers(players: dict[int, dict], row: tuple, col: tuple) -> list[int]:
    return [i for i, p in players.items() if fits(p, *row) and fits(p, *col)]


def make_sheet(rng: random.Random, players: dict[int, dict], known: set[int], tops: tuple, avoid: set, cache: dict) -> dict:
    big, side = tops
    free = [t for t in big if t not in avoid]
    for _ in range(20_000):
        cols = rng.sample(free, 3)
        rows = [rng.choice([t for t in free if t not in cols]), *rng.sample([t for t in side if t not in avoid or t[0] == "position"], 2)]
        if sum(t[0] == "position" for t in rows) > 1 or sum(t[0] == "trophy" for t in rows) > 1:
            continue
        ok = True
        for r, c in itertools.product(rows, cols):
            if (r, c) not in cache:
                ids = answers(players, r, c)
                cache[(r, c)] = (len(ids), len(known & set(ids)))
            n, famous = cache[(r, c)]
            if n < 6 or famous < 3:
                ok = False
                break
        if ok:
            rng.shuffle(rows)
            say = lambda t: {"kind": t[0], "value": t[1], "label": label(*t)}                                       # noqa: E731
            return {"rows": [say(t) for t in rows], "cols": [say(t) for t in cols]}
    raise RuntimeError("No Clean Sheet puzzle found")


# ---------------------------------------------------------------------------- Higher or Lower
# Legends join in wherever a price isn't asked for.
QUESTIONS = {"value": "Who is worth more right now?", "goals": "Who scored more league goals in {season}?", "caps": "Who played more games for their country?",
             "intl": "Who scored more goals for their country?", "age": "Who is older?", "height": "Who is taller?"}
ask = lambda kind, season: QUESTIONS[kind].format(season=f"{season[:4]}-{season[-2:]}")                         # noqa: E731
ORDER = ["value", "intl", "value", "goals", "age", "value", "caps", "height", "intl", "value"]


def facts_for_duels(today: dict[int, dict], stars: dict[int, dict], value: dict[int, float], goals: dict[int, int]) -> dict[str, dict[int, float]]:
    both = {**today, **stars}
    return {"value": {i: value[i] for i in today},
            "goals": {i: goals[i] for i, p in today.items() if p["group"] in ("FWD", "MID") and goals.get(i, 0) >= 3},
            "caps": {i: p["caps"] for i, p in both.items() if p["caps"]}, "intl": {i: p["goals"] for i, p in both.items() if p["caps"] and p["goals"] and p["goals"] >= 5},
            "age": {i: date.fromisoformat(p["dob"][:10]).toordinal() for i, p in both.items()}, "height": {i: p["height"] for i, p in both.items() if p["height"]}}


def season_goals(season: str) -> dict[int, int]:
    """League goals by FotMob id in "2025-2026". FotMob's count: Understat's differs by one here and there."""
    df = pd.read_csv(DATA_DIR / f"fotmob_{season[2:4]}{season[-2:]}.csv", usecols=["fotmob_id", "goals"])
    return {int(i): int(n) for i, n in df.groupby("fotmob_id")["goals"].sum().items()}


def corrected(duel: dict, goals: dict[int, int], season: str) -> dict:
    """A published day keeps its pairs and its answers, but a wrong count of goals is put right."""
    pairs = []
    for p in duel["pairs"]:
        if p["kind"] == "goals" and p["question"] == ask("goals", season):
            a, b = (goals.get(p[s]["id"], p[s]["value"]) for s in "ab")
            if a != b and (a > b) == (p["a"]["value"] > p["b"]["value"]):
                p = {**p, "a": {**p["a"], "value": a}, "b": {**p["b"], "value": b}}
        pairs.append(p)
    return {**duel, "pairs": pairs}


def apart(kind: str, a: float, b: float, hard: float) -> bool:
    """Far enough apart to be fair, close enough to make you think. hard: 0 for the first pair, 1 for the last."""
    lo, hi = min(a, b), max(a, b)
    if kind == "value":
        return lo > 0 and 1.6 - 0.35 * hard <= hi / lo <= 4 - 2 * hard
    least, most = {"goals": (4, 12), "caps": (CAPS_STALE + 1, 60), "intl": (6, 30), "age": (365, 365 * 7), "height": (4, 15)}[kind]
    return least <= hi - lo <= most


def make_duel(rng: random.Random, famous: dict[int, dict], data: dict[str, dict[int, float]], season: str, resting: set[int]) -> dict:
    pairs, used = [], set(resting)
    for n, kind in enumerate(ORDER):
        ids = [i for i in data[kind] if i not in used]
        for _ in range(5000):
            a, b = rng.sample(ids, 2)
            if apart(kind, data[kind][a], data[kind][b], n / (len(ORDER) - 1)):
                break
        else:
            raise RuntimeError(f"No {kind} pair found")
        used |= {a, b}
        side = lambda i: {"id": i, "name": famous[i]["name"], "club": famous[i]["club"], "shirt": famous[i]["shirt"],         # noqa: E731
                          "legend": famous[i]["legend"], "value": famous[i]["dob"][:10] if kind == "age" else data[kind][i]}
        pairs.append({"kind": kind, "question": ask(kind, season), "a": side(a), "b": side(b)})
    return {"pairs": pairs}


# ---------------------------------------------------------------------------- 1v1 matches
def match_pool(old: dict, people: dict[int, dict], famous: dict[int, dict], by: dict, known: set[int], peak: dict[int, float], tops: tuple, cache: dict, data: dict, season: str) -> dict:
    """old: the last pool. A puzzle in it that still holds stays, so the file rarely changes.
    could: for each square of a grid, how many players fit and two well-known ones, to show when time is up."""
    fame = lambda i: (-peak.get(i, 60), i)                             # legends have no price: beside today's stars    # noqa: E731
    fours: list[dict] = []
    for n in range(MATCH_FOURS):
        was = old.get("four", [])[n:n + 1]
        if was and sound(was[0]["groups"], famous):
            four = was[0]
        else:
            last = fours[-6:]
            four = make_four(random.Random(f"match four {n}"), famous, by, {(g["kind"], g["value"]) for p in last for g in p["groups"]}, {i for p in last[-2:] for i, _ in p["players"]})
        fours.append({**four, "groups": [with_also(g, four["players"], people) for g in four["groups"]]})
    sheets: list[dict] = []
    for n in range(MATCH_SHEETS):
        was = old.get("sheet", [])[n:n + 1]
        if was and all(len(known & set(answers(people, (r["kind"], r["value"]), (c["kind"], c["value"])))) >= 3 for r in was[0]["rows"] for c in was[0]["cols"]):
            sheet = was[0]
        else:
            sheet = make_sheet(random.Random(f"match sheet {n}"), people, known, tops, {(t["kind"], t["value"]) for p in sheets[-2:] for t in p["rows"] + p["cols"]}, cache)
        ok = [answers(people, (r["kind"], r["value"]), (c["kind"], c["value"])) for r in sheet["rows"] for c in sheet["cols"]]
        sheets.append({**sheet, "could": [[len(ids), [people[i]["name"] for i in sorted(known & set(ids), key=fame)[:2]]] for ids in ok]})
    used = sorted({i for kind in data.values() for i in kind})
    return {"four": fours, "sheet": sheets, "duel": {"season": season, "data": {k: v for k, v in data.items() if k != "age"},
            "people": {i: {k: famous[i][k] for k in ("name", "club", "shirt", "legend")} | {"dob": famous[i]["dob"][:10]} for i in used}}}


def deal_duel(rng: random.Random, pool: dict) -> dict:
    """Ten fresh pairs from the pool's facts (as read back from JSON)."""
    people = {int(i): p for i, p in pool["people"].items()}
    data = {k: {int(i): v for i, v in d.items()} for k, d in pool["data"].items()} | {"age": {i: date.fromisoformat(p["dob"]).toordinal() for i, p in people.items()}}
    return make_duel(rng, people, data, pool["season"], set())


# ---------------------------------------------------------------------------- the calendar
def build(players: dict[int, dict], legends: dict[str, dict], seasons: pd.DataFrame, old: dict, today: date, blocked: set[int] = frozenset(), goals: dict[int, int] | None = None,
          prices: dict[int, float] | None = None) -> dict:
    minutes = seasons.groupby("k")["time"].sum()
    twice = Counter(name_key(p["name"]) for p in players.values())
    peak = {i: max(v for _, v in p["points"]) for i, p in players.items()}
    people = everyone(players, legends)
    solid = {i for i, p in players.items() if p["known"] and p["stints"] and i not in blocked}
    enough = lambda i, value, played: i in solid and peak[i] >= value and minutes.get(name_key(players[i]["name"]), 0) >= played          # noqa: E731
    now = {i: p for i, p in sorted(people.items()) if enough(i, FAMOUS_PEAK, FAMOUS_MINUTES) and p["country"] and p["group"] and twice[name_key(p["name"])] == 1}
    stars = {i: p for i, p in sorted(people.items()) if p["star"] and p["country"] and i not in blocked}
    famous = {**now, **stars}
    known = {i for i in players if enough(i, KNOWN_PEAK, KNOWN_MINUTES)} | set(stars)
    print(f"{len(now)} well-known players of today and {len(stars)} legends, {len(known)} known enough for the grid")
    if len(now) < 150:
        raise RuntimeError("Too few well-known players")

    season = seasons["season"].max()
    goals = season_goals(season) if goals is None else goals
    value = {i: (prices or {}).get(i) or p["points"][-1][1] for i, p in players.items()}
    by, by_now, tops, cache, data = topics(famous), topics(now), grid_topics(people, known), {}, facts_for_duels(now, stars, value, goals)
    first, frozen = LAUNCH - timedelta(days=PRESEASON), today + timedelta(days=FREEZE_DAYS)
    days = [(first + timedelta(days=i)).isoformat() for i in range((today + timedelta(days=HORIZON) - first).days + 1)]
    out: dict = {"duel": {}, "four": {}, "sheet": {}}

    def recent(game: str, n: int, read) -> set:
        return {x for d in list(out[game])[-n:] for x in read(out[game][d])}
    asked = lambda gs: [(g["kind"], g["value"]) for g in gs]                                                      # noqa: E731
    for d in days:
        keep = {g: old.get(g, {}).get(d) for g in out} if d <= frozen.isoformat() else {}
        was = old.get("four", {}).get(d)
        if was and sound(was["groups"], famous):          # later days keep a puzzle that still holds, so the file rarely changes
            keep["four"] = was
        rng = lambda g: random.Random(f"{g} {d}")                                                                # noqa: E731
        if not keep.get("four"):
            modern = date.fromisoformat(d).weekday() % 3 == 0                    # Monday, Thursday and Sunday: today's players only
            keep["four"] = make_four(rng("four"), now if modern else famous, by_now if modern else by, recent("four", 6, lambda p: asked(p["groups"])),
                                     recent("four", 2, lambda p: [i for i, _ in p["players"]]))
        out["four"][d] = {**keep["four"], "groups": [with_also(g, keep["four"]["players"], people) for g in keep["four"]["groups"]]}
        out["sheet"][d] = keep.get("sheet") or make_sheet(rng("sheet"), people, known, tops, recent("sheet", 2, lambda p: asked(p["rows"] + p["cols"])), cache)
        out["duel"][d] = corrected(keep["duel"], goals, season) if keep.get("duel") else make_duel(rng("duel"), famous, data, season, recent("duel", 3, lambda p: [x[s]["id"] for x in p["pairs"] for s in "ab"]))
    best = sorted(now, key=lambda i: (-value[i], i))[:DECK]
    out["deck"] = [[i, now[i]["name"], now[i]["club"], now[i]["shirt"], value[i]] for i in best]
    out["match"] = match_pool(old.get("match", {}), people, famous, by, known, peak, tops, cache, data, season)
    return out


def main() -> int:
    values = pd.read_csv(DATA_DIR / "fotmob_values.csv").drop_duplicates("fotmob_id")
    history = pd.read_csv(DATA_DIR / "fotmob_value_history.csv.gz")
    tm = pd.read_csv(DATA_DIR / "transfermarkt_players.csv", low_memory=False)
    players = bg.build_players(values, history, bg.link_bios(values, tm), bg.read_gz(DATA_DIR / "game_facts.json.gz", {}))
    out = build(players, bg.read_gz(bg.LEGENDS, {}), bg.load_seasons(), {**bg.read_gz(DAILY, {}), "match": bg.read_gz(MATCH, {})}, pipeline_today(), set(read_json(DATA_DIR / "game_blocklist.json") or []),
                prices=(average(values["fotmob_id"], values["market_value_in_eur"]) / 1e6).round(2).set_axis(values["fotmob_id"]).dropna().to_dict())
    bg.write_gz(MATCH, out.pop("match"))
    bg.write_gz(DAILY, out)
    print(f"{len(out['four'])} days of three games, to {max(out['four'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
