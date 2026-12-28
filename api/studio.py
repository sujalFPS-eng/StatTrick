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
from urllib.parse import quote, urlencode

import pandas as pd

from api import lists, llm
from api.news import OTHER_SPORT, SOCCER
from api.services import GK_RANKED, KEEPER_STATS, SURE_MATCHES, _name_linker, _num, clubs_now, comparable, radar_metrics, season_rollup, stat_percentile
from api.store import DETAIL_MIN, DETAILED_STATS, DataStore, profile_seasons, search_key, to_records
from src.common import canon_club

CHART_TYPES = ["radar", "bar", "scatter", "percentile", "line", "pizza", "swarm", "butterfly", "value"]      # plus "top", which has no players
MAX_PLAYERS = 4
MAX_STATS = 18
CLEARLY_BIGGER = {"full": 2.0, "last": 2.0, "first": 4.0}      # "Bellingham" is Jude: worth this many times the next one; "Bruno" is nobody
TOP_DETAIL_MINUTES = 900       # a leaderboard finds the flukes, so it asks for ten full games

# "All recorded stats", in the order the pizza and butterfly group them. Keepers get their own list:
# attacking stats are zero for nearly all of them, and a zero would rank as a high percentile.
OUTFIELD_STATS = ["gls_per90", "xg_per90", "sh_per90", "sot_per90", "ast_per90", "xag_per90", "box_per90", "pass_per90", "final3_per90", "long_per90",
                  "drb_per90", "press_per90", "rec_per90", "tkl_per90", "int_per90", "blk_per90", "clr_per90", "aer_won_per90"]

