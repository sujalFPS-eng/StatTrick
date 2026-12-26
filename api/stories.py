"""Story ideas: short, factual hooks computed from the database, each with the chart that shows it.

Written for football videos, so every hook states numbers that are in the data and says "model" or
"forecast" when that's where a number comes from. A kind is skipped when its data is thin (short
careers, uncertain price matches, no detailed stats, ties) instead of padding the list.
Computed once per DataStore, which is replaced when the data is refreshed.
"""
from __future__ import annotations

import logging
import threading
from datetime import date
from urllib.parse import quote, urlencode

import pandas as pd

from api import services
from api.services import MIN_SQUAD, _num, stat_percentile
from api.store import DataStore, to_records
from api.studio import default_stats
from src.common import SURE_MATCHES
from src.similarity_engine import KEY_STATS, SHOWN

log = logging.getLogger("stattrick.api")

MIN_MINUTES = 1500             # career minutes behind any player story: a newcomer's numbers are too early to headline
MIN_ADV_SHARE = 0.2            # share of those minutes with detailed stats
SCREENER_MINUTES = 1500        # the Screener's default
BIG_PRICE_M = 50.0
STARS = 12
CLONE_MAX_PRICE = 0.4          # a cheap clone costs at most this share of the star's price
CLONE_MIN_SIMILARITY = 63.0       # the closest player to a star is typically at 73
CLONE_MAX_AGE = 28             # nobody replaces a star with a 33-year-old
MIN_RACE_MINUTES = 450         # five full games this season before finishing means anything

CLUB_NAMES = {"Paris Saint-Germain": "PSG", "Borussia Mönchengladbach": "Mönchengladbach"}      # as a commentator says them

_lock = threading.Lock()


def eur(v: float) -> str:
    """Same rounding as the front end's eur()."""
    if v < 0:
        return f"−{eur(-v)}"
    if v >= 1000:
        return f"€{v / 1000:.2f}B"
    return f"€{v:.0f}M" if v >= 10 else f"€{v:.1f}M" if v >= 1 else f"€{v * 1000:.0f}K"


def _player_url(p: str) -> str:
    return f"/player/{quote(p)}"


def _club(name) -> str:
    return CLUB_NAMES.get(str(name), str(name))


def _priced_elsewhere(r) -> str | None:
    """Values stop in June: a player who moved since then was priced at the old club."""
    old = r.get("priced_at")
    return f"Priced while at {_club(old)}, now at {_club(r['squad'])}." if isinstance(old, str) else None


def _stayed(df: pd.DataFrame) -> pd.DataFrame:
    """Without the players who have changed clubs since their price or stats: a bargain on last season's club isn't a story."""
    return df[~df["moved"]]


def _story(kind: str, hook: str, detail: str, players: list[str], chart: dict, link: str, as_of: str | None,
           club: str | None = None, caveat: str | None = None, key: str | None = None) -> dict:
    ident = "-".join([kind, *(services.search_key(x).replace(" ", "-") for x in ([key] if key else players[:2] or [club or ""]) if x)])
    return {"id": ident, "kind": kind, "hook": hook, "detail": detail, "players": players, "club": club,
            "chart": chart, "link": link, "caveat": caveat, "as_of": as_of}


def _trusted(df: pd.DataFrame, detailed: bool = True) -> pd.DataFrame:
    """Active players whose price and stats rest on enough data to tell a story about."""
    need = {"actual_value_m", "predicted_value_m", "min", "active_now"}
    if not need <= set(df.columns):
        return df.iloc[0:0]
    out = df[df["active_now"].astype(bool) & (_num(df["min"]) >= MIN_MINUTES)
             & _num(df["actual_value_m"]).notna() & _num(df["predicted_value_m"]).notna()]
    if "match_method" in out.columns:
        out = out[out["match_method"].isin(SURE_MATCHES)]
    if detailed and "adv_minutes_share" in out.columns:
        out = out[_num(out["adv_minutes_share"]) >= MIN_ADV_SHARE]
    return out


