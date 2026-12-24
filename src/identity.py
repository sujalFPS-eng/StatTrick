"""Who is who: one FotMob player id per person, across sources that spell names differently.

A player used to be keyed on name + birth year alone (pkey). That merged two people who share both (PSG's and
Genoa's Vitinha, both born in 2000) and split one person whose sources disagree on the spelling ("Obite" / "Evan
N'Dicka"), who then kept stale minutes or dropped out of the season in progress. FotMob gives every player an id
and lists his birth date, so link_fotmob_ids():

  1. splits a pkey that two FotMob players share, row by row, by the clubs each has played for. The one with fewer
     minutes gets the pkey "<name>|<year>|<id>"; everyone else keeps the pkey they had;
  2. gives every other pkey the id of the FotMob player it matches (exact name, or a similar name with the same
     birth year and a club he has played for);
     Someone whose names have nothing in common is matched on his minutes and goals instead;
  3. gives two pkeys that turn out to be one id a single pkey, unless their seasons contradict each other.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from rapidfuzz import fuzz

from src.common import DATA_DIR, canon_club, name_key, read_json

SAME_MINUTES = 0.10            # two rows for one club and season are one person's if their minutes agree this well
ENOUGH_MINUTES = 450           # five full games: below that, two team-mates of one age can share their minutes by chance
SUB_POSITION_GROUP = {"Goalkeeper": "GK", "Centre-Back": "DF", "Left-Back": "DF", "Right-Back": "DF",
                      "Defensive Midfield": "MF", "Central Midfield": "MF", "Attacking Midfield": "MF",
                      "Left Midfield": "MF", "Right Midfield": "MF", "Left Winger": "FW", "Right Winger": "FW",
                      "Centre-Forward": "FW", "Second Striker": "FW"}


def load_bios() -> pd.DataFrame | None:
    """fotmob_id, name, born, pos, pkey for everyone FotMob gives a birth date, or None without the file."""
    path = DATA_DIR / "fotmob_values.csv"
    if not path.exists():
        return None
    v = pd.read_csv(path).drop_duplicates("fotmob_id")
    v = v[v["name"].notna() & v["date_of_birth"].notna()].copy()
    v["born"] = pd.to_datetime(v["date_of_birth"], errors="coerce").dt.year.astype(float)
    v["pos"] = v["sub_position"].map(SUB_POSITION_GROUP).fillna("")
    v["pkey"] = v["name"].map(name_key) + "|" + v["born"].astype(int).astype(str)
    return v.reset_index(drop=True)


def _clubs_of(ids: set, bios: pd.DataFrame) -> dict[int, set]:
    """Every club each player has been at: FotMob's value history, its season files and his current club."""
    out: dict[int, set] = {i: set() for i in ids}
    for i, c in zip(bios["fotmob_id"], bios["current_club_name"]):
        if i in out and isinstance(c, str):
            out[i].add(canon_club(c))
    names = {int(k): v for k, v in (read_json(DATA_DIR / "game_clubs.json") or {}).items() if v}
    path = DATA_DIR / "fotmob_value_history.csv.gz"
    if path.exists():
        h = pd.read_csv(path, usecols=["fotmob_id", "team_id"]).dropna().drop_duplicates()
        for i, t in h[h["fotmob_id"].isin(ids)].itertuples(index=False):
            if int(t) in names:
                out[int(i)].add(canon_club(names[int(t)]))
    for path in DATA_DIR.glob("fotmob_[0-9][0-9][0-9][0-9].csv"):
        s = pd.read_csv(path, usecols=["fotmob_id", "team_title"])
        for i, t in s[s["fotmob_id"].isin(ids)].itertuples(index=False):
            out[int(i)].add(canon_club(t))
    return out


