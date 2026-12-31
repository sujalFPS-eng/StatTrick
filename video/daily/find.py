"""Finds the day's video stories: checked numbers in, scripts out. No model writes a number here.

    python -m video.daily.find --day 2026-12-26 --out video/build/day.json [--log log.json]

Every story is one of the formats in FORMATS. A story carries its words (`beats`), what the pictures need (`data`)
and `numbers`: every number it is allowed to say. `check` refuses a script that says any other.
Season totals: data/fotmob_*.csv and FotMob's league tables. Prices and similar players: the live StatTrick API, so a
video says what the app says. What performs on our accounts and who is in the news only change the order.
"""
from __future__ import annotations

import argparse
import gzip
import json
import logging
import random
import re
import sys
from datetime import date, datetime, timedelta, timezone
from functools import cached_property
from itertools import combinations, product
from pathlib import Path
from urllib.parse import quote

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.common import name_key                                    # noqa: E402
from src.ingest_fotmob import LEAGUES, SITE, _get, page_props, table_rows   # noqa: E402
from video.daily import matches                                     # noqa: E402

log = logging.getLogger("video")
API = "https://stattrick-api.onrender.com"
LINK = "stattrick.vercel.app"
PER_DAY = 2                            # on Instagram, videos made by hand included (Sujal, 30 Dec 2026)
BIG = {"Barcelona", "Real Madrid", "Arsenal", "Liverpool", "Manchester City", "Manchester United", "Chelsea", "Bayern München", "Bayern Munich", "Paris Saint-Germain"}      # clubs most viewers follow
SPARE = 1                              # one more is filmed, for the day a video fails its checks
REST_DAYS = 6                          # a player's name leads one video, then rests this long
FRESH_HOURS = 36                       # season numbers older than this are not used
UNCOMMON = {"erase", "shots", "lie"}        # stories and odd facts, next to the debates and games people already know from us
SEASON_FORMATS = {"towers", "settle", "ranking", "blame", "rest"} | UNCOMMON         # out of date after the next match: posted first
SHORT = {"Manchester City": "Man City", "Manchester United": "Man United", "Brighton and Hove Albion": "Brighton", "Brighton & Hove Albion": "Brighton",
         "Newcastle United": "Newcastle", "Tottenham Hotspur": "Spurs", "AFC Bournemouth": "Bournemouth", "Leeds United": "Leeds", "Hull City": "Hull",
         "Crystal Palace": "Palace", "Ipswich Town": "Ipswich", "Nottingham Forest": "Forest", "Coventry City": "Coventry", "Paris Saint-Germain": "PSG",
         "Bayern München": "Bayern Munich", "Bayer Leverkusen": "Leverkusen", "Borussia Dortmund": "Dortmund", "Borussia Mönchengladbach": "Gladbach", "1. FC Köln": "Köln", "Deportivo Alavés": "Alavés", "Internazionale": "Inter"}
short = lambda c: SHORT.get(c, c)
FULL = {"Pedro", "Júnior", "Junior", "Jr.", "Jesus", "Henrique", "Paulo", "Lucas", "Gabriel", "García", "Silva", "Santos", "Williams", "Martínez", "Hernández", "Fernández"}


def surname(n: str) -> str:
    """What a fan calls him. A last name that is a first name, shared by many, or Korean order stays whole."""
    if name_key(n) in ("vinicius junior", "fermin lopez"):
        return n.split()[0]
    w = n.split()
    if len(w) < 2 or w[-1] in FULL or re.search("-[a-z]", w[-1]):
        return n
    i = len(w) - 1
    while i > 1 and w[i - 1].lower() in ("de", "van", "der", "den", "di", "el", "ter", "dos", "da", "le", "mac"):
        i -= 1
    return " ".join(w[i:]) if i > 0 else n




# ---------- sources ----------
class Sources:
    def __init__(self, day: date):
        self.day = day
        start = day.year if day.month >= 7 else day.year - 1
        self.tag = f"{start % 100:02d}{(start + 1) % 100:02d}"
        s = pd.read_csv(ROOT / f"data/fotmob_{self.tag}.csv")
        # a player who moved in the season has a row per club: his total counts, his last club shows
        self.season = s[s.league.isin(LEAGUES.values())].copy()
        report = json.loads((ROOT / "data/coverage_report.json").read_text())
        checks = [c for c in report["checks"] if c["check"].endswith("match stats") and c["check"].split(" match")[0] in LEAGUES.values()]
        self.fresh = bool(checks) and all(c["status"] == "ok" for c in checks) and (day - date.fromisoformat(report["checked_on"])).days <= 1
        self.players = json.load(gzip.open(ROOT / "data/game_players.json.gz"))
        self.facts = json.load(gzip.open(ROOT / "data/game_facts.json.gz"))
        self.extra = json.load(gzip.open(ROOT / "data/game_extra.json.gz"))
        v = pd.read_csv(ROOT / "data/fotmob_values.csv")
        self.values = v[v.market_value_in_eur.notna()].drop_duplicates("fotmob_id").set_index("fotmob_id")
        self.prices, self.price_lines = {}, {}                          # what a video may show. EUR M, from Transfermarkt; without the files no video names a price
        if (now := ROOT / "data/transfermarkt_values.csv").exists():
            t = pd.read_csv(now)
            self.prices = {int(i): float(v) / 1e6 for i, v in zip(t.fotmob_id, t.value_eur) if pd.notna(v) and v > 0}
        if (past := ROOT / "data/transfermarkt_value_history.csv.gz").exists():
            for i, q in pd.read_csv(past).dropna(subset=["value_eur"]).sort_values("date").groupby("fotmob_id"):
                self.price_lines[int(i)] = [[str(d)[:10], round(float(v) / 1e6, 2)] for d, v in zip(q.date, q.value_eur)]
        self.http = requests.Session()
        self._matches: dict[int, list] = {}
        self.won: set[str] = set()                                      # men who won a "missing piece" video lately

    @cached_property
    def games(self) -> pd.DataFrame:
        """This season's league matches, a row per player and match."""
        return matches.load(ROOT / "data/matches", 2000 + int(self.tag[:2]))

    @cached_property
    def men(self) -> pd.DataFrame:
        """Season totals from those matches, for players whose goals agree with the season file."""
        t = matches.totals(self.games)
        s = self.season.groupby("fotmob_id").agg(full=("player_name", "last"), club=("team_title", "last"), check=("goals", "sum"))
        t = t.join(s, how="inner"); t = t[t.goals == t.check].copy()
        t["role"] = [self.role(i) for i in t.index]
        t["keeper"] = [self.values.sub_position.get(i) == "Goalkeeper" for i in t.index]
        t["famous"] = [name_key(n) in FAMOUS or (self.value(i) or 0) >= 60 for i, n in t.full.items()]
        return t[t.full.map(name_key).map(t.full.map(name_key).value_counts()) == 1]

    def matches(self, comp: int) -> list[dict]:
        if comp not in self._matches:
            self._matches[comp] = page_props(_get(self.http, f"{SITE}/leagues/{comp}/fixtures").text)["fixtures"]["allMatches"]
        return self._matches[comp]

    def left(self, comp: int) -> list[tuple[int, int, str]]:
        """Matches still to play: home, away, day."""
        return [(int(x["home"]["id"]), int(x["away"]["id"]), x["status"]["utcTime"][:10]) for x in self.matches(comp) if not x["status"].get("finished")]

    def results(self, comp: int) -> tuple[list[tuple], dict[int, str], dict[str, tuple[int, int]]]:
        """Finished matches (id, home, away, goals, goals), club names by id, and the real table: name -> (place, points)."""
        all_ = self.matches(comp)
        done = [(int(x["id"]), int(x["home"]["id"]), int(x["away"]["id"]), *map(int, x["status"]["scoreStr"].split(" - "))) for x in all_ if x["status"].get("finished") and x["status"].get("scoreStr")]
        rows = table_rows(page_props(_get(self.http, f"{SITE}/leagues/{comp}/table").text))
        return done, {int(x[s]["id"]): x[s]["name"] for x in all_ for s in ("home", "away")}, {r["name"]: (int(r["idx"]), int(r["pts"])) for r in rows}

    def api(self, path: str):
        r = self.http.get(API + path, timeout=90)
        r.raise_for_status()
        return r.json()

    def table(self, comp: int) -> dict[str, tuple[int, int]]:
        """club -> (goals scored, matches played), own goals included: a sum over players would miss those."""
        rows = table_rows(page_props(_get(self.http, f"{SITE}/leagues/{comp}/table").text))
        return {r["name"]: (int(r["scoresStr"].split("-")[0]), int(r["played"])) for r in rows}

    def shirt(self, pid) -> str:
        n = (self.facts.get(str(int(pid))) or {}).get("shirt")
        return str(n) if n else ""

    def shirt_of(self, name: str) -> str:
        return next((self.shirt(i) for i, p in self.players.items() if p["name"] == name), "")

    def role(self, pid) -> str | None:
        """striker, winger, playmaker... from FotMob's position. The rivals file knows better for the men in it."""
        name = name_key((self.players.get(str(int(pid))) or {}).get("name", ""))
        return next((r for r, pairs in RIVALS.items() if any(name == name_key(n) for q in pairs for n in q)), None) or ROLE.get(self.values.sub_position.get(int(pid)))

    def price(self, pid) -> float | None:
        """The only price a video says or shows: Transfermarkt's, the one fans know."""
        return self.prices.get(int(pid))

    def value(self, pid) -> float | None:
        """FotMob's price. Only to tell which players are stars; never in a script, on screen or in a caption."""
        v = self.values.market_value_in_eur.get(int(pid))
        return None if v is None or pd.isna(v) else round(float(v) / 1e6, 1)


def money(v: float) -> str:
    return f"{v:.1f} million" if round(v, 1) % 1 else f"{v:.0f} million"


def tag(v: float) -> str:
    return "€" + (f"{v:.1f}M" if round(v, 1) % 1 else f"{v:.0f}M")


def beat(i: str, text: str, say: str | None = None) -> dict:
    return {"id": i, "text": text} | ({"say": say} if say else {})


def cta(line: str) -> dict:
    return beat("cta", f"{line} It's live at {LINK}.", f"{line} It's live at stat trick dot ver-sell dot app.")


def numbers(*xs) -> list[str]:
    return sorted({t for x in xs for t in ({f"{x:g}", f"{x:.1f}"} if isinstance(x, float) else {str(x)})})


def names_in(beats) -> set[str]:
    """Words with a capital in the middle of a sentence: names, which no one can check by ear from a transcript."""
    return {w for b in beats for w in re.findall(r"(?<![.?!] )(?<!^)\b[^\W\d_a-z][\w'-]+", b["text"])} | {w for b in beats for w in re.findall(r"[^\W\d_]*[À-ž][\w'-]*", b["text"])}


def named(x, key: str = "") -> set[str]:
    """The player and club names a story shows."""
    if isinstance(x, dict):
        return set().union(*(named(v, k) for k, v in x.items()))
    if isinstance(x, (list, tuple)):
        return set().union(set(), *(named(v, key) for v in x))
    return set(x.split()) if isinstance(x, str) and key in ("name", "full", "club", "clubs", "rival", "three", "rows") else set()


def story(fmt, key, players, title, beats, data, nums, post, tags, strength) -> dict:
    return {"format": fmt, "key": f"{fmt}:{key}", "players": players, "names": sorted(names_in(beats) | named(data) | {w for p in players for w in p.split()}), "title": title, "beats": beats, "data": data, "numbers": nums,
            "post": post, "tags": tags, "strength": strength}