# words people type -> column. Longest aliases are tried first ("xg chain" before "xg").
STAT_ALIASES = {
    "gls_per90": ["goals", "goal", "scoring", "scorer", "scorers", "goalscorers", "goalscorer", "scored", "golden boot", "finishers", "finisher"],
    "ast_per90": ["assists", "assist"],
    "xg_per90": ["xg", "expected goals"],
    "xag_per90": ["xa", "xag", "expected assists", "chance creation", "chances created", "key passes", "creativity", "creators", "playmaking"],
    "sh_per90": ["shots", "shooting", "shot volume"],
    "sot_per90": ["shots on target", "on target"],
    # of two columns with the same word the first the table has gets it: tables from before 25 Dec 2026 lack these three
    "pass_per90": ["passes", "passing", "passers", "passer", "passes completed"],
    "long_per90": ["long passes", "long balls", "long passers"],
    "final3_per90": ["passes into the final third", "final third passes", "passes in the final third"],
    "box_per90": ["touches in the box", "box touches", "touches in the penalty area", "touches in the opposition box"],
    "drb_per90": ["dribbles", "dribbling", "dribblers", "dribbler", "take ons"],
    "prgc_per90": ["forward runs", "carries", "progressive carries", "carrying", "dribbles", "dribbling", "dribblers", "dribbler", "ball carrying", "ball carriers"],
    "prgp_per90": ["forward passes", "progressive passes", "passes", "passing", "passers", "passer", "progression"],
    "rec_per90": ["balls won back", "win the ball back", "wins the ball back", "won the ball back", "winning the ball back", "ball winners", "ball winning", "ball recoveries", "recoveries"],
    "press_per90": ["balls won high up", "pressing", "possession won"],
    "tkl_per90": ["tackles", "tackling", "tacklers", "tackler"],
    "int_per90": ["interceptions", "interception"],
    "clr_per90": ["clearances", "clearance"],
    "blk_per90": ["blocks", "blocking", "shots blocked"],
    "aer_won_per90": ["headers won", "aerials", "aerial duels", "headers", "aerial"],
    "saves_per90": ["saves", "shot stopping"],
    "psxg_net_per90": ["psxg", "goals prevented"],
    "actual_value_m": ["market value", "value", "valuable", "price", "transfermarkt", "worth", "expensive", "cost", "cheapest", "cheap", "priciest"],
    "predicted_value_m": ["model value", "performance value", "fair value"],
    "age_clean": ["age", "oldest", "youngest"],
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
TOP_WORDS = re.compile(r"\b(top|best|most|cheapest|priciest|oldest|youngest|fewest|lowest|least|worst|highest|leading|leaders?|leaderboard|ranking|(goal)?scorers?|who (has|is|scored|leads?|made|won))\b")
# "midfielders by interceptions", "young players", "players worth under 20 million": a list without the word "top"
LIST_WORDS = re.compile(r"\b(players|footballers|young|teenage|teenagers?|wonderkids?|under[- ]?\d\d|u\d\d)\b")
LOWEST_WORDS = re.compile(r"\b(cheapest|cheap|fewest|lowest|least|worst)\b")
SEASON_WORDS = re.compile(r"\b(this (season|year)|(goal)?scorers?|scored|golden boot|most (goals|assists)|so far|right now|currently)\b")

STOP = set("""the and with for on of in compare compared vs versus show me my a an chart charts graph this that season seasons per 90 between how
 does do did plot player players where rank ranking his her their them they against other best worst ever most top who whos better than strikers
 wingers midfielders defenders keepers is are was has have had much many give want see can you could please make draw get find create build what
 which when why list table stats stat statistics data numbers number over under last past years year months since from to by at all time total
 every each more less highest lowest good great bad well big real right left now currently so far leads lead leader leaders leading leaderboard
 across among about like its it be we i he she football soccer league leagues europe european world club team teams young youngest old oldest
 aged age years olds plus or not no yes performance analysis analyse overview report card recent form game games match matches minutes video
 nice cool hey hi both just only side also still today change changed
 since dropped rise risen fall fallen cheapest priciest fewest least million millions euros teenage teenager teenagers wonderkid wonderkids
 been going will win combined footballers anyone someone everyone recorded totals sorted ranked ranks ordered using based among
 replace replacing replacement next new similar alternative hidden""".split())
# chart and stat words are never surnames ("pizza" is one letter from "Piazza")
STOP |= {w for words in (*CHART_WORDS.values(), *STAT_ALIASES.values()) for phrase in words for w in search_key(phrase).split()}

# Asked for often, never recorded here: say so instead of drawing something else in silence.
MISSING_STATS = ["pass accuracy", "pass completion", "possession",
                 "touches", "highest paid", "best paid", "top paid", "distance covered", "distance", "runs the most", "run the most", "ran the most", "runs most", "covers the most ground", "most ground covered", "kilometres", "kilometers", "top speed", "sprints", "fouls", "offsides", "corners",
                 "big chances", "penalties", "penalty takers", "penalty", "free kicks", "free kick takers", "free kick", "duels won", "duels", "crosses", "motm", "trophies", "wages", "salary",
                 "fastest", "quickest", "how fast", "pace", "speed", "sprint speed", "tallest", "height", "how tall",
                 "match rating", "ratings", "rating", "heatmap", "heat map", "shot map", "nutmegs", "own goals"]
SAID_AS = {"highest paid": "wages", "best paid": "wages", "top paid": "wages", "salary": "wages", "fastest": "speed", "quickest": "speed", "how fast": "speed",
           "pace": "speed", **dict.fromkeys(["distance", "runs the most", "run the most", "ran the most", "runs most", "covers the most ground", "most ground covered", "kilometres", "kilometers"], "distance covered"), "top speed": "speed", "sprint speed": "speed", "tallest": "heights", "height": "heights", "free kick takers": "free kicks", "free kick": "free kicks", "penalty takers": "penalties", "penalty": "penalties", "how tall": "heights"}
# What another page answers, or nobody here can. Read on the whole question, before a word of it is taken for a name.
BALLON = re.compile(r"\bball?on\s?d['’]?\s?or\b|\bbal[oó]n de oro\b", re.I)
SIGN = re.compile(r"\bwho (?:should|could|can|will|must|do|does) .{0,40}\b(?:sign|buy|need)\b|\bwhat (?:do|does|should) .{0,40}\b(?:need|sign|buy)\b|\btransfer targets?\b", re.I)
TEAMS = re.compile(r"\b(?:which|what|best|worst|top|youngest|oldest|cheapest|richest|strongest|most \w+)(?: \d+)? (?:teams?|clubs?|squads?)\b|\bsquad(?:'s)? (?:value|worth|age|cost|price)s?\b|\baverage age\b", re.I)
DEALS = re.compile(r"\btransfer (?:fees?|records?)\b|\b(?:expensive|biggest|record|best|worst|top|cheapest|latest|recent|new|free)(?: \d+)? (?:transfers?|signings?|deals?)\b", re.I)
RECENT = re.compile(r"\b(?:last|past|previous) (?:\d+|few|couple of|two|three|four|five|six|ten) (?:games|matches|weeks|gameweeks|matchdays)\b|\b(?:this|last|past) (?:month|week|weekend|gameweek|matchday)\b", re.I)
AT_AGE = re.compile(r"\b(?:at|when) (?:the )?(?:age (?:of )?|(?:he|they) (?:was|were) )?(1[5-9]|2\d|3\d)\b(?! ?(?:million|m\b|goals|games))|\bat (?:the same|that) age\b|"
                    r"(?<!under )(?<!over )(?<!below )(?<!above )\b(?:aged?|age of) (?:1[5-9]|2\d|3\d)\b|\bas an? (?:(?:1[5-9]|2\d|3\d)[- ]years?[- ]old|teenager)\b", re.I)
BEST_XI = re.compile(r"\b(?:best|dream|ideal|strongest|combined|starting|perfect) (?:xi|eleven|11(?=\W*(?:$|(?:of|this|in|from|for|at)\b)))\b|\bteams? of the (?:season|year|decade|week|month)\b", re.I)
FREE_AGENTS = re.compile(r"\bfree agents?\b|\b(?:without a|no) (?:club|team)\b", re.I)
# Not in our data at all, so a list of this season's league goals would be the answer to another question
NOT_HERE = re.compile(r"\b(?:cups?|euros?|championship|olympics|copa|coppa|coupe|pokal|afcon|(?:europa|conference|nations|saudi(?: pro)?) league|league (?:one|two)|eredivisie|liga portugal|primeira liga|mls|brasileirao|"
                      r"internationals?|all[- ]time|decade|century|history|ever)\b", re.I)
CONTRACT = re.compile(r"\b(?:who(?:se)? (?:is|are)? ?|with (?:a |their )?)?(?:(?:running |going )?out of contract|(?:expiring|ending) contracts?|contracts? (?:is |are |that )?(?:up|ends?|ending|expir\w+|runs? out|running out))"
                      r"(?: (?:in|by|this|next)? ?(?:the )?(?:(?:summer|end) (?:of )?)?(20\d\d|summer|year|season))?", re.I)
SIDE = re.compile(r"\b(left|right)[- ]?(?=(?:sided )?(?:wing|back|full|mid))|\b([lr])(?=bs?\b|ws?\b|wbs?\b)", re.I)
LUCKY = re.compile(r"\b(?:luckiest|lucky|most clinical|overperform\w*(?: (?:their |the )?xg)?)\b", re.I)
UNLUCKY = re.compile(r"\b(?:unluckiest|unlucky|most wasteful|least clinical|underperform\w*(?: (?:their |the )?xg)?)\b", re.I)
# Words for something the season files count, where a player's page only has a stat that stopped in 2024-25 or an estimate
COUNTED = {"dribbles": re.compile(r"\bdribbl\w+\b", re.I), "chances": re.compile(r"\b(?:chances created|chance creation|key passes|chance creators?)\b", re.I)}
STOPPED = {"prgp_per90", "prgc_per90"}      # nobody has published these since 2024-25
# Questions that aren't about a chart of players at all. Read on the whole question, so "strikers like Haaland" still has its strikers.
TABLES = re.compile(r"\b(?:(?:league|premier league|epl|prem|la ?liga|serie a|bundesliga|ligue 1) (?:tables?|standings|winners?|champions)|standings|league positions?|"
                    r"who(?:'?s| is) (?:top of|bottom of|winning) the \w+|who (?:will|is going to|won|wins) (?:win )?(?:the )?(?:premier league|epl|prem|la ?liga|serie a|bundesliga|ligue 1|league|title)|"
                    r"title race|relegation|fixtures?|kick[- ]?offs?|live scores?|line[- ]?ups?|(?:match |last |latest |today'?s )results?)\b", re.I)
LIKE = re.compile(r"\b(?:(?:players?|some(?:one|body)|any(?:one|body)|strikers?|forwards?|attackers?|wingers?|midfielders?|playmakers?|defenders?|[\w-]*backs?|(?:goal)?keepers?|plays?|playing) (?:just |exactly |most )?like|"
                  r"similar (?:players? |style )?to|(?:most )?similar (?:players?|profiles?)|(?:statistical )?(?:twins?|clones?|look-?alikes?|doppelg[aä]ngers?|copy|copies) (?:of|for|to)|"
                  r"(?:cheaper|younger) (?:version|alternative|copy|option)s?|alternatives? (?:to|for)|(?:replacements? for|replace|replacing)|(?:the )?next|the new)\b", re.I)
# "underpriced" is about the bargain score, not the price; "best value" too, but "best market value" is the price
UNDER = re.compile(r"\b(?:most |biggest |best )?(?:under[- ]?(?:priced|valued|rated)|bargains?|hidden gems?|value for money|good value|(?<!market )(?<=best )value(?! over))\b", re.I)
OVER = re.compile(r"\b(?:most |biggest )?over[- ]?(?:priced|valued|rated)\b", re.I)
BARGAIN_MINUTES = 1500         # as on Find bargains
# Famous enough to be typed, and not in a top-five league, so a near match would be the wrong person.
ELSEWHERE = ["lionel messi", "leo messi", "messi", "cristiano ronaldo", "ronaldo", "cr7", "neymar", "benzema", "luis suarez", "kante", "sadio mane",
             "ronaldinho", "maradona", "pele", "zidane", "iniesta", "xavi", "henry", "ibrahimovic", "zlatan", "hazard", "thiago silva",
             "sergio ramos", "osimhen", "victor osimhen", "son", "heung min son", "son heung min", "kroos", "toni kroos", "modric"]

LEAGUE_WORDS = {"premier league": "Premier League", "epl": "Premier League", "prem": "Premier League", "la liga": "La Liga", "laliga": "La Liga",
                "serie a": "Serie A", "bundesliga": "Bundesliga", "ligue 1": "Ligue 1", "ligue un": "Ligue 1", "england": "Premier League",
                "spain": "La Liga", "italy": "Serie A", "germany": "Bundesliga", "france": "Ligue 1"}
IN_TITLES = {"Premier League": "the Premier League", "Bundesliga": "the Bundesliga"}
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
    "forwards?(?! (?:runs?|pass(?:es|ing)?)\\b)|attackers?|attack": ["ST", "WINGER"],
    "midfielders?|midfields?|mids": ["CM", "CDM", "CAM"],
    "defenders?|defen[cs]es?|back ?(line|four|three)": ["CB", "FULLBACK"]}
POSITION_NAMES = {"GK": "goalkeepers", "CB": "centre-backs", "FULLBACK": "full-backs", "CDM": "defensive midfielders", "CM": "central midfielders",
                  "CAM": "attacking midfielders", "WINGER": "wingers", "ST": "strikers", "CB,FULLBACK": "defenders", "CAM,CDM,CM": "midfielders",
                  "ST,WINGER": "forwards"}