def split_shared_keys(df: pd.DataFrame, bios: pd.DataFrame) -> pd.DataFrame:
    shared = bios[bios["pkey"].duplicated(keep=False) & bios["pkey"].isin(set(df["pkey"]))]
    if shared.empty:
        return df
    from src.valuation_model import _club_ok
    clubs = _clubs_of(set(shared["fotmob_id"].astype(int)), bios)
    for pkey, g in shared.groupby("pkey"):
        rows = df.index[df["pkey"] == pkey]
        ids = [int(i) for i in g["fotmob_id"]]
        for r in rows:
            hits = [i for i in ids if any(_club_ok([df.at[r, "squad"]], c) for c in clubs[i])]
            if len(hits) == 1:
                df.at[r, "fotmob_id"] = hits[0]
        mins = df.loc[rows].groupby("fotmob_id")["min"].sum().sort_values(ascending=False)
        if len(mins):                                       # rows no club settles stay with the main player
            df.loc[rows, "fotmob_id"] = df.loc[rows, "fotmob_id"].fillna(mins.index[0])
        for i in mins.index[1:]:
            df.loc[rows[df.loc[rows, "fotmob_id"] == i], "pkey"] = f"{pkey}|{int(i)}"
        print(f"  {pkey}: {len(mins)} different players, split by club")
    return df


def _match_ids(df: pd.DataFrame, bios: pd.DataFrame) -> pd.Series:
    """pkey -> fotmob_id for the pkeys that have none yet."""
    from src.valuation_model import _club_ok, match_transfermarkt
    todo = df[df["fotmob_id"].isna()].sort_values(["season", "min"])
    if todo.empty:
        return pd.Series(dtype=float)
    last = todo.drop_duplicates("pkey", keep="last")[["pkey", "player", "born", "squad"]]
    last = last.merge(todo.groupby("pkey")["squad"].agg(lambda s: sorted(set(s))).rename("career_squads"), on="pkey")
    pool = pd.DataFrame({
        "player_id": bios["fotmob_id"].astype(int), "name": bios["name"], "nkey": bios["name"].map(name_key),
        "dob": pd.to_datetime(bios["date_of_birth"], errors="coerce"), "dob_year": bios["born"],
        "current_club_name": bios["current_club_name"], "market_value_m": bios["market_value_in_eur"] / 1e6,
        "contract_exp": pd.NaT, "sub_position": bios["sub_position"], "international_caps": np.nan, "last_season": 0})
    m = match_transfermarkt(last, pool).merge(last, on="pkey")
    # an exact name a year apart is accepted for a price; for an identity it also needs a club in common
    sure = (m["match_method"] != "exact") | (m["dob"].dt.year == m["born"]) \
        | np.array([_club_ok(s, c) for s, c in zip(m["career_squads"], m["tm_club"])], dtype=bool)
    # WRatio scores a name inside a longer word at 90, which made Betis's Rodri their Rodrigo Riquelme
    sure &= np.array([bool(set(a.split()) & set(b.split())) or fuzz.ratio(a, b) >= 85
                      for a, b in zip(m["player"].map(name_key), m["tm_match_name"].map(name_key))], dtype=bool)
    return m[sure].set_index("pkey")["tm_player_id"].astype(float)


def _match_by_career(df: pd.DataFrame, bios: pd.DataFrame) -> pd.Series:
    """pkey -> fotmob_id for those still without one, on a club from any point of the career. match_transfermarkt
    only knows a player's club today, so someone who has just moved ("Pape Matar Sarr" of Tottenham, FotMob's
    "Pape Sarr" of Juventus) needs this. Same birth year, a club in common and one candidate only."""
    todo = df[df["fotmob_id"].isna() & df["born"].notna()]
    by_year = {y: g for y, g in bios.groupby("born")}
    near = {}
    for pkey, g in todo.groupby("pkey"):
        pool = by_year.get(float(g["born"].iloc[0]))
        if pool is None:
            continue
        nk = name_key(g["player"].iloc[0])
        hits = [int(i) for i, n in zip(pool["fotmob_id"], pool["pkey"].str.rsplit("|", n=1).str[0]) if _same_name(nk, n)]
        if hits:
            near[pkey] = (hits, sorted(set(g["squad"])))
    if not near:
        return pd.Series(dtype=float)
    from src.valuation_model import _club_ok
    clubs, out = _clubs_of({i for hits, _ in near.values() for i in hits}, bios), {}
    for pkey, (hits, squads) in near.items():
        ok = [i for i in hits if any(_club_ok(squads, c) for c in clubs[i])]
        if len(ok) == 1:
            out[pkey] = ok[0]
    return pd.Series(out, dtype=float)


