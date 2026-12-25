"""Ballon d'Or race: who would win if voting closed today.

France Football gives its jurors three criteria, in this order: individual performances (decisive
and impressive), team performances and achievements, then class and fair play. Since 2021-22 the
award covers one season. The Race Score follows the same three, out of 100 points:

  individual (58)   league goals + assists, league-adjusted                       20
                    league expected goals + assists, league-adjusted               8
                    all-round play: average match rating (xG chain if no ratings)  10
                    minutes, league-adjusted                                       5
                    Champions League goals + assists                              15
  team (39)         the club's league points per game, league-adjusted            17
                    the club's Champions League run                               22
  fair play (3)     yellow and red cards per 10 full matches

In a season with a national team tournament two more parts join, and the rest shrink to make room:

  individual (15)   goals + assists there; the tournament's best player gets full marks
  team (12)         how far the country got

Those 27 points are for a World Cup, where they equal what the Champions League is then worth. A smaller
trophy counts for less (NATIONAL_TROPHIES). Team results are 40% of team + player: any share
from 38% to 50% puts four of the last five winners first, and 40% keeps the player first, as the award's rules do.

League weights (LEAGUE_WEIGHTS): a goal in a stronger league counts for more. Each league's
strength is the mean of two public ratings, both relative to the best league: UEFA's five-year
association coefficient and the average Opta Power Rating of its clubs. Voters react to that gap
only partly, so half of it is applied: on five past awards, half strength ordered the nominees
better than either no weighting or the full gap (src/backtest_ballon_dor.py). Champions League
parts are not adjusted, because everyone there faces the same field.

Each part is a share of the season's best, not a percentile: percentiles squash the top, and the
race is decided exactly there. A part with no data yet is left out and the other weights are
scaled up, so the score always stays out of 100.

Not covered: domestic cups, the Club World Cup, and players outside the Big-5 leagues.

Inputs (data/): fotmob_YYZZ.csv or understat_YYZZ.csv, whichever has more matches played;
         fotmob_ucl_YYZZ.csv; fotmob_national_YYZZ.csv with national_tournaments.csv; fotmob_teams_YYZZ.csv (or understat_teams_YYZZ.csv).
Outputs: data/ballon_dor.csv (the current table) and data/ballon_dor_history.csv (top 50 per
         run, for the week-by-week chart). Run weekly by the MLOps workflow, after ingestion.

Usage:   python src/ballon_dor.py
"""
from __future__ import annotations

import gzip
import json
import sys
from collections import Counter
from datetime import date
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from src.common import DATA_DIR, canon_club, canon_league, current_season_start, name_key

# --------------------------------------------------------------------------- league strength
# UEFA five-year association coefficients (17 Dec 2026) and average Opta Power Rating of the
# league's clubs (theanalyst.com, 11 Jun 2025). Update once a year.
UEFA_COEFFICIENT = {"Premier League": 109.935, "Serie A": 95.732, "La Liga": 89.649,
                    "Bundesliga": 88.438, "Ligue 1": 75.796}
OPTA_AVERAGE = {"Premier League": 92.6, "Serie A": 87.0, "La Liga": 87.0, "Bundesliga": 86.3, "Ligue 1": 85.5}
LEAGUE_GAP_USED = 0.5


def league_weights(gap_used: float = LEAGUE_GAP_USED) -> dict[str, float]:
    """1.0 for the strongest league; the others lose `gap_used` of their distance to it."""
    top_u, top_o = max(UEFA_COEFFICIENT.values()), max(OPTA_AVERAGE.values())
    strength = {k: (UEFA_COEFFICIENT[k] / top_u + OPTA_AVERAGE[k] / top_o) / 2 for k in UEFA_COEFFICIENT}
    return {k: round(1 - gap_used * (1 - v), 2) for k, v in strength.items()}


LEAGUE_WEIGHTS = league_weights()
UNKNOWN_LEAGUE_WEIGHT = min(LEAGUE_WEIGHTS.values())

# --------------------------------------------------------------------------- the score's parts
# key, aspect, points out of 100, label, what it measures
PARTS = [
    ("output", "individual", 20, "League goals + assists", "Adjusted for league strength"),
    ("underlying", "individual", 8, "League chances", "How good their chances were, taken and set up, adjusted for league strength"),
    ("allround", "individual", 10, "All-round play", "Average match rating, adjusted for league strength"),
    ("availability", "individual", 5, "Minutes", "Adjusted for league strength"),
    ("ucl_output", "individual", 15, "Champions League goals + assists", "The biggest club stage"),
    ("league_form", "team", 17, "Club's league form", "Points per game, adjusted for league strength"),
    ("ucl_run", "team", 22, "Club's Champions League run", "How far the club got; points per game before the knockouts"),
    ("fair_play", "fair_play", 3, "Fair play", "Fewer yellow and red cards"),
]
ASPECTS = ["individual", "team", "fair_play"]
PART_WEIGHTS = {key: pts / 100 for key, _, pts, _, _ in PARTS}