# One season's totals: this season's from the Ballon d'Or race table where it has them, the rest from FotMob's season files.
SEASON_STATS = lists.TOTALS
SEASON_OF = {"gls_per90": "goals", "ast_per90": "assists", "xg_per90": "xg", "xag_per90": "xa", "sh_per90": "shots", "sot_per90": "shots_on_target",
             "tkl_per90": "tackles", "int_per90": "interceptions", "clr_per90": "clearances", "blk_per90": "blocks", "saves_per90": "saves",
             "psxg_net_per90": "goals_prevented", "pass_per90": "passes", "long_per90": "long_passes", "rec_per90": "recoveries", "press_per90": "high_wins",
             "drb_per90": "dribbles"}
# Which positions Understat's letters can stand for ("F M S": forward, midfield, substitute)
LETTERS = {"GK": {"GK"}, "D": {"CB", "FULLBACK"}, "M": {"CDM", "CM", "CAM", "WINGER"}, "F": {"ST", "WINGER"}}
STAT_NAMES = {"gls_per90": "goals", "ast_per90": "assists", "xg_per90": "expected goals", "xag_per90": "expected assists", "sh_per90": "shots",
              "sot_per90": "shots on target", "prgc_per90": "forward runs", "prgp_per90": "forward passes", "pass_per90": "passes completed",
              "long_per90": "long passes", "drb_per90": "dribbles", "rec_per90": "balls won back", "press_per90": "balls won high up", "tkl_per90": "tackles",
              "int_per90": "interceptions", "clr_per90": "clearances", "blk_per90": "shots blocked", "aer_won_per90": "headers won",
              "saves_per90": "saves", "psxg_net_per90": "goals prevented", "box_per90": "touches in the box",
              "final3_per90": "passes into the final third", "actual_value_m": "market value"}
TOP_STATS = {**STAT_NAMES, "age_clean": "age", "edge_z": "bargain score"}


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


def find_clubs(text: str, store: DataStore) -> tuple[list[str], str]:
    """(the clubs named, the text without them). Read before player names, or Milan is Milan van Ewijk and Madrid a
    misspelt Marí. A longer player name around the word wins: "Milan Škriniar", "Paris Brunner"."""
    words = [(m.start(), m.end(), search_key(m.group(0))) for m in re.finditer(r"[^\W_]+(?:['’][^\W_]+)*", text)]
    full, found = _name_index(store)["full"], {}
    free = [True] * len(words)
    spans = lambda n: ((i, " ".join(w[2] for w in words[i:i + n])) for i in range(len(words) - n + 1) if all(free[i:i + n]))      # noqa: E731
    for n in range(min(6, len(words)), 0, -1):
        for i, phrase in list(spans(n)):
            if not all(free[i:i + n]) or phrase in LEAGUE_WORDS:
                continue
            if n > 1 and phrase in full:
                free[i:i + n] = [False] * n
                continue
            if words[i][2] in ("at", "the", "in", "of", "for", "from", "and", "best", "top") or not (club := store.club(phrase)):
                continue
            if n == 1 and phrase in STOP:      # "nice chart of Saka", but "at Nice" and "Nice top scorers"
                after = words[i + 1][2] if i + 1 < len(words) else ""
                if not (i and (words[i - 1][2] in ("at", "for", "from", "of", "in") or text[words[i][0]].isupper())) and after not in ("top", "best", "scorers", "goals", "assists", "players", "strikers"):
                    continue
            free[i:i + n] = [False] * n
            found[i] = (club, words[i][0], words[i + n - 1][1])
    for _, a, b in sorted(found.values(), key=lambda f: -f[1]):
        text = f"{text[:a]} the {text[b:]}"
    return list(dict.fromkeys(found[i][0] for i in sorted(found))), text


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


def _every(t: str) -> tuple[list[str], str]:
    """(the leagues named, in the order typed; the text without them)."""
    at = {}
    for k, v in sorted(LEAGUE_WORDS.items(), key=lambda x: -len(x[0])):
        if m := re.search(rf"\b{k}\b", t):
            at.setdefault(v, m.start())
            t = re.sub(rf"\b{k}\b", lambda x: " " * len(x.group(0)), t)
    return sorted(at, key=at.get), t


def find_top(store: DataStore, text: str, stats: list[str], position: list[str], asked_for: dict | None = None, unknown: bool = False,
             clubs: list[str] | None = None) -> dict | None:
    """"top 10 scorers in La Liga", "young midfielders by interceptions" -> a leaderboard request, or None. asked_for:
    the conditions lists.read() found. unknown: a word is left that may be a name, so only a clear request counts."""
    t, want = " ".join(text.lower().split()), asked_for or lists.read("")
    leagues, _ = _every(t)
    leagues = [want["league"]] * bool(want["league"]) + leagues
    club = clubs[0] if clubs else None
    stat_words, narrowed = [s for s in stats if s in TOP_STATS], any(want[k] is not None for k in ("country", "born_from", "born_to", "max_value", "min_value", "over_age", "under_age")) or bool(want.get("contract"))
    clean = re.search(r"\bclean sheets?\b", t)
    named = bool(stat_words or want["cards"] or clean or want.get("bargain") or want.get("counted"))
    if not (TOP_WORDS.search(t) or want.get("bargain") or want.get("counted") or (not unknown and (position or narrowed or (LIST_WORDS.search(t) and (named or leagues or club or not re.search(r"\bplayers\b", t)))
                                                    or (named and (leagues or club or want["season"] or want["competition"]))))):
        return None
    notes = list(want["notes"])
    if len(leagues) > 1:
        notes.append(f"A list covers one league or all five, so this is {leagues[0]} and {_and(leagues[1:])} was left out.")
    if clubs and len(clubs) > 1:
        notes.append(f"A list covers one club at a time, so this is {club} and {_and(clubs[1:])} {'was' if len(clubs) == 2 else 'were'} left out.")
    age = re.search(r"\b(?:under|below|younger than|u)[ -]?(\d\d)s?\b", t)
    n = re.search(r"\btop (\d+)\b", t) or re.search(r"\b(\d+) (?:best|top|highest|cheapest|priciest|oldest|youngest|lowest|worst|most|players)\b", t)
    one_season = bool(want["season"] or want["competition"])

    # which stat
    order = "asc" if LOWEST_WORDS.search(t) or re.search(r"\byoungest\b", t) else "desc"
    limit_on_price = want["max_value"] is not None or want["min_value"] is not None
    if limit_on_price and len(stat_words) > 1:
        stat_words = [s for s in stat_words if s != "actual_value_m"]          # "strikers worth under 20 million by goals"
    default = "actual_value_m" if limit_on_price or want.get("contract") else "gls_per90" if not position else "psxg_net_per90" if position == ["GK"] else radar_metrics(position[0], store.players.columns)[0]
    if not stat_words and default in STOPPED and _has_season(store, "chances"):
        default = "chances"
    if one_season and not stat_words and default not in SEASON_OF and default not in SEASON_STATS:
        default = "tkl_per90" if set(position) <= {"CB", "FULLBACK", "CDM"} else "g_plus_a" if "gls_per90" in store.players.columns else default
    stat = want["cards"] or ("clean_sheets" if clean else stat_words[0] if stat_words else default)
    if re.search(r"\b(oldest|youngest)\b", t) and "age_clean" in stat_words:
        stat = "age_clean"
    if want.get("bargain"):
        stat, order = "edge_z", "asc" if want["bargain"] == "over" else "desc"
    elif want.get("counted"):
        stat, order = want["counted"], "asc" if want.get("unlucky") else "desc"
        stat_words = [s for s in stat_words if s not in ("prgc_per90", "xag_per90", "gls_per90", "xg_per90")] if stat != "dribbles" else [s for s in stat_words if s != "prgc_per90"]
    dropped = [TOP_STATS[s] for s in stat_words if s != stat and not (stat == "edge_z" and s == "actual_value_m")]

    # totals of one season, or per match over recent ones
    totals = one_season or SEASON_WORDS.search(t) or stat in SEASON_STATS or (stat_words and stat in ("gls_per90", "ast_per90"))        # "top 5 assists" is a count
    per_match = re.search(r"\bper (90|game|match)\b", t)
    if order == "asc" and stat not in SEASON_STATS and not one_season:
        totals = False                       # hundreds of players have no goals yet
    season = bool(totals) and (stat in SEASON_STATS or stat in SEASON_OF) and (one_season or stat in SEASON_STATS or not per_match) and (one_season or _has_season(store, SEASON_OF.get(stat, stat)))
    if season:
        both = {"gls_per90", "ast_per90"} <= set(stat_words) and not want["cards"]
        dropped = [d for d in dropped if not both or d not in ("goals", "assists")]
        stat = "g_plus_a" if both else SEASON_OF.get(stat, stat)
        if per_match:
            notes.append("This counts totals for one season, not numbers per match.")
    elif one_season:
        when = " and ".join([lists.span(want["season"])] * bool(want["season"]) + ["the Champions League"] * bool(want["competition"]))
        notes.append(f"{'Prices here are' if stat in ('actual_value_m', 'edge_z') else 'Ages here are' if stat == 'age_clean' else f'We have {TOP_STATS[stat]}'} "
                     f"{'only today’s' if not stat.endswith('_per90') else 'only over recent league seasons together'}, so {when} {'were' if want['season'] and want['competition'] else 'was'} left out.")
    if dropped:
        notes.append(f"A list ranks one stat, so {_and(dropped)} {'was' if len(dropped) == 1 else 'were'} left out.")
    if want["competition"] and season and leagues:
        notes.append(f"The Champions League list covers every club in it, so {leagues[0]} was left out.")
        leagues = []
    return {"stat": stat, "basis": "season" if season else "per90", "limit": min(25, max(3, int(n.group(1)))) if n else 10, "position": position,
            "league": leagues[0] if leagues else None, "club": club, "notes": notes, "named": named or limit_on_price,
            "under_age": want["under_age"] or float(age.group(1)) if age or want["under_age"] else 20.0 if "teenage" in t else 23.0 if re.search(r"\b(young|wonderkids?)\b", t) else None,
            "order": order, "contract": want.get("contract"), "side": want.get("side") if set(position) <= {"FULLBACK", "WINGER"} and position else None, **{k: want[k] if season else None for k in ("season", "competition")},
            **{k: want[k] for k in ("country", "born_from", "born_to", "over_age", "max_value", "min_value")}}


