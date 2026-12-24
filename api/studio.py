"""Chart Studio: turn a typed request ("compare Yamal and Saka on xA and carries") into a chart.

parse() reads the text with a rule-based parser first: player names are matched against the
database (accent- and case-insensitive, surnames too), stats against a list of aliases, the
chart type against keywords. Only when that finds no player and a Gemini key is set does it ask
the model, and then only for names and column ids, which are validated the same way. The model
never sees or produces numbers: every value on the chart comes from the database (data(), top()).

A name is never guessed silently. An exact full or known-as name is taken; a shared surname goes to
the famous player only when clearly more valuable than the rest, with a note; a misspelt or
ambiguous one comes back as `suggestions` for the visitor to pick from.
"""
from __future__ import annotations

import re
from difflib import get_close_matches

import pandas as pd

from api import llm
from api.news import OTHER_SPORT, SOCCER
from api.services import GK_RANKED, KEEPER_STATS, _name_linker, _num, clubs_now, comparable, radar_metrics, season_rollup, stat_percentile
from api.store import DETAIL_MIN, DETAILED_STATS, DataStore, profile_seasons, search_key, to_records

CHART_TYPES = ["radar", "bar", "scatter", "percentile", "line", "pizza", "swarm", "butterfly", "value"]      # plus "top", which has no players
MAX_PLAYERS = 4
MAX_STATS = 15
CLEARLY_BIGGER = {"full": 2.0, "last": 2.0, "first": 4.0}      # "Bellingham" is Jude: worth this many times the next one; "Bruno" is nobody
TOP_DETAIL_MINUTES = 900       # a leaderboard finds the flukes, so it asks for ten full games

# "All recorded stats", in the order the pizza and butterfly group them. Keepers get their own list:
# attacking stats are zero for nearly all of them, and a zero would rank as a high percentile.
OUTFIELD_STATS = ["gls_per90", "xg_per90", "sh_per90", "sot_per90", "ast_per90", "xag_per90", "prgp_per90", "prgc_per90",
                  "tkl_per90", "int_per90", "blk_per90", "clr_per90", "aer_won_per90"]

# words people type -> column. Longest aliases are tried first ("xg chain" before "xg").
STAT_ALIASES = {
    "gls_per90": ["goals", "goal", "scoring", "scorer", "scorers", "goalscorers", "goalscorer", "scored", "golden boot", "finishers", "finisher"],
    "ast_per90": ["assists", "assist"],
    "xg_per90": ["xg", "expected goals"],
    "xag_per90": ["xa", "xag", "expected assists", "chance creation", "chances created", "key passes", "creativity", "creators", "playmaking"],
    "sh_per90": ["shots", "shooting", "shot volume"],
    "sot_per90": ["shots on target", "on target"],
    "prgc_per90": ["forward runs", "carries", "progressive carries", "carrying", "dribbles", "dribbling", "dribblers", "dribbler", "ball carrying", "ball carriers"],
    "prgp_per90": ["forward passes", "progressive passes", "passes", "passing", "passers", "passer", "progression"],
    "tkl_per90": ["tackles", "tackling", "tacklers", "tackler"],
    "int_per90": ["interceptions", "interception"],
    "clr_per90": ["clearances", "clearance"],
    "blk_per90": ["blocks", "blocking", "shots blocked"],
    "aer_won_per90": ["headers won", "aerials", "aerial duels", "headers", "aerial"],
    "saves_per90": ["saves", "shot stopping"],
    "psxg_net_per90": ["psxg", "goals prevented"],
    "actual_value_m": ["market value", "value", "valuable", "price", "transfermarkt", "worth", "expensive", "cost"],
    "predicted_value_m": ["model value", "performance value", "fair value"],
    "age_clean": ["age"],
    "min": ["minutes"],
}
# checked in this order: the more specific request wins
CHART_WORDS = {
    "swarm": ["swarm", "beeswarm", "distribution", "where does", "where do", "rank among", "compared to other", "spread"],
    "butterfly": ["head to head", "head-to-head", "h2h", "butterfly", "mirror"],
    "pizza": ["pizza", "wheel", "strengths"],
    "line": ["over time", "seasons", "season by season", "trend", "career", "history", "per season", "by season", "each season",
             "every season", "over the years"],
    "scatter": ["scatter", "plot", "vs", "against", "versus"],
    "percentile": ["percentile", "percentiles", "how good", "how well"],
    "radar": ["radar", "spider", "profile"],
    "bar": ["bar", "bars", "side by side"],
}
VERSUS = ("vs", "against", "versus")          # between two players these mean "compare", not "scatter"
TOP_WORDS = re.compile(r"\b(top|best|most|highest|leading|leaders?|leaderboard|ranking|(goal)?scorers?|who (has|is|scored|leads?|made|won))\b")
SEASON_WORDS = re.compile(r"\b(this (season|year)|(goal)?scorers?|scored|golden boot|most (goals|assists)|so far|right now|currently)\b")