# National team tournaments: how much each is worth next to a World Cup. FIFA's ranking gives a late
# World Cup match 60 points, a late continental one 40 and a Nations League final 25 (1.00, 0.67, 0.42).
# The continental cups are then spread by how many of the world's best nations and players they bring
# together. A judgement, not a measurement.
NATIONAL_TROPHIES = {"World Cup": 1.00, "Euro": 0.70, "Copa América": 0.55, "Africa Cup of Nations": 0.40,
                     "Nations League Finals": 0.30, "Asian Cup": 0.25, "Gold Cup": 0.20}
# Points in a World Cup season. With a smaller tournament they shrink by its weight, with none they are 0,
# and the other parts share what is left of the 100.
NATIONAL_PARTS = [
    ("national_output", "individual", 15, "National team goals + assists", "At a national tournament; its best player gets full marks"),
    ("national_run", "team", 12, "National team's run", "How far the country got, by how much the trophy matters"),
]
FINALS_ONLY = "Nations League Finals"   # only its last four teams count, not the qualifying campaign
NATIONAL_WEIGHTS = {key: pts / 100 for key, _, pts, _, _ in NATIONAL_PARTS}
ALL_PARTS = PARTS + NATIONAL_PARTS
PART_ASPECT = {key: aspect for key, aspect, *_ in ALL_PARTS}
WEIGHTS = {a: round(sum(PART_WEIGHTS[k] for k in PART_WEIGHTS if PART_ASPECT[k] == a), 2) for a in ASPECTS}


def part_weights(tournament: float = 0.0) -> dict[str, float]:
    """Each part's share of the score, adding up to 1. tournament: the weight of the season's biggest
    national tournament so far (0 = none yet)."""
    national = {k: v * tournament for k, v in NATIONAL_WEIGHTS.items()}
    left = 1 - sum(national.values())
    return {**{k: v * left for k, v in PART_WEIGHTS.items()}, **national}


MIN_MINUTES_SHARE = 0.30        # a contender has played at least 30% of the busiest player's minutes
RATING_FLOOR = 6.0              # an ordinary match rating; the all-round part counts what is above it
CARD_POINTS = 20                # fair play lost per yellow per 10 full matches (a red counts as 3)
UCL_LEAGUE_PHASE_GAMES = 8
UCL_STAGE_SCORE = {"W": 100, "F": 70, "SF": 50, "QF": 30, "R16": 15, "PO": 5, "LP": 0}
UCL_STAGE_TEXT = {"W": "won the Champions League", "F": "reached the Champions League final",
                  "SF": "reached the Champions League semi-finals",
                  "QF": "reached the Champions League quarter-finals",
                  "R16": "reached the Champions League last 16", "PO": "reached the Champions League play-offs",
                  "LP": "went out in the Champions League league phase"}
NATIONAL_STAGE_SCORE = {"W": 100, "F": 70, "SF": 50, "QF": 30, "": 0}
NATION_ALIASES = {"usa": "united states", "turkey": "turkiye", "dr congo": "congo dr", "cote divoire": "ivory coast"}
HISTORY_TOP_N = 50

# Understat's registered names -> the names fans know
DISPLAY_NAMES = {"Kylian Mbappe-Lottin": "Kylian Mbappé", "Fabián": "Fabián Ruiz", "Dayotchanculle Upamecano":
                 "Dayot Upamecano", "Jonathan Christian David": "Jonathan David", "William Pacho": "Willian Pacho"}

UCL_FINALS_PATH = DATA_DIR / "ucl_finals.csv"            # season, winner, runner_up: add a row after each final
TOURNAMENTS_PATH = DATA_DIR / "national_tournaments.csv" # one row per tournament: add the results when it ends
RACE_PATH = DATA_DIR / "ballon_dor.csv"
HISTORY_PATH = DATA_DIR / "ballon_dor_history.csv"


def season_label(start: int) -> str:
    return f"{start % 100:02d}{(start + 1) % 100:02d}"


def _share_of_best(s: pd.Series) -> pd.Series:
    """0-100: each value as a share of the largest (0 when nothing is positive)."""
    top = s.max()
    return (s.clip(lower=0) / top * 100) if top and top > 0 else s * 0.0


def _min_max(s: pd.Series) -> pd.Series:
    lo, hi = s.min(), s.max()
    return (s - lo) / (hi - lo) * 100 if hi > lo else s * 0.0 + 50.0