def _this_season(store: DataStore) -> str | None:
    if store.race is not None and len(store.race) and "season" in store.race.columns:
        return str(store.race["season"].iloc[0])
    return next(iter(lists.season_files()), None)


def _has_season(store: DataStore, stat: str) -> bool:
    """Is this counted for the season under way?"""
    if store.race is not None and len(store.race) and SEASON_STATS[stat][0] in store.race.columns:
        return True
    df = lists.season_totals(now) if (now := _this_season(store)) else None
    return df is not None and SEASON_STATS[stat][0] in df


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
    text = re.sub(r"\b(under|below|over|above) (?:the )?(?:age(?: of)?|aged) (?=\d\d\b)", r"\1 ", text, flags=re.I)      # "under the age of 23" isn't "aged 23"
    full = text
    in_box = any(a in text for a in STAT_ALIASES["box_per90"])                  # those touches we do have
    text, missing = _cut(text, [m for m in MISSING_STATS if not (in_box and m == "touches")])
    negated = lists.NEGATED.search(text)
    clubs, text = find_clubs(text, store)
    ends = CONTRACT.search(text)
    side = SIDE.search(text)
    text = CONTRACT.sub(" ", text)
    want = lists.read(text)
    want["contract"] = int(ends.group(1)) if ends and (ends.group(1) or "").isdigit() else int((_this_season(store) or f"{pd.Timestamp.now().year}")[-4:]) if ends else None
    want["side"] = {"l": "Left", "r": "Right"}[(side.group(1) or side.group(2))[0].lower()] if side else None
    want["unlucky"], lucky = bool(UNLUCKY.search(text)), LUCKY.search(text)
    want["counted"] = "over_xg" if want["unlucky"] or lucky else next((k for k, words in COUNTED.items() if words.search(text)), None)
    text, under = UNDER.subn(" ", UNLUCKY.sub(" ", LUCKY.sub(" ", want["text"])))
    text, over = OVER.subn(" ", text)
    want["bargain"] = "under" if under else "over" if over else None
    position, text = find_positions(text)
    got = find_players(re.sub(r"\bclean sheets?\b", " ", text, flags=re.I), store)
    players, notes, suggestions = got["players"], got["notes"], got["suggestions"]
    if missing:
        missing = list(dict.fromkeys(SAID_AS.get(m, m) for m in missing))
        notes.insert(0, f"We don't have {' or '.join(missing)}, so that was left out.")
    stats = find_stats(text, columns)
    source = "rules"
    nothing = lambda why, go=None: {"players": [], "stats": [], "chart": "bar", "notes": [*notes, why], "source": source, "suggestions": [], "top": None, "go": go or []}      # noqa: E731
    if (page := _another_page(full, players, clubs, stats)):
        notes, suggestions = [], []
        return nothing(*page)
    if players and LIKE.search(full) and (len(players) == 1 or not (stats or re.search(r"\b(compare[ds]?|vs|versus|against)\b", full, re.I))):
        return nothing("A chart can't search for similar players, but StatTrick can. This opens the closest matches.", _look_alikes(players, want, full))
    if not players and not suggestions and notes and LIKE.search(full) and "isn't in our data" in notes[-1]:      # "who is the next Messi" isn't a list of goals
        return nothing("So there is nobody to compare with. Try 'players like Lamine Yamal'.")
    # club and league words are understood; what is left may be a name or a condition we don't know
    understood = [w for k in LEAGUE_WORDS if re.search(rf"\b{k}\b", search_key(text)) for w in k.split()] + [w for g in _ngrams(" ".join(got["rest"]), 3) if g in LEAGUE_WORDS for w in g.split()]
    unknown = [w for w in got["rest"] if w not in understood and not re.fullmatch(r"u\d\ds?", w)]

    if not stats and TABLES.search(full) and (not players or not find_players(TABLES.sub(" ", text), store)["players"]):      # "who will win" isn't Will Hughes
        return nothing("StatTrick doesn't have league tables, fixtures or results: it is about players. Try 'top scorers in the Premier League'.")
    if not players and not suggestions and len(stats) > 1 and not negated and re.search(r"\b(vs|v|versus|against|scatter|plot)\b", full, re.I):
        return _two_stats(stats, position, clubs, want, notes, unknown, text)
    if not players and not suggestions and (top_ := find_top(store, text, stats, position, want, bool(unknown), clubs)):
        said, named = top_.pop("notes"), top_.pop("named")
        if missing and not named:              # a list of goals is no answer to "most trophies"
            notes.pop(0)
            return nothing(f"We don't have {' or '.join(missing)}, so there is nothing to rank. Try 'top scorers' or 'most tackles'.")
        if negated:                    # the list would show exactly what was meant to be left out
            return nothing(f"Lists here can't leave anything out, so there is no chart for '{negated.group(0)}'. Ask for what you do want, e.g. 'top scorers in La Liga'.")
        if not named and re.search(r"\bworst\b|\bbest\b|\btop\b", full, re.I) and (re.search(r"\bworst\b", full, re.I) or (position and set(position) <= {"CB", "FULLBACK", "CDM"})):
            word = "worst" if re.search(r"\bworst\b", full, re.I) else "best"
            by = ["saves", "clean sheets", "goals prevented"] if position == ["GK"] else ["tackles", "interceptions", "assists"] if position == ["FULLBACK"] else ["tackles", "interceptions", "clearances"] if position and set(position) <= {"CB", "FULLBACK", "CDM"} else ["goals", "assists", "tackles"]
            if word == "worst":
                kinder = re.sub(r"\bworst\b", "best", full, flags=re.I)
                return nothing("No single number says who is worst, and a low count often just means a different job. Try the top of the list instead.",
                               [{"to": f"/studio?ask={quote(f'{kinder} by {b}')}", "label": f"Most {b}"} for b in by])
            return nothing("Best at what? No single number says it for defenders, so pick one.", [{"to": f"/studio?ask={quote(f'{full} by {b}')}", "label": f"Most {b}"} for b in by])
        if (absent := [w for w in want["left_out"] if NOT_HERE.search(w)]):
            return nothing(f"We don't have numbers for {_and(absent)}: StatTrick covers the top five leagues and the Champions League, one season at a time. Try 'top scorers this season'.")
        if (gone := _not_held(top_)):
            return nothing(gone)
        notes += said
        left = [*want["left_out"], *(f"'{w}'" for w in unknown[:3])]
        plain = not named and not position and not any(top_[k] for k in ("country", "born_from", "born_to", "under_age", "over_age", "season", "competition", "club", "contract"))
        if plain and re.search(r"\b(teams?|clubs?)\b", full, re.I):
            return nothing("Charts here compare players, not clubs. Try 'top scorers at Arsenal'.")
        if plain and left:                     # the part we can't follow was the whole question
            return nothing(f"A list here can't follow {_and(left)}. Try a league, a position, a nationality or an age, e.g. 'best Spanish midfielders'.")
        if left:
            notes.append(f"A list here can't follow {_and(left)}, so {'that was' if len(left) == 1 else 'they were'} left out.")
        if top_["basis"] == "per90" and "this season" in text.lower() and top_["stat"].endswith("_per90"):
            notes.append("This season's totals aren't in our data for this, so it ranks per-90 rates over recent seasons.")
        if not named:
            notes.append(f"No stat named, so this ranks {SEASON_STATS[top_['stat']][1] if top_['stat'] in SEASON_STATS else TOP_STATS[top_['stat']]}. Add one, e.g. 'best strikers by assists'.")
        return {"players": [], "stats": [top_["stat"]], "chart": "top", "notes": notes, "source": source, "suggestions": [], "top": top_}

    if missing and not players and not suggestions and not stats:
        notes.pop(0)
        return nothing(f"We don't have {' or '.join(missing)}, so there is nothing to draw. Try 'top scorers' or 'most tackles'.")

    go = []
    if players and want["bargain"]:            # "is Pedri overpriced?"
        stats = stats or [s for s in ("actual_value_m",) if s in columns]
        go = [{"to": f"/player/{quote(p, safe='')}?tab=price", "label": f"{p}: price against our estimate"} for p in players]
        notes.append("This chart shows the market price. Whether that is too much is on the player's page.")
    if players:
        dropped = [*([lists.span(want["season"])] if want["season"] else []), *(["the Champions League"] if want["competition"] else [])]
        if dropped:
            notes.append(f"Player charts use recent league seasons together, so {_and(dropped)} {'was' if len(dropped) == 1 else 'were'} left out. Lists can do it: 'top scorers in {dropped[0]}'.")
        if want["cards"]:
            notes.append(f"We only have {SEASON_STATS[want['cards']][1]} for lists, e.g. 'most yellow cards in La Liga', so that was left out.")
    text = full                                # "over the last 3 years" says which chart suits the players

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

    if (got["rest"] or clubs) and source == "rules":
        if (understood or clubs) and not players and not suggestions:
            notes.append("Charts here compare players, not clubs. Try 'top scorers at Arsenal'.")
            if clubs:
                return nothing(notes.pop(), _club_pages(clubs))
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
            "top": None, "go": go}