STOP = set("""the and with for on of in compare compared vs versus show me my a an chart charts graph this that season seasons per 90 between how
 does do did plot player players where rank ranking his her their them they against other best worst ever most top who whos better than strikers
 wingers midfielders defenders keepers is are was has have had much many give want see can you could please make draw get find create build what
 which when why list table stats stat statistics data numbers number over under last past years year months since from to by at all time total
 every each more less highest lowest good great bad well big real right left now currently so far leads lead leader leaders leading leaderboard
 across among about like its it be we i he she football soccer league leagues europe european world club team teams young youngest old oldest
 aged age years olds plus or not no yes performance analysis analyse overview report card recent form game games match matches minutes video
 nice cool hey hi both just only side also still today change changed
 since dropped rise risen fall fallen""".split())
# chart and stat words are never surnames ("pizza" is one letter from "Piazza")
STOP |= {w for words in (*CHART_WORDS.values(), *STAT_ALIASES.values()) for phrase in words for w in search_key(phrase).split()}

# Asked for often, never recorded here: say so instead of drawing something else in silence.
MISSING_STATS = ["yellow cards", "yellow card", "red cards", "red card", "bookings", "cards", "pass accuracy", "pass completion", "possession",
                 "clean sheets", "clean sheet", "touches", "highest paid", "best paid", "top paid", "distance covered", "distance", "top speed", "sprints", "fouls", "offsides", "corners",
                 "big chances", "penalties", "free kicks", "duels won", "duels", "crosses", "long balls", "motm", "trophies", "wages", "salary",
                 "match rating", "ratings", "rating", "heatmap", "heat map", "shot map", "nutmegs", "own goals"]
# Famous enough to be typed, and not in a top-five league, so a near match would be the wrong person.
ELSEWHERE = ["lionel messi", "leo messi", "messi", "cristiano ronaldo", "ronaldo", "cr7", "neymar", "benzema", "luis suarez", "kante", "sadio mane",
             "ronaldinho", "maradona", "pele", "zidane", "iniesta", "xavi", "henry", "ibrahimovic", "zlatan", "hazard", "thiago silva",
             "sergio ramos", "osimhen", "victor osimhen", "son", "heung min son", "son heung min", "kroos", "toni kroos", "modric"]

LEAGUE_WORDS = {"premier league": "Premier League", "epl": "Premier League", "prem": "Premier League", "la liga": "La Liga", "laliga": "La Liga",
                "serie a": "Serie A", "bundesliga": "Bundesliga", "ligue 1": "Ligue 1", "ligue un": "Ligue 1", "england": "Premier League",
                "spain": "La Liga", "italy": "Serie A", "germany": "Bundesliga", "france": "Ligue 1"}
# Tried in this order on text without hyphens, so the specific phrase wins: "centre forwards" before "forwards".
POSITION_WORDS = {
    "(centre|center|central) ?(backs?|hal(f|ves)|defen[cs]e|defen[cs]ers?|defenders?)|cbs?": ["CB"],
    "((full|wing|left|right) ?|left wing |right wing )backs?|fbs|lbs|rbs": ["FULLBACK"],
    "(centre|center) ?forwards?|(out and out )?strikers?|(number|no) ?(9|nine)s?": ["ST"],
    "((left|right) )?wingers?|wide (forwards?|players?|men)": ["WINGER"],
    "(attacking|offensive) (midfielders?|midfield|mids?)|(number|no) ?(10|ten)s?|playmakers?|cams": ["CAM"],
    "(defensive|holding|deep) (midfielders?|midfield|mids?)|(number|no) ?(6|six|sixe)s?|cdms?": ["CDM"],
    "(central|centre|center|box to box) (midfielders?|midfield|mids?)|(number|no) ?(8|eight)s?|cms": ["CM"],
    "(goal)?keepers?|goalies?|gks?|shot stoppers?": ["GK"],
    "forwards?|attackers?|attack": ["ST", "WINGER"],
    "midfielders?|midfields?|mids": ["CM", "CDM", "CAM"],
    "defenders?|defen[cs]es?|back ?(line|four|three)": ["CB", "FULLBACK"]}
POSITION_NAMES = {"GK": "goalkeepers", "CB": "centre-backs", "FULLBACK": "full-backs", "CDM": "defensive midfielders", "CM": "central midfielders",
                  "CAM": "attacking midfielders", "WINGER": "wingers", "ST": "strikers", "CB,FULLBACK": "defenders", "CAM,CDM,CM": "midfielders",
                  "ST,WINGER": "forwards"}
# This season's totals come from the Ballon d'Or race table. id -> (its column, what it is)
SEASON_STATS = {"goals": ("goals", "goals"), "assists": ("assists", "assists"), "g_plus_a": ("g_plus_a", "goals + assists"),
                "xg": ("xG", "expected goals"), "xa": ("xA", "expected assists")}