def _club_key(name) -> str:
    return name_key(canon_club(name))


def _clubs(titles) -> list[str]:
    return [x.strip() for x in str(titles).split(",") if x.strip()]


def _club_mean(titles: pd.Series, lookup: dict, missing: float | None = None) -> pd.Series:
    """Mean of a club value over a player's clubs ("Aston Villa,Chelsea"). Clubs not in `lookup` count
    as `missing`, or are skipped when that is None; NaN when no club is left."""
    def one(t):
        vals = [lookup.get(k, missing) for k in map(_club_key, _clubs(t))]
        vals = [v for v in vals if v is not None and pd.notna(v)]
        return float(np.mean(vals)) if vals else np.nan
    return titles.map(one).astype(float)


# --------------------------------------------------------------------------- Champions League
def ucl_stages(table: pd.DataFrame, ucl: pd.DataFrame | None) -> dict[str, str]:
    """{club key: furthest stage reached} once the league phase is over; empty before that.

    The league phase is 8 matches. Clubs placed 1st-8th go straight to the last 16, 9th-24th play a
    two-legged play-off, the rest are out. From there, the most matches any of a club's players has
    appeared in says how far it got. A final isn't always visible that way (nobody may have played
    every match) and never says who won, so finalists come from data/ucl_finals.csv."""
    games = pd.Series(dtype=float)
    if ucl is not None and not ucl.empty and "games" in ucl.columns:
        games = ucl.assign(_k=ucl["team_title"].map(_club_key)).groupby("_k")["games"].max()
    league_phase_over = (pd.to_numeric(table["played"], errors="coerce") >= UCL_LEAGUE_PHASE_GAMES).all()
    if not (league_phase_over or games.max() > UCL_LEAGUE_PHASE_GAMES):
        return {}
    out = {}
    for club, position in zip(table["team"], table["position"]):
        key = _club_key(club)
        extra = games.get(key, 0) - UCL_LEAGUE_PHASE_GAMES - (0 if position <= 8 else 2)
        if position > 24:
            out[key] = "LP"
        elif position > 8 and extra <= 0:
            out[key] = "PO"
        else:
            out[key] = "R16" if extra <= 2 else "QF" if extra <= 4 else "SF" if extra <= 6 else "F"
    if "season" in table.columns and UCL_FINALS_PATH.exists():
        finals = pd.read_csv(UCL_FINALS_PATH)
        for f in finals[finals["season"] == table["season"].iloc[0]].itertuples():
            out[_club_key(f.winner)], out[_club_key(f.runner_up)] = "W", "F"
    return out


def ucl_run(teams: pd.DataFrame | None, ucl: pd.DataFrame | None) -> tuple[dict, dict]:
    """({club key: score as a share of the best club}, {club key: stage}). Both empty without data."""
    if teams is None or teams.empty:
        return {}, {}
    stages = {}
    if "ucl_round" in teams.columns:                      # known results (past seasons)
        known = teams[teams["ucl_round"].isin(list(UCL_STAGE_SCORE))]
        stages = {_club_key(t): r for t, r in zip(known["team"], known["ucl_round"])}
    table = teams[teams["league"] == "Champions League"]
    if not stages and len(table):
        stages = ucl_stages(table, ucl)
    if stages:
        raw = {k: UCL_STAGE_SCORE[stage] for k, stage in stages.items()}
    else:                                                 # league phase: points per game so far
        raw = {_club_key(t): float(p) for t, p in zip(table["team"], table["ppg"]) if pd.notna(p)}
    top = max(raw.values(), default=0)
    return ({k: v / top * 100 for k, v in raw.items()} if top > 0 else {}), stages


def _match(df: pd.DataFrame, other: pd.DataFrame) -> tuple[pd.Series, pd.Series, pd.Series]:
    """(other's key, contenders' key, which contenders may use it): on FotMob id, else on name."""
    if "fotmob_id" in other.columns and "fotmob_id" in df.columns:
        return other["fotmob_id"].astype("Int64"), df["fotmob_id"].astype("Int64"), pd.Series(True, index=df.index)
    key_p = df["player_name"].map(name_key)
    # two players can share a name ("Rodri", "Vitinha"): the one at a listed club, else the busiest
    clubs = set(other["team_title"].dropna().map(_club_key)) if "team_title" in other.columns else set()
    at_club = df["team_title"].map(lambda t: any(_club_key(c) in clubs for c in _clubs(t)))
    order = df.assign(_k=key_p, _c=at_club).sort_values(["_c", "time"], ascending=False)
    return other["player_name"].map(name_key), key_p, ~order.duplicated("_k").reindex(df.index)