def _club_pages(clubs: list[str]) -> list[dict]:
    return [{"to": f"/team/{quote(c, safe='')}", "label": f"{c}: squad and prices"} for c in clubs[:4]]


def _another_page(text: str, players: list[str], clubs: list[str], stats: list[str]) -> tuple[str, list[dict]] | None:
    """(why there is no chart, the pages to open instead) for a question that isn't one for a chart."""
    if BALLON.search(text):
        return "The Ballon d'Or race has its own page, with every contender's score explained.", [{"to": "/ballon-dor", "label": "See the Ballon d'Or race"}]
    if BEST_XI.search(text) and not players:
        return "StatTrick can't pick a team. The Ballon d'Or race ranks this season's best players one by one.", [{"to": "/ballon-dor", "label": "See the Ballon d'Or race"}]
    if FREE_AGENTS.search(text) and not players:
        return "Everyone here plays for a club, so there is no list of free agents. We can list whose contract ends this season.", [{"to": f"/studio?ask={quote('players out of contract this season')}", "label": "Contracts ending this season"}]
    if SIGN.search(text) and not players:
        return "What a club needs has its own page: where the squad is short, and who could help.", \
            [{"to": f"/gaps?{urlencode({'club': c})}", "label": f"What {c} need"} for c in clubs[:4]] or [{"to": "/gaps", "label": "What a club needs"}]
    if DEALS.search(text) and not players:
        return "We don't have transfer fees, only what each player is worth today. Try 'most valuable players'.", [{"to": "/news", "label": "Transfer news"}]
    if TEAMS.search(text) and players and not stats and re.search(r"\b(for|suits?|fits?)\b", text, re.I):
        return "How well a club suits a player is on the player's page, under Club fit.", [{"to": f"/player/{quote(p, safe='')}", "label": p} for p in players]
    if TEAMS.search(text) and not players:
        ages = [{"to": "/stories", "label": "Youngest and oldest squads"}] if re.search(r"\b(young|old|age)", text, re.I) else []
        return "Charts here compare players, not clubs. A club's squad, prices and ages are on its own page.", _club_pages(clubs) or [*ages, {"to": "/team", "label": "Squad and prices"}]
    if RECENT.search(text) and not players:
        return "We have totals for whole seasons, not for the last few games. Try 'top scorers this season'.", [{"to": "/stories", "label": "Who is hot and who is cold"}]
    if AT_AGE.search(text) and players:
        q = urlencode([*(("player", p) for p in players), ("stat", next((s for s in stats if s.endswith("_per90")), "gls_per90")), ("chart", "line")])
        return "We can't compare players at the same age. We can show them season by season.", [{"to": f"/studio?{q}", "label": f"{_and([p.split()[-1] for p in players])}, season by season"}]
    if re.search(r"\bcontracts?\b", text, re.I) and players:
        return "How long a contract runs is at the top of the player's page.", [{"to": f"/player/{quote(p, safe='')}", "label": p} for p in players]
    return None


def _look_alikes(players: list[str], want: dict, text: str) -> list[dict]:
    """Where the closest matches are: the player's page, or Find a replacement when there is a price or an age to keep to."""
    limits = {}
    if want["max_value"]:
        limits["budget"] = f"{min(200, max(1, round(want['max_value'])))}"
    if want["under_age"]:
        limits["age"] = f"{min(36, max(17, round(want['under_age']) - 1))}"
    if limits or re.search(r"\b(cheap\w*|replac\w+|alternatives?)\b", text, re.I):
        return [{"to": f"/replace?{urlencode({'player': p, **limits})}", "label": f"Who could replace {p}"} for p in players]
    return [{"to": f"/player/{quote(p, safe='')}?tab=similar", "label": f"Players like {p}"} for p in players]


