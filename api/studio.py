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
from api.services import _num, percentile, radar_metrics, season_rollup
from api.store import DataStore, to_records
from src.common import name_key

CHART_TYPES = ["radar", "bar", "scatter", "percentile", "line"]
MAX_PLAYERS = 4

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
CHART_WORDS = {
    "radar": ["radar", "pizza", "spider", "profile"],
    "scatter": ["scatter", " vs ", "against", "versus", "plot"],
    "line": ["over time", "seasons", "season by season", "trend", "career", "history"],
    "percentile": ["percentile", "percentiles", "rank among", "how good"],
    "bar": ["bar", "bars", "side by side"],
}
STOP = {"the", "and", "with", "for", "on", "of", "in", "compare", "vs", "versus", "show", "me", "a", "an", "chart",
        "this", "season", "per", "90", "between", "how", "does", "do", "plot", "players"}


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
        if cands is None:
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
    t = f" {text.lower()} "
    for chart in ["line", "scatter", "percentile", "radar", "bar"]:
        if any(w in t for w in CHART_WORDS[chart]):
            if chart == "scatter" and n_stats < 2:
                continue
            return chart
    if n_stats >= 5 or (n_stats == 0 and n_players >= 1):
        return "radar"
    return "bar"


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

    chart = find_chart(text, len(players), len(stats))
    if not stats and players:
        pos = str(store.row(players[0]).get("pos_clean", "CM"))
        stats = radar_metrics(pos, columns)
    if chart == "scatter":
        stats = stats[:2]
    if chart == "line":
        stats = [s for s in stats if s.endswith("_per90")][:1] or ["gls_per90"]
    if not players:
        notes.append("No player found. Try full names, e.g. 'Compare Bukayo Saka and Lamine Yamal on xA and carries'.")
    return {"players": players[:MAX_PLAYERS], "stats": stats[:10], "chart": chart, "notes": notes, "source": source}


def data(store: DataStore, players: list[str], stats: list[str], chart: str) -> dict:
    """Values for a chart spec, straight from the database. Unknown names or columns are dropped."""
    df = store.players
    players = [p for p in players if store.row(p) is not None][:MAX_PLAYERS]
    stats = [s for s in stats if s in df.columns]
    chart = chart if chart in CHART_TYPES else "bar"
    out = {"chart": chart, "players": players, "stats": stats}
    if not players or not stats:
        return {**out, "rows": []}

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
        return {**out, "series": series}

    if chart == "scatter" and len(stats) >= 2:
        x, y = stats[:2]
        positions = {str(store.row(p).get("pos_clean")) for p in players}
        pool = df[df["pos_clean"].isin(positions) & _num(df[x]).notna() & _num(df[y]).notna()]
        if "active_now" in pool.columns:
            pool = pool[pool["active_now"].astype(bool) | pool["player"].isin(players)]
        return {**out, "positions": sorted(positions),
                "points": to_records(pool[["player", "squad", "pos_clean", x, y]].rename(columns={x: "x", y: "y"}))}

    pos = str(store.row(players[0]).get("pos_clean", "CM"))
    rows = []
    for p in players:
        r = store.row(p)
        own = str(r.get("pos_clean", pos))
        rows.append({"player": p, "squad": r.get("squad"), "pos_clean": own,
                     "values": {s: (None if pd.isna(r.get(s)) else float(r.get(s))) for s in stats},
                     # radar: everyone against the first player's position; percentile bars: own position
                     "percentiles": {s: percentile(df, s, r.get(s), pos if chart == "radar" else own) for s in stats}})
    return {**out, "basis_position": pos, "rows": rows}