def _ucl_player_totals(df: pd.DataFrame, ucl: pd.DataFrame | None) -> pd.DataFrame:
    """Champions League goals and assists per contender."""
    out = pd.DataFrame({"ucl_goals": np.nan, "ucl_assists": np.nan}, index=df.index)
    if ucl is None or ucl.empty:
        return out
    key_u, key_p, mine = _match(df, ucl)
    for col, src in (("ucl_goals", "goals"), ("ucl_assists", "assists")):
        totals = pd.to_numeric(ucl[src], errors="coerce").groupby(key_u).sum()
        out[col] = key_p.map(totals).astype(float).where(mine).fillna(0.0)
    return out


# --------------------------------------------------------------------------- national teams
def _nation_key(name) -> str:
    k = name_key(name)
    return NATION_ALIASES.get(k, k)


def _stage_of(tournament) -> tuple[dict[str, str], bool]:
    """({nation key: stage}, whether the row is complete) from one row of national_tournaments.csv. Until
    it is complete, a nation that isn't named may still have gone far."""
    cell = lambda c: [x for x in str(tournament.get(c) or "").split(";") if x and x != "nan"]  # noqa: E731
    if not cell("winner"):
        return {}, False
    late = "semi_finalists" if tournament["tournament"] == FINALS_ONLY else "quarter_finalists"
    return {_nation_key(n): stage for col, stage in (("quarter_finalists", "QF"), ("semi_finalists", "SF"),
                                                     ("runner_up", "F"), ("winner", "W")) for n in cell(col)}, bool(cell("runner_up") and cell(late))


def national_part(df: pd.DataFrame, tournaments: pd.DataFrame | None, players: pd.DataFrame | None):
    """(per-contender columns, weight of the biggest tournament counted).

    players: tournament, player_name, nation, goals, assists. A contender's best tournament counts, so a
    Nations League can't add to a World Cup. Someone who wasn't there scores 0."""
    cols = ["national_output", "national_run", "nt_tournament", "nt_nation", "nt_stage", "nt_goals", "nt_assists", "nt_best"]
    out = pd.DataFrame(np.nan, index=df.index, columns=cols[:2]).reindex(columns=cols).astype({c: object for c in cols[2:]})
    if tournaments is None or players is None or players.empty:
        return out, 0.0
    played = [t for _, t in tournaments.iterrows() if (players["tournament"] == t["tournament"]).any()
              and (t["tournament"] != FINALS_ONLY or _stage_of(t)[0])]
    biggest = max((NATIONAL_TROPHIES.get(t["tournament"], 0) for t in played), default=0.0)
    if not biggest:
        return out, 0.0
    out["national_output"] = 0.0
    out["national_run"] = 0.0 if any(_stage_of(t)[0] for t in played) else np.nan
    best_total = pd.Series(-1.0, index=df.index)
    for t in played:
        share = NATIONAL_TROPHIES.get(t["tournament"], 0) / biggest
        stages, complete = _stage_of(t)
        squad = players[players["tournament"] == t["tournament"]]
        if t["tournament"] == FINALS_ONLY:               # the data covers every nation of the campaign
            squad = squad[squad["nation"].map(_nation_key).isin(set(stages))]
        squad = squad.reset_index(drop=True)
        ga = squad["goals"].fillna(0) + squad["assists"].fillna(0)
        star = squad["player_name"].map(name_key) == name_key(t.get("best_player") or "")
        output = _share_of_best(ga).where(~star, 100.0) * share
        stage = squad["nation"].map(lambda n: stages.get(_nation_key(n), "" if complete else None)).astype(object)
        run = stage.map(NATIONAL_STAGE_SCORE) * share
        key_o, key_p, mine = _match(df, squad)
        rows = squad.assign(national_output=output, national_run=run, nt_tournament=t["tournament"], nt_nation=squad["nation"],
                            nt_stage=stage, nt_goals=squad["goals"], nt_assists=squad["assists"], nt_best=star)
        rows = rows.assign(_k=key_o).drop_duplicates("_k").set_index("_k")
        hit = mine & key_p.isin(rows.index)
        found = rows.loc[key_p[hit]].set_axis(key_p[hit].index)
        total = found["national_output"] + found["national_run"].astype(float).fillna(0)
        better = total[total > best_total[total.index]].index
        out.loc[better, cols] = found.loc[better, cols]
        best_total[better] = total[better]
    return out.astype({"national_output": float, "national_run": float}), biggest


