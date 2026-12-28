"""Transfermarkt's own prices, and the average of theirs and FotMob's that the app shows.

Sujal's decision of 28 December 2026: the app shows the average of the two sites, the videos Transfermarkt's price alone.
Against 468 real fees of 2026 the average missed by EUR 4.7M, FotMob alone by 5.6M and Transfermarkt alone by 5.7M.

Transfermarkt can't be read directly, so this uses free copies on Hugging Face:
  prices   minmaxxxer/transfermarkt-player-market-values-YYYY-MM (CC BY 4.0): the squads of the top five leagues on one day
  history  ngeorgea/transfermarkt-player-scores (CC0): every past update, until June 2026

Writes:
  data/transfermarkt_values.csv            fotmob_id, tm_id, name, value_eur, value_date (when Transfermarkt set it),
                                           seen_on (when the copy was read)
  data/transfermarkt_value_history.csv.gz  fotmob_id, date, value_eur

Usage:
    python src/transfermarkt_prices.py                          # take a newer copy of the prices, if there is one
    python src/transfermarkt_prices.py --history FOLDER         # also the history: player_valuations.csv from the second copy
"""
from __future__ import annotations

import argparse
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
import requests

from src.common import DATA_DIR, name_key, today

VALUES, HISTORY = DATA_DIR / "transfermarkt_values.csv", DATA_DIR / "transfermarkt_value_history.csv.gz"
HUB = "https://huggingface.co"
COPIES = re.compile(r"^minmaxxxer/transfermarkt-player-market-values-(\d{4}-\d{2})$")
NEEDS = {"player_id", "name", "date_of_birth", "market_value_eur", "market_value_date", "previous_market_value_eur", "previous_market_value_date"}
MIN_ROWS, MAX_VALUE = 2000, 400e6
MAX_AGE_DAYS = 365              # a copy older than this no longer counts: the app then shows FotMob's price alone
HEADERS = {"User-Agent": "Mozilla/5.0"}


# ---------------------------------------------------------------------------- the average
def current(on: pd.Timestamp | None = None) -> pd.DataFrame:
    """fotmob_id -> value_eur, value_date, seen_on, for copies that are recent enough."""
    if not VALUES.exists():
        return pd.DataFrame(columns=["value_eur", "value_date", "seen_on"])
    t = pd.read_csv(VALUES).drop_duplicates("fotmob_id").set_index("fotmob_id")
    on = pd.Timestamp(today()) if on is None else on
    return t[pd.to_datetime(t["seen_on"]) >= on - pd.Timedelta(days=MAX_AGE_DAYS)]


def average(ids: pd.Series, fotmob_eur: pd.Series) -> pd.Series:
    """The price the app shows: halfway between the two sites, or the only one there is."""
    theirs = pd.to_numeric(ids, errors="coerce").map(current()["value_eur"])
    return pd.concat([pd.to_numeric(fotmob_eur, errors="coerce"), theirs], axis=1).mean(axis=1)


def average_history(fotmob: pd.DataFrame) -> pd.DataFrame:
    """fotmob: fotmob_id, date, value. At every update of either site, the average of what the two said then. A player
    Transfermarkt has no recent price for keeps FotMob's line, and a line starts once both sites have a price."""
    if not HISTORY.exists():
        return fotmob
    fotmob = fotmob.assign(date=fotmob["date"].astype(str).str[:10])
    known = set(current().index)
    tm = pd.read_csv(HISTORY)
    tm = tm[tm["fotmob_id"].isin(known)]
    both = fotmob["fotmob_id"].isin(set(tm["fotmob_id"]))
    a = fotmob[both].drop_duplicates(["fotmob_id", "date"], keep="last")
    m = a[["fotmob_id", "date", "value"]].merge(tm.rename(columns={"value_eur": "theirs"}), on=["fotmob_id", "date"], how="outer")
    m = m.sort_values(["fotmob_id", "date"])
    m[["value", "theirs"]] = m.groupby("fotmob_id")[["value", "theirs"]].ffill()
    m = m.dropna(subset=["value", "theirs"]).assign(value=lambda d: (d["value"] + d["theirs"]) / 2)
    return pd.concat([fotmob.loc[~both, ["fotmob_id", "date", "value"]], m[["fotmob_id", "date", "value"]]], ignore_index=True)


# ---------------------------------------------------------------------------- reading the copies
def link(tm: pd.DataFrame, ours: pd.DataFrame) -> dict[int, int]:
    """tm player_id -> fotmob_id. Same name and birth date, else the only one born that day who shares a name."""
    words = lambda k: {w for w in k.split() if len(w) > 2}                                          # noqa: E731
    ours = ours.dropna(subset=["date_of_birth"]).drop_duplicates("fotmob_id")
    born: dict[str, list] = {}
    for i, n, d in zip(ours["fotmob_id"], ours["name"], ours["date_of_birth"]):
        born.setdefault(str(d)[:10], []).append((int(i), name_key(n)))
    out = {}
    for i, n, d in zip(tm["player_id"], tm["name"], tm["date_of_birth"]):
        k, there = name_key(n), born.get(str(d)[:10], [])
        near = [j for j, o in there if o == k] or [j for j, o in there if words(o) & words(k)]
        if len(near) == 1:
            out[int(i)] = near[0]
    twice = pd.Series(out).duplicated(keep=False) if out else pd.Series(dtype=bool)
    return {i: j for i, j in out.items() if not twice[i]}