SEASON_OF = {"gls_per90": "goals", "ast_per90": "assists", "xg_per90": "xg", "xag_per90": "xa"}
# Which positions Understat's letters can stand for ("F M S": forward, midfield, substitute)
LETTERS = {"GK": {"GK"}, "D": {"CB", "FULLBACK"}, "M": {"CDM", "CM", "CAM", "WINGER"}, "F": {"ST", "WINGER"}}
STAT_NAMES = {"gls_per90": "goals", "ast_per90": "assists", "xg_per90": "expected goals", "xag_per90": "expected assists", "sh_per90": "shots",
              "sot_per90": "shots on target", "prgc_per90": "forward runs", "prgp_per90": "forward passes", "tkl_per90": "tackles",
              "int_per90": "interceptions", "clr_per90": "clearances", "blk_per90": "shots blocked", "aer_won_per90": "headers won",
              "saves_per90": "saves", "psxg_net_per90": "goals prevented", "actual_value_m": "market value"}


def _alias_table(columns) -> list[tuple[str, str]]:
    pairs = [(a, col) for col, aliases in STAT_ALIASES.items() if col in columns for a in aliases]
    return sorted(pairs, key=lambda p: -len(p[0]))


def find_stats(text: str, columns) -> list[str]:
    t = f" {text.lower()} "
    first: dict[str, int] = {}
    for alias, col in _alias_table(columns):
        pat = r"(?<![a-z])" + re.escape(alias) + r"(?![a-z])"
        m = re.search(pat, t)
        if m:
            first[col] = min(first.get(col, m.start()), m.start())
            # blank it out (same length, so positions stay valid): "shots on target" must not also count as "shots"
            t = re.sub(pat, lambda x: " " * len(x.group(0)), t)
    return sorted(first, key=first.get)       # in the order the user typed them


def _name_index(store: DataStore) -> dict[str, dict[str, list[str]]]:
    """phrase -> players, in order of how sure it is: a whole name, a surname ("de bruyne"), a first name or half
    of a double-barrelled one ("White" is Ben White before Morgan Gibbs-White)."""
    if not hasattr(store, "_name_index"):
        idx = {"full": {}, "last": {}, "first": {}}
        add = lambda kind, k, p: p in idx[kind].setdefault(k, []) or idx[kind][k].append(p)      # noqa: E731
        for p, keys in store.names.items():
            halves = {search_key(x) for part in p.split() for x in part.split("-")[1:]}
            for k in keys:
                w = k.split()
                add("full", k, p)
                for i in range(1, len(w)):
                    add("first" if (tail := " ".join(w[i:])) in halves else "last", tail, p)
                if len(w) > 1:
                    add("first", w[0], p)
        store._name_index = idx
    return store._name_index


def _pick(store: DataStore, cands: list[str], kind: str = "last") -> tuple[str | None, list[str]]:
    """(the one clearly meant or None, all of them with the most valuable first)."""
    worth = lambda p: float(v) if pd.notna(v := store.row(p).get("actual_value_m")) else 0.0      # noqa: E731
    ranked = sorted(cands, key=worth, reverse=True)
    clear = len(ranked) == 1 or (worth(ranked[0]) > 0 and worth(ranked[0]) >= CLEARLY_BIGGER[kind] * worth(ranked[1]))
    return ranked[0] if clear else None, ranked


def find_positions(text: str) -> tuple[list[str], str]:
    """(the positions named, the text without them). They are never names: "centre-backs" isn't Noahkai Banks."""
    t, found = re.sub(r"(?<=\w)[-‐–](?=\w)", " ", text), []
    for words, pos in POSITION_WORDS.items():
        new = re.sub(rf"(?<!\w)({words})(?!\w)", " the ", t, flags=re.I)      # "the" keeps the words around it apart
        if new != t:
            found += [p for p in pos if p not in found]
            t = new
    return (found, t) if found else ([], text)