# --------------------------------------------------------------------------- the race
def _per_player(players: pd.DataFrame) -> pd.DataFrame:
    """One row per player: a move between two leagues gives two rows, each weighted by its league."""
    df = players.copy()
    for c in ["time", "games", "goals", "assists", "npg", "npxG", "xA", "xG", "xGChain"]:
        have = c in df.columns
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0) if have else np.nan
    for c in ["rating", "yellow_cards", "red_cards"]:
        df[c] = pd.to_numeric(df[c], errors="coerce") if c in df.columns else np.nan
    df["npxG"] = df["npxG"].fillna(df["xG"])              # FotMob publishes xG with penalties only
    df["league_weight"] = df["league"].map(lambda x: LEAGUE_WEIGHTS.get(canon_league(x), UNKNOWN_LEAGUE_WEIGHT))
    w = df["league_weight"]
    df["_output"] = (df["goals"] + df["assists"]) * w
    df["_underlying"] = (df["npxG"] + df["xA"]) * w
    df["_chain"] = df["xGChain"] * w
    df["_minutes"] = df["time"] * w
    df["_rating_min"] = df["rating"] * df["time"]
    df["_rated_min"] = df["time"].where(df["rating"].notna(), 0.0)

    key = next((c for c in ("fotmob_id", "id") if c in df.columns), "player_name")
    df = df.dropna(subset=[key]).sort_values("time", ascending=False)
    df["team_title"] = df["team_title"].fillna("Unknown club").astype(str)
    keep = [c for c in ("player_name", "league", "position", "season") if c in df.columns and c != key]
    sums = ["time", "games", "goals", "assists", "npg", "xG", "npxG", "xA", "yellow_cards", "red_cards",
            "_output", "_underlying", "_chain", "_minutes", "_rating_min", "_rated_min"]
    # Built-in sums, not one Python call per player and column: the API runs this each time it starts.
    out = df.drop_duplicates(key)[[key, *keep, "team_title"]].set_index(key)      # the row with most minutes
    moved = df[df.duplicated(key, keep=False)]
    if len(moved):
        out.loc[moved[key].unique(), "team_title"] = moved.groupby(key, sort=False)["team_title"].agg(lambda s: ",".join(dict.fromkeys(s)))
    out = out.join(df.groupby(key, sort=False)[sums].sum(min_count=1)).reset_index()      # all missing stays missing
    out["league_weight"] = out["_minutes"] / out["time"].replace(0, np.nan)
    out["rating"] = out["_rating_min"] / out["_rated_min"].replace(0, np.nan)
    return out