def _price_rows(df: pd.DataFrame) -> dict:
    cols = {"player": "name", "squad": "sub", "actual_value_m": "a", "predicted_value_m": "b",
            "pred_value_low_m": "low", "pred_value_high_m": "high"}
    have = {k: v for k, v in cols.items() if k in df.columns}
    return {"type": "dumbbell", "rows": to_records(df[list(have)].rename(columns=have)),
            "a_label": "Market price", "b_label": "Our estimate"}


def _underpriced_u23(store, pool, as_of):
    """The Screener's own list and order, minus players who moved since the June prices: their price tag is
    from another league, so "the market says" would be the wrong claim to put in a video."""
    if not {"age_clean", "outside_band", "edge_z", "pred_value_low_m"} <= set(store.players.columns):
        return None
    names = [r["player"] for r in services.screener(store, max_age=22.99, min_minutes=SCREENER_MINUTES, limit=100)["rows"]]
    if not names:
        return None
    u = store.players.set_index("player", drop=False).loc[names].head(5)
    r = u.iloc[0]
    return _story("underpriced_u23", f"{r['player']} costs {eur(r['actual_value_m'])}. Our estimate: {eur(r['predicted_value_m'])}.",
                  f"Age {int(r['age_clean'])}, {_club(r['squad'])}. Anything under {eur(r['pred_value_low_m'])} looks cheap to us. Of the under-23s "
                  f"with {SCREENER_MINUTES:,}+ league minutes in the last six seasons and still at the club they were priced at, nobody looks like a better bargain.",
                  [r["player"]], _price_rows(u), _player_url(r["player"]), as_of)


def _big_price_gap(store, pool, as_of):
    b = _stayed(pool[_num(pool["actual_value_m"]) >= BIG_PRICE_M])
    if b.empty:
        return None
    b = b.reindex((b["actual_value_m"] - b["predicted_value_m"]).abs().sort_values(ascending=False).index)
    r = b.iloc[0]
    side = "above" if r["actual_value_m"] > r["predicted_value_m"] else "below"
    return _story("big_price_gap", f"{r['player']} costs {eur(r['actual_value_m'])}. Going by performances alone, our estimate is {eur(r['predicted_value_m'])}.",
                  f"{eur(abs(r['actual_value_m'] - r['predicted_value_m']))} {side} our estimate, the widest gap among players priced "
                  f"at {eur(BIG_PRICE_M)} or more who haven't changed clubs since.", [r["player"]], _price_rows(b.head(5)), _player_url(r["player"]), as_of,
                  caveat="Our estimate looks at age, minutes, performance, league and position. It doesn't know about fame, trophies or contracts.")


def _season_date(store) -> str:
    """"2026-2027, up to 11 games": how far this season's numbers go."""
    race, games = store.race, services.stats_rounds(store)
    season = str(race["season"].iloc[0]) if race is not None and len(race) and "season" in race.columns else store.current_season or "This season"
    return f"{season}, up to {games} games" if games else season


def _finishing(store, pool, as_of):
    """Hottest and coldest against expected goals + assists this season, from the race table."""
    race = store.race
    if race is None or race.empty or not {"xG", "xA", "g_plus_a", "games", "player_name"} <= set(race.columns):
        return []
    r = race.assign(x=_num(race["xG"]) + _num(race["xA"]), y=_num(race["g_plus_a"])).dropna(subset=["x", "y"])
    if "time" in r.columns:
        r = r[_num(r["time"]) >= MIN_RACE_MINUTES]
    r = r.assign(d=r["y"] - r["x"]).sort_values("d", ascending=False)
    if len(r) < 20:
        return []
    link = services._name_linker(store.players["player"], store.names)
    r["team_title"] = services.clubs_now(store, r["player_name"].map(link), r["team_title"])
    when = _season_date(store)
    chart_pool = pd.concat([r.head(3), r.tail(3), r.sort_values("y", ascending=False).head(40)]).drop_duplicates("player_name")
    chart_pool["player_name"] = [link(n) or n for n in chart_pool["player_name"]]
    points = to_records(chart_pool.rename(columns={"player_name": "name", "team_title": "sub"})[["name", "sub", "x", "y"]])
    out = []
    for kind, row, others in [("hot", r.iloc[0], r.head(3)), ("cold", r.iloc[-1], r.tail(3).iloc[::-1])]:
        name = link(row["player_name"]) or row["player_name"]
        n = int(row["y"])
        did = f"{n} goals and assists" if n > 1 else "no goals or assists" if n == 0 else "1 goal or assist" if "goals" not in r.columns \
            else "1 goal and no assists" if int(row["goals"]) == 1 else "1 assist and no goals"
        ahead = f"{abs(row['d']):.1f} {'more' if kind == 'hot' else 'fewer'} than expected"
        out.append(_story(
            kind, f"{name} has {did} this season, from chances worth {row['x']:.1f}.",
            f"{_club(row['team_title'])}, {int(row['games'])} games. {ahead}, the furthest {'above' if kind == 'hot' else 'below'} "
            f"of anyone with {MIN_RACE_MINUTES}+ minutes in the top five leagues.",
            [name] if link(row["player_name"]) else [],
            {"type": "scatter", "points": points, "highlight": [link(n) or n for n in others["player_name"]], "diagonal": True,
             "x_label": "Goals + assists their chances were worth", "y_label": "Goals + assists they have"},
            _player_url(name) if link(row["player_name"]) else "/ballon-dor", when,
            caveat="Chances are the player's own shots and the ones they set up for others. Early-season gaps this size usually shrink.", key=name))
    return out