def _two_stats(stats: list[str], position: list[str], clubs: list[str], want: dict, notes: list[str], unknown: list[str], text: str) -> dict:
    """"xG vs goals Premier League": both stats at once, a dot for everyone there."""
    leagues, _ = _every(" ".join(text.lower().split()))
    leagues = [want["league"]] * bool(want["league"]) + leagues
    if len(stats) > 2:
        notes.append(f"This chart shows two stats at a time, so {_and([TOP_STATS.get(s, s) for s in stats[2:]])} {'was' if len(stats) == 3 else 'were'} left out.")
    if len(leagues) > 1:
        notes.append(f"This covers one league or all five, so this is {leagues[0]} and {_and(leagues[1:])} was left out.")
    if len(clubs) > 1:
        notes.append(f"This covers one club at a time, so this is {clubs[0]} and {_and(clubs[1:])} was left out.")
    left = [*want["left_out"], *([lists.span(want["season"])] if want["season"] else []), *(["the Champions League"] if want["competition"] else []), *([want["country"]] if want["country"] else []),
            *(["the price"] if want["max_value"] is not None or want["min_value"] is not None else []), *(["the age"] if want["under_age"] or want["over_age"] else []),
            *(["the birth year"] if want["born_from"] or want["born_to"] else []), *(f"'{w}'" for w in unknown[:3])]
    if left:
        notes.append(f"A chart of two stats can't follow {_and(left)}, so {'that was' if len(left) == 1 else 'they were'} left out.")
    return {"players": [], "stats": stats[:2], "chart": "scatter", "notes": notes, "source": "rules", "suggestions": [], "top": None, "go": [],
            "field": {"league": leagues[0] if leagues else None, "club": clubs[0] if clubs else None, "position": position}}


def _not_held(top_: dict) -> str | None:
    """Why there is no list for that season, or None."""
    if top_["basis"] != "season" or not top_["season"]:
        return None
    ucl, stat = top_["competition"] == "ucl", top_["stat"]
    held = lists.recorded_from(stat, ucl)
    if top_["season"] in held or not held:
        return None
    what, where = SEASON_STATS[stat][1], " in the Champions League" if ucl else ""
    return f"We don't have {what}{where} for {lists.span(top_['season'])}. We have them from {lists.span(held[-1])} to {lists.span(held[0])}" \
           + (f", without {_and([lists.span(x) for x in gaps])}." if (gaps := [x for x in lists.season_files(ucl) if held[-1] < x < held[0] and x not in held]) else ".")


def _played_lately(df: pd.DataFrame) -> pd.DataFrame:
    """Recent seasons weigh more, so for someone who hardly plays now an hour decides the number. eff_min counts minutes the same way."""
    return df[_num(df["eff_min"]).fillna(0) >= TOP_DETAIL_MINUTES] if "eff_min" in df.columns else df


def _pool(df: pd.DataFrame, players: list[str]) -> pd.DataFrame:
    """Who to draw around the chosen players: active this season with a few games behind them (the store has
    already blanked stats that rest on fewer)."""
    keep = df["active_now"].astype(bool)
    if "min" in df.columns:
        keep &= _num(df["min"]) >= DETAIL_MIN
    return df[keep | df["player"].isin(players)]