def compute_race(players: pd.DataFrame, teams: pd.DataFrame | None = None,
                 ucl: pd.DataFrame | None = None, tournaments: pd.DataFrame | None = None,
                 national: pd.DataFrame | None = None) -> pd.DataFrame:
    """The full race table, best first. Only players above the minutes bar are ranked.

    teams: team, league, ppg, and position for the "Champions League" rows (optional ucl_round).
    tournaments, national: this season's rows of national_tournaments.csv and who did what there."""
    if players.empty:
        return players.copy()
    df = _per_player(players)
    df = df[df["time"] >= MIN_MINUTES_SHARE * df["time"].max()].reset_index(drop=True)
    df["g_plus_a"] = df["goals"] + df["assists"]
    df["g_plus_a_per90"] = df["g_plus_a"] / df["time"].clip(lower=1) * 90

    p = pd.DataFrame(index=df.index)
    p["output"] = _share_of_best(df["_output"])
    p["underlying"] = _share_of_best(df["_underlying"])
    if df["rating"].notna().any():
        p["allround"] = _share_of_best((df["rating"] - RATING_FLOOR) * df["league_weight"])
    else:
        p["allround"] = _share_of_best(df["_chain"])
    p["availability"] = _share_of_best(df["_minutes"])

    df[["ucl_goals", "ucl_assists"]] = _ucl_player_totals(df, ucl)
    df["ucl_g_plus_a"] = df["ucl_goals"] + df["ucl_assists"]
    p["ucl_output"] = _share_of_best(df["ucl_g_plus_a"])

    p["league_form"] = np.nan
    if teams is not None and not teams.empty:
        t = teams[teams["league"] != "Champions League"].copy()
        weight = t["league"].map(lambda x: LEAGUE_WEIGHTS.get(canon_league(x), UNKNOWN_LEAGUE_WEIGHT))
        form = _min_max(pd.to_numeric(t["ppg"], errors="coerce") * weight)
        p["league_form"] = _club_mean(df["team_title"], dict(zip(t["team"].map(_club_key), form)))
    run, stages = ucl_run(teams, ucl)
    # a club that isn't in the Champions League scores 0, not "unknown"
    p["ucl_run"] = _club_mean(df["team_title"], run, missing=0.0) if run else np.nan
    best = df["team_title"].map(lambda ts: max((c for c in _clubs(ts) if _club_key(c) in stages), default=None,
                                               key=lambda c: UCL_STAGE_SCORE[stages[_club_key(c)]]))
    df["ucl_club"] = best                                 # the club that stage belongs to
    df["ucl_stage"] = [stages[_club_key(c)] if isinstance(c, str) else None for c in best]

    cards = df["yellow_cards"] + 3 * df["red_cards"].fillna(0)
    p["fair_play"] = (100 - CARD_POINTS * cards / (df["time"] / 900)).clip(0, 100)

    nt, biggest = national_part(df, tournaments, national)
    p[list(NATIONAL_WEIGHTS)] = nt[list(NATIONAL_WEIGHTS)]
    df = df.join(nt.drop(columns=list(NATIONAL_WEIGHTS)))
    df["national_weight"] = biggest

    w = pd.Series(part_weights(biggest))
    p = p[w.index].astype(float)
    known = p.notna()
    used = known * w                                      # weight each player's known parts carry
    points = p.fillna(0) * w
    scale = used.sum(axis=1)
    for k in w.index:
        df[f"part_{k}"] = p[k]
        df[f"points_{k}"] = points[k] / scale
    for a in ASPECTS:
        cols = [k for k in w.index if PART_ASPECT[k] == a]
        df[a] = points[cols].sum(axis=1) / used[cols].sum(axis=1).replace(0, np.nan)
    df["race_score"] = points.sum(axis=1) / scale

    df = df.sort_values(["race_score", "g_plus_a"], ascending=False).reset_index(drop=True)
    df["rank"] = np.arange(1, len(df) + 1)
    df["player_name"] = df["player_name"].replace(DISPLAY_NAMES)
    df = _add_reasons(df)
    cols = ["rank", "player_name", "team_title", "league", "league_weight", "position", "games", "time", "goals",
            "assists", "npg", "xG", "npxG", "xA", "rating", "yellow_cards", "red_cards", "g_plus_a",
            "g_plus_a_per90", "ucl_goals", "ucl_assists", "ucl_g_plus_a", "ucl_club", "ucl_stage",
            "nt_tournament", "nt_nation", "nt_stage", "nt_goals", "nt_assists", "nt_best", "national_weight",
            *[f"part_{k}" for k in w.index], *[f"points_{k}" for k in w.index],
            *ASPECTS, "race_score", "why", "held_back", "season"]
    return df[[c for c in cols if c in df.columns]]


# --------------------------------------------------------------------------- plain-language reasons
def _n(x, one: str, many: str | None = None) -> str:
    return f"{int(x)} {one if int(x) == 1 else (many or one + 's')}"


def _league_name(name: str) -> str:
    return f"the {name}" if name in ("Premier League", "Bundesliga") else str(name)


def _goals_text(goals, assists) -> str:
    both = [_n(x, one) for x, one in ((goals, "goal"), (assists, "assist")) if pd.notna(x) and x > 0]
    return " and ".join(both) or "no goals or assists"


def _strength_text(key: str, r) -> str:
    club = _clubs(r["team_title"])[0]
    if key == "output":
        return f"{_goals_text(r['goals'], r['assists'])} in {_league_name(r['league'])}"
    if key == "underlying":
        return f"{r['npxG'] + r['xA']:.1f} expected goals and assists"
    if key == "allround":
        return f"{r['rating']:.2f} average match rating" if pd.notna(r["rating"]) else "heavily involved in the club's chances"
    if key == "availability":
        return f"{int(r['time']):,} league minutes"
    if key == "ucl_output":
        return f"{_goals_text(r['ucl_goals'], r['ucl_assists'])} in the Champions League"
    if key == "league_form":
        return f"{club} are among the best sides in the top five leagues"
    if key == "ucl_run":
        return f"{r['ucl_club']} {UCL_STAGE_TEXT[r['ucl_stage']]}" if isinstance(r["ucl_stage"], str) else f"{club}'s strong Champions League league phase"
    if key == "national_output":
        did = _goals_text(r["nt_goals"], r["nt_assists"])
        if r["nt_best"] is True:
            return f"best player at the {r['nt_tournament']}" + (f", with {did}" if r["nt_goals"] > 0 or r["nt_assists"] > 0 else "")
        return f"{did} at the {r['nt_tournament']}"
    if key == "national_run":
        return f"{NATIONAL_STAGE_TEXT[r['nt_stage']]} the {r['nt_tournament']} with {r['nt_nation']}"
    return "few cards"