# ---------- the formats ----------
def towers(src: Sources, rng) -> list[dict]:
    """One man against twenty clubs: he alone has outscored several of them."""
    clubs = sorted(((short(c), g) for c, (g, _) in src.table(47).items()), key=lambda x: x[1])
    out = []
    if len(clubs) != 20 or min(p for _, p in src.table(47).values()) < 8:
        return out
    for _, p in src.season.sort_values("goals", ascending=False).head(5).iterrows():
        g, xg, n = int(p.goals), round(p.xG), surname(p.player_name)
        beaten = [c for c in clubs if c[1] < g]
        if p.league == "Premier League" or len(beaten) < 3 or p.xG <= 0:
            continue
        rival = beaten[-1]
        three = [beaten[0], beaten[len(beaten) // 2], beaten[-2] if len(beaten) > 3 else beaten[-1]]
        three = list(dict.fromkeys(three))
        diff = g - xg
        if diff >= 3:
            twist = [beat("twist", f"Now here's the weird bit. The chances he got were worth about {xg} goals. He scored {g}."),
                     beat("mean", "So is he just that good, or does it catch up with him?")]
        else:
            twist = [beat("twist", f"And no, it's not luck. The chances he got were worth about {xg} goals. He scored {g}."),
                     beat("mean", "He just keeps getting on the end of them.")]
        marks = [m for m in range(5 * (g // 5 + 1), 60, 5) if m - g >= 4][:3]
        out.append(story("towers", f"{name_key(p.player_name)}:{g}", [p.player_name], f"{p.player_name} vs the whole Premier League", [
            beat("hook", rng.choice([f"{rival[0]}, the whole team, have {rival[1]} league goals. {n} has {g}. On his own.",
                                     f"{n} has {g} league goals. {rival[0]}, the entire club, have {rival[1]}."])),
            beat("oneman", "So I put him up against every club in the Premier League."),
            beat("line", " ".join(f"{c}, {x}." for c, x in three)),
            beat("count", f"He's outscored {len(beaten)} of the 20 clubs. One guy."),
            *twist,
            beat("ask", f"Where does he finish? {marks[0]}, {marks[1]}, {marks[2]}? Go on, give me a number."),
            cta("Put any player against any club yourself.")],
            {"name": n, "goals": g, "chances": xg, "clubs": clubs, "rival": rival[0], "three": [c for c, _ in three], "marks": marks},
            numbers(g, xg, len(beaten), 20, *marks, *[x for _, x in [*three, rival]]),
            f"{p.player_name} has {g} league goals. {len(beaten)} of the 20 Premier League clubs have fewer. The strange part: his chances were worth about {xg}.\n\nWhere does he finish?",
            [n, short(p.team_title), "premierleague"], 60 + 4 * len(beaten)))
    return out


PER_GAME = {"shots_on_target", "dribbles_won", "tackles", "interceptions"}     # FotMob gives these per 90 minutes, rounded: a season total made from them can be off
# Fans compare a winger with a winger. FotMob's position -> the role; no video ever sets two roles against each other
ROLE = {"Centre-Forward": "striker", "Left Winger": "winger", "Right Winger": "winger", "Left Midfield": "winger", "Right Midfield": "winger", "Attacking Midfield": "playmaker",
        "Central Midfield": "midfielder", "Defensive Midfield": "midfielder", "Centre-Back": "centre-back", "Left-Back": "full-back", "Right-Back": "full-back"}
RIVALS = json.loads((Path(__file__).parent / "rivals.json").read_text())        # role -> pairs people already argue about, best first
FAMOUS = {name_key(n) for pairs in RIVALS.values() for pair in pairs for n in pair}
G, A, KP, SOT, DR, TK, IC, BC = (("goals", "Goals"), ("assists", "Assists"), ("key_passes", "Chances created"), ("shots_on_target", "Shots on target, per game"), ("dribbles_won", "Dribbles, per game"),
                                 ("tackles", "Tackles, per game"), ("interceptions", "Interceptions, per game"), ("big_chances_created", "Big chances created"))
# what each role is judged on. The first five count; a later one steps in for a draw
SIDE = {"striker": [G, SOT, A, KP, DR, BC], "winger": [G, A, DR, KP, SOT, BC], "playmaker": [G, A, KP, DR, SOT, BC], "midfielder": [KP, TK, IC, A, G, DR, BC],
        "centre-back": [TK, IC, KP, G, SOT], "full-back": [KP, A, TK, IC, DR, G]}


def settle(src: Sources, rng) -> list[dict]:
    """Two players of the same role, five rounds, this season's league numbers. Rivals people already argue about go first."""
    s, out = src.season.set_index("fotmob_id"), []
    s = s[~s.index.duplicated(keep=False)]
    men = {int(i): (p, src.role(i)) for i, p in src.players.items() if int(i) in s.index and s.time[int(i)] >= 450}
    ids = {name_key(p["name"]): i for i, (p, _) in sorted(men.items(), key=lambda x: src.value(x[0]) or 0)}      # two men of one name: the more valuable
    known = {frozenset((ids[name_key(a)], ids[name_key(b)])): (n, role) for role, pairs in RIVALS.items() for n, (a, b) in enumerate(pairs) if name_key(a) in ids and name_key(b) in ids}
    top = [i for i, (p, role) in men.items() if role and (src.value(i) or 0) >= 60 and s.time[i] >= 700]
    pairs = {**{frozenset((a, b)): (None, men[a][1]) for a in top for b in top if a < b and men[a][1] == men[b][1]}, **known}
    for pair, (rank, role) in pairs.items():
        a, b = sorted(pair)
        pa, pb, va, vb = men[a][0], men[b][0], src.value(a) or 0, src.value(b) or 0
        if pa["club"] == pb["club"] or rank is None and max(va, vb) / min(va, vb) > 1.5:
            continue
        uneven = max(s.time[a], s.time[b]) / min(s.time[a], s.time[b]) > 1.3       # totals would only show who played more
        if uneven and rank is None:
            continue
        stat = lambda i, k: round(s.at[i, k] / s.time[i] * 90, 1) if k in PER_GAME or uneven else int(round(s.at[i, k]))
        rounds = [(label if ", per" in label or not uneven else f"{label}, per game", stat(a, k), stat(b, k), k) for k, label in SIDE[role]]
        # a 0 in shots, dribbles or tackles means "not recorded", and a draw settles nothing
        rounds = [r[:3] for r in rounds if r[1] != r[2] and (min(r[1:3]) > 0 or r[3] in ("goals", "assists") and not uneven)][:5]
        if len(rounds) < 5:
            continue
        wins = sum(x > y for _, x, y in rounds)
        if rank is None and wins not in (2, 3):                                     # nobody asked for this one, so it has to be close
            continue
        if wins < 3:
            rounds, a, b, pa, pb, wins = [(l, y, x) for l, x, y in rounds], b, a, pb, pa, 5 - wins
        na, nb = surname(pa["name"]), surname(pb["name"])
        won, lost = [r for r in rounds if r[1] > r[2]], [r for r in rounds if r[1] < r[2]]
        order = {3: lambda: [won[0], lost[0], lost[1], won[1], won[2]], 4: lambda: [won[0], lost[0], *won[1:]], 5: lambda: won}[wins]()
        l = [q[0][0].lower() + q[0][1:].replace(", per game", "" if uneven else " per game") for q in order]
        flip = rng.random() < .5                                                    # or the first name would always be the winner
        if flip:
            order, first, last = [(t, y, x) for t, x, y in order], (b, pb, nb), (a, pa, na)
        else:
            first, last = (a, pa, na), (b, pb, nb)
        n, duel = [f"{x} against {y}" for _, x, y in order], f"{first[2]} or {last[2]}"
        # full sentences: the voice reads a list of fragments slowly and flat
        lines = [f"On {l[0]} it's {n[0]}, so {na} takes the first.", *{
            3: [f"For {l[1]} it's {n[1]}, and {nb} levels it.", f"Next is {l[2]}, {n[2]}, and now {nb} is ahead.", f"But on {l[3]} it's {n[3]}, so that's two all.", f"So it all comes down to {l[4]}. It's {n[4]}, and {na} wins it three two."],
            4: [f"For {l[1]} it's {n[1]}, and {nb} levels it.", f"Next is {l[2]}, {n[2]}, so {na} is back in front.", f"On {l[3]} it's {n[3]}, and that's three one.", f"And the last one is {l[4]}, {n[4]}, so it's four one to {na}."],
            5: [f"For {l[1]} it's {n[1]}, and that's two.", f"Next is {l[2]}, {n[2]}, so it's already over.", f"On {l[3]} it's {n[3]}, and {nb} still has nothing.", f"And the last one is {l[4]}, {n[4]}, so {na} wins it five nil."]}[wins]]
        ask = {3: ["Are you buying that?", "Go on, tell me I'm wrong."], 4: ["Did you see that coming?"], 5: ["So is this debate over?"]}[wins]
        out.append(story("settle", f"{min(a, b)}-{max(a, b)}", [first[1]["name"], last[1]["name"]], f"{duel}? Five rounds", [
            beat("hook", f"{duel}? Pick one now." if rank is None else rng.choice([f"{duel}? Pick one now.", f"Everyone's got an opinion on {first[2]} and {last[2]}, so let's actually settle it."])),
            beat("rule", {3: "It goes all the way to the last round.", 4: "One of them loses four rounds out of five.", 5: "One of them doesn't win a single round."}[wins]), *[beat(f"r{i + 1}", t) for i, t in enumerate(lines)],
            beat("ask", rng.choice(ask)), cta("Compare any two players yourself.")],
            {**{side: {"name": x[2], "club": x[1]["club"], "shirt": src.shirt(x[0])} for side, x in (("a", first), ("b", last))}, "rounds": order, "role": role},
            numbers(*range(6), *[x for q in order for x in q[1:]]),
            f"{first[1]['name']} or {last[1]['name']}? Five rounds, this season's league numbers" + (", and it went to the last one." if wins == 3 else ".") + "\n\nWho are you taking?",
            [na, nb, short(pa["club"])], 42 + (va + vb) / 8 + (10 if {pa["club"], pb["club"]} & BIG else 0) if rank is None else 135 - 3 * rank - 2 * list(SIDE).index(role)))
    return out


LISTS = [("big_chances_created", "big chances created", "Who sets up the most big chances in Europe?", "Nobody in Europe sets up more big chances than the guy at number one, and I bet you don't guess him.", None),
         ("dribbles_won", "dribbles completed per game", "Who beats the most players in Europe?", "One player in Europe goes past more defenders every game than anyone else.", None),
         ("unlucky", "goals short of his chances", "The unluckiest strikers in Europe", "These five should have way more goals than they do.", None),
         ("lucky", "goals above his chances", "The most lethal finishers in Europe", "These five keep scoring chances they have no business scoring.", None),
         ("u21", "league goals, aged 21 or under", "The best young scorers in Europe", "None of these five are older than twenty-one. Look at these numbers.", 21)]


def ranking(src: Sources, rng) -> list[dict]:
    """A top five counted down, number one hidden until the end."""
    out = []
    born = {int(i): p["dob"] for i, p in src.players.items() if p.get("dob")}
    for key, label, title, hook, _ in LISTS:
        s = src.season[src.season.time >= 600].copy()
        if key == "unlucky":
            s = s[s.xG >= 5]; s["v"] = (s.xG - s.goals).round(1)
        elif key == "lucky":
            s["v"] = (s.goals - s.xG).round(1); s = s[s.xG > 0]
        elif key == "u21":
            s["dob"] = s.fotmob_id.map(born).fillna(s.fotmob_id.map(src.values.date_of_birth))
            s = s[s.dob.notna()]
            cut = (src.day.replace(year=src.day.year - 22)).isoformat()
            s = s[s.dob > cut]; s["v"] = s.goals.astype(int)
        else:
            s = s[s.time >= 900]; s["v"] = (s[key] / s.time * 90).round(1) if key in PER_GAME else s[key].round().astype(int)
        top = s.sort_values(["v", "time"], ascending=[False, True]).head(6)
        v = list(top.v)
        if len(v) < 6 or v[0] == v[1] or v[4] == v[5]:           # no clear winner, or an unfair cut
            continue
        rows = [[surname(p.player_name), short(p.team_title), float(p.v) if isinstance(p.v, float) else int(p.v)] for _, p in top.head(5).iterrows()]
        num = lambda x: f"{x:.1f}".removesuffix(".0") if isinstance(x, float) else str(x)
        gap = {"dribbles_won": "a game", "unlucky": "goals short", "lucky": "goals more than expected"}.get(key, "")
        unit = f" {gap}" if gap else ""
        out.append(story("ranking", f"{key}:{name_key(rows[0][0])}:{num(rows[0][2])}", list(top.head(5).player_name)[:1], title, [
            beat("hook", hook),
            beat("p5", f"Number five is {rows[4][0]}, of {rows[4][1]}, {'' if key == 'unlucky' else 'with '}{num(rows[4][2])}{unit}."),
            beat("p4", f"Four is {rows[3][0]}, with {num(rows[3][2])}."),
            beat("p3", f"Then it's {rows[2][0]}, on {num(rows[2][2])}."),
            beat("p2", f"And {rows[1][0]} is second, with {num(rows[1][2])}."),
            beat("guess", f"So who's number one? He plays for {rows[0][1]}. Last chance to guess."),
            beat("p1", f"It's {rows[0][0]}, {'' if key == 'unlucky' else 'with '}{num(rows[0][2])}{unit}."),
            beat("ask", "Did you get him? Be honest."),
            cta("Make your own list in ten seconds.")],
            {"title": title, "label": label, "rows": [[n, c, num(x)] for n, c, x in rows], "clubs": list(top.head(5).team_title), "shirts": [src.shirt(i) for i in top.head(5).fotmob_id], "size": [float(r[2]) for r in rows]},
            numbers(1, 5, *[num(r[2]) for r in rows], 21, 10, 4),
            f"{title}\n\nTop five leagues, this season, league games only. Did you get number one?",
            ["footballstats", rows[0][0], short(rows[0][1])], 62 if key in ("lucky", "u21", "dribbles_won") else 56))
    return out


def twin(src: Sources, rng) -> list[dict]:
    """A star and the cheap player who plays most like him."""
    out, price = [], lambda x: x.get("transfermarkt_value_m") or 0
    if not src.prices:
        return out
    stars = [x for x in src.api("/players?limit=60") if price(x) >= 60 and x["active_now"] and x["pos_clean"] != "GK"]
    known = [x for x in stars if name_key(re.sub(r" \(.*\)", "", x["player"])) in FAMOUS]
    rest = [x for x in stars if x not in known]
    for st in rng.sample(known, min(9, len(known))) + rng.sample(rest, min(5, len(rest))):
        for c in src.api(f"/players/{quote(st['player'], safe='')}/clones?top_k=25&same_position=true"):
            v, w = price(st), price(c)
            if not w or w > min(v * .25, 25) or c["similarity"] < 58 or c["confidence"] < 50 or c["priced_at"] or c["squad"] == st["squad"] or c["age_clean"] > 31:
                continue
            a, b = re.sub(r" \(.*\)", "", st["player"]), re.sub(r" \(.*\)", "", c["player"])
            na, nb, sim, v, w = surname(a), surname(b), int(round(c["similarity"])), float(tag(v)[1:-1]), float(tag(w)[1:-1])
            times = int(v // w)
            out.append(story("twin", f"{name_key(a)}:{name_key(b)}", [a, b], f"{a}'s €{w:g}M twin", [
                beat("hook", rng.choice([f"{na} costs {money(v)} euros. This guy plays just like him, for {money(w)}.",
                                         f"What if you could get {na} for {money(w)} euros?"])),
                beat("rule", f"So who is he? He's {int(c['age_clean'])}, and he plays for {short(c['squad'])}."),
                beat("reveal", f"It's {b}. Of all the bargains in his position who are 31 or younger, nobody plays more like {na}."),
                beat("score", f"Style match, {sim} out of 100."),
                beat("price", f"You could buy {times} of him for one {na}." if times > 3 else f"He's less than a quarter of the price."),
                beat("but", "Now, same style doesn't mean he's as good. But if you can't afford the real thing?"),
                beat("ask", f"Would you take him at your club?"),
                cta("Find any player's twin.")],
                {"a": {"name": na, "club": st["squad"], "shirt": src.shirt_of(a), "price": tag(v)}, "b": {"name": nb, "full": b, "club": c["squad"], "shirt": src.shirt_of(b), "price": tag(w)}, "match": sim, "times": times if times > 3 else 0},
                numbers(v, w, sim, 100, times, 31, int(c["age_clean"])),
                f"{a}: {tag(v)}. {b}: {tag(w)}. The style match is {sim} out of 100.\n\nSame style, not same quality. Prices are Transfermarkt's. Would you take him?",
                [na, nb, short(st["squad"])], 38 + (sim - 58) + min(v, 200) / 5 + (12 if st["squad"] in BIG else 0)))
            break
    return out


NO_THE = {"LaLiga", "Serie A", "Ligue 1"}
THE = {c: f"the {c}" for c in ("Netherlands", "United States", "Czech Republic", "Democratic Republic of the Congo", "Republic of the Congo", "Dominican Republic", "Central African Republic", "Philippines", "Faroe Islands")} | {"Gambia": "The Gambia"}
HAS_NUMBER = re.compile(r"Ligue 1|Mainz 05|Schalke 04|1\. FC")


def guess(src: Sources, rng) -> list[dict]:
    """Curler as a video: five clues, one footballer. Only extra puzzles, so no day of the game is spoiled."""
    out = []
    for key, p in src.extra.items():
        t = [x[0] for x in (p.get("trophies") or [])]
        path = [s["club"] for s in p["stints"]]
        mates, points = (p.get("teammates") or [])[:3], src.price_lines.get(p["id"], [])
        if p.get("legend") or len(points) < 8 or not 3 <= len(path) <= 6 or len(mates) < 3 or not t or not 2 <= len(p["name"].split()) <= 3:
            continue
        peak = max(v for _, v in points)
        if peak < 25:
            continue
        hidden = p["hidden"]
        clubs = [c for c in path if c != hidden]
        won = [w for w in dict.fromkeys(t) if w in ("World Cup", "Champions League", "EURO", "Copa America", "Europa League", "Premier League", "LaLiga", "Serie A", "Bundesliga", "Ligue 1", "FA Cup", "Copa del Rey")][:2]
        if not won or len(clubs) < 2 or len(set(path)) != len(path):
            continue
        pk, first, last = round(peak, 1), clubs[0], clubs[-1]
        group = {"FWD": "forward", "MID": "midfielder", "DEF": "defender", "GK": "goalkeeper"}[p["group"]]
        ini = "".join(w[0].upper() for w in p["name"].split())
        out.append(story("guess", key, [p["name"]], "Name him before the 90th minute", [
            beat("hook", rng.choice(["Bet you can't name this footballer in thirty seconds.", "Five clues, one footballer. Shout when you've got him."])),
            beat("c1", f"This line is his price, year by year. He's a {group}, and he peaked at {money(pk)}."),
            beat("c2", f"30 minutes. He's from {THE.get(p['country'], p['country'])}, and he's won {' and '.join(w if w in NO_THE else 'the ' + w for w in won)}."),
            beat("c3", f"Half-time. He's played for {first} and {last}. There's a club I'm not telling you."),
            beat("c4", f"60 minutes. He's shared a dressing room with {mates[0]}, {mates[1]} and {mates[2]}."),
            beat("c5", f"Last chance. His initials are {' '.join(ini)}. Three, two, one."),
            beat("reveal", f"{p['name']}."),
            beat("ask", "What minute did you get him? Tell me in the comments."),
            beat("cta", f"This is Curler, and there's a new player every day. Play today's at {LINK}.", "This is Curler, and there's a new player every day. Play today's at stat trick dot ver-sell dot app.")],
            {"points": points, "peak": tag(pk), "name": surname(p["name"]), "club": p["stints"][-1]["club"], "shirt": str(p.get("shirt") or ""),
             "clues": [[group.capitalize(), f"Peak price: {tag(pk)}"], [p["country"], ", ".join(won)], [f"{first} → ? →", last], [f"Played with {mates[0]},", f"{mates[1]} and {mates[2]}"], ["Initials", ". ".join(ini) + "."]]},
            numbers(pk, 5, 30, 60), "Can you name him before half-time? 15 minutes is 100 points, 90 is 10.\n\nNo spoilers, just your minute.",
            ["guesstheplayer", "footballquiz", "footballtrivia"], 55 + min(peak, 120) / 10))
    return out


def higher(src: Sources, rng) -> list[dict]:
    """Higher or lower on price: four well-known players of one role, three questions, each with a beat of silence to answer in."""
    men = [(p["name"], p["club"], src.price(i), src.shirt(i), src.role(i)) for i, p in src.players.items() if not p["legend"] and p.get("club") and src.price(i) and ((src.value(i) or 0) >= 60 or (src.value(i) or 0) >= 20 and name_key(p["name"]) in FAMOUS)]
    pools = [q for r in SIDE if len(q := [m for m in men if m[4] == r]) >= 6]
    out = []
    for n in range(40 if pools else 0):
        pool = pools[n % len(pools)]
        for _ in range(200):
            four = rng.sample(pool, 4)
            v = [x[2] for x in four]
            ups = [v[i + 1] > v[i] for i in range(3)]
            ratio = [max(v[i], v[i + 1]) / min(v[i], v[i + 1]) for i in range(3)]
            if len({surname(x[0]) for x in four}) == 4 and len({x[1] for x in four}) == 4 and 1 <= sum(ups) <= 2 and sum(name_key(x[0]) in FAMOUS for x in four) >= 3 and all(1.15 <= r <= 2.2 for r in ratio) and ratio[2] == min(ratio):
                break
        else:
            continue
        s = [surname(x[0]) for x in four]
        w = ["Higher" if u else "Lower" for u in ups]
        m = [money(float(tag(x)[1:-1])) for x in v]
        out.append(story("higher", ":".join(sorted(map(name_key, s))), [x[0] for x in four][:2], "Higher or lower? Nobody gets the last one", [
            beat("hook", rng.choice([f"Higher or lower, {four[0][4]}s only. And the last one gets everybody.", f"Four {four[0][4]}s, and I bet you can't put a price on all of them."])),
            beat("q0", f"{s[0]} is worth {m[0]} euros."),
            beat("q1", f"So is {s[1]} higher, or lower?") | {"gap": 1.5},
            beat("a1", f"It's {w[0].lower()}, at {m[1]}."),
            beat("q2", f"Okay, next up is {s[2]}. Higher or lower?") | {"gap": 1.5},
            beat("a2", f"That one's {w[1].lower()}, at {m[2]}."),
            beat("q3", f"Last one, and this is the hard one. What about {s[3]}?") | {"gap": 1.7},
            beat("a3", f"It's {w[2].lower()}, at {m[3]}."),
            beat("ask", "How many did you get? And no cheating."),
            beat("cta", f"Play the full game free at {LINK}.", "Play the full game, free, at stat trick dot ver-sell dot app.")],
            {"cards": [{"name": s[i], "full": four[i][0], "club": four[i][1], "shirt": four[i][3], "price": tag(v[i])} for i in range(4)], "up": ups, "role": four[0][4]},
            numbers(*[float(tag(x)[1:-1]) for x in v], 3), "Four players, higher or lower. Prices are Transfermarkt's.\n\nHow many did you get? 3 out of 3 and I don't believe you.",
            ["higherorlower", "footballquiz", *s[:1]], 44 + sum(v) / 40 + (2.2 - ratio[2]) * 6 + 4 * sum(name_key(x[0]) in FAMOUS for x in four)))
    return out


PLACE = "zeroth first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split()
LEAGUE = {"Premier League": "the Premier League", "Bundesliga": "the Bundesliga"}
poss = lambda n: n + ("'" if n.endswith("s") else "'s")
some = lambda n, one, more=None: f"{n} {one if n == 1 else more or one + 's'}"


def erase(src: Sources, rng) -> list[dict]:
    """The league table with one man's goals taken off every score: his club tumbles, or strangely doesn't."""
    out = []
    for comp, league in LEAGUES.items():
        results, clubs, real = src.results(comp)
        games = src.games[src.games.league == league]
        if len(results) < 80 or {r[0] for r in results} - set(games.match_id):       # a match without scorers would leave his goals in
            continue
        base = matches.table(results)
        extra = {c: real[clubs[c]][1] - v[1] for c, v in base.items() if real[clubs[c]][1] != v[1]}
        base = matches.table(results, extra)
        level = {c for c in base if base[c][0] != real[clubs[c]][0]}                  # level on points, and the league orders those its own way
        for (pid, club), g in games[games.goals > 0].groupby(["fotmob_id", "team_id"]):
            if pid not in src.men.index or club in level or (n := int(g.goals.sum())) < 7 or n != src.men.goals[pid]:
                continue
            p = src.men.loc[pid]
            after = matches.table(results, extra, {(int(a), club): int(b) for a, b in zip(g.match_id, g.goals)})
            (was, had, won), (now, has, _) = base[club], after[club]
            fall, lost = now - was, had - has
            if any(c != club and after[c][1] == has for c in after) and league in ("La Liga", "Serie A"):       # ties there go to the matches between the two
                continue
            stays = fall == 0 and was == 1 and n >= 12
            if not (fall >= 4 or stays) or lost < 2 or not (p.famous or clubs[club] in BIG or fall >= 8):
                continue
            name, full, side = surname(p.full), p.full, short(clubs[club])
            order = lambda t: [[short(clubs[c]), t[c][1]] for c in sorted(t, key=lambda c: t[c][0])]
            hook = rng.choice([f"I deleted every goal {full} has scored this season. All {n} of them.", f"What if {full} had never scored this season? I deleted all {n} goals."])
            if stays:
                end = [beat("land", f"And they're still top. {n} goals gone, and nobody catches them."), beat("twist", f"So maybe {side} aren't a one man team after all."), beat("ask", f"Would they really win it without him?")]
            else:
                end = [beat("land", f"And they drop all the way from {PLACE[was]} to {PLACE[now]}."), beat("twist", "Okay, somebody else would have played, and maybe scored a few. But that's a lot of places for one man."),
                       beat("ask", "Is there anyone who matters more to his team?")]
            out.append(story("erase", f"{name_key(full)}:{n}", [full], f"I deleted {poss(name)} goals from the table", [
                beat("hook", hook),
                beat("now", f"Right now {side} are {PLACE[was]} in {LEAGUE.get(league, league)}, with {had} points."),
                beat("rule", "Now take him away, and the points start to go."),
                beat("cost", f"That costs them {some(lost, 'point')}. {had} becomes {has}."), *end,
                cta("Look up your club's main man yourself.")],
                {"name": name, "club": clubs[club], "shirt": src.shirt(pid), "goals": n, "side": side, "league": league, "before": order(base), "after": order(after), "was": was, "now": now, "had": had, "has": has},
                numbers(n, had, has, lost), f"{full} has {n} league goals. Take them off every score and {side} " + (f"are still top of {LEAGUE.get(league, league)}." if stays else f"go from {PLACE[was]} to {PLACE[now]} in {LEAGUE.get(league, league)}.")
                + "\n\nSomeone else would have played, so it's a game, not a prediction. Who should I delete next?", [name, side, "whatif"], 60 + 5 * min(fall, 10) + (20 if p.famous else 0) + (30 if stays else 0)))
    return out


def shots(src: Sources, rng) -> list[dict]:
    """A famous man who can't score, next to one of his role who can't miss. Every ball is a shot they really took."""
    m, out = src.men[src.men.role.isin(["striker", "winger", "playmaker"])], []
    for i, p in m[m.famous & (m.shots >= 20) & (m.goals <= 3)].iterrows():
        worth = round(p.xg)
        if p.xg - p.goals < 1.3:
            continue
        better = m[(m.role == p.role) & (m.shots <= p.shots) & (m.shots >= p.shots * .6) & (m.goals >= max(6, 3 * p.goals)) & (m.club != p.club)]
        if better.empty:
            continue
        j = max(better.index, key=lambda k: (better.goals[k] - p.goals + 3 * better.famous[k], better.shots[k]))
        q = better.loc[j]
        a, b, few = surname(p.full), surname(q.full), int(p.shots - q.shots)
        out.append(story("shots", f"{name_key(p.full)}:{name_key(q.full)}", [p.full, q.full], f"{p.shots} shots, {some(p.goals, 'goal') if p.goals else 'no goals'}", [
            beat("hook", f"{p.full} has had {p.shots} shots in the league this season, and " + (f"he's scored {p.goals}." if p.goals > 1 else "only one went in." if p.goals else "not one has gone in.")),
            beat("rule", "Every ball you see here is one of those shots."),
            beat("worth", f"An average player would have about {worth} goals from the same chances."),
            beat("but", f"Now look at {q.full}, of {short(q.club)}. " + (f"He's had {few} fewer {'shot' if few == 1 else 'shots'}." if few else "He's had exactly as many shots.")),
            beat("hot", f"And he's got {q.goals} goals."),
            beat("mean", "The funny thing is, this usually evens out. The cold one warms up, and the hot one cools down."),
            beat("ask", f"So who scores more from here, {a} or {b}?"),
            cta("See who's due a goal at your club.")],
            {"a": {"name": a, "club": p.club, "shirt": src.shirt(i), "shots": int(p.shots), "goals": int(p.goals), "worth": worth}, "b": {"name": b, "club": q.club, "shirt": src.shirt(j), "shots": int(q.shots), "goals": int(q.goals)}},
            numbers(int(p.shots), int(p.goals), worth, few, int(q.goals)),
            f"{p.full}: {some(p.shots, 'shot')}, {some(p.goals, 'goal')}. {q.full}: {some(q.shots, 'shot')}, {some(q.goals, 'goal')}. League only, this season.\n\nWho scores more from here?",
            [a, b, short(p.club)], 84 + 4 * min(p.xg - p.goals, 4) - 2 * p.goals + (6 if p.club in BIG else 0) + (8 if q.famous else 0)))
    return out


def claims(src: Sources) -> tuple[list[dict], list[dict]]:
    """Things about this season that sound wrong and are true, and things that sound right and aren't. Each: kind, who, what is said, the proof."""
    m, true, false = src.men, [], []
    m = m[(m.minutes >= 700) & (m.leagues == 1)]
    known = m[m.famous & ~m.keeper]
    card = lambda i, p: {"name": surname(p.full), "club": p.club, "shirt": src.shirt(i)}
    add = lambda to, kind, i, p, text, short_, proof, *extra: to.append({"kind": kind, "who": card(i, p), "full": [p.full, *(x.full for x in extra)], "text": text, "short": short_, "proof": proof[0], "nums": proof[1], "star": max(src.value(k) or 0 for k in (i, *(x.name for x in extra)))})
    attack = known[known.role.isin(["striker", "winger"])]
    for i, k in m[m.keeper].sort_values("passes", ascending=False).head(12).iterrows():
        for _, p in attack[(attack.minutes >= 900) & (k.passes >= 1.4 * attack.passes)].iterrows():
            add(true, "keeper", i, k, f"{k.full}, a goalkeeper, has completed more passes than {p.full}.", ["More passes than", surname(p.full)], (f"It's {k.passes} against {p.passes}.", [k.passes, p.passes]), p)
    for i, d in m[(m.role == "centre-back") & (m.goals >= 3)].iterrows():
        for _, p in attack[(attack.goals >= 1) & (attack.goals < d.goals)].iterrows():
            add(true, "defender", i, d, f"{d.full}, a centre-back, has more goals than {p.full}.", ["More goals than", surname(p.full)], (f"It's {d.goals} against {p.goals}.", [d.goals, p.goals]), p)
    for i, p in known[known.goals >= 7].iterrows():
        away = p.goals - p.home_goals
        if away <= 1:
            add(true, "home", i, p, f"{p.full} has scored {p.goals} times, and " + ("just one came away from home." if away else "not one came away from home."), [f"{p.goals} goals,", "one away from home" if away else "none away from home"], (f"{p.home_goals} of the {p.goals} were at home.", [p.home_goals, p.goals]))
    for col, verb, what, unit in (("offsides", "gets caught offside more than", "offside", "times"), ("dispossessed", "gets the ball nicked off him more than", "losing the ball", "times"), ("fouls_won", "gets fouled more than", "being fouled", "times")):
        for league, g in m.groupby("league"):
            g = g.sort_values(col, ascending=False)
            if len(g) < 6 or g[col].iloc[0] == g[col].iloc[1]:
                continue
            i, p = g.index[0], g.iloc[0]
            if p.famous:
                add(true, col, i, p, f"Nobody in {LEAGUE.get(league, league)} {verb} {p.full}.", [f"Number one in {league}", f"for {what}"], (f"It's happened {p[col]} {unit}.", [p[col]]))
            else:
                for j, q in g.iloc[1:5][g.famous.iloc[1:5]].iterrows():
                    if q[col] < p[col]:
                        add(false, col, j, q, f"Nobody in {LEAGUE.get(league, league)} {verb} {q.full}.", [f"Number one in {league}", f"for {what}"], (f"It's {p.full}, {p[col]} times. {surname(q.full)} is on {q[col]}.", [p[col], q[col]]))
    quiet = m[~m.famous & m.role.isin(["striker", "winger"]) & (m.goals >= 7)]
    for i, p in attack[(attack.goals >= 4) & (attack.minutes >= 800)].iterrows():
        for _, q in quiet[(quiet.goals > p.goals) & (quiet.goals <= p.goals + 6) & (quiet.role == p.role)].iterrows():
            add(false, "goals", i, p, f"{p.full} has more league goals than {q.full}, of {short(q.club)}.", ["More goals than", f"{surname(q.full)}"], (f"{surname(q.full)} has {q.goals}, and {surname(p.full)} has {p.goals}.", [q.goals, p.goals]), q)
    return true, false


def lie(src: Sources, rng) -> list[dict]:
    """Two truths and a lie, all from this season, with a countdown to find it."""
    true, false = claims(src)
    out, word = [], ["one", "two", "three"]
    pick = lambda pool: rng.choice(sorted(rng.sample(pool, min(4, len(pool))), key=lambda c: -c["star"])[:2])
    for _ in range(60 if len({c["kind"] for c in true}) > 1 and false else 0):
        kinds = rng.sample(sorted({c["kind"] for c in true}), 2)
        bad = pick([c for c in false if c["kind"] == (k := rng.choice(sorted({c["kind"] for c in false})))])
        good = [pick([c for c in true if c["kind"] == k]) for k in kinds]
        three, at = good[:], rng.randrange(3)
        three.insert(at, bad)
        who = [n for c in three for n in c["full"]]
        if len({surname(n) for n in who}) < len(who) or len({c["kind"] for c in three}) < 3 or len({c["who"]["club"] for c in three}) < 3:
            continue
        first, second = [i for i in range(3) if i != at]
        out.append(story("lie", ":".join(sorted(map(name_key, who))), [c["full"][0] for c in three], "Two truths and a lie", [
            beat("hook", rng.choice(["Two of these are true, and one's a lie. Bet you pick the wrong one.", "Two truths and a lie, this season's league games only. See if you can spot it."])),
            *[beat(f"s{i + 1}", f"Number {word[i]}. {c['text']}") for i, c in enumerate(three)],
            beat("wait", "So which one's the lie?") | {"gap": 3},
            beat("t1", f"Well, number {word[first]} is true. {three[first]['proof']}"),
            beat("t2", f"And number {word[second]} is true as well. {three[second]['proof']}"),
            beat("lie", f"So number {word[at]} is the lie. {bad['proof']}"),
            beat("ask", "Did it get you? Be honest."),
            cta("Check any stat yourself.")],
            {"cards": [{**c["who"], "short": c["short"]} for c in three], "lie": at, "order": [first, second]},
            numbers(3, *[int(n) for c in three for n in c["nums"]]), "Two truths and a lie, from this season's league games. Which one did you pick?\n\nNo spoilers, just your number.",
            ["footballquiz", "footballtrivia", surname(bad["full"][0])], 60 + min(sum(c["star"] for c in three), 400) / 16))
    return out

# ---------- a club's missing piece ----------
SPOT = {"Right Winger": ((82, 83, 93, 103), "right winger", "right wing", "right"), "Left Winger": ((87, 88, 97, 107), "left winger", "left wing", "left"), "Centre-Forward": ((104, 105, 106, 114, 115, 116), "striker", "front", "front")}
# what the three middle tests ask: column, what it is called on screen, limits to choose from, the question, why it matters (two ways to say it), what a man does "2.4 times a game"
ASK = {"dr": ("Dribbles past a man, per 90 minutes", "{}+ dribbles past a man", (1.5, 2, 2.5), "Can he|beat a man?", ("Most teams sit deep against {club}, so he has to go past his man at least {n} times a game.", "Against a packed defence somebody has to take a man on, and we want {n} dribbles a game."), "beats his man {} times a game"),
       "ch": ("Chances created, per 90 minutes", "{}+ chances created", (.8, .9, 1.2, 1.5, 2), "Does he|create?", ("Beating your man is worth nothing if the next pass goes nowhere, so we want {n} chances a game.", "He has to set up his team-mates too, at least {n} chances a game."), "sets up {} chances a game"),
       "work": ("Balls won back, per 90 minutes", "{}+ balls won back", (2.5, 3, 3.5, 4, 4.5, 5, 5.5), "Does he|win it back?", ("The best teams defend from the front, so he has to win the ball back {n} times a game.", "Nobody at this level gets to stand and watch, so we want {n} balls won back a game."), "wins the ball back {} times a game"),
       "th": ("Expected goals, per 90 minutes", "{}+ expected goals", (.2, .25, .3, .35, .4, .45, .5, .6), "Does he|get chances?", ("Finishing runs hot and cold, but good forwards always get chances, so we want {n} expected goals a game.", "The men up there now are short of goals, so his own chances have to be worth {n} a game."), "gets chances worth {} goals a game"),
       "air": ("Headers won, per 90 minutes", "{}+ headers won", (1.5, 2, 2.5, 3, 3.5, 4), "Does he|win headers?", ("{club} put in plenty of crosses, and somebody has to win {n} headers a game.", "When the pass isn't on, he has to win the long ball, so we want {n} headers won a game."), "wins {} headers a game")}
TOP_PRICE, READY, JUST_MOVED = 100, 15, 300          # EUR M nobody pays in January; EUR M below which a big club would be a leap; days in which nobody moves again, so last summer's signings stay out
LOOK_AT = BIG | {"Tottenham Hotspur", "Newcastle United", "Juventus", "Milan", "Internazionale", "Napoli", "Borussia Dortmund", "Atlético de Madrid"}


def spots(src: Sources, pos: str) -> pd.DataFrame:
    """Club -> what the men who started in this position did in those league games."""
    g = src.games
    q = g[(g.started == 1) & g.slot.isin(SPOT[pos][0])]
    t = q.groupby(["league", "team"]).agg(games=("match_id", "nunique"), goals=("goals", "sum"), assists=("assists", "sum"), xg=("npxg", "sum"), xa=("xa", "sum")).reset_index()
    t[["goals", "assists"]] = t[["goals", "assists"]].astype(int)
    t["played"] = t.team.map(g.groupby("team").match_id.nunique())
    t = t[t.games >= .7 * t.played].copy()                                 # a club that plays without the position doesn't lack a man there
    t["worth"] = t.goals + (t.assists if pos != "Centre-Forward" else 0)
    t["each"] = t.worth / t.games
    t["place"] = t.groupby("league").each.rank(ascending=False, method="min")
    t["luck"] = ((t.xg + (t.xa if pos != "Centre-Forward" else 0)) / t.games).groupby(t.league).rank(ascending=False, method="min")      # near the top: the chances are there, so it is a bad run and not a hole
    return t


def candidates(src: Sources, pos: str) -> pd.DataFrame:
    """Every man of that position in the five leagues with his numbers per 90 minutes."""
    g = src.games.sort_values("date")
    cols = ["minutes", "goals", "dribbles", "chances", "npxg", "tackles", "interceptions", "recoveries", "headers_won"]
    t = g.groupby("fotmob_id").agg(name=("player_name", "last"), club=("team", "last"), league=("league", "last"), **{c: (c, "sum") for c in cols})
    t = t[[src.values.sub_position.get(i) == pos for i in t.index]].copy()
    t["tm"] = [src.price(i) for i in t.index]
    t["age"] = [(src.day - date.fromisoformat(str(d)[:10])).days / 365.25 if pd.notna(d := src.values.date_of_birth.get(i)) else None for i in t.index]
    t = t[t.tm.notna() & t.age.notna()].copy()
    per = lambda x: x / t.minutes * 90
    t["dr"], t["ch"], t["th"], t["work"] = per(t.dribbles), per(t.chances), per(t.npxg), per(t.tackles + t.interceptions + t.recoveries)
    t["air"] = per(t.headers_won)
    m = pd.read_csv(ROOT / "data/fotmob_transfers.csv")
    m = m[pd.to_datetime(m.date) >= pd.Timestamp(src.day) - pd.to_timedelta([365 if k == "loan" else JUST_MOVED for k in m.kind], unit="D")]
    t["moved"] = t.index.isin(m.fotmob_id)
    return t.sort_values("tm", ascending=False)


def plays(club: str, know: pd.DataFrame, pos: str) -> tuple[str, dict[str, str], list, list[str]]:
    """How a club plays, from its matches: a sentence to open with, reasons for the tests that fit it, the numbers in both, and two lines for the screen."""
    if name_key(club) not in know.index:
        return "", {}, [], []
    k = know.loc[name_key(club)]
    nice = lambda i: "the most in the league" if i == 1 else f"the {nth(i)} most in the league"
    ball, high, wide = round(float(k.possession)), round(float(k.high_wins), 1), round(float(k.crosses), 1)
    facts = [(k.crosses_place + (0 if pos == "Centre-Forward" else 3), f"{club} find a man with {wide:g} crosses a game, {nice(k.crosses_place)}.", [wide, k.crosses_place], f"{wide:g} good crosses a game"),
             (k.high_wins_place, f"{club} win the ball close to the other goal {high:g} times a game, {nice(k.high_wins_place)}.", [high, k.high_wins_place], f"{high:g} high ball wins a game"),
             (k.possession_place, f"{club} keep the ball {ball} percent of the time, {nice(k.possession_place)}.", [ball, k.possession_place], f"{ball}% of the ball")]
    place, line, nums, tag_ = min(facts, key=lambda f: f[0])
    place_of, why = nums[1], {}
    if k.possession_place <= 6:
        why["dr"] = f"{club} keep the ball {ball} percent of the time, so teams sit deep. He has to go past his man {{n}} times a game."
    if k.high_wins_place <= 6 and "close to" not in line:
        why["work"] = f"{club} win the ball close to the other goal {high:g} times a game. To fit in, he needs {{n}} balls won back."
    if "keep the ball" in line:
        why.pop("dr", None)
    return (line if place <= 6 else ""), why, [*(int(x) if float(x).is_integer() else x for x in nums), ball, high], [tag_, f"{nth(place_of)} in the league"] if place <= 6 else []


def missing(src: Sources, rng) -> list[dict]:
    """What a big club lacks: every candidate in the five leagues goes through six tests until one man is left."""
    out, plain = [], lambda v: f"{v:g}"
    know, won = style(src), set(src.won)
    for pos, (_, job, wing, side) in SPOT.items():
        table_, men = spots(src, pos), candidates(src, pos)
        fronts = [("th", "ch", "work"), ("th", "air", "ch"), ("th", "air", "work")]
        trios = fronts if pos == "Centre-Forward" else [("dr", "ch", "work"), *combinations(("dr", "ch", "th", "work"), 3)][:5]
        for _, n in table_[table_.team.isin(LOOK_AT)].iterrows():
            same = table_[table_.league == n.league]
            own = men[men.club == n.team]
            if ((own.tm >= 90) | own.name.map(name_key).isin(FAMOUS)).any() or n.place <= len(same) / 2 or n.luck <= len(same) / 3 or n.games < 10:                  # only a real problem is a story
                continue
            best = same.sort_values(["each", "games"], ascending=False).iloc[0]
            pool = men[men.club != n.team]
            regular = pool[(pool.minutes >= 750) & (pool.tm >= READY)]
            young = regular[regular.age < 26]
            why = lambda p: "price" if p.tm > TOP_PRICE else "rival" if p.league == n.league and p.club in BIG else "moved" if p.moved else ""
            free = young[[not why(p) for p in young.itertuples()]]
            tries = []
            for keys, lim in ((t, x) for t in trios for x in product(*(ASK[k][2] for k in t))):
                left, counts, steps = young, [len(pool), len(regular), len(young)], []
                for k, v in zip(keys, lim):
                    left = left[left[k] >= v]; counts.append(len(left)); steps.append(left)
                last = left[left.index.isin(free.index)]
                counts.append(len(last))
                if len(last) in (2, 3) and all(a > b for a, b in zip(counts, counts[1:])):
                    ratios = [b / a for a, b in zip(counts[2:], counts[3:])]
                    tries.append((3 - len(last), max(ratios) - min(ratios), trios.index(keys), lim, counts, steps, last))
            if not tries:
                continue
            rank = {k: regular[k].rank(ascending=False, method="min") for k in ASK}
            place_ = lambda keys, last: sorted(last.index, key=lambda i: -sum(rank[k][i] * (3 if k == "th" and pos == "Centre-Forward" else 1) for k in keys))          # the winner is the last one
            # a man who has just won another club's video is no news: then another set of tests, if there is one
            old, crosses = lambda x: name_key(x[6].name[place_(trios[x[2]], x[6])[-1]]) in won, name_key(short(n.team)) in know.index and know.loc[name_key(short(n.team))].crosses_place <= 6
            _, _, trio, lim, counts, steps, last = min(tries, key=lambda x: (old(x), pos == "Centre-Forward" and ("air" in trios[x[2]]) != crosses, *x[:4]))
            keys = trios[trio]
            gone = pd.Series(0, index=pool.index)
            for i, keep in reversed(list(enumerate([regular, young, *steps, last], 1))):
                gone[~pool.index.isin(keep.index)] = i
            order = place_(keys, last)
            w, wid = last.loc[order[-1]], order[-1]
            won.add(name_key(w["name"]))
            top = "th" if pos == "Centre-Forward" else min(keys, key=lambda k: rank[k][wid])          # a striker is there for his chances
            place, value = int(rank[top][wid]), round(float(w[top]), 2 if top == "th" else 1)
            falls = [pool[gone == i].iloc[0] if (gone == i).any() else None for i in range(1, 7)]       # the dearest man each test sends home
            star = max((f for f in falls[2:] if f is not None), key=lambda f: f.tm)
            club, sn = short(n.team), lambda p: surname(p["name"])
            fact, fits, known, seen = plays(club, know, pos)
            deep = name_key(club) in know.index and know.loc[name_key(club)].possession_place <= 6
            asks = []
            for i, (k, v) in enumerate(zip(keys, lim)):
                f = falls[i + 2]
                # said as "create chances": on its own, "create?" is heard as "create, eight" and the take is thrown away
                asks.append(beat(f"t{i + 3}", f"Test {i + 3}. {ASK[k][3].replace('|', ' ').replace('create?', 'create chances?')} {(fits.get(k) or (ASK[k][4][1] if k == 'ch' and 'dr' not in keys or k == 'dr' and not deep or k == 'air' and not crosses else rng.choice(ASK[k][4]))).format(club=club, n=plain(v))}" + (f" Out goes {sn(f)}." if f is not None and f.tm >= 30 else "") + f" {counts[i + 3]} left."))
            f6 = falls[5]
            no = {"price": f"he is worth {money(f6.tm)} euros", "rival": f"{short(f6.club)} won't sell to a rival", "moved": "he only just changed clubs"}[why(f6)]
            bars = [[surname(p.name), round(float(p.tm), 1), why(p)] for p in steps[-1].rename(columns={"name": "who"}).assign(name=lambda d: d.who).itertuples(index=False)][:6]
            got = f"{n.goals} goal{'s' * (n.goals != 1)}" + (f" and {n.assists} assist{'s' * (n.assists != 1)}" if pos != "Centre-Forward" else "")
            theirs = f"{best.goals}" + (f" and {best.assists}" if pos != "Centre-Forward" else "")
            g = src.games[(src.games.team == n.team) & (src.games.started == 1) & src.games.slot.isin(SPOT[pos][0])]
            tried = [[surname(a), int(b)] for a, b in g.player_name.value_counts().head(4).items()]
            goals, weak = int(w.goals), max(keys, key=lambda k: rank[k][wid])
            low = round(float(w[weak]), 2 if weak == "th" else 1)
            risk = f"The worry is goals, because he only has {goals} in the league all season." if goals <= 3 else f"The worry is that he only {ASK[weak][5].format(plain(low))}." if rank[weak][wid] > len(regular) / 3 else f"The worry is the price, because that is a lot of money for {goals} league goals."
            brag = f"the most of all {len(regular)} regulars we looked at" if place == 1 else f"and only {place - 1} of the {len(regular)} regulars we looked at do{'es' * (place == 2)} better"
            second = min((k for k in keys if k != top), key=lambda k: rank[k][wid])
            also = plain(round(float(w[second]), 2 if second == "th" else 1))
            shines = f"He {ASK[top][5].format(plain(value))}, {brag}." if place <= 4 else f"He {ASK[top][5].format(plain(value))}, and he also {ASK[second][5].format(also)}."
            hooks = [f"{club} need a {job}. So we put {counts[0]} of them through 6 tests, and even {star['name']} didn't make it.",
                     f"Who fixes {club}'s {'attack' if side == 'front' else wing}? We started with {counts[0]} {job}s, so expect to lose some big names. Even {star['name']} goes home.",
                     f"{club} need a {job}, and there are {counts[0]} to pick from. So who gets the job? Spoiler, it isn't {star['name']}."]
            who = f"the men who started {'up front' if side == 'front' else 'on the ' + side}"
            beats = [beat("hook", rng.choice(hooks)),
                     beat("need", f"{fact} But in {n.games} league games, {who} have {got}. {short(best.team)}'s have {theirs}." if fact else f"In {n.games} league games, {who} for {club} have {got}. {short(best.team)}'s have {theirs}."),
                     beat("t1", f"Test 1. Is he ready? " + rng.choice([f"He needs 750 league minutes this season and a price of at least {READY} million, and that leaves just {counts[1]}.", f"Anyone under 750 league minutes goes home, and so does anyone worth less than {READY} million. That leaves {counts[1]}."])),
                     beat("t2", f"Test 2. Is he under 26? " + rng.choice([f"{club} want the next ten years, not the last two.", "A big signing should still be getting better.", "This one hurts, because plenty of good players go here."]) + f" {counts[2]} left."), *asks,
                     beat("t6", f"Test 6. Can they get him? {sn(f6)} passed everything, but {no}. So {counts[6]} are left."),
                     beat("final", ", ".join(pool.name[i] for i in order[:-1]) + ", and our winner."),
                     beat("win", f"{w['name']}, of {short(w.club)}. {shines} And he is worth {money(w.tm)}."),
                     beat("risk", risk), cta(rng.choice(["So, would you sign him? Run your own search for free.", "Would you sign him, or keep looking? Run your own search for free."]))]
            beaten = [i for i in pool[pool.name == star["name"]].index if i in regular.index and pool[top][i] < value]          # the famous man, if the winner beats him here
            versus = [wid, *beaten, *order[-2::-1]][:3]
            data = {"club": club, "slot": job, "side": side, "counts": counts, "men": [{"n": surname(p.who), "c": p.club, "out": int(gone[i]), "tm": round(float(p.tm), 1), "age": round(float(p.age), 2)} for i, p in zip(pool.index, pool.rename(columns={"name": "who"}).itertuples(index=False))],
                    "star": pool.index.get_loc(star.name), "byes": [None if f is None or f.tm < 30 else int(pool.index.get_loc(f.name)) for f in falls],
                    "tests": [{"q": ["Is he", "ready?"], "rule": f"750+ minutes, worth €{READY}M+", "show": "play"}, {"q": ["Is he", "under 26?"], "rule": "25 or younger", "show": "age"},
                              *({"q": ASK[k][3].split("|"), "rule": ASK[k][1].format(plain(v)), "show": k} for k, v in zip(keys, lim)), {"q": ["Can they", "get him?"], "rule": "", "show": "pay"}],
                    "need": [got.replace(" and ", ", "), f"in {n.games} games"], "fact": seen, "tried": tried, "bars": bars, "cap": TOP_PRICE,
                    "finalists": [{"name": pool.name[i], "club": pool.club[i], "age": int(pool.age[i]), "tm": round(float(pool.tm[i]), 1)} for i in order],
                    "versus": {"label": ASK[top][0], "rows": [[surname(pool.name[i]), round(float(pool[top][i]), 2 if top == "th" else 1)] for i in dict.fromkeys(versus)]},
                    "number": src.shirt(wid), "risk": [str(goals), "league goals all season"] if goals <= 3 or rank[weak][wid] <= len(regular) / 3 else [plain(low), ASK[weak][0].split(",")[0].lower() + " a game"]}
            nums = numbers(*known, *counts, *range(1, 7), 750, 26, READY, *(plain(v) for v in lim), int(n.games), int(n.goals), int(n.assists), int(best.goals), int(best.assists), plain(value), plain(low), also, goals, len(regular), place - 1, money(f6.tm).split()[0], money(w.tm).split()[0])
            s = story("missing", f"{name_key(n.team)}:{name_key(job)}", [w["name"], club], f"{club} need a {job}: {counts[0]} players, 6 tests, 1 left", beats, data, nums,
                      f"{counts[0]} {job}s. 6 tests. Only 1 is left for {club}, and it isn't {star['name']}.\n\nWould you sign the winner, or did we throw out the right man too early?\n\nValues from Transfermarkt.",
                      [club, job, "transfernews"], 170 + 40 * (n.place / len(same)) + 10 * (n.worth <= 2))
            s["names"] = sorted(set(s["names"]) | {x for f in falls if f is not None for x in f["name"].split()})
            out.append(s)
    return out


# ---------- who is to blame ----------
nth = lambda n: f"{n}{'th' if 10 < n % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"
GUILTY = 3          # goals lost against an ordinary team of the league from which a part of the team is guilty


def style(src: Sources) -> pd.DataFrame:
    """How each club plays: possession and high ball wins a game, with its place in the league. Index: name_key of the club's short name."""
    f = ROOT / f"data/fotmob_styles_{src.tag}.csv"
    t = pd.read_csv(f)
    t = t[t.league.isin(LEAGUES.values())].copy()
    for c in ("possession", "high_wins", "crosses"):
        t[f"{c}_place"] = t.groupby("league")[c].rank(ascending=False, method="min").astype(int)
    t.index = [name_key(short(x)) for x in t.team]
    return t


def sides(g: pd.DataFrame) -> pd.DataFrame:
    """team_id -> what one league's clubs did for and against: goals, shots and the worth of the chances."""
    m = g.groupby(["match_id", "team_id"]).agg(xg=("xg", "sum"), shots=("shots", "sum")).reset_index()
    o = m.merge(m, on="match_id"); o = o[o.team_id_x != o.team_id_y].groupby("team_id_x").agg(xga=("xg_y", "sum"), faced=("shots_y", "sum"))
    t = g.groupby("team_id").agg(team=("team", "last"), games=("match_id", "nunique"), goals=("goals", "sum"), shots=("shots", "sum"), xg=("xg", "sum"), conceded=("conceded", "sum"), xgot=("xgot_faced", "sum")).join(o)
    t["create"] = (t.xg / t.games).mean() * t.games - t.xg          # goals each part cost, next to an ordinary team
    t["finish"] = t.xg - t.goals
    t["defend"] = t.xga - (t.xga / t.games).mean() * t.games
    t["keep"] = t.conceded - t.xgot
    t["ordinary"] = (t.xga / t.games).mean() * t.games
    t["each"] = t.xga / t.faced
    t["place"] = ((t.xg - t.xga) / t.games).rank(ascending=False, method="min").astype(int)
    return t


def blame(src: Sources, rng) -> list[dict]:
    """A big club is doing badly: four suspects, and the numbers clear some of them."""
    out, know = [], style(src)
    for comp, lg in LEAGUES.items():
        g = src.games[src.games.league == lg]
        t = sides(g)
        if not t.team.isin(LOOK_AT).any():
            continue
        done, names, real = src.results(comp)
        late = [r for r in done if r[0] not in set(g.match_id)]                      # last night's matches: per game they hardly move the league, but the club itself has to be complete
        if len(late) > .03 * len(done):
            continue
        for tid, c in t[t.team.isin(LOOK_AT)].iterrows():
            if any(tid in r[1:3] for r in late):
                continue
            pos = real.get(names.get(int(tid)), (0, 0))[0]
            if pos < (7 if c.team in BIG else 10) or c.games < 10 or name_key(short(c.team)) not in know.index:
                continue
            club, n, k = short(c.team), len(t), know.loc[name_key(short(c.team))]
            cost = {x: float(c[x]) for x in ("create", "finish", "defend", "keep")}
            bad = [x for x in cost if cost[x] >= GUILTY]
            if not 1 <= len(bad) <= 3:
                continue
            say = lambda x: "Guilty." if x in bad else "Cleared."
            per = lambda col: (t[col] / t.games)
            most = lambda i: "the most in the league" if i == 1 else f"the {nth(i)} most in the league"
            shots, sp = round(float(c.shots / c.games)), int(per("shots").rank(ascending=False, method="min")[tid])
            faced, fp = round(float(c.faced / c.games)), int(per("faced").rank(method="min")[tid])
            qp = int(t.each.rank(ascending=False, method="min")[tid])
            own = g[(g.team_id == tid)].groupby("player_name").agg(goals=("goals", "sum"), xg=("xg", "sum"))
            own["gap"] = own.xg - own.goals
            w = own.sort_values("gap").iloc[-1]; wx, wg = round(float(w.xg), 1), int(w.goals)
            goalies = g[(g.team_id == tid) & g.xgot_faced.notna() & (g.saves.notna())].groupby("player_name").minutes.sum()
            one = len(goalies) and goalies.max() >= .9 * goalies.sum()
            he = "he" if one else "they"
            xg, goals, xga, plain, xgot, let = round(float(c.xg)), int(c.goals), round(float(c.xga)), round(float(c.ordinary)), round(float(c.xgot)), int(c.conceded)
            ball = round(float(k.possession))
            creators = f"{club} have the ball {ball} percent of the time and take {shots} shots a game, {most(sp)}."
            if "create" in bad:
                creators += f" But those shots are not worth much."if sp <= n / 2 else ""
            if "defend" in bad and qp <= 3 and fp <= n / 2:
                back = f"They only face {faced} shots a game, fewer than most teams. But " + ("each one is a better chance than any other team gives away." if qp == 1 else f"the chances are far too good, {most(qp).replace('most', 'best')} for the other side.")
            else:
                back = f"They gave away chances worth {xga} goals, and an ordinary team here gives away {plain}."
            keeper = f"The shots {he} had to stop were worth {xgot} goals, and {he} let in {let}." + ("" if "keep" in bad else " That's better than it should be." if xgot - let >= 2 else " That's about normal.")
            charge = {"create": "too few good chances cost {}", "finish": "missed chances cost {}", "defend": "the defence cost {}", "keep": "the goalkeeping cost {}"}
            order = sorted(bad, key=lambda x: -cost[x])
            parts = [charge[x].format(f"{round(cost[x])} goals" if i == 0 else round(cost[x])) for i, x in enumerate(order)]
            verdict = "So here's the verdict. Next to an ordinary team, " + (", ".join(parts[:-1]) + ", and " if len(parts) > 1 else "") + parts[-1] + "."
            rank = int(c.place)
            twist = (f"Rank the league by chances instead of goals, and {club} drop to {nth(rank)}. So it could be worse." if rank >= pos + 3 else f"Rank the league by chances instead of goals, and {club} are still only {nth(rank)}. So don't call it bad luck.")
            free = 4 - len(bad)
            robbed = rank <= pos - 3                                                 # the surprise opens the video, and the line-up explains it
            if robbed:
                twist = f"And that's how a team with the {nth(rank)} best chances ends up {nth(pos)}."
            beats = [beat("hook", f"{club} are {nth(pos)}, but on chances they should be {nth(rank)}. So who broke them? We have 4 suspects, and the numbers clear {free} of them." if robbed else
                          f"{club} are {nth(pos)} after {int(c.games)} games. So who broke them? We have 4 suspects, and the numbers clear {free} of them."),
                     beat("s1", f"Suspect 1, the creators. {creators} {say('create')}"),
                     beat("s2", f"Suspect 2, the finishers. Those chances were worth {xg} goals, and they put away {goals}." + (f" {surname(w.name)} alone had chances worth {wx} goals, and scored {wg or 'none'}." if "finish" in bad else "") + f" {say('finish')}"),
                     beat("s3", f"Suspect 3, the defence. {back} {say('defend')}"),
                     beat("s4", f"Suspect 4, the {'keeper' if one else 'keepers'}. {keeper} {say('keep')}"),
                     beat("verdict", verdict), beat("twist", twist), cta("Who would you blame? Check your own club for free.")]
            strip = lambda q: {"rows": [round(float(v), 3) for v in q.sort_values(ascending=False)], "at": int(q.rank(ascending=False, method="first")[tid]) - 1}
            data = {"club": club, "side": c.team, "pos": pos, "games": int(c.games), "size": n, "guilty": [x in bad for x in cost], "cost": [round(v) for v in cost.values()], "rank": rank, "ball": ball,
                    "shots": shots, "take": strip(per("shots")), "faced": faced, "danger": strip(t.each if qp <= 3 else per("xga")), "dangerLabel": "How good each chance against them is" if qp <= 3 else "Worth of the chances they give away",
                    "xg": xg, "goals": goals, "worst": [surname(w.name), wx, wg] if "finish" in bad else None, "xga": xga, "ordinary": plain, "xgot": xgot, "let": let}
            nums = numbers(1, 2, 3, 4, free, pos, int(c.games), ball, shots, sp, faced, qp, xg, goals, wx, wg, xga, plain, xgot, let, rank, *(round(cost[x]) for x in bad))
            out.append(story("blame", f"{name_key(c.team)}", [club], f"Who broke {club}? 4 suspects, {free} cleared", beats, data, nums,
                             f"{club} are {nth(pos)}. We put 4 suspects in a line-up and let the numbers decide.\n\nWho would you blame: the attack, the defence or someone else?",
                             [club, lg.replace(" ", ""), "tactics"], 150 + 5 * pos + 15 * (rank <= pos - 3)))
    return out


# ---------- the rest of the season ----------
FANS = {"Real Madrid": 1.2, "Barcelona": 1.2, "Manchester United": 1.2, "Liverpool": 1.2, "Arsenal": 1.15, "Chelsea": 1.1, "Manchester City": 1.1, "Bayern München": 1.05, "Paris Saint-Germain": 1.05, "Tottenham Hotspur": .75, "Juventus": .8, "Milan": .75, "Internazionale": .75}      # Sujal, 30 Dec 2026: clubs with more fans do better (Liverpool 3,808 views, 11 shares; Spurs 1,515 and none)
FEW_FANS = .5
SEASONS = 10_000


def rest_of(g: pd.DataFrame, done: list[tuple], left: list[tuple], points: dict[int, int], seed: int, runs: int = SEASONS):
    """Plays the matches that are left `runs` times. Each club scores as well as its chances and goals so far say, pulled towards the league's middle, a bit better at home, and
    every run draws how good each club really is a little differently. Returns club ids, places (runs x clubs), points (runs x clubs) and results (runs x matches: 1 home win, 0 draw, -1 away win)."""
    rnd, ids = np.random.default_rng(seed), sorted(points)
    at = {c: i for i, c in enumerate(ids)}
    made, let, n, diff, scored = (np.zeros(len(ids)) for _ in range(5))
    xg = g.groupby(["match_id", "team_id"]).xg.sum()
    home = away = 0
    for m, h, a, x, y in done:
        i, j = at[h], at[a]
        p, q = .65 * xg.get((m, h), x) + .35 * x, .65 * xg.get((m, a), y) + .35 * y          # chances say more about the matches to come than goals do
        made[i] += p; let[i] += q; made[j] += q; let[j] += p; n[i] += 1; n[j] += 1
        diff[i] += x - y; diff[j] += y - x; scored[i] += x; scored[j] += y; home += x; away += y
    mean, k = made.sum() / n.sum(), 5
    att, dfn, edge = (made + k * mean) / (n + k) / mean, (let + k * mean) / (n + k) / mean, (home / max(away, 1)) ** .5
    att, dfn = (np.exp(np.log(v) + rnd.normal(0, .13, (runs, len(ids)))) for v in (att, dfn))
    pts, gd, gf = (np.tile(np.array(v, float), (runs, 1)) for v in ([points[c] for c in ids], diff, scored))
    out = np.zeros((runs, len(left)), int)
    for k, (h, a) in enumerate(left):
        i, j = at[h], at[a]
        x, y = rnd.poisson(mean * edge * att[:, i] * dfn[:, j]), rnd.poisson(mean / edge * att[:, j] * dfn[:, i])
        out[:, k] = np.sign(x - y)
        pts[:, i] += np.where(x > y, 3, x == y); pts[:, j] += np.where(y > x, 3, x == y)
        gd[:, i] += x - y; gd[:, j] += y - x; gf[:, i] += x; gf[:, j] += y
    order = np.argsort(-(pts * 1e6 + gd * 1e3 + gf + rnd.random(pts.shape) * .5), axis=1)
    place = np.empty_like(order); np.put_along_axis(place, order, np.arange(1, len(ids) + 1)[None, :], axis=1)
    return ids, place, pts.astype(int), out


MONTHS = "January February March April May June July August September October November December".split()


def rest(src: Sources, rng) -> list[dict]:
    """The rest of a big club's season, played ten thousand times. What the clubs' chances say, never what will happen."""
    out = []
    for comp, lg in LEAGUES.items():
        g = src.games[src.games.league == lg].assign(team_id=lambda d: d.team_id.astype(int))
        done, names, real = src.results(comp)
        left = src.left(comp)
        points = {c: real[n][1] for c, n in names.items() if n in real}
        if len(done) < 80 or len(left) < 40 or len(points) != len(real) or len([r for r in done if r[0] not in set(g.match_id)]) > .03 * len(done):
            continue
        ids, place, pts, res = rest_of(g, done, [r[:2] for r in left], points, src.day.toordinal())
        n = len(ids)
        for i, c in enumerate(ids):
            team = names[c]
            now = real[team][0]
            if FANS.get(team, 0) < 1 and team not in LOOK_AT:
                continue
            if any(c in m[:2] and date.fromisoformat(m[2]) <= src.day + timedelta(days=1) for m in left):      # they play before most people see the video, and then every number is old
                continue
            hit = {"down": place[:, i] > n - 3, "title": place[:, i] == 1, "four": place[:, i] <= 4}
            share = {k: v.mean() for k, v in hit.items()}
            goal = "down" if share["down"] >= .03 and n == 20 else "title" if .05 <= share["title"] <= .95 else "four" if .05 <= share["four"] <= .95 else None
            if not goal:
                continue
            won, club, of = hit[goal], short(team), round(100 * share[goal])
            count = np.bincount(place[:, i], minlength=n + 1)[1:]
            often = int(count.argmax()) + 1
            usual = [p for p in range(1, n + 1) if count[p - 1] >= .002 * SEASONS]                    # a place seen in fewer than 20 seasons is a freak
            best, worst = min(usual), max(usual)
            typical = int(np.median(pts[:, i]))
            mine = [(k, h == c, a if h == c else h, d) for k, (h, a, d) in enumerate(left) if c in (h, a)]

            def swing(k, home):                                                       # how much one match changes the answer
                w, l = res[:, k] == (1 if home else -1), res[:, k] == (-1 if home else 1)
                return won[w].mean(), won[l].mean()
            k, home, foe, when = max(mine, key=lambda m: abs(np.subtract(*swing(m[0], m[1]))))
            win, lose = (round(100 * x) for x in swing(k, home))
            what = {"down": "go down", "title": "win the league", "four": "finish in the top four"}[goal]
            does = {"down": "They go down", "title": "They win the league", "four": "They finish in the top four"}[goal]
            fear = {"down": f"Can {club} really go down?", "title": f"Are {club} really winning the league?" if now == 1 else f"Can {club} still win the league?", "four": f"Will {club} make the top four?"}[goal]
            answer = f"{does} in {of} out of every 100."
            thin = {"down": of < 15, "title": of < 15, "four": of < 15}[goal]
            turn = {"down": "So it's a small chance, and it's still a real one." if thin else "That is not a joke any more.", "title": "So the door is still open, just." if thin else f"And remember, that's a team in {nth(now)}." if now > 2 and of >= 30 else "So nobody should be booking a parade yet." if of < 70 else "It's theirs to lose.",
                    "four": "So they need a big run, and soon." if thin else "So every point matters from here." if of < 70 else "It would take a real collapse to miss it."}[goal]
            d = date.fromisoformat(when)
            beats = [beat("hook", f"{fear} They're {nth(now)} right now, so we played the rest of their season 10,000 times."),
                     beat("how", "In some of them, everything goes right. In others, it all falls apart."),
                     beat("best", f"In a dream season, {club} finish {nth(best)}. In a nightmare, they finish {nth(worst)}."),
                     beat("often", f"Most of the time they land {nth(often)}, and a normal season ends on {typical} points."),
                     beat("key", f"Now, one of the biggest matches they have left. {short(names[foe])}, {'at home' if home else 'away'}, in {MONTHS[d.month - 1]}. If they win it, {club} {what} in {win} out of 100. If they lose it, that becomes {lose}."),
                     beat("answer", f"So here's the answer. {answer} {turn}"),
                     cta("So, what do you think happens? Look at your own club for free.")]
            data = {"club": club, "side": team, "league": LEAGUE.get(lg, lg), "now": now, "size": n, "matches": len(left), "goal": goal, "of": of, "best": best, "worst": worst, "often": often, "points": typical, "share": [round(float(x) / SEASONS, 4) for x in count],
                    "games": [[short(names[f]), "home" if h else "away"] for _, h, f, _ in mine], "key": {"foe": short(names[foe]), "home": bool(home), "month": MONTHS[d.month - 1], "win": win, "lose": lose}}
            strength = 175 if goal == "down" else 150 + 40 * (1 - abs(of - 50) / 50)
            out.append(story("rest", f"{name_key(team)}:{goal}:{src.day:%Y-%m}", [club], f"We played {club}'s season 10,000 times", beats, data, numbers("10.000", 100, 10, now, len(left), best, worst, often, typical, of, win, lose),
                             f"We played the rest of {club}'s season 10,000 times. How often do they {what}?\n\nIt's a simulation from every team's chances and goals so far, not a promise. We tested it on the last three seasons first.\n\nWhat's your prediction?",
                             [club, lg.replace(" ", ""), "whatif"], strength))
    return out


FORMATS = {"towers": towers, "settle": settle, "ranking": ranking, "twin": twin, "guess": guess, "higher": higher, "erase": erase, "shots": shots, "lie": lie, "missing": missing, "blame": blame, "rest": rest}


# ---------- checks and choice ----------
WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}


def check(s: dict) -> list[str]:
    """What is wrong with a script. Empty means every number it says is one the data gave us."""
    bad, allowed = [], set(s["numbers"])
    for b in s["beats"]:
        for n in re.findall(r"\d+(?:[.,]\d+)?", HAS_NUMBER.sub("", b["text"])):
            if n.replace(",", ".") not in allowed:
                bad.append(f"{b['id']}: {n} is not in the data")
    text = " ".join(b["text"] for b in s["beats"])
    if LINK not in text:
        bad.append("does not say where the app is")
    if re.search(r"\b(bet on|odds|nan|None)\b", text):
        bad.append("words that should not be there")
    if not 45 <= len(text.split()) <= {"missing": 290, "blame": 230, "rest": 190}.get(s["format"], 150):
        bad.append(f"{len(text.split())} words")
    return bad


def buzz(src: Sources, watch: list[str]) -> dict[str, float]:
    """How much a player is talked about today: headlines on StatTrick's news page and titles that do well on similar channels."""
    heat: dict[str, float] = {}
    try:
        for it in src.api("/news")["items"]:
            for p in it.get("players") or []:
                heat[name_key(p)] = heat.get(name_key(p), 0) + 1
    except Exception as e:                                                       # noqa: BLE001  the order is a nicety
        log.warning("no news today: %s", e)
    for title, times in watch_titles(src, watch):
        t = f" {name_key(title)} "
        for p in src.players.values():
            if len(k := name_key(surname(p["name"]))) > 4 and f" {k} " in t:
                heat[name_key(p["name"])] = heat.get(name_key(p["name"]), 0) + min(times, 4)
    return heat


def watch_titles(src: Sources, channels: list[str]):
    """(title, views compared with that channel's usual) for the last week, from YouTube's public feeds."""
    out = []
    for c in channels:
        try:
            x = src.http.get(f"https://www.youtube.com/feeds/videos.xml?channel_id={c}", timeout=30).text
            rows = [(m[1], m[2], int(m[3])) for m in re.finditer(r"<entry>.*?<title>(.*?)</title>.*?<published>(.*?)</published>.*?views=\"(\d+)\".*?</entry>", x, re.S)]
            usual = sorted(r[2] for r in rows)[len(rows) // 2] or 1
            week = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
            out += [(t, v / usual) for t, d, v in rows if d > week and v > usual]
        except Exception as e:                                                   # noqa: BLE001
            log.warning("channel %s: %s", c, e)
    return out


def results(done: list[dict]) -> dict[str, float]:
    """Format -> how its videos did against our average (1 = average), pulled towards 1 while there are few."""
    seen = [(d["format"], d["views"]) for d in done if d.get("views") is not None]
    if len(seen) < 6:
        return {}
    mean = sum(v for _, v in seen) / len(seen) or 1
    fmt: dict[str, list] = {}
    for f, v in seen:
        fmt.setdefault(f, []).append(min(v / mean, 4))
    return {f: (sum(v) + 4) / (len(v) + 4) for f, v in fmt.items()}


def crowd(s: dict) -> float:
    """Bigger clubs have more fans to show a video to. 1 for a story that is not about a club."""
    club = s["data"].get("side") if s["format"] in ("blame", "erase", "rest") else s["data"].get("club") if s["format"] == "missing" else None
    return next((v for k, v in FANS.items() if club in (k, short(k))), FEW_FANS) if club else 1.0


def winners(src: Sources, done: list[dict]) -> set[str]:
    """Who won a "missing piece" video in the last weeks: the same man is not every club's answer."""
    return {name_key(d["players"][0]) for d in done if d["format"] == "missing" and d["day"] > (src.day - timedelta(days=45)).isoformat()}


def choose(src: Sources, stories: list[dict], done: list[dict], heat: dict[str, float], rng) -> tuple[list[dict], list[dict]]:
    """The day's stories in as many formats as there are, then the runners-up as suggestions."""
    won = winners(src, done)
    again = (src.day - timedelta(days=45)).isoformat()                               # a rivalry can come back once the numbers have moved
    used = {d["key"] for d in done if d["format"] != "settle" or d["day"] > again}
    resting = lambda days: {name_key(p) for d in done if d["day"] > (src.day - timedelta(days=days)).isoformat() for p in d["players"]}
    tired, rivals_tired = resting(REST_DAYS), resting(2)                             # the big debates share a few stars, so those rest for a day only
    yesterday = {d["format"] for d in done if d["day"] == (src.day - timedelta(days=1)).isoformat()}
    works = results(done)
    good = []
    for s in stories:
        if s["key"] in used or s["format"] == "missing" and name_key(s["players"][0]) in won or {name_key(p) for p in s["players"]} & (rivals_tired if s["format"] == "settle" else tired) or (s["format"] in SEASON_FORMATS and not src.fresh):
            continue
        if bad := check(s):
            log.warning("%s left out: %s", s["key"], "; ".join(bad))
            continue
        hot = 0 if s["format"] == "guess" else max((heat.get(name_key(p), 0) for p in s["players"]), default=0)       # a name in the news would give the game away
        big = crowd(s)
        s["score"] = round(big * (s["strength"] + 5 * min(hot, 5) + 10 * (s["format"] != "settle" and any(name_key(p) in FAMOUS for p in s["players"]))) * works.get(s["format"], 1) * (.85 if s["format"] in yesterday else 1) * rng.uniform(.94, 1.06), 1)
        s["why"] = ", ".join(filter(None, [f"in the news ({hot:.0f})" if hot else "", f"this format does {works[s['format']]:.1f}x our average" if s["format"] in works else ""])) or "strong numbers"
        good.append(s)
    good.sort(key=lambda s: -s["score"])
    picks, names = [], set()
    proven = max((f for f in works if works[f] > 1 and any(s["format"] == f for s in good)), key=works.get, default=None)
    for need in [s for s in good if s["format"] == "missing"][:1]:                 # Sujal, 31 Dec 2026: what a club needs goes first, because people watch it three times as long as anything else
        picks.append(need); names |= {name_key(p) for p in need["players"]}
    if proven and proven != "missing" and (best := next((s for s in good if s["format"] == proven and not {name_key(p) for p in s["players"]} & names), None)):        # the format people watch most always has a place, however strong the day's other stories are
        picks.append(best); names |= {name_key(p) for p in best["players"]}
    for each in (1, 2, 3):                               # a format comes again only on a day with too few stories
        for s in good:
            who = {name_key(p) for p in s["players"]}
            kinds = [p["format"] for p in picks]
            full = each == 1 and s["format"] in UNCOMMON and any(k in UNCOMMON for k in kinds)        # one a day, so the other formats keep their place
            if len(picks) < PER_DAY + SPARE and kinds.count(s["format"]) < each and not full and not who & names:
                picks.append(s); names |= who
    if picks[1:] and picks[0]["format"] != "missing" and proven and picks[1]["score"] > picks[0]["score"]:
        picks[:2] = picks[1::-1]                         # YouTube takes the first one, so the day's strongest story keeps that place
    rest, seen = [], {p["key"] for p in picks}
    for s in good:
        if s["key"] not in seen and [r["format"] for r in rest].count(s["format"]) < 1:
            rest.append(s)
    return picks, rest[:4]


def room(done: list[dict], day: date) -> int:
    """How many videos the day still takes on Instagram. One scheduled by hand goes first and counts."""
    return max(0, PER_DAY - sum(e.get("at", {}).get("instagram", "")[:10] == day.isoformat() for e in done))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    a = argparse.ArgumentParser(); a.add_argument("--day", default=date.today().isoformat()); a.add_argument("--out", required=True); a.add_argument("--log")
    a = a.parse_args()
    day, rng = date.fromisoformat(a.day), random.Random(a.day)
    done = json.loads(Path(a.log).read_text()) if a.log and Path(a.log).exists() else []
    src, stories, notes = Sources(day), [], []
    src.won = winners(src, done)
    for name, make in FORMATS.items():
        try:
            got = make(src, rng); stories += got; log.info("%s: %d stories", name, len(got))
        except Exception as e:                                                   # noqa: BLE001  one broken source must not cost the day
            log.warning("%s: %s: %s", name, type(e).__name__, e); notes.append(f"{name} found nothing: {type(e).__name__}")
    watch = json.loads((Path(__file__).parent / "watch.json").read_text())
    picks, ideas = choose(src, stories, done, buzz(src, list(watch.values())), rng)
    left = room(done, day)
    if left < PER_DAY:
        notes.append(f"{PER_DAY - left} made by hand already on Instagram today, so {left} automatic")
        keep = left + SPARE if left else 0
        picks, ideas = picks[:keep], (picks[keep:] + ideas)[:4]
    if not src.fresh:
        notes.append("season stats were not fresh, so only prices and games were used")
    if not src.prices:
        notes.append("no Transfermarkt prices in data/, so no twin, guess or higher-or-lower video")
    for i, p in enumerate(picks):
        p["id"] = f"{a.day}-{i + 1}-{p['format']}"
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"day": a.day, "videos": picks, "ideas": [{k: s[k] for k in ("format", "title", "players", "why", "score")} for s in ideas], "notes": notes}, ensure_ascii=False, indent=1))
    for p in picks:
        log.info("%s  %s  %s (%s)", p["id"], p["score"], p["title"], p["why"])


if __name__ == "__main__":
    main()