def _clone(store, pool, as_of):
    """The closest cheap match to any of the most valuable players."""
    if store.sim_engine is None:
        return None
    price = dict(zip(pool["player"], _num(pool["actual_value_m"])))
    cheap = dict(zip(_stayed(pool)["player"], _num(_stayed(pool)["actual_value_m"])))
    age = dict(zip(pool["player"], _num(pool["age_clean"]))) if "age_clean" in pool.columns else {}
    best = None
    for star in pool.sort_values("actual_value_m", ascending=False)["player"].head(STARS):
        res = services.similar(store, star, 40, same_position=True, active_only=True).rename(columns={"player": "Player", "similarity": "sim"})
        if res.empty:
            continue
        res = res[res["Player"].map(lambda p, s=star: cheap.get(p, 1e9) <= CLONE_MAX_PRICE * price[s] and age.get(p, 0) < CLONE_MAX_AGE) & (res["sim"] >= CLONE_MIN_SIMILARITY)]
        if len(res) and (best is None or res["sim"].max() > best[2]):
            top = res.sort_values("sim", ascending=False).iloc[0]
            best = (star, top["Player"], float(top["sim"]))
    if not best:
        return None
    star, clone, sim = best
    a, b = store.row(star), store.row(clone)
    pos = str(a["pos_clean"])
    # what the position is about, as in the match itself: goals say nothing about two centre-backs
    stats = [c for c in (SHOWN.get(s, s) for s in KEY_STATS.get(pos, ())) if c in store.players and pd.notna(a.get(c)) and pd.notna(b.get(c))]
    stats = stats or default_stats(store, star, "butterfly")
    rows = [{"stat": s, "l": stat_percentile(store.players, s, a, pos), "r": stat_percentile(store.players, s, b, pos),
             "lv": services.to_records(pd.DataFrame([{"v": a.get(s)}]))[0]["v"],
             "rv": services.to_records(pd.DataFrame([{"v": b.get(s)}]))[0]["v"]} for s in stats]
    return _story("clone", f"{clone} plays {sim:.0f}% like {star}. Price: {eur(price[clone])} against {eur(price[star])}.",
                  f"{_club(b['squad'])}, age {int(b['age_clean'])}. Among players under {CLONE_MAX_AGE} who cost at most {CLONE_MAX_PRICE:.0%} as much, "
                  f"nobody plays more like one of the {STARS} most valuable players. Players who changed clubs since they were priced are left out.", [star, clone],
                  {"type": "butterfly", "left": star, "right": clone, "rows": rows, "basis_position": pos},
                  "/compare?" + urlencode([("player", star), ("player", clone)], quote_via=quote), as_of,
                  caveat="This compares how they play, not how good they are.")


def _squads(store) -> pd.DataFrame:
    a = store.players[store.players["active_now"].astype(bool)]
    g = a.assign(mv=_num(a["actual_value_m"]), pv=_num(a["predicted_value_m"]), age=_num(a["age_clean"])).groupby("squad")
    t = pd.DataFrame({"n": g.size(), "mv": g["mv"].sum(), "pv": g["pv"].sum(), "age": g["age"].median()})
    return t[t["n"] >= MIN_SQUAD]