def find_players(text: str, store: DataStore) -> dict:
    """{players in typed order, notes, suggestions, rest: words nobody answers to}. Longest names first."""
    words = search_key(re.sub(r"['’]s\b", "", text)).split()
    idx = _name_index(store)
    notes, suggestions, at = [], [], {}
    free = [True] * len(words)

    def take(i, n, player=None):
        free[i:i + n] = [False] * n
        if player and player not in at:
            at[player] = i

    def spans(n):
        return ((i, " ".join(words[i:i + n])) for i in range(len(words) - n + 1) if all(free[i:i + n]))

    typed = lambda phrase: phrase.title()      # noqa: E731

    def did_you_mean(phrase, options):
        suggestions.append({"typed": phrase, "options": options, "picked": None})
        notes.append(f"Nobody in our data is called '{typed(phrase)}'. Did you mean {' or '.join(options[:2])}?")

    for kind in ("full", "misspelt", "last", "first"):
        for n in (3, 2) if kind == "misspelt" else range(min(6, len(words)), 0, -1):
            for i, phrase in list(spans(n)):
                if not all(free[i:i + n]) or (n == 1 and (phrase in STOP or len(phrase) < 3)):
                    continue
                if phrase in ELSEWHERE and not any(phrase in k for k in idx.values()):
                    notes.append(f"{typed(phrase)} isn't in our data: it covers players in Europe's top five leagues.")
                    take(i, n)
                    continue
                if kind == "misspelt":         # before surnames, or "Bruno Fernandez" would be Enzo Fernández
                    if not STOP & set(phrase.split()) and (close := get_close_matches(phrase, idx["full"], n=3, cutoff=0.87)):
                        did_you_mean(phrase, list(dict.fromkeys(p for c in close for p in idx["full"][c]))[:4])
                        take(i, n)
                    continue
                cands = idx[kind].get(phrase)
                if not cands:
                    continue
                own = [p for p in cands if store.names[p][0] == phrase]      # called exactly this, not just known as it
                pick, ranked = _pick(store, own or cands, kind)
                before = words[i - 1] if i and free[i - 1] else ""
                if kind == "last" and len(before) > 2 and before not in STOP and not store.club(before) and not idx["full"].get(before) \
                        and not idx["last"].get(before):      # "Thiago Silva": a first name that none of our Silvas has
                    did_you_mean(f"{before} {phrase}", ranked[:4])
                    take(i - 1, n + 1)
                    continue
                also = [p for k in ("full", "last", "first") for p in idx[k].get(phrase, [])] if n == 1 and not own else ranked
                others = [p for p in _pick(store, list(dict.fromkeys(also)))[1] if p != pick][:4]
                take(i, n, pick)
                if pick is None:
                    notes.append(f"{len(ranked)} players match '{typed(phrase)}': pick one.")
                    suggestions.append({"typed": phrase, "options": ranked[:5], "picked": None})
                elif others:
                    notes.append(f"Took '{typed(phrase)}' to mean {pick}.")
                    suggestions.append({"typed": phrase, "options": [pick, *others], "picked": pick})
    rest = [w for w, f in zip(words, free) if f and len(w) > 2 and w not in STOP and not w.isdigit()]
    unknown = []
    for w in rest:
        close = [c for c in get_close_matches(w, [*idx["last"], *idx["full"]], n=6, cutoff=0.8) if " " not in c] if len(w) > 4 else []
        if close:
            options = _pick(store, list(dict.fromkeys(p for c in close for p in idx["full"].get(c, []) + idx["last"].get(c, []))))[1][:4]
            did_you_mean(w, options)
        else:
            unknown.append(w)
    players = sorted(at, key=at.get)
    if len(players) > MAX_PLAYERS:
        notes.append(f"A chart holds {MAX_PLAYERS} players, so {' and '.join(players[MAX_PLAYERS:])} {'was' if len(players) == MAX_PLAYERS + 1 else 'were'} left out.")
    return {"players": players[:MAX_PLAYERS], "notes": notes, "suggestions": suggestions, "rest": unknown}


def _cut(text: str, phrases) -> tuple[str, list[str]]:
    """(text without the phrases, the phrases that were in it)."""
    hit = []
    for p in sorted(phrases, key=len, reverse=True):
        new = re.sub(r"(?<![a-z0-9])" + re.escape(p) + r"(?![a-z0-9])", " ", text, flags=re.I)
        if new != text:
            hit.append(p)
            text = new
    return text, hit


def find_top(store: DataStore, text: str, stats: list[str], position: list[str]) -> dict | None:
    """"top 10 scorers in La Liga", "best xG among strikers under 23" -> a leaderboard request, or None."""
    t = " ".join(text.lower().split())
    if not TOP_WORDS.search(t):
        return None
    league = next((v for k, v in LEAGUE_WORDS.items() if re.search(rf"\b{k}\b", t)), None)
    club = next((c for w in _ngrams(search_key(t), 3) if w not in STOP and (c := store.club(w))), None)
    age = re.search(r"\b(?:under|below|younger than|u)[ -]?(\d\d)s?\b", t)
    n = re.search(r"\btop (\d+)\b", t) or re.search(r"\b(\d+) (?:best|top|highest)\b", t)
    asked = [s for s in stats if s in STAT_NAMES]
    default = "gls_per90" if not position else "psxg_net_per90" if position == ["GK"] else radar_metrics(position[0], store.players.columns)[0]
    stat = asked[0] if asked else default
    totals = SEASON_WORDS.search(t) or (asked and stat in ("gls_per90", "ast_per90"))        # "top 5 assists" is a count
    season = bool(totals) and not re.search(r"\bper (90|game|match)\b", t) and stat in SEASON_OF and store.race is not None and len(store.race) > 0
    if season:
        stat = "g_plus_a" if {"gls_per90", "ast_per90"} <= set(asked) else SEASON_OF[stat]
    return {"stat": stat, "basis": "season" if season else "per90", "limit": min(25, max(3, int(n.group(1)))) if n else 10, "position": position,
            "league": league, "club": club,
            "under_age": float(age.group(1)) if age else 20.0 if "teenage" in t else 23.0 if re.search(r"\b(young|wonderkids?)\b", t) else None}


def _ngrams(key: str, most: int):
    w = key.split()
    return (" ".join(w[i:i + n]) for n in range(most, 0, -1) for i in range(len(w) - n + 1))