def _season_files() -> pd.DataFrame:
    """Everyone's minutes and goals per club and season, from FotMob's own season files."""
    need = ["fotmob_id", "team_title", "time", "goals", "season"]
    parts = [pd.read_csv(p, usecols=lambda c: c in need) for p in sorted(DATA_DIR.glob("fotmob_[0-9][0-9][0-9][0-9].csv"))]
    parts = [p for p in parts if set(need) <= set(p.columns)]             # the oldest files have goals but no minutes
    if not parts:
        return pd.DataFrame(columns=["fotmob_id", "time", "goals", "season", "squad"])
    out = pd.concat(parts, ignore_index=True).dropna(subset=["fotmob_id", "time"])
    return out.assign(squad=out["team_title"].map(canon_club))


def _match_by_minutes(df: pd.DataFrame, bios: pd.DataFrame, files: pd.DataFrame) -> pd.Series:
    """pkey -> fotmob_id for those whose two names have nothing in common ("José Luis García Vayá" is FotMob's
    "Pepelu", "Cucho" its "Juan Hernández"). Same birth year, and in the same club and season the same goals and
    all but the same minutes: in most of his seasons, or in one of them if the names are at least alike.
    FBref's rows for the season in progress run weeks behind, so that season never counts against a match, and there
    a name almost the same ("Chupete", "Chupe") only needs FotMob to be ahead.
    Names that are nothing alike need real minutes behind them, and nobody else holding that place in the squad."""
    if not {"gls", "min"} <= set(df.columns) or files.empty:
        return pd.Series(dtype=float)
    todo = df[df["fotmob_id"].isna() & df["born"].notna() & (df["min"] >= 90)]
    seen = files.merge(bios[["fotmob_id", "name", "born"]], on="fotmob_id")
    both = todo[["pkey", "player", "born", "season", "squad", "min", "gls"]].merge(seen, on=["season", "squad", "born"])
    latest = files["season"].max()
    behind = (both["season"] == latest) & (both["time"] >= both["min"]) & np.array(
        [fuzz.ratio(name_key(a), name_key(b)) >= 80 for a, b in zip(both["player"], both["name"])], dtype=bool)
    close = (both["min"] - both["time"]).abs() <= (0.02 * both["min"]).clip(lower=15)
    both = both[behind | (close & (both["gls"] == both["goals"]))]
    past = todo[todo["season"] < latest].groupby("pkey").size()
    seasons, out = past.reindex(todo["pkey"].unique()).fillna(1), {}
    taken = set(df.dropna(subset=["fotmob_id"])[["fotmob_id", "season", "squad"]].itertuples(index=False, name=None))
    for pkey, g in both.groupby("pkey"):
        hits = g.groupby("fotmob_id").agg(n=("season", "size"), name=("name", "first"), minutes=("min", "max"))
        a = name_key(g["player"].iloc[0])
        free = {i: not any((i, s, c) in taken for s, c in zip(g["season"], g["squad"])) for i in hits.index}
        ok = [i for i, h in hits.iterrows() if _alike(a, name_key(h["name"]))
              or (h["n"] > seasons[pkey] / 2 and h["minutes"] >= ENOUGH_MINUTES and free[i])]
        if len(ok) == 1:
            out[pkey] = ok[0]
    return pd.Series(out, dtype=float)