def _club_premium(store, pool, as_of):
    t = _squads(store)
    n_clubs = len(t)
    # against clubs that cost about as much, as on the Team page: next to its own price every big club looks overpriced
    now = store.players[store.players["active_now"].astype(bool)]
    usual = {c: u for c in t.index if (u := services.usual_estimate(now, c))}
    if usual:
        club = min(usual, key=lambda c: usual[c]["difference_m"])
        order = sorted(usual, key=lambda c: usual[c]["difference_m"])[:5]
        normal = lambda c: float(t.at[c, "mv"] * usual[c]["usual_share"])                                     # noqa: E731
        if usual[club]["difference_m"] >= 0:
            return None
        return _story("club_premium", f"Clubs that cost as much as {_club(club)} usually get a {eur(normal(club))} estimate from us. {_club(club)} get {eur(t.at[club, 'pv'])}.",
                      f"{_club(club)}'s {int(t.at[club, 'n'])} players cost {eur(t.at[club, 'mv'])}. No other club falls as far short of the {usual[club]['clubs']} clubs "
                      f"closest to it in price, among {n_clubs} with at least {MIN_SQUAD} players in our data.", [],
                      {"type": "dumbbell", "rows": [{"name": _club(c), "sub": f"{int(t.at[c, 'n'])} players", "a": normal(c), "b": float(t.at[c, "pv"]), "low": None, "high": None}
                                                    for c in order], "a_label": "Usual at this price", "b_label": "Our estimate"},
                      f"/team/{quote(club)}", as_of, club=club, caveat="Our estimates go by performances. Fame and long contracts add to a real price.")
    t = t[t["mv"] > t["pv"]]
    if t.empty:
        return None
    t = t.reindex((t["mv"] - t["pv"]).sort_values(ascending=False).index)
    club, r = t.index[0], t.iloc[0]
    rows = [{"name": _club(c), "sub": f"{int(x['n'])} players", "a": float(x["mv"]), "b": float(x["pv"]), "low": None, "high": None}
            for c, x in t.head(5).iterrows()]
    return _story("club_premium", f"The market prices {int(r['n'])} {_club(club)} players at {eur(r['mv'])}. Going by performances alone, our estimate is {eur(r['pv'])}.",
                  f"{eur(r['mv'] - r['pv'])} above our estimate, the widest gap of the {n_clubs} clubs with at least {MIN_SQUAD} players in our data.", [],
                  {"type": "dumbbell", "rows": rows, "a_label": "Market price", "b_label": "Our estimate"},
                  f"/team/{quote(club)}", as_of, club=club,
                  caveat="Adding up single estimates runs a little low for a whole squad.")


def _forecasts(store, pool, as_of):
    if "forecast_change_pct" not in pool.columns or "forecast_value_m" not in pool.columns:
        return []
    pool = _trusted(store.players, detailed=False)       # a forecast rests on price history, not on the detailed stats
    f = pool[_num(pool["forecast_change_pct"]).notna() & _num(pool["forecast_value_m"]).notna()]
    out = []
    for kind, floor, up in [("riser", 10.0, True), ("faller", BIG_PRICE_M, False)]:
        g = f[_num(f["actual_value_m"]) >= floor].sort_values("forecast_change_pct", ascending=not up)
        if g.empty or (g.iloc[0]["forecast_change_pct"] > 0) != up:
            continue
        r = g.iloc[0]
        pts = services.value_history(store, r["player"])["points"]
        pts = [{"date": p["date"], "value": p["value_m"]} for p in pts if p["value_m"] is not None]
        if len(pts) < 2:
            continue
        if not isinstance(r.get("forecast_for"), str):
            continue
        end, due = date.fromisoformat(pts[-1]["date"]), date.fromisoformat(r["forecast_for"])
        fc = to_records(pd.DataFrame([{"date": r["forecast_for"],
                                       "value": r["forecast_value_m"], "low": r.get("forecast_low_m"), "high": r.get("forecast_high_m")}]))[0]
        out.append(_story(kind, f"{r['player']} was priced at {eur(r['actual_value_m'])} in {end:%B %Y}. Our forecast for {due:%B %Y}: {eur(r['forecast_value_m'])}.",
                          f"{_club(r['squad'])}, age {int(r['age_clean'])}. {r['forecast_change_pct']:+.0f}%, the biggest forecast {'rise' if up else 'fall'} "
                          f"among players worth {eur(floor)} or more with {MIN_MINUTES:,}+ minutes in our data.".replace("-", "−"), [r["player"]],
                          {"type": "value", "series": [{"player": r["player"], "points": pts, "forecast": fc}]},
                          _player_url(r["player"]), as_of,
                          caveat=" ".join(filter(None, [f"Likely range {eur(r['forecast_low_m'])} to {eur(r['forecast_high_m'])}." if pd.notna(r.get("forecast_low_m")) else None,
                                                        _priced_elsewhere(r)])) or None))
    return out