def _weakness_text(key: str, r) -> str:
    club = _clubs(r["team_title"])[0]
    if key == "output":
        return f"only {_n(r['g_plus_a'], 'league goal or assist', 'league goals and assists')}" if r["g_plus_a"] else "no league goals or assists"
    if key == "underlying":
        return f"only {r['npxG'] + r['xA']:.1f} expected goals and assists"
    if key == "allround":
        return f"{r['rating']:.2f} average match rating" if pd.notna(r["rating"]) else "less involved in build-up"
    if key == "availability":
        return f"only {int(r['time']):,} league minutes"
    if key == "ucl_output":
        return (f"only {_n(r['ucl_g_plus_a'], 'Champions League goal or assist', 'Champions League goals and assists')}"
                if r["ucl_g_plus_a"] else "no Champions League goals or assists")
    if key == "league_form":
        return f"{club}'s league results"
    if key == "ucl_run":
        if r["ucl_stage"] == "LP":
            return f"{r['ucl_club']} {UCL_STAGE_TEXT['LP']}"
        if isinstance(r["ucl_stage"], str):
            return f"{r['ucl_club']} only {UCL_STAGE_TEXT[r['ucl_stage']]}"
        return f"{club} not getting a Champions League run" if r["part_ucl_run"] == 0 else f"{club}'s Champions League results"
    if key in NATIONAL_WEIGHTS:
        if key == "national_output":
            return f"{'only ' if r['nt_goals'] + r['nt_assists'] else ''}{_goals_text(r['nt_goals'], r['nt_assists'])} at the {r['nt_tournament']}"
        return f"{r['nt_nation']} {NATIONAL_EXIT_TEXT[r['nt_stage']]} the {r['nt_tournament']}"
    reds = r["red_cards"] if pd.notna(r["red_cards"]) else 0
    return _n(r["yellow_cards"], "yellow card") + (f" and {_n(reds, 'red card')}" if reds else "")


NATIONAL_STAGE_TEXT = {"W": "won", "F": "reached the final of", "SF": "reached the semi-finals of",
                       "QF": "reached the quarter-finals of", "": "played at"}
NATIONAL_EXIT_TEXT = {"W": "won", "F": "lost the final of", "SF": "went out in the semi-finals of",
                      "QF": "went out in the quarter-finals of", "": "went out early at"}


def _add_reasons(df: pd.DataFrame, field: int = 30) -> pd.DataFrame:
    """why: the parts that lift a player most above the average top-30 contender.
    held_back: the part that loses most ground to that average. Fair play is worth too little to be a why."""
    keys = list(PART_ASPECT)
    pts = df[[f"points_{k}" for k in keys]].set_axis(keys, axis=1)
    known = df[[f"part_{k}" for k in keys]].set_axis(keys, axis=1).notna()
    edge = (pts - pts.head(field).mean()).where(known)
    why, held = [], []
    for i, r in df.iterrows():
        if i >= HISTORY_TOP_N:                            # only the rows anyone reads
            why.append(None), held.append(None)
            continue
        e = edge.loc[i].dropna().sort_values(ascending=False)
        if not isinstance(r["nt_tournament"], str):       # not being at a tournament is no mark against him
            e = e.drop(list(NATIONAL_WEIGHTS), errors="ignore")
        elif not isinstance(r["nt_stage"], str):
            e = e.drop("national_run", errors="ignore")
        if r["nt_best"] is not True and (pd.isna(r["nt_goals"]) or pd.isna(r["nt_assists"])):
            unknown = not (r["nt_goals"] > 0 or r["nt_assists"] > 0)
            e = e.drop("national_output", errors="ignore") if unknown or e.get("national_output", 0) < 0 else e
        best = [k for k in e.index if e[k] > 0 and r[f"part_{k}"] > 0 and k != "fair_play"][:3]
        best = best or [pts.loc[i, [k for k in e.index if k != "fair_play"]].astype(float).idxmax()]
        text = "; ".join(_strength_text(k, r) for k in best)
        why.append(text[:1].upper() + text[1:])
        worst = e.index[-1] if len(e) and e.iloc[-1] < -1 else None
        text = _weakness_text(worst, r) if worst else None
        held.append(text[:1].upper() + text[1:] if text else None)
    return df.assign(why=why, held_back=held)


def available_parts(race: pd.DataFrame) -> list[dict]:
    """The score's parts with the points each is worth in this table (0 when it has no data yet).
    `national`: a national team part, which only counts in a season with a tournament."""
    has = {k: bool(f"part_{k}" in race.columns and race[f"part_{k}"].notna().any()) for k in PART_ASPECT}
    weights = part_weights(float(race["national_weight"].iloc[0]) if "national_weight" in race.columns and len(race) else 0.0)
    scale = sum(weights[k] for k in weights if has[k]) or 1.0
    return [{"key": k, "aspect": a, "label": label, "note": note, "has_data": has[k], "national": k in NATIONAL_WEIGHTS,
             "points": round(100 * weights[k] / scale, 1) if has[k] else 0.0}
            for k, a, _, label, note in ALL_PARTS]


