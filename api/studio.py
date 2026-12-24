"""Chart Studio: turn a typed request ("compare Yamal and Saka on xA and carries") into a chart.

parse() reads the text with a rule-based parser first: player names are matched against the
database (accent- and case-insensitive, surnames too), stats against a list of aliases, the
chart type against keywords. Only when that finds no player and a Gemini key is set does it ask
the model, and then only for names and column ids, which are validated the same way. The model
never sees or produces numbers: every value on the chart comes from the database (data()).
"""
from __future__ import annotations

import re
from difflib import get_close_matches

import pandas as pd

from api import llm
from api.services import KEEPER_STATS, _num, radar_metrics, season_rollup, stat_percentile
from api.store import DataStore, to_records
from src.common import name_key

CHART_TYPES = ["radar", "bar", "scatter", "percentile", "line", "pizza", "swarm", "butterfly", "value"]
MAX_PLAYERS = 4
MAX_STATS = 15
FULL_CAREER_STATS = {"gls_per90", "ast_per90", "xg_per90", "xag_per90", "sh_per90", "sot_per90"}
POOL_MIN_MINUTES = 450         # five full games: one clearance in a minute on the pitch is 90 per 90

# "All recorded stats", in the order the pizza and butterfly group them. Keepers get their own list:
# attacking stats are zero for nearly all of them, and a zero would rank as a high percentile.
OUTFIELD_STATS = ["gls_per90", "xg_per90", "sh_per90", "sot_per90", "ast_per90", "xag_per90", "prgp_per90", "prgc_per90",
                  "tkl_per90", "int_per90", "blk_per90", "clr_per90", "aer_won_per90"]
KEEPER_PIZZA = ["saves_per90", "psxg_net_per90", "prgp_per90", "clr_per90", "aer_won_per90"]

# words people type -> column. Longest aliases are tried first ("xg chain" before "xg").
STAT_ALIASES = {
    "gls_per90": ["goals", "goal", "scoring"],
    "ast_per90": ["assists", "assist"],
    "xg_per90": ["xg", "expected goals"],
    "xag_per90": ["xa", "xag", "expected assists", "chance creation", "chances created", "key passes", "creativity"],
    "sh_per90": ["shots", "shooting", "shot volume"],
    "sot_per90": ["shots on target", "on target"],
    "prgc_per90": ["carries", "progressive carries", "carrying", "dribbles", "dribbling", "ball carrying"],
    "prgp_per90": ["progressive passes", "passes", "passing", "progression"],
    "tkl_per90": ["tackles", "tackling"],
    "int_per90": ["interceptions", "interception"],
    "clr_per90": ["clearances", "clearance"],
    "blk_per90": ["blocks", "blocking"],
    "aer_won_per90": ["aerials", "aerial duels", "headers", "aerial"],
    "saves_per90": ["saves", "shot stopping"],
    "psxg_net_per90": ["psxg", "goals prevented"],
    "actual_value_m": ["market value", "value", "price", "transfermarkt"],
    "predicted_value_m": ["model value", "performance value", "fair value"],
    "age_clean": ["age"],
    "min": ["minutes"],
}
# checked in this order: the more specific request wins
CHART_WORDS = {
    "swarm": ["swarm", "beeswarm", "distribution", "where does", "where do", "rank among", "compared to other", "spread"],
    "butterfly": ["head to head", "head-to-head", "h2h", "butterfly", "mirror"],
    "pizza": ["pizza", "wheel", "strengths"],
    "line": ["over time", "seasons", "season by season", "trend", "career", "history"],
    "scatter": ["scatter", "plot", "vs", "against", "versus"],
    "percentile": ["percentile", "percentiles", "how good"],
    "radar": ["radar", "spider", "profile"],
    "bar": ["bar", "bars", "side by side"],
}
VALUE_WORDS = re.compile(r"\b(value|price|worth)\b.*\b(over time|history|over the (years|seasons)|by season)\b"
                         r"|\bhistory of .*\b(value|price)\b")
VERSUS = ("vs", "against", "versus")          # between two players these mean "compare", not "scatter"
STOP = {"the", "and", "with", "for", "on", "of", "in", "compare", "vs", "versus", "show", "me", "a", "an", "chart",
        "this", "season", "per", "90", "between", "how", "does", "do", "plot", "players", "where", "rank", "his", "her",
        "their", "against", "other", "best", "worst", "ever", "most", "top", "who", "better", "strikers", "wingers", "midfielders", "defenders", "keepers"}
# chart and stat words are never surnames ("pizza" is one letter from "Piazza")
STOP |= {w for words in (*CHART_WORDS.values(), *STAT_ALIASES.values()) for phrase in words for w in name_key(phrase).split()}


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


