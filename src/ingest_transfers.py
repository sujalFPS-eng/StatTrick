"""Transfers and the fees really paid, from FotMob's public pages -> data/fotmob_transfers.csv.

A league page lists its clubs' last 100 moves, a club page about a year of them. So every run reads the five league pages, and
the first one (or --clubs) reads each club's page as well. Moves stay in the file for good; the newest copy of a move wins.

Columns: fotmob_id, name, date, from_club, to_club, kind (fee, free, loan, undisclosed), fee_eur, market_value_eur (FotMob's
estimate when we first saw the move). Contract extensions are left out.

Usage:
    python src/ingest_transfers.py             # the five leagues
    python src/ingest_transfers.py --clubs     # and every club's page, about 100 requests
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import requests

from src.common import DATA_DIR
from src.ingest_fotmob import LEAGUES, SITE, _get, page_props

PATH = DATA_DIR / "fotmob_transfers.csv"
COLS = ["fotmob_id", "name", "date", "from_club", "to_club", "kind", "fee_eur", "market_value_eur"]
KEY = ["fotmob_id", "from_club", "to_club", "kind"]
SAME_MOVE_DAYS = 45             # a move announced, then registered: one move with two dates


def find_moves(obj) -> list[dict]:
    """Every transfer row anywhere in a page."""
    out, stack = [], [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            if "playerId" in cur and "transferDate" in cur:
                out.append(cur)
            else:
                stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
    return out


def club_ids(obj) -> set[int]:
    """The clubs in a league page's table."""
    out, stack = set(), [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            if "pts" in cur and "played" in cur and str(cur.get("id") or "").isdigit():
                out.add(int(cur["id"]))
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
    return out


def to_frame(moves: list[dict]) -> pd.DataFrame:
    rows = []
    for m in moves:
        if m.get("contractExtension") or not m.get("toClub") or m.get("fromClub") == m.get("toClub"):
            continue
        fee = m.get("fee") if isinstance(m.get("fee"), dict) else {}
        text, value = str(fee.get("feeText") or "").lower(), fee.get("value")
        kind = "loan" if m.get("onLoan") or "loan" in text else "free" if "free" in text else "fee" if value else "undisclosed"
        rows.append({"fotmob_id": m["playerId"], "name": m.get("name"), "date": str(m["transferDate"])[:10], "from_club": m.get("fromClub"),
                     "to_club": m["toClub"], "kind": kind, "fee_eur": value if kind == "fee" else None, "market_value_eur": m.get("marketValue")})
    return pd.DataFrame(rows, columns=COLS)


def merge(old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """One row per move. The fee can become known, or be corrected, after the move; the market value is the first one seen."""
    d = pd.concat([old.assign(_new=0), new.assign(_new=1)], ignore_index=True)
    d["_day"] = pd.to_datetime(d["date"], errors="coerce")
    d = d[d["_day"].notna()].sort_values([*KEY[:3], "_day", "_new"], kind="stable")
    who = [d[c] for c in KEY[:3]]
    far = d.groupby(KEY[:3], dropna=False)["_day"].diff().dt.days.gt(SAME_MOVE_DAYS)
    d["_move"] = far.groupby(who, dropna=False).cumsum()
    by = d.sort_values("_new", kind="stable").groupby([*KEY[:3], "_move"], dropna=False, sort=False)
    out = by.last().reset_index()
    out["market_value_eur"] = by["market_value_eur"].first().to_numpy()
    known = out["kind"].eq("undisclosed") & out["fee_eur"].notna()                     # a page that forgot a fee we had
    out.loc[known, "kind"] = "fee"
    out.loc[out["kind"] != "fee", "fee_eur"] = None
    return out[COLS].sort_values(["date", "fotmob_id"], ascending=[False, True]).reset_index(drop=True)


def ingest(clubs: bool = False) -> pd.DataFrame:
    old = pd.read_csv(PATH) if PATH.exists() else pd.DataFrame(columns=COLS)
    clubs, moves, ids = clubs or old.empty, [], set()
    with requests.Session() as session:
        def read(url: str) -> None:
            try:
                r = _get(session, url)
                props = page_props(r.text) if r.status_code == 200 else None
                found = find_moves((props or {}).get("transfers") or (props or {}).get("fallback"))
                moves.extend(found)
                ids.update(club_ids((props or {}).get("table")))
                print(f"  {url.removeprefix(SITE)}: {len(found)} moves")
            except Exception as exc:                                   # noqa: BLE001  one page less, not no file
                print(f"  {url}: {type(exc).__name__}: {str(exc)[:100]}")
        for comp in LEAGUES:
            read(f"{SITE}/leagues/{comp}/transfers/x")
        for club in sorted(ids) if clubs else []:
            read(f"{SITE}/teams/{club}/transfers/x")
    out = merge(old, to_frame(moves)) if moves else old
    if len(out) and len(out) >= len(old) * 0.9:
        out.to_csv(PATH, index=False)
        print(f"  saved {len(out):,} moves, {int(out['fee_eur'].notna().sum()):,} with a fee -> {PATH.name}")
    return out


if __name__ == "__main__":
    if ingest("--clubs" in sys.argv).empty:
        sys.exit("No transfers found")