def _young_league(store, pool, as_of):
    u = _stayed(_trusted(store.players, detailed=False))
    u = u[_num(u["age_clean"]) < 23]
    n = u[u["outside_band"] == 1].groupby("league").size().reindex(store.leagues, fill_value=0).sort_values(ascending=False)     # a league with none is told as 0
    if len(n) < 2 or n.iloc[0] < 3 or n.iloc[0] == n.iloc[1]:
        return None
    total = u.groupby("league").size()
    lg = n.index[0]
    return _story("young_league", f"The {lg} has {n.iloc[0]} under-23s who cost less than we'd call fair, the most of any top-five league."
                  if lg in ("Premier League", "Bundesliga") else
                  f"{lg} has {n.iloc[0]} under-23s who cost less than we'd call fair, the most of any top-five league.",
                  "Out of the under-23s we price who are still at the club they were priced at: " + ", ".join(f"{k} {v} of {total[k]}" for k, v in n.items()) + ".", [],
                  {"type": "bars", "rows": [{"name": k, "value": int(v)} for k, v in n.items()], "highlight": [lg],
                   "value_label": "Under-23s who cost less than we'd call fair"}, "/screener", as_of, key=lg)


def _squad_ages(store, pool, as_of):
    t = _squads(store).sort_values("age")
    when = _season_date(store)
    out = []
    for kind, i in [("oldest_squad", -1), ("youngest_squad", 0)]:
        if len(t) < 10 or t["age"].iloc[i] == t["age"].iloc[-2 if i else 1]:
            continue
        club, r = t.index[i], t.iloc[i]
        a = store.players[(store.players["squad"] == club) & store.players["active_now"].astype(bool)]
        points = to_records(a[["player", "squad", "age_clean"]].rename(columns={"age_clean": "x"}))
        old = kind == "oldest_squad"
        named = a.sort_values("age_clean", ascending=not old)["player"].head(3).tolist()
        out.append(_story(kind, f"Half of the {_club(club)} squad is {int(r['age'])} or {'older' if old else 'younger'}: the {'oldest' if old else 'youngest'} we track in the top five leagues.",
                          f"The middle player is {r['age']:.1f} years old, against {t['age'].median():.1f} at a typical club. {int(r['n'])} players with minutes this season.", [],
                          {"type": "swarm", "points": points, "picked": named, "x_label": "Age"}, f"/team/{quote(club)}", when, club=club,
                          caveat=f"Among the {len(t)} clubs with at least {MIN_SQUAD} players in our data."))
    return out


def build(store: DataStore) -> list[dict]:
    as_of = services.values_as_of(store)
    pool = _trusted(store.players)
    out = []
    for fn in (_underpriced_u23, _big_price_gap, _finishing, _clone, _club_premium, _forecasts, _young_league, _squad_ages):
        try:
            got = fn(store, pool, as_of)
        except Exception:                      # one kind missing a column must not lose the others
            log.exception("Story %s failed", fn.__name__)
            continue
        out += got if isinstance(got, list) else [got] if got else []
    return out


def stories(store: DataStore) -> dict:
    with _lock:                                # the clone search takes a second: compute once per store
        if not hasattr(store, "_stories"):
            store._stories = build(store)
    return {"stories": store._stories, "season": store.current_season,
            "stats_rounds": services.stats_rounds(store), "values_as_of": services.values_as_of(store)}