def season_tournaments(start: int) -> pd.DataFrame:
    """This season's rows of national_tournaments.csv. A winner nobody has filled in yet is taken from
    FotMob's trophy lists (data/game_facts.json.gz), which the weekly run refreshes."""
    if not TOURNAMENTS_PATH.exists():
        return pd.DataFrame(columns=["tournament"])
    t = pd.read_csv(TOURNAMENTS_PATH, dtype=str, keep_default_na=False)
    t = t[t["season"] == f"{start}-{start + 1}"].reset_index(drop=True)
    unknown = t["winner"] == ""
    if unknown.any():
        t.loc[unknown, "winner"] = [_winner_from_trophies(x["tournament"], x["edition"]) for _, x in t[unknown].iterrows()]
    return t


# FotMob's names for the tournaments in its trophy lists; editions read "2027 Kenya" or "2026/2027"
FOTMOB_TROPHY = {"World Cup": "World Cup", "Euro": "EURO", "Copa América": "Copa America", "Gold Cup": "CONCACAF Gold Cup",
                 "Africa Cup of Nations": "Africa Cup of Nations", "Nations League Finals": "UEFA Nations League A",
                 "Asian Cup": "Asian Cup"}


@lru_cache(maxsize=2)
def _trophy_lists(path: Path, changed: float) -> list:
    """Every [team, trophy, editions] in the file; read again only when the file changes."""
    facts = json.loads(gzip.decompress(path.read_bytes()))
    return [entry for x in facts.values() for entry in (x or {}).get("trophies") or []]


def _winner_from_trophies(tournament: str, edition: str) -> str:
    path = DATA_DIR / "game_facts.json.gz"
    try:
        entries = _trophy_lists(path, path.stat().st_mtime)
    except (OSError, ValueError):
        return ""
    wanted = FOTMOB_TROPHY.get(tournament)
    found = Counter(team for team, trophy, editions in entries
                    if trophy == wanted and any(e.startswith(edition) or e.endswith(f"/{edition}") for e in editions))
    return found.most_common(1)[0][0] if found else ""


def update_history(race: pd.DataFrame, on: str, path: Path = HISTORY_PATH, top_n: int = HISTORY_TOP_N) -> pd.DataFrame:
    """Append this run's top N to the history file (a rerun on the same day replaces that day)."""
    snap = race.head(top_n)[["rank", "player_name", "team_title", "race_score", "season"]].copy()
    snap.insert(0, "date", on)
    if path.exists():
        old = pd.read_csv(path)
        old = old[old["date"] != on]
        snap = pd.concat([old, snap], ignore_index=True)
    snap.to_csv(path, index=False)
    return snap


def _read(name: str) -> pd.DataFrame | None:
    path = DATA_DIR / name
    return pd.read_csv(path) if path.exists() else None


def load_inputs(start: int | None = None):
    """(players, teams or None, ucl or None, tournaments, national team players or None) for the season starting `start` (default: the latest)."""
    def league_files(s):
        found = [d for d in (_read(f"fotmob_{season_label(s)}.csv"), _read(f"understat_{season_label(s)}.csv"))
                 if d is not None and len(d)]
        return found
    if start is None:
        start = current_season_start()
        if not league_files(start):
            start -= 1
    files = league_files(start)
    if not files:
        raise FileNotFoundError(f"no league stats for {start}")
    players = max(files, key=lambda d: d["games"].max())  # ties go to FotMob, listed first
    label = season_label(start)
    teams = _read(f"fotmob_teams_{label}.csv")
    if teams is None:
        teams = _read(f"understat_teams_{label}.csv")
    national = _read(f"fotmob_national_{label}.csv")
    if national is not None:
        national = national.rename(columns={"league": "tournament", "team_title": "nation"})
    return players, teams, _read(f"fotmob_ucl_{label}.csv"), season_tournaments(start), national


if __name__ == "__main__":
    race = compute_race(*load_inputs())
    race.to_csv(RACE_PATH, index=False)
    update_history(race, date.today().isoformat())
    missing = [x["label"] for x in available_parts(race) if not x["has_data"] and not x["national"]]
    print(f"Ballon d'Or race: {len(race)} contenders. No data yet for: {', '.join(missing) or 'nothing'}")
    print(race.head(10)[["rank", "player_name", "team_title", "g_plus_a", "race_score", "why"]].to_string(index=False))