def find_chart(text: str, n_players: int, n_stats: int, price_only: bool = False) -> str:
    """price_only: the market price is all that was asked for, and that has a history to draw."""
    t = " ".join(text.lower().split())
    has = lambda w: re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", t)      # noqa: E731
    for chart, words in CHART_WORDS.items():
        hit = [w for w in words if has(w)]
        if chart == "scatter" and (n_stats < 2 or (n_players >= 2 and all(w in VERSUS for w in hit))):
            continue
        if hit and not (price_only and chart in ("line", "scatter", "bar")):
            return chart
    if price_only:
        return "value"
    if n_stats == 0 and n_players == 2:
        return "butterfly"
    if n_stats >= 5 or (n_stats == 0 and n_players >= 1):
        return "radar"
    return "bar"


def suit_chart(chart: str, n_players: int) -> tuple[str, list[str]]:
    """The nearest chart that suits this many players, with a note when that isn't the one asked for."""
    if chart == "butterfly" and n_players == 1:
        return "percentile", ["Head-to-head needs two players, so this shows percentile bars."]
    if chart == "butterfly" and n_players > 2:
        return "bar", ["Head-to-head fits two players, so this shows bars."]
    if chart == "pizza" and n_players > 1:
        return chart, ["A pizza shows one player, so this uses the first."]
    return chart, []


def default_stats(store: DataStore, player: str, chart: str) -> list[str]:
    """What to draw when no stat was named."""
    row, cols = store.row(player), set(store.players.columns)
    pos = str(row.get("pos_clean", "CM"))
    if chart == "value":
        return ["actual_value_m"]
    if chart in ("pizza", "butterfly"):
        want = [s for s in (GK_RANKED if pos == "GK" else OUTFIELD_STATS) if s in cols]
        return [s for s in want if stat_percentile(store.players, s, row) is not None] or want
    stats = radar_metrics(pos, cols)
    return stats[:1] if chart in ("swarm", "line") else stats[:2] if chart == "scatter" else stats


def _llm_parse(text: str, columns) -> dict:
    stat_list = ", ".join(f"{c} ({STAT_ALIASES[c][0]})" for c in STAT_ALIASES if c in columns)
    prompt = (
        "Extract a football chart request as JSON with keys players (list of full player names as a fan "
        f"would write them, at most {MAX_PLAYERS}), stats (list of ids from this list only: {stat_list}), and "
        f"chart (one of {', '.join(CHART_TYPES)}). Use empty lists when unsure. Do not add any other keys.\n"
        f"Request: {text[:500]}"
    )
    return llm.generate_json(prompt)


def parse(store: DataStore, text: str) -> dict:
    if OTHER_SPORT.search(text) and not SOCCER.search(text):
        return {"players": [], "stats": [], "chart": "bar", "source": "rules", "suggestions": [], "top": None,
                "notes": ["StatTrick only covers soccer. Try 'top 10 scorers in La Liga'."]}
    columns = set(store.players.columns)
    text, missing = _cut(text, MISSING_STATS)
    position, text = find_positions(text)
    got = find_players(text, store)
    players, notes, suggestions = got["players"], got["notes"], got["suggestions"]
    if missing:
        notes.insert(0, f"We don't have {' or '.join('wages' if 'paid' in m else m for m in missing)}, so that was left out.")
    stats = find_stats(text, columns)
    source = "rules"

    if not players and not suggestions and (top_ := find_top(store, text, stats, position)):
        if top_["basis"] == "per90" and "this season" in text.lower():
            notes.append("This season's totals aren't in our data for this, so it ranks per-90 rates over recent seasons.")
        if not stats:
            notes.append(f"No stat named, so this ranks {STAT_NAMES.get(top_['stat']) or SEASON_STATS[top_['stat']][1]}. Add one, e.g. 'best strikers by assists'.")
        return {"players": [], "stats": [top_["stat"]], "chart": "top", "notes": notes, "source": source, "suggestions": [], "top": top_}

    if not players and not suggestions and llm.available():
        try:
            out = _llm_parse(text, columns)
            for raw in out.get("players", [])[:MAX_PLAYERS]:
                more = find_players(str(raw), store)
                players += [g for g in more["players"] if g not in players]
                notes += more["notes"]
                suggestions += more["suggestions"]
            stats = stats or [s for s in out.get("stats", []) if s in columns]
            source = "gemini"
        except Exception:                      # model down or bad JSON: keep the rule-based result
            notes.append("The language model couldn't read this; showing what the rules found.")

    if got["rest"] and source == "rules":
        words, clubs = " ".join(got["rest"]), []
        for w in _ngrams(words, 3):            # club and league words are understood, just not needed here
            clubs += w.split() if w in LEAGUE_WORDS or store.club(w) else []
        unknown = [w for w in got["rest"] if w not in clubs]
        if clubs and not players and not suggestions:
            notes.append("Charts here compare players, not clubs. Try 'top scorers at Arsenal'.")
        if unknown:
            notes.append(f"Didn't recognise {', '.join(repr(w) for w in unknown[:3])}" + (", so that was ignored." if players else
                         ". If that's a player, they may not be in a top-five league."))

    price_only = stats == ["actual_value_m"]
    chart, more = suit_chart(find_chart(text, len(players), len(stats), price_only), len(players))
    if players:
        notes += more
    asked = list(stats)
    if chart == "line":
        stats = [s for s in stats if s.endswith("_per90")][:1] or ["gls_per90"]
    elif chart == "value":
        stats = ["actual_value_m"]
    elif players and (not stats or (chart == "pizza" and len(stats) < 3)):     # under three slices isn't a pizza
        stats = default_stats(store, players[0], chart)
    stats = stats[:{"scatter": 2, "swarm": 1}.get(chart, MAX_STATS)]
    if players:
        left = [STAT_NAMES[s] for s in asked if s not in stats and s in STAT_NAMES]
        if left and chart in ("line", "swarm", "scatter", "value"):
            notes.append(f"This chart shows {'two stats' if chart == 'scatter' else 'one stat'} at a time, so {' and '.join(left)} "
                         f"{'was' if len(left) == 1 else 'were'} left out.")
        if re.search(r"\bthis season\b", text, re.I) and chart not in ("line", "value"):
            notes.append("These numbers are per full match over recent seasons, with the latest counting most, not this season alone.")
    elif not suggestions and not notes:
        notes.append("No player found. Try a name, e.g. 'Compare Bukayo Saka and Lamine Yamal on goals and assists', or 'top 10 scorers in La Liga'.")
    return {"players": players[:MAX_PLAYERS], "stats": stats, "chart": chart, "notes": notes, "source": source, "suggestions": suggestions,
            "top": None}