def newest_copy() -> tuple[str, str] | None:
    """(dataset, month) of the latest copy of the prices."""
    found = requests.get(f"{HUB}/api/datasets", params={"search": "transfermarkt-player-market-values", "limit": 50}, headers=HEADERS, timeout=60)
    found.raise_for_status()
    ids = [(m.group(0), m.group(1)) for d in found.json() if (m := COPIES.match(d["id"]))]
    return max(ids, key=lambda x: x[1]) if ids else None


def read_copy(dataset: str, month: str) -> tuple[pd.DataFrame, str]:
    """The table and the day it was read from Transfermarkt."""
    base = f"{HUB}/datasets/{dataset}"
    r = requests.get(f"{base}/resolve/main/transfermarkt_player_market_values_{month.replace('-', '_')}.csv", headers=HEADERS, timeout=120)
    r.raise_for_status()
    df = pd.read_csv(io.BytesIO(r.content))
    says = requests.get(f"{base}/raw/main/README.md", headers=HEADERS, timeout=60).text
    day = re.search(r"Read from Transfermarkt on (\d{1,2} \w+ \d{4})", says)
    return df, str(pd.Timestamp(day.group(1)).date()) if day else f"{month}-01"


def sound(df: pd.DataFrame) -> bool:
    if not NEEDS <= set(df.columns) or len(df) < MIN_ROWS:
        return False
    v = pd.to_numeric(df["market_value_eur"], errors="coerce").dropna()
    return len(v) > 0.8 * len(df) and v.min() >= 0 and 50e6 < v.max() <= MAX_VALUE


def write(df: pd.DataFrame, seen_on: str, ours: pd.DataFrame) -> dict[int, int]:
    ids = link(df, ours)
    t = df.assign(fotmob_id=df["player_id"].map(ids), tm_id=df["player_id"], value_eur=df["market_value_eur"].replace(0, np.nan), value_date=df["market_value_date"],
                  seen_on=seen_on).dropna(subset=["fotmob_id", "value_eur"])
    t = t.astype({"fotmob_id": int, "value_eur": int})[["fotmob_id", "tm_id", "name", "value_eur", "value_date", "seen_on"]]
    t.sort_values("fotmob_id").to_csv(VALUES, index=False)
    print(f"{len(t):,} of {len(df):,} Transfermarkt prices matched, read on {seen_on}")
    # the copy knows the last two updates of everyone
    now = [df.assign(fotmob_id=df["player_id"].map(ids), date=df[f"{p}market_value_date"], value_eur=df[f"{p}market_value_eur"])
           for p in ("", "previous_")]
    add_history(pd.concat(now))
    return ids


def add_history(rows: pd.DataFrame) -> None:
    """rows: fotmob_id, date, value_eur."""
    rows = rows[["fotmob_id", "date", "value_eur"]].dropna()
    rows = rows[rows["value_eur"] > 0]
    rows = rows.assign(date=rows["date"].astype(str).str[:10]).astype({"fotmob_id": int, "value_eur": int})
    old = [pd.read_csv(HISTORY)] if HISTORY.exists() else []
    out = pd.concat([*old, rows]).drop_duplicates(["fotmob_id", "date"], keep="last").sort_values(["fotmob_id", "date"])
    out.to_csv(HISTORY, index=False, compression={"method": "gzip", "mtime": 0})
    print(f"History: {len(out):,} updates of {out['fotmob_id'].nunique():,} players")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--history", type=Path, help="folder with player_valuations.csv")
    args = ap.parse_args()
    held = str(pd.read_csv(VALUES)["seen_on"].max()) if VALUES.exists() else ""
    copy = newest_copy()
    if copy and (args.history or copy[1] > held[:7]):
        df, seen_on = read_copy(*copy)
        if not sound(df):
            print(f"{copy[0]} doesn't look right: keeping what we have")
            return 1
        write(df, seen_on, pd.read_csv(DATA_DIR / "fotmob_values.csv"))
    else:
        print(f"No newer copy than the one of {held or 'never'}")
    if args.history:
        t = pd.read_csv(VALUES)
        h = pd.read_csv(args.history / "player_valuations.csv", usecols=["player_id", "date", "market_value_in_eur"])
        h = h.assign(fotmob_id=h["player_id"].map(t.set_index("tm_id")["fotmob_id"]), value_eur=h["market_value_in_eur"])
        add_history(h)
    return 0


if __name__ == "__main__":
    sys.exit(main())