def find_players(text: str, names: list[str]) -> tuple[list[str], list[str]]:
    """(players found, notes). Full names first, then unique surnames, then close spellings."""
    key = f" {name_key(text)} "
    keys = {n: name_key(n) for n in names}
    found = [n for n, k in sorted(keys.items(), key=lambda kv: -len(kv[1])) if len(k) > 3 and f" {k} " in key]
    notes = []
    where: dict[str, int] = {}
    covered = " ".join(keys[n] for n in found)
    by_last: dict[str, list[str]] = {}
    for n, k in keys.items():
        by_last.setdefault(k.split()[-1], []).append(n)
    words = [w for w in key.split() if len(w) > 2 and w not in STOP and w not in covered.split()]
    for w in words:
        cands = by_last.get(w)
        if cands is None and len(w) > 4:       # "best" is one letter from "Beste"; short words are rarely misspelt names
            close = get_close_matches(w, list(by_last), n=1, cutoff=0.85)
            cands = by_last.get(close[0]) if close else None
        if not cands:
            continue
        if len(cands) == 1:
            if cands[0] not in found:
                found.append(cands[0])
                where[cands[0]] = key.find(f" {w} ")
        else:
            notes.append(f"'{w}' matches {len(cands)} players ({', '.join(cands[:4])}); type the full name.")
    found.sort(key=lambda n: where.get(n, key.find(f" {keys[n]} ")))      # in the order the user typed them
    return found[:MAX_PLAYERS], notes


def find_chart(text: str, n_players: int, n_stats: int) -> str:
    t = " ".join(text.lower().split())
    has = lambda w: re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", t)      # noqa: E731
    if VALUE_WORDS.search(t):
        return "value"
    for chart, words in CHART_WORDS.items():
        hit = [w for w in words if has(w)]
        if chart == "scatter" and (n_stats < 2 or (n_players >= 2 and all(w in VERSUS for w in hit))):
            continue
        if hit:
            return chart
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
        want = [s for s in (KEEPER_PIZZA if pos == "GK" else OUTFIELD_STATS) if s in cols]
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
    names = store.players["player"].dropna().astype(str).tolist()
    columns = set(store.players.columns)
    players, notes = find_players(text, names)
    stats = find_stats(text, columns)
    source = "rules"

    if not players and llm.available():
        try:
            out = _llm_parse(text, columns)
            for raw in out.get("players", [])[:MAX_PLAYERS]:
                got, more = find_players(str(raw), names)
                players += [g for g in got if g not in players]
                notes += more
            stats = stats or [s for s in out.get("stats", []) if s in columns]
            source = "gemini"
        except Exception:                      # model down or bad JSON: keep the rule-based result
            notes.append("The language model couldn't read this; showing what the rules found.")

    chart, more = suit_chart(find_chart(text, len(players), len(stats)), len(players))
    if players:
        notes += more
    if chart == "line":
        stats = [s for s in stats if s.endswith("_per90")][:1] or ["gls_per90"]
    elif chart == "value":
        stats = ["actual_value_m"]
    elif players and (not stats or (chart == "pizza" and len(stats) < 3)):     # under three slices isn't a pizza
        stats = default_stats(store, players[0], chart)
    stats = stats[:{"scatter": 2, "swarm": 1}.get(chart, MAX_STATS)]
    if not players:
        notes.append("No player found. Try full names, e.g. 'Compare Bukayo Saka and Lamine Yamal on xA and carries'.")
    return {"players": players[:MAX_PLAYERS], "stats": stats, "chart": chart, "notes": notes, "source": source}


def _pool(df: pd.DataFrame, players: list[str], stats: list[str]) -> pd.DataFrame:
    """Who to draw around the chosen players: active this season, with POOL_MIN_MINUTES behind the stats shown.
    Tackles, passes and the like are only recorded for part of a career (adv_minutes_share)."""
    keep = df["active_now"].astype(bool)
    if "min" in df.columns:
        minutes = _num(df["min"])
        if "adv_minutes_share" in df.columns and not set(stats) <= FULL_CAREER_STATS:
            minutes = minutes * _num(df["adv_minutes_share"]).fillna(1.0)
        keep &= minutes >= POOL_MIN_MINUTES
    return df[keep | df["player"].isin(players)]


def data(store: DataStore, players: list[str], stats: list[str], chart: str) -> dict:
    """Values for a chart spec, straight from the database. Unknown names or columns are dropped;
    with no stats at all, the chart's own defaults are used."""
    df = store.players
    players = [p for p in players if store.row(p) is not None][:MAX_PLAYERS]
    stats = [s for s in stats if s in df.columns]
    chart = chart if chart in CHART_TYPES else "bar"
    chart, notes = suit_chart(chart, len(players))
    if chart == "pizza":
        players = players[:1]
    if players and (not stats or chart == "value"):
        stats = default_stats(store, players[0], chart)
    stats = stats[:MAX_STATS]
    out = {"chart": chart, "players": players, "stats": stats, "notes": notes}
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
        pool = _pool(df[df["pos_clean"].isin(positions) & _num(df[stat]).notna()], players, [stat])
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
        pool = _pool(df[df["pos_clean"].isin(positions) & _num(df[x]).notna() & _num(df[y]).notna()], players, [x, y])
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