def _pool(df: pd.DataFrame, players: list[str]) -> pd.DataFrame:
    """Who to draw around the chosen players: active this season with a few games behind them (the store has
    already blanked stats that rest on fewer)."""
    keep = df["active_now"].astype(bool)
    if "min" in df.columns:
        keep &= _num(df["min"]) >= DETAIL_MIN
    return df[keep | df["player"].isin(players)]


def _and(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _fits(rows: pd.DataFrame, position: list[str], under_age: float | None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(the rows that fit, those that might). Players without a StatTrick page have no age, and only a rough
    position letter: enough for "defenders", not for "strikers"."""
    yes, no = pd.Series(True, index=rows.index), pd.Series(False, index=rows.index)
    if position:
        letters = rows["letters"] if "letters" in rows.columns else pd.Series(None, index=rows.index)
        can = [{p} if isinstance(p, str) else set().union(*(LETTERS.get(x, set()) for x in str(t).split())) for p, t in zip(rows["pos_clean"], letters)]
        yes &= pd.Series([bool(c) and c <= set(position) for c in can], index=rows.index)
        no |= pd.Series([bool(c) and not c & set(position) for c in can], index=rows.index)
    if under_age:
        age = _num(rows["age_clean"])
        yes, no = yes & (age < under_age), no | (age >= under_age)
    return rows[yes], rows[~yes & ~no]


def top(store: DataStore, stat: str, basis: str = "per90", limit: int = 10, position: list[str] | None = None, league: str | None = None,
        club: str | None = None, under_age: float | None = None) -> dict:
    """A leaderboard: this season's totals (basis "season") or per-90 rates over recent seasons and market values."""
    df = store.players
    notes = []
    position = [p for p in position or [] if p in set(df["pos_clean"])]
    club = store.club(club) if club else None
    if basis == "season" and (stat not in SEASON_STATS or store.race is None or store.race.empty):
        basis, stat = "per90", next((k for k, v in SEASON_OF.items() if v == stat), stat)
        notes.append("This season's totals aren't available for this, so it shows per-90 rates over recent seasons.")
    if basis == "season":
        r = store.race
        link = r["player_name"].map(_name_linker(df["player"], store.names))
        col, label = SEASON_STATS[stat]
        rows = pd.DataFrame({"_link": link, "player": link.fillna(r["player_name"]), "squad": clubs_now(store, link, r["team_title"]),
                             "letters": r["position"] if "position" in r.columns else None,
                             "league": r.get("league"), "value": _num(r[col]), "minutes": _num(r["time"]) if "time" in r.columns else None})
        rows = rows.merge(df[["player", "pos_clean", "age_clean"]].rename(columns={"player": "_link"}), on="_link", how="left")
        for c, known in (("pos_clean", "fotmob_position"), ("age_clean", "fotmob_age")):        # no StatTrick page, but FotMob knows
            if known in r.columns:
                rows[c] = rows[c].where(rows[c].notna(), pd.Series(r[known].to_numpy(), index=rows.index))
        rows["linked"] = rows["_link"].notna()
        games = _num(r["games"]).max() if "games" in r.columns else None
        season = str(r["season"].iloc[0]) if "season" in r.columns else "This season"
        source = f"{season}, league games only" + (f", up to {int(games)} played" if pd.notna(games) else "")
        stat_label, tail = f"{label[:1].upper()}{label[1:]} this season", f"for {label} this season"
    else:
        if stat not in df.columns or stat not in STAT_NAMES:
            notes.append("That stat isn't recorded, so this ranks goals per full match.")
            stat = "gls_per90"
        label, money = STAT_NAMES[stat], stat == "actual_value_m"
        rows = _pool(df, []).assign(value=lambda d: _num(d[stat]), linked=True).rename(columns={"min": "minutes"})
        if stat in DETAILED_STATS and "detail_minutes" in rows.columns:
            rows = rows[rows["detail_minutes"] >= TOP_DETAIL_MINUTES].assign(minutes=lambda d: d["detail_minutes"])
        elif not money and "minutes" in rows.columns:
            rows = rows[_num(rows["minutes"]) >= TOP_DETAIL_MINUTES]
        if stat in KEEPER_STATS or stat not in (*GK_RANKED, "actual_value_m"):
            rows = rows[(rows["pos_clean"] == "GK") == (stat in KEEPER_STATS)]
        stat_label = "Market value" if money else f"{label[:1].upper()}{label[1:]} per full match"
        tail = "by market value" if money else f"for {label} per full match"
        source = "FotMob" if money else "Recent seasons count more"
        if not money and stat in store.timeline.columns and len(rows) and "minutes" in rows.columns:
            on = profile_seasons(store.timeline).loc[lambda t: t[stat].notna(), "season"].astype(str)
            if len(on):
                span = " to ".join(dict.fromkeys(f"{x[:4]}-{x[-2:]}" for x in (on.min(), on.max())))
                source = f"League games {span}, recent seasons count more. Players with {rows['minutes'].min() // 100 * 100:,.0f}+ minutes" \
                    if " to " in span else f"League games {span}. Players with {TOP_DETAIL_MINUTES}+ minutes"
    if league:
        rows = rows[rows["league"].astype(str) == league]
    if club:
        rows = rows[rows["squad"].astype(str).map(lambda s: club in s.split(" / "))]
    rows = rows[_num(rows["value"]).notna() & ((rows["value"] > 0) | (stat in KEEPER_STATS))].sort_values(["value", *(["minutes"] if "minutes" in rows.columns else [])], ascending=[False, True][:1 + ("minutes" in rows.columns)])
    rows, unsure = _fits(rows, position, under_age)
    # someone we can't place matters only with enough to make the list
    unsure = unsure[unsure["value"] >= (rows["value"].iloc[limit - 1] if len(rows) >= limit else 0)]
    out = {"chart": "top", "players": [], "stats": [stat], "basis": basis, "stat_label": stat_label, "source": source, "notes": notes,
           "title": "Nobody in our data fits that.", "rows": [], "left_out": len(unsure)}
    show = lambda v: f"€{v:.0f}M" if stat == "actual_value_m" else f"{v:.0f}" if stat in ("goals", "assists", "g_plus_a") else f"{v:.2f}" if basis == "per90" else f"{v:.1f}"      # noqa: E731
    if len(unsure):
        named = [f"{p} ({show(v)})" for p, v in zip(unsure["player"].head(3), unsure["value"])]
        named += [f"{len(unsure) - 3} more"] if len(unsure) > 3 else []
        what = " and ".join(["exact position"] * bool(position) + ["age"] * bool(under_age))
        notes.append(f"This ranks only players StatTrick prices. {len(unsure)} {'other is' if len(unsure) == 1 else 'others are'} left out because we don't know their {what}: {_and(named)}.")
    if rows.empty:
        return out
    who = (POSITION_NAMES.get(",".join(sorted(position))) or _and([POSITION_NAMES[p] for p in position])) if position else ""
    who = f"{f'under-{under_age:.0f} ' if under_age else ''}{who or ('players' if under_age else '')}"
    where = club or ({"Premier League": "the Premier League", "Bundesliga": "the Bundesliga"}.get(league, league) if league else "the top five leagues")
    best = rows["value"].iloc[0]
    first = rows.loc[rows["value"] == best, "player"].tolist()
    lead = _and(first) if len(first) <= 3 else f"{len(first)} players"
    verb = "leads" if len(first) == 1 else "lead"
    scope = f"{where}'s {who}" if who and club else f"{who} in {where}" if who else f"{where}"
    out["title"] = f"{'Among players StatTrick prices, ' if len(unsure) else ''}{lead} {verb} {scope} {tail}: {show(best)}"
    if len(first) > limit:
        notes.append(f"{len(first)} players share first place.")
    elif tied := int((rows["value"].iloc[limit:] == rows["value"].iloc[min(limit, len(rows)) - 1]).sum()):
        notes.append(f"{tied} more {'player is' if tied == 1 else 'players are'} level with the last one shown, on {show(rows['value'].iloc[limit - 1])}.")
    out["rows"] = to_records(rows[[c for c in ["player", "squad", "league", "pos_clean", "value", "minutes", "linked"] if c in rows.columns]].head(limit))
    return out


def data(store: DataStore, players: list[str], stats: list[str], chart: str) -> dict:
    """Values for a chart spec, straight from the database. Unknown names or columns are dropped;
    with no stats at all, the chart's own defaults are used."""
    df = store.players
    notes = [f"{p} isn't in our data." for p in players if store.row(p) is None]
    players = list(dict.fromkeys(store.find(p) for p in players if store.row(p) is not None))[:MAX_PLAYERS]
    stats = [s for s in stats if s in df.columns]
    chart = chart if chart in CHART_TYPES else "bar"
    chart, more = suit_chart(chart, len(players))
    notes += more
    if chart == "pizza":
        players = players[:1]
    if players and (not stats or chart == "value"):
        stats = default_stats(store, players[0], chart)
    picked = [store.row(p) for p in players]
    keepers = [str(r.get("pos_clean")) == "GK" for r in picked]
    if chart in ("radar", "percentile", "pizza", "butterfly", "swarm") and players and all(keepers) and not set(stats) & set(GK_RANKED):
        notes.append("Goalkeepers aren't ranked on that, so this shows goalkeeping stats.")
        stats = default_stats(store, players[0], chart)
    elif chart != "value" and players and all(keepers):
        stats = [s for s in stats if s in GK_RANKED or not s.endswith("_per90")] or stats
    if not comparable(picked):
        notes.append("A goalkeeper and an outfield player do different jobs, so they aren't ranked against each other.")
        chart = chart if chart in ("line", "value", "scatter") else "bar"
    stats = stats[:MAX_STATS]
    for p, r in zip(players, picked):
        thin = [s for s in stats if s in DETAILED_STATS and pd.isna(r.get(s))] if chart not in ("line", "value") else []
        if thin:
            notes.append(f"{p}: not enough recorded minutes for {_and([STAT_NAMES[s] for s in thin])} (we need {DETAIL_MIN}).")
    out = {"chart": chart, "players": players, "stats": stats, "notes": notes, "comparable": comparable(picked)}
    if not players or not stats:
        return {**out, "rows": []}

    if chart == "value":
        vh = store.value_history
        series = []
        for p in players:
            pts = vh[vh["pkey"] == store.row(p).get("pkey")].sort_values("date")
            pts = pts[_num(pts["value_m"]).notna()]
            series.append({"player": p, "points": to_records(pts[["date", "value_m"]].rename(columns={"value_m": "value"}))})
        return {**out, "series": series}

    if chart == "swarm":
        stat = stats[0]
        positions = {str(store.row(p).get("pos_clean")) for p in players}
        if stat in KEEPER_STATS:
            positions &= {"GK"}
            notes += [] if positions else ["Only goalkeepers have this stat."]
        pool = _pool(df[df["pos_clean"].isin(positions) & _num(df[stat]).notna()], players)
        return {**out, "stats": [stat], "positions": sorted(positions),
                "points": to_records(pool[["player", "squad", "pos_clean", stat]].rename(columns={stat: "x"}))}

    if chart == "line":
        stat = stats[0]
        series = []
        for p in players:
            row = store.row(p)
            tl = store.timeline
            if tl.empty or stat not in tl.columns:
                continue
            hist = tl[tl["pkey"] == row.get("pkey")] if "pkey" in tl.columns else tl[tl["player"] == p]
            roll = season_rollup(hist.copy())
            roll = roll[_num(roll["min"]) > 0] if not roll.empty else roll
            series.append({"player": p, "points": to_records(roll[["season", stat]].rename(columns={stat: "value"}))
                           if not roll.empty else []})
        known = [p["season"] for s in series for p in s["points"] if p["value"] is not None]
        if known and store.current_season and max(known) < store.current_season:
            notes.append(f"This stat is recorded up to {max(known)[:4]}-{max(known)[-2:]}, so the line stops there.")
        return {**out, "series": series}

    if chart == "scatter" and len(stats) >= 2:
        x, y = stats[:2]
        positions = {str(store.row(p).get("pos_clean")) for p in players}
        pool = _pool(df[df["pos_clean"].isin(positions) & _num(df[x]).notna() & _num(df[y]).notna()], players)
        return {**out, "positions": sorted(positions),
                "points": to_records(pool[["player", "squad", "pos_clean", x, y]].rename(columns={x: "x", y: "y"}))}

    pos = str(store.row(players[0]).get("pos_clean", "CM"))
    rows = []
    for p in players:
        r = store.row(p)
        own = str(r.get("pos_clean", pos))
        rows.append({"player": p, "squad": r.get("squad"), "pos_clean": own,
                     "values": {s: (None if pd.isna(r.get(s)) else float(r.get(s))) for s in stats},
                     # radar and butterfly: everyone against the first player's position; the rest: their own
                     "percentiles": {s: stat_percentile(df, s, r, pos if chart in ("radar", "butterfly") else own)
                                     for s in stats}})
    return {**out, "basis_position": pos, "rows": rows}