def _and(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _fits(rows: pd.DataFrame, position: list[str], under_age: float | None, over_age: float | None = None, country: str | None = None,
          born_from: int | None = None, born_to: int | None = None, max_value: float | None = None, min_value: float | None = None,
          contract: int | None = None, side: str | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(the rows that fit, those that might). Players without a StatTrick page may have no age, nationality or price, and
    only a rough position letter: enough for "defenders", not for "strikers"."""
    yes, no = pd.Series(True, index=rows.index), pd.Series(False, index=rows.index)

    def need(known, good):
        nonlocal yes, no
        yes, no = yes & known & good, no | (known & ~good)

    if position:
        letters = rows["letters"] if "letters" in rows.columns else pd.Series(None, index=rows.index)
        can = [{p} if isinstance(p, str) else set().union(*(LETTERS.get(x, set()) for x in str(t).split())) for p, t in zip(rows["pos_clean"], letters)]
        yes &= pd.Series([bool(c) and c <= set(position) for c in can], index=rows.index)
        no |= pd.Series([bool(c) and not c & set(position) for c in can], index=rows.index)
    age = _num(rows["age_clean"])
    if under_age:
        need(age.notna(), age < under_age)
    if over_age:
        need(age.notna(), age >= over_age)
    if country:
        need(rows["country"].notna(), rows["country"] == country)
    if born_from or born_to:
        year = _num(rows["born_year"])
        need(year.notna(), (year >= (born_from or 0)) & (year <= (born_to or 9999)))
    if contract:
        need(rows["contract"].notna(), _num(rows["contract"]) == contract)
    if side:
        need(rows["side"].notna(), rows["side"] == side)
    if max_value is not None or min_value is not None:
        price = _num(rows["price"])
        need(price.notna(), (price <= (max_value if max_value is not None else float("inf"))) & (price >= (min_value or 0)))
    return rows[yes], rows[~yes & ~no]


def _season_rows(store: DataStore, stat: str, season: str | None, ucl: bool, league: str | None) -> pd.DataFrame | None:
    """One season's totals, a row per player: fotmob_id, name, squad (the club then), league, value, minutes."""
    now, col = _this_season(store), SEASON_STATS[stat][0]
    df = store.players
    if not ucl and season in (None, now) and store.race is not None and len(store.race) and col in store.race.columns:
        r = store.race.reset_index(drop=True)
        link = r["player_name"].map(_name_linker(df["player"], store.names))
        get = lambda c: r[c] if c in r.columns else pd.Series(None, index=r.index, dtype=object)      # noqa: E731
        return pd.DataFrame({"fotmob_id": _num(get("fotmob_id")), "name": r["player_name"], "_link": link, "squad": clubs_now(store, link, r["team_title"]), "letters": get("position"),
                             "league": get("league"), "value": _num(r[col]), "minutes": _num(get("time")), "games": _num(get("games")),
                             "known_position": get("fotmob_position"), "known_age": _num(get("fotmob_age"))})
    f = lists.season_totals(season or now, ucl) if season or now else None
    if f is None or col not in f:
        return None
    f = f[f["league"] == league] if league else f
    f = f.assign(value=_num(f[col]), club=f["team_title"].astype(str).map(lambda c: store.club(c) or canon_club(c)))
    # a player who changed league in January has a row for each: add them up
    out = f.sort_values("time", ascending=False).groupby("fotmob_id", sort=False).agg(
        name=("player_name", "first"), squad=("club", lambda c: " / ".join(dict.fromkeys(c))), league=("league", "first"), value=("value", lambda v: v.sum(min_count=1)),
        minutes=("time", "sum"), games=("games", "sum")).reset_index()
    if stat not in lists.DECIMAL_TOTALS:
        out["value"] = out["value"].round()      # FotMob gives some counts per match only, so they come back as 57.96
    ids = {}
    if "fotmob_id" in df.columns:
        ids = {float(i): p for i, p in zip(_num(df["fotmob_id"]), df["player"]) if pd.notna(i)}
    out["_link"] = out["fotmob_id"].astype(float).map(ids).astype(object)
    out["minutes"] = out["minutes"].where(out["minutes"] > 0)
    out["letters"] = out["known_position"] = out["known_age"] = None
    return out


def _about(n_from, n_to) -> str:
    return f"born in {n_from}" if n_from == n_to else f"born in {n_from} or later" if n_from and not n_to else f"born in {n_to} or earlier" if n_to and not n_from else f"born between {n_from} and {n_to}"


def _euros(v: float) -> str:
    return f"€{v:.0f}M" if v >= 10 or v == int(v) else f"€{v:.1f}M" if v >= 1 else f"€{v * 1000:.0f}K"


def top(store: DataStore, stat: str, basis: str = "per90", limit: int = 10, position: list[str] | None = None, league: str | None = None,
        club: str | None = None, under_age: float | None = None, season: str | None = None, competition: str | None = None, country: str | None = None,
        born_from: int | None = None, born_to: int | None = None, over_age: float | None = None, max_value: float | None = None,
        min_value: float | None = None, order: str = "desc", contract: int | None = None, side: str | None = None) -> dict:
    """A ranked list. basis "season": totals of one season (this one unless `season` says so) in the leagues or the
    Champions League (competition "ucl"). basis "per90": rates over recent seasons, market prices and ages."""
    df = store.players
    notes = []
    position = [p for p in position or [] if p in set(df["pos_clean"])]
    typed_club, club = club, (store.club(club) or canon_club(club)) if club else None
    ucl, low = competition == "ucl", order == "asc"
    now = _this_season(store)
    past = bool(season) and season != now
    if ucl:
        league = None
    raw = _season_rows(store, stat, season, ucl, league) if basis == "season" and stat in SEASON_STATS else None
    if basis == "season" and raw is None and not past and not ucl:
        basis, stat = "per90", next((k for k, v in SEASON_OF.items() if v == stat), stat)
        notes.append("This season's totals aren't available for this, so it shows per-90 rates over recent seasons.")
    pages = df[["player", "pos_clean", "age_clean"]].assign(price=_num(df["actual_value_m"]) if "actual_value_m" in df.columns else None,
                                                            _id=_num(df["fotmob_id"]) if "fotmob_id" in df.columns else None)
    seasons = lists.recorded_from(stat, ucl) if stat in SEASON_STATS else []
    if basis == "season":
        label = SEASON_STATS[stat][1]
        when = ("in the Champions League " if ucl and club else "") + (f"in {lists.span(season)}" if past else "this season")
        games = None if raw is None else raw["games"].max()
        shown = lists.span(season) if past else str(store.race["season"].iloc[0]) if store.race is not None and len(store.race) and "season" in store.race.columns else season or now or "This season"
        source = f"{shown}, {'Champions League' if ucl else 'league'} games only" + (f", up to {int(games)} played" if pd.notna(games) and games and not past else "")
        stat_label, tail = f"{label[:1].upper()}{label[1:]} {when}", f"for {label} {when}"
        if raw is None:
            rows = pd.DataFrame(columns=["player", "squad", "league", "pos_clean", "age_clean", "value", "minutes", "linked", "fotmob_id", "name", "price"])
            notes.append(_not_held({"basis": basis, "season": season or now, "competition": competition, "stat": stat}) or f"We don't have {label} for that.")
        else:
            rows = raw.merge(pages.rename(columns={"player": "_link"}), on="_link", how="left")
            for c, known in (("pos_clean", "known_position"), ("age_clean", "known_age")):        # no StatTrick page, but FotMob knows
                rows[c] = rows[c].where(rows[c].notna(), rows[known])
            rows["fotmob_id"] = rows["fotmob_id"].where(rows["fotmob_id"].notna(), rows["_id"])
            rows["player"] = rows["_link"].where(rows["_link"].notna(), rows["name"])
            rows["linked"] = rows["_link"].notna()
            if league:
                rows = rows[rows["league"].astype(str) == league]
            elif not ucl and past and len(have := sorted(raw["league"].unique())) < 5:
                notes.append(f"For {lists.span(season)} we only have {_and([IN_TITLES.get(h, h) for h in have])}.")
            if low:
                rows = rows[_num(rows["minutes"]) >= TOP_DETAIL_MINUTES]
    else:
        if stat not in df.columns or stat not in TOP_STATS:
            notes.append("That stat isn't recorded, so this ranks goals per full match.")
            stat = "gls_per90"
        label, money, ages, bargain = TOP_STATS[stat], stat == "actual_value_m", stat == "age_clean", stat == "edge_z"
        rows = _pool(df, []).assign(value=lambda d: _num(d[stat]), linked=True, name=lambda d: d["player"],
                                    price=lambda d: _num(d["actual_value_m"]) if "actual_value_m" in d.columns else None).rename(columns={"min": "minutes"})
        if "fotmob_id" not in rows.columns:
            rows["fotmob_id"] = None
        if stat.endswith("_per90"):
            rows = _played_lately(rows)
        if stat in DETAILED_STATS and "detail_minutes" in rows.columns:
            rows = rows[rows["detail_minutes"] >= TOP_DETAIL_MINUTES].assign(minutes=lambda d: d["detail_minutes"])
        elif not money and not ages and "minutes" in rows.columns:
            rows = rows[_num(rows["minutes"]) >= TOP_DETAIL_MINUTES]
        if not ages and (stat in KEEPER_STATS or stat not in (*GK_RANKED, "actual_value_m", "edge_z")):
            rows = rows[(rows["pos_clean"] == "GK") == (stat in KEEPER_STATS)]
        if bargain:                            # the same guards as Find bargains, for any age
            sure = rows["match_method"].isin(SURE_MATCHES) if "match_method" in rows.columns else True
            rows = rows[sure & ~rows["moved"] & (_num(rows["minutes"]) >= BARGAIN_MINUTES) & (_num(rows["outside_band"]) == (-1 if low else 1))]
            if low:
                notes.append("Our estimate runs low for the most famous players, so part of the gap can be ours.")
        stat_label = "Market value" if money else "Bargain score" if bargain else "Age" if ages else f"{label[:1].upper()}{label[1:]} per full match"
        tail = "by market value" if money else f"for {label} per full match"
        source = "FotMob and Transfermarkt, averaged" if money else "FotMob" if ages else "FotMob and Transfermarkt prices against our estimates" if bargain else "Recent seasons count more"
        if stat.endswith("_per90") and stat in store.timeline.columns and len(rows) and "minutes" in rows.columns:
            on = profile_seasons(store.timeline).loc[lambda t: t[stat].notna(), "season"].astype(str)
            if len(on):
                years = " to ".join(dict.fromkeys(f"{x[:4]}-{x[-2:]}" for x in (on.min(), on.max())))
                source = f"League games {years}, recent seasons count more. Players with {rows['minutes'].min() // 100 * 100:,.0f}+ minutes" \
                    if " to " in years else f"League games {years}. Players with {TOP_DETAIL_MINUTES}+ minutes"
                if stat in STOPPED and store.current_season and on.max() < store.current_season:
                    notes.append(f"Nobody has published {label} since {on.max()[:4]}-{on.max()[-2:]}, so this list stops there.")
        if league:
            rows = rows[rows["league"].astype(str) == league]
    if club:
        rows = rows[rows["squad"].astype(str).map(lambda s: club in s.split(" / "))]
        if rows.empty:
            notes.append(f"We have nobody at {typed_club} for this.")
    if len(rows):
        known = lists.facts(rows["fotmob_id"], rows["name"])
        rows = rows.assign(side=known["side"], contract=known["contract"], country=known["country"], born_year=known["born"].dt.year, pos_clean=rows["pos_clean"].where(rows["pos_clean"].notna(), known["position"]),
                           letters=(rows["letters"] if "letters" in rows.columns else known["letter"]))
        rows["letters"] = rows["letters"].where(rows["letters"].notna(), known["letter"])
        # someone's age when that season began; today's age for this season
        day = pd.Timestamp(int(season[:4]), 8, 1) if past else pd.Timestamp.now()
        age = (day - known["born"]).dt.days / 365.25
        rows["age_clean"] = age if past else _num(rows["age_clean"]).where(_num(rows["age_clean"]).notna(), age)
        if past and (under_age or over_age):
            notes.append(f"Ages are from the start of {lists.span(season)}.")
        if low and basis == "season" and "GK" not in position and stat not in lists.KEEPER_TOTALS:
            rows = rows[(rows["pos_clean"] != "GK") & (rows["letters"].astype(str) != "GK")]
        if stat == "age_clean":
            rows["value"] = _num(rows["age_clean"])
    # an outfield player has no saves or goals prevented: FotMob writes 0
    keep = rows["value"].notna() & (rows["value"] != 0 if stat in lists.KEEPER_TOTALS else (rows["value"] > 0) | (stat in KEEPER_STATS) | low)
    by = ["value", *(["minutes"] if "minutes" in rows.columns else [])]
    rows = rows[keep].sort_values(by, ascending=[low, not low][:len(by)] if low else [False, True][:len(by)])
    rows, unsure = _fits(rows, position, under_age, over_age, country, born_from, born_to, max_value, min_value, contract, side) if len(rows) else (rows, rows)
    # someone we can't place matters only with enough to make the list
    edge = rows["value"].iloc[limit - 1] if len(rows) >= limit else float("inf") if low else 0
    unsure = unsure[unsure["value"] <= edge] if low else unsure[unsure["value"] >= edge]
    if stat == "age_clean":
        rows = rows.assign(value=rows["value"].floordiv(1))
        unsure = unsure.iloc[:0]
    out = {"chart": "top", "players": [], "stats": [stat], "basis": basis, "stat_label": stat_label, "source": source, "notes": notes, "seasons": seasons,
           "title": "No clear bargain fits that right now. Try a wider age, price or league." if stat == "edge_z" and not low else "Nobody in our data fits that.", "rows": [], "left_out": len(unsure)}
    show = lambda v: _euros(v) if stat == "actual_value_m" else f"{v:.0f}" if stat == "age_clean" or (stat in SEASON_STATS and stat not in lists.DECIMAL_TOTALS) else f"{v:.2f}" if basis == "per90" else f"{v:.1f}"      # noqa: E731
    if len(unsure):
        named = [f"{p} ({show(v)})" for p, v in zip(unsure["player"].head(3), unsure["value"])]
        named += [f"{len(unsure) - 3} more"] if len(unsure) > 3 else []
        what = [*["exact position"] * bool(position), *["age"] * bool(under_age or over_age or born_from or born_to), *["nationality"] * bool(country),
                *["price"] * (max_value is not None or min_value is not None), *["contract"] * bool(contract), *["side"] * bool(side)]
        ranks = "This ranks only players StatTrick prices." if not past and not ucl and not country and not (born_from or born_to) else "This ranks only players we have those details for."
        notes.append(f"{ranks} {len(unsure)} {'other is' if len(unsure) == 1 else 'others are'} left out because we don't know their {' and '.join(what)}: {_and(named)}.")
    if rows.empty:
        return out
    who = (POSITION_NAMES.get(",".join(sorted(position))) or _and([POSITION_NAMES[p] for p in position])) if position else ""
    if side and who:                           # "left-backs", "right wingers"
        who = f"{side.lower()}-backs" if position == ["FULLBACK"] else f"{side.lower()} {who}"
    span = under_age and over_age and under_age > over_age       # "aged 19", "aged 20 to 23"
    before = ([f"under-{under_age:.0f}"] if under_age and not span else []) + ([lists.DEMONYMS.get(country, [country])[0]] if country else [])
    price = f"worth {_euros(min_value)} to {_euros(max_value)}" if min_value is not None and max_value is not None else f"worth up to {_euros(max_value)}" if max_value is not None \
        else f"worth {_euros(min_value)} or more" if min_value is not None else ""
    after = ([f"aged {over_age:.0f}" + (f" to {under_age - 1:.0f}" if under_age - over_age > 1 else "")] if span else [f"aged {over_age:.0f} or older"] if over_age else []) + ([_about(born_from, born_to)] if born_from or born_to else []) + ([f"{'now ' * past}{price}"] if price else []) + ([f"with a contract until {contract}"] if contract else [])
    who = " ".join([*before, who or ("players" if before or after else ""), *after]).strip()
    all_five = "the top five leagues" if basis != "season" or raw is None or not past or raw["league"].nunique() == 5 else _and([IN_TITLES.get(h, h) for h in sorted(raw["league"].unique())])
    where = club or ("the Champions League" if ucl else IN_TITLES.get(league, league) if league else all_five)
    best = rows["value"].iloc[0]
    first = rows.loc[rows["value"] == best, "player"].tolist() if stat != "age_clean" else rows["player"].head(1).tolist()
    lead = _and(first) if len(first) <= 3 else f"{len(first)} players"
    prefix = "" if not len(unsure) else "Among players StatTrick prices, " if notes[-1].startswith("This ranks only players StatTrick") else "Among players we have details for, "
    if low or stat == "age_clean":
        at = f"{'at' if club else 'in'} {where}"
        kind = {"age_clean": "youngest" if low else "oldest", "actual_value_m": "cheapest", "edge_z": "most overpriced"}.get(stat)
        title = f"the {kind} {who or 'players'} {at}: {lead}, {show(best)}" if kind else f"the lowest {stat_label[:1].lower()}{stat_label[1:]} {f'among {who} ' if who else ''}{at}: {lead}, {show(best)}"
        out["title"] = prefix + (title if prefix else title[:1].upper() + title[1:])
    else:
        verb = "led" if past else "leads" if len(first) == 1 else "lead"
        scope = f"{where}'s {who}" if who and club else f"{who} in {where}" if who else where
        out["title"] = f"{prefix}{lead} {verb} {scope} {tail}: {show(best)}"
    if stat == "over_xg" and low:
        out["title"] = f"{prefix}{lead} {'is' if len(first) == 1 else 'are'} the furthest below expected goals {f'among {who} ' if who else ''}{at} {when}: {show(best).replace('-', '−')}"
    if stat == "edge_z":                       # in euros, which say more than a score
        r = rows.iloc[0]
        euros = f"the market says {_euros(r['actual_value_m'])}, we say {_euros(r['predicted_value_m'])}"
        out["title"] = f"{out['title'].rsplit(':', 1)[0]}: {r['player']}. {euros[:1].upper()}{euros[1:]}" if low else f"{prefix}{r['player']} is the best bargain among {who or 'players'} {'at' if club else 'in'} {where}: {euros}"
    if len(first) > limit:
        notes.append(f"{len(first)} players share first place.")
    elif stat != "age_clean" and (tied := int((rows["value"].iloc[limit:] == rows["value"].iloc[min(limit, len(rows)) - 1]).sum())):
        notes.append(f"{tied} more {'player is' if tied == 1 else 'players are'} level with the last one shown, on {show(rows['value'].iloc[limit - 1])}.")
    out["rows"] = to_records(rows[[c for c in ["player", "squad", "league", "pos_clean", "value", "minutes", "linked"] if c in rows.columns]].head(limit))
    return out


def field(store: DataStore, stats: list[str], position: list[str] | None = None, league: str | None = None, club: str | None = None) -> dict:
    """Two stats for everyone in a league, a club or a position, with no player picked out."""
    df = store.players
    stats = list(dict.fromkeys(s for s in stats if s in df.columns and s in TOP_STATS))[:2]
    club, position = (store.club(club) or canon_club(club)) if club else None, [p for p in position or [] if p in set(df["pos_clean"])]
    out = {"chart": "scatter", "players": [], "stats": stats, "notes": [], "comparable": True, "positions": position, "points": []}
    if len(stats) < 2:
        return {**out, "notes": ["This chart needs two stats."]}
    pool = _pool(df, [])
    keepers = any(s in KEEPER_STATS for s in stats)
    pool = pool[pool["pos_clean"].isin(position) if position else (pool["pos_clean"] == "GK") == keepers]
    if "min" in pool.columns:                  # fewer minutes put the flukes on the edges
        pool = _played_lately(pool[_num(pool["min"]) >= TOP_DETAIL_MINUTES])
    if league:
        pool = pool[pool["league"].astype(str) == league]
    if club:
        pool = pool[pool["squad"] == club]
    x, y = stats
    pool = pool[_num(pool[x]).notna() & _num(pool[y]).notna()]
    who = POSITION_NAMES.get(",".join(sorted(position))) or (_and([POSITION_NAMES[p] for p in position]) if position else "goalkeepers" if keepers else "players")
    return {**out, "scope": f"{who} {f'at {club}' if club else f'in {IN_TITLES.get(league, league)}' if league else 'in the top five leagues'}", "min_minutes": TOP_DETAIL_MINUTES,
            "points": to_records(pool[["player", "squad", "pos_clean", x, y]].rename(columns={x: "x", y: "y"}))}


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