def _alike(a: str, b: str) -> bool:
    """Any word in common, give or take a letter: "chuky san jose" and "chuki", "danny loader" and "danny namaso"."""
    return any(fuzz.ratio(x, y) >= 80 for x in a.split() for y in b.split() if min(len(x), len(y)) > 2)


def _same_name(a: str, b: str) -> bool:
    """One name holds every word of the other ("pape sarr", "pape matar sarr"), or they are a letter or so apart."""
    x, y = set(a.split()), set(b.split())
    return bool(x) and bool(y) and (x <= y or y <= x or fuzz.ratio(a, b) >= 90)


def _contradict(a: pd.DataFrame, b: pd.DataFrame) -> bool:
    """Do two sets of player-seasons show two people? They do if one club-season has different minutes."""
    both = a.merge(b, on=["season", "squad"], suffixes=("_a", "_b"))
    gap = (both["min_a"] - both["min_b"]).abs()
    return bool((gap > (SAME_MINUTES * both[["min_a", "min_b"]].max(axis=1)).clip(lower=90)).any())


def link_fotmob_ids(df: pd.DataFrame, bios: pd.DataFrame | None = None) -> pd.DataFrame:
    """Player-seasons with a `fotmob_id` wherever one is known, and one pkey per person. See the module notes."""
    df = df.reset_index(drop=True)
    df["fotmob_id"] = np.nan
    bios = load_bios() if bios is None else bios
    if bios is None or bios.empty:
        return df
    df = split_shared_keys(df, bios)
    df["fotmob_id"] = df["fotmob_id"].fillna(df["pkey"].map(_match_ids(df, bios)))
    late = _match_by_career(df, bios)
    df["fotmob_id"] = df["fotmob_id"].fillna(df["pkey"].map(late))

    twins = _match_by_minutes(df, bios, _season_files())
    df["fotmob_id"] = df["fotmob_id"].fillna(df["pkey"].map(twins))

    names = dict(zip(bios["fotmob_id"].astype(float), bios["name"]))
    # a one-word nickname ("Cucho") says more than FotMob's "Juan Hernández"; a full name says less than "Pepelu"
    called = {twins[k]: (p if len(p.split()) == 1 else names[twins[k]])
              for k, p in df[df["pkey"].isin(twins.index)].drop_duplicates("pkey")[["pkey", "player"]].itertuples(index=False)}
    merged, pairs = 0, []
    for _, g in df.dropna(subset=["fotmob_id"]).groupby("fotmob_id"):
        if g["pkey"].nunique() < 2:
            continue
        order = g.groupby("pkey")["min"].sum().sort_values(ascending=False).index
        kept = g[g["pkey"] == order[0]]
        for other in order[1:]:
            o = g[g["pkey"] == other]
            if _contradict(kept, o):
                df.loc[o.index, "fotmob_id"] = np.nan        # someone else after all
                continue
            pairs.append(f"{other} -> {order[0]}")
            df.loc[o.index, "pkey"] = order[0]
            df.loc[df["pkey"] == order[0], "player"] = names[float(o["fotmob_id"].iloc[0])]      # the name fans know him by
            kept, merged = pd.concat([kept, o]), merged + 1
    named = df["fotmob_id"].map(called)
    df["player"] = named.fillna(df["player"])
    if len(twins):
        print("  same minutes under another name: " + ", ".join(f"{k} -> {names[i]}" for k, i in twins.items()))
    if merged:
        sort = [c for c in ("rank", "min") if c in df.columns]
        df = (df.sort_values(sort, ascending=[c == "rank" for c in sort], kind="stable")
                .groupby(["pkey", "season", "squad"], as_index=False, sort=False).first())
    if pairs:
        print("  same player under two names: " + ", ".join(pairs))
    print(f"FotMob ids: {df.loc[df['fotmob_id'].notna(), 'pkey'].nunique():,} of {df['pkey'].nunique():,} players; "
          f"{merged} double identities merged")
    return df
