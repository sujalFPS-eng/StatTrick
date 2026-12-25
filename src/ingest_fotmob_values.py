"""Market values, contracts and value history from FotMob player pages (replaces Transfermarkt).

Why: the Transfermarkt snapshot we used (dcaribou/transfermarkt-datasets) paused in July 2026:
its newest valuation is 12 June 2026 and it has no 2026-27 squads, and transfermarkt.com answers
GitHub Actions with a bot challenge. FotMob player pages carry a market value with a low / high
band and a dated history (SciSports' model, so the numbers differ from Transfermarkt's), plus
contract end, birth date, club and position. Decided 21 Dec 2026 to switch.

Which players: everyone in data/fotmob_YYZZ.csv (season in progress and the one before) with at
least MIN_MINUTES minutes, about 3,300 pages. (A 300-minute floor left 8% of the value model's
pool unvalued on the first run, e.g. players injured for most of last season.) Values change slowly, so after the first full run
each week refreshes the quarter of players fetched longest ago (plus any new ones).

Outputs
  data/fotmob_values.csv            cache, one row per player (value, band, contract, ...)
  data/fotmob_value_history.csv.gz  one row per player per dated value
  data/game_facts.json.gz           shirt number and trophies per player, for the daily game (src/build_game.py)
  data/players.csv                  rewritten in the Transfermarkt layout valuation_model.py reads,
  data/player_valuations.csv.gz     and the history layout market_forecast.py reads, once at least
                                    MIN_VALUED players have a value. international_caps and any
                                    position FotMob lacks are carried over by name + birth date
                                    from the last Transfermarkt snapshot, which the first switch
                                    keeps as data/transfermarkt_players.csv.

Usage:
    python src/ingest_fotmob_values.py              # weekly: new players + stalest quarter
    python src/ingest_fotmob_values.py --all        # refetch everyone
"""
from __future__ import annotations

import gzip
import json
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import requests

from src.common import DATA_DIR, current_season_start, name_key
from src.positions import main_position

SITE = "https://www.fotmob.com"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                         "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
           "Accept-Language": "en-US,en;q=0.9"}
PAUSE_S = 1.0
MIN_MINUTES = 1        # the value model's pool is anyone who played in the last two seasons
REFRESH_SHARE = 0.25
MIN_VALUED = 1_500
CACHE = DATA_DIR / "fotmob_values.csv"
HISTORY = DATA_DIR / "fotmob_value_history.csv.gz"
FACTS = DATA_DIR / "game_facts.json.gz"

# FotMob league label -> Transfermarkt competition id (players.csv keeps the TM layout)
COMPETITION = {"Premier League": "GB1", "La Liga": "ES1", "Serie A": "IT1",
               "Bundesliga": "L1", "Ligue 1": "FR1"}
# FotMob position label -> Transfermarkt sub_position (valuation_model.TM_ROLE keys)
POSITION = {
    "keeper": "Goalkeeper", "goalkeeper": "Goalkeeper",
    "centre-back": "Centre-Back", "center back": "Centre-Back", "centre back": "Centre-Back",
    "left-back": "Left-Back", "left back": "Left-Back", "left wing-back": "Left-Back",
    "right-back": "Right-Back", "right back": "Right-Back", "right wing-back": "Right-Back",
    "defensive midfielder": "Defensive Midfield", "defensive midfield": "Defensive Midfield",
    "central midfielder": "Central Midfield", "central midfield": "Central Midfield",
    "attacking midfielder": "Attacking Midfield", "attacking midfield": "Attacking Midfield",
    "left midfielder": "Left Midfield", "right midfielder": "Right Midfield",
    "left winger": "Left Winger", "right winger": "Right Winger",
    "striker": "Centre-Forward", "centre-forward": "Centre-Forward", "second striker": "Second Striker",
}


# ---------------------------------------------------------------------------- parsing
def _find(obj, key):
    """First value stored under `key` anywhere in a nested dict / list."""
    stack = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            if key in cur:
                return cur[key]
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
    return None


def _date(v) -> str | None:
    if isinstance(v, dict):
        v = v.get("utcTime") or v.get("dateValue")
    t = pd.to_datetime(v, errors="coerce", utc=True)
    return None if pd.isna(t) else t.strftime("%Y-%m-%d")


def _games_by_position(data) -> dict:
    """{FotMob's slot number: games there} from a player page."""
    desc = _find(data, "positionDescription")
    played = (desc.get("positions") or []) if isinstance(desc, dict) else []
    return {str(p["position"]): int(p["occurences"]) for p in played if isinstance(p, dict) and str(p.get("position") or "").isdigit() and p.get("occurences")}


def _position(data) -> str | None:
    """Where he plays most (src/positions.py); FotMob's own main position when the page has no games per position."""
    if name := main_position(_games_by_position(data)):
        return name
    desc = _find(data, "positionDescription") or {}
    labels = []
    prim = desc.get("primaryPosition") if isinstance(desc, dict) else None
    if isinstance(prim, dict):
        labels.append(prim.get("label"))
    for p in (desc.get("positions") or []) if isinstance(desc, dict) else []:
        if isinstance(p, dict) and p.get("isMainPosition"):
            labels.append((p.get("strPos") or {}).get("label"))
    for label in labels:
        if label and str(label).strip().lower() in POSITION:
            return POSITION[str(label).strip().lower()]
    return None


def parse_player_page(html: str) -> tuple[dict, list] | None:
    """(player row, [(date, value, team id), ...]) from a FotMob player page, or None."""
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, flags=re.S)
    if not m:
        return None
    data = json.loads(m.group(1))
    info = {}
    for item in _find(data, "playerInformation") or []:
        if isinstance(item, dict):
            info[item.get("translationKey") or item.get("title")] = item.get("value") or {}
    value = (info.get("transfer_value") or {}).get("numberValue")
    history = []
    mv = _find(data, "marketValues")
    for point in (mv.get("values") if isinstance(mv, dict) else None) or []:
        if isinstance(point, dict) and point.get("value") is not None and _date(point.get("date")):
            history.append((_date(point["date"]), float(point["value"]), point.get("teamId"),
                            point.get("lowerBound"), point.get("upperBound")))
    history.sort()
    if value is None and history:
        value = history[-1][1]
    team = _find(data, "primaryTeam") or {}
    ld = re.search(r'"@type":"Person","name":"(.*?)"', html)
    row = {
        "name": _find(data, "name") if not ld else json.loads(f'"{ld.group(1)}"'),
        "market_value_in_eur": float(value) if value is not None else None,
        "value_low": history[-1][3] if history else None,
        "value_high": history[-1][4] if history else None,
        "value_date": history[-1][0] if history else None,
        "date_of_birth": _date(_find(data, "birthDate")),
        "contract_expiration_date": _date(_find(data, "contractEnd")) or _date(info.get("contract_end")),
        "current_club_name": team.get("teamName") if isinstance(team, dict) else None,
        "current_club_id": team.get("teamId") if isinstance(team, dict) else None,
        "sub_position": _position(data),
    }
    return row, [(d, v, t) for d, v, t, _, _ in history]


def parse_facts(html: str) -> dict | None:
    """{"shirt": 4, "trophies": [[team, competition, [seasons won]], ...]} from a player page. trophies is None
    when the page has no trophy section to read, [] when the section is there and empty."""
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, flags=re.S)
    if not m:
        return None
    data = json.loads(m.group(1))
    shirt = None
    for item in _find(data, "playerInformation") or []:
        if isinstance(item, dict) and item.get("translationKey") == "shirt":
            value = item.get("value") or {}
            shirt = value.get("numberValue") or value.get("fallback") if isinstance(value, dict) else value
    section, trophies = _find(data, "playerTrophies"), None
    if isinstance(section, list):
        trophies = [[t.get("teamName"), x.get("leagueName"), [str(w) for w in x["seasonsWon"]]]
                    for t in section if isinstance(t, dict) for x in t.get("tournaments") or []
                    if isinstance(x, dict) and x.get("leagueName") and x.get("seasonsWon")]
    return {"shirt": int(shirt) if str(shirt or "").isdigit() else None, "trophies": trophies}


def read_facts() -> dict[str, dict]:
    return json.loads(gzip.decompress(FACTS.read_bytes())) if FACTS.exists() else {}


# ---------------------------------------------------------------------------- selection
def wanted_players() -> pd.DataFrame:
    """fotmob_id, league, minutes for everyone with MIN_MINUTES in the last two seasons."""
    cur = current_season_start()
    frames = []
    for start in (cur, cur - 1):
        path = DATA_DIR / f"fotmob_{start % 100:02d}{(start + 1) % 100:02d}.csv"
        if path.exists():
            df = pd.read_csv(path, usecols=["fotmob_id", "league", "time"])
            df["start"] = start
            frames.append(df[df["time"] >= MIN_MINUTES])
    if not frames:
        return pd.DataFrame(columns=["fotmob_id", "league"])
    df = pd.concat(frames).sort_values(["start", "time"], ascending=False)
    return df.drop_duplicates("fotmob_id")[["fotmob_id", "league", "start"]]


def pick_batch(wanted: pd.DataFrame, cache: pd.DataFrame, refetch_all: bool, facts: dict | None = None) -> list:
    if refetch_all or cache.empty:
        return list(wanted["fotmob_id"])
    known = cache.set_index("fotmob_id")["fetched_at"]
    new = [p for p in wanted["fotmob_id"] if p not in known.index]
    old = known[known.index.isin(wanted["fotmob_id"])].sort_values()
    n_old = max(1, int(len(wanted) * REFRESH_SHARE))
    batch = new + list(old.index[:n_old])
    # players whose page was last read before trophies were kept: once, however recent their value is
    return batch if facts is None else batch + [p for p in old.index[n_old:] if str(int(p)) not in facts]


# ---------------------------------------------------------------------------- outputs
def to_transfermarkt_layout(cache: pd.DataFrame, wanted: pd.DataFrame) -> pd.DataFrame:
    """players.csv rows in the Transfermarkt layout, with caps / missing positions carried over."""
    df = cache.merge(wanted[["fotmob_id", "league", "start"]], on="fotmob_id", how="left")
    out = pd.DataFrame({
        "player_id": df["fotmob_id"].astype(int),
        "name": df["name"],
        "last_season": df["start"].fillna(current_season_start()).astype(int),
        "date_of_birth": df["date_of_birth"],
        "sub_position": df["sub_position"],
        "contract_expiration_date": df["contract_expiration_date"],
        "current_club_id": df["current_club_id"],
        "current_club_name": df["current_club_name"],
        "current_club_domestic_competition_id": df["league"].map(COMPETITION),
        "market_value_in_eur": df["market_value_in_eur"],
        "value_low_in_eur": df["value_low"],
        "value_high_in_eur": df["value_high"],
        "value_source": "fotmob",
    })
    old_path = DATA_DIR / "transfermarkt_players.csv"
    out["international_caps"] = pd.NA
    if old_path.exists():
        old = pd.read_csv(old_path, low_memory=False,
                          usecols=lambda c: c in {"name", "date_of_birth", "international_caps", "sub_position",
                                                  "value_source"})
        if "value_source" in old.columns:
            old = old[old["value_source"] != "fotmob"]                # only real TM rows carry over
        if len(old):
            old["k"] = old["name"].map(name_key) + "|" + pd.to_datetime(
                old["date_of_birth"], errors="coerce").dt.strftime("%Y-%m-%d")
            old = old.drop_duplicates("k").set_index("k")
            k = out["name"].map(name_key) + "|" + out["date_of_birth"].astype(str)
            out["international_caps"] = k.map(old["international_caps"])
            out["sub_position"] = out["sub_position"].fillna(k.map(old["sub_position"]))
    return out


def ingest(refetch_all: bool = False) -> int:
    wanted = wanted_players()
    if wanted.empty:
        sys.exit("FATAL: no fotmob_YYZZ.csv files - run src/ingest_fotmob.py first.")
    cache = pd.read_csv(CACHE) if CACHE.exists() else pd.DataFrame(columns=["fotmob_id", "fetched_at"])
    hist = pd.read_csv(HISTORY) if HISTORY.exists() else pd.DataFrame(columns=["fotmob_id", "date", "value", "team_id"])
    facts = read_facts()
    batch = pick_batch(wanted, cache, refetch_all, facts)
    print(f"{len(wanted):,} players wanted, {len(cache):,} cached, fetching {len(batch):,} pages")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    rows, points, failed = [], [], 0
    with requests.Session() as session:
        for i, pid in enumerate(batch, 1):
            try:
                r = session.get(f"{SITE}/players/{int(pid)}/x", headers=HEADERS, timeout=40)
                parsed = parse_player_page(r.text) if r.status_code == 200 else None
                extra = parse_facts(r.text) if parsed else None
            except Exception as exc:                                       # noqa: BLE001
                print(f"  {pid}: {type(exc).__name__}")
                parsed = None
            time.sleep(PAUSE_S)
            if parsed is None:
                failed += 1
                continue
            row, history = parsed
            rows.append({"fotmob_id": int(pid), **row, "fetched_at": now})
            points += [(int(pid), d, v, t) for d, v, t in history]
            if extra:
                facts[str(int(pid))] = extra
            if i % 250 == 0:
                print(f"  {i:,}/{len(batch):,} pages ({failed} failed)")
    print(f"Fetched {len(rows):,} players, {failed} failed")
    if len(batch) >= 50 and failed > 0.5 * len(batch):
        sys.exit("FATAL: most player pages failed (layout change or blocked); keeping the old files.")

    if rows:
        fresh = pd.DataFrame(rows)
        cache = pd.concat([cache[~cache["fotmob_id"].isin(fresh["fotmob_id"])], fresh], ignore_index=True)
        cache.to_csv(CACHE, index=False)
        new_hist = pd.DataFrame(points, columns=["fotmob_id", "date", "value", "team_id"])
        hist = pd.concat([hist[~hist["fotmob_id"].isin(fresh["fotmob_id"])], new_hist], ignore_index=True)
        hist.to_csv(HISTORY, index=False, compression="gzip")
        FACTS.write_bytes(gzip.compress(json.dumps(facts, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0))
        with_trophies = sum(bool(f["trophies"]) for f in facts.values())
        print(f"Trophies and shirt numbers: {len(facts):,} players read, {with_trophies:,} have won something, "
              f"{sum(f['trophies'] is None for f in facts.values()):,} without a trophy section")

    valued = cache[cache["fotmob_id"].isin(wanted["fotmob_id"]) & cache["market_value_in_eur"].notna()]
    print(f"{len(valued):,} of {len(wanted):,} wanted players have a FotMob value")
    if len(valued) < MIN_VALUED:
        print(f"Not switching players.csv yet: need {MIN_VALUED:,} valued players.")
        return 0
    tm_copy = DATA_DIR / "transfermarkt_players.csv"
    current = DATA_DIR / "players.csv"
    if not tm_copy.exists() and current.exists():
        # first switch: keep the last Transfermarkt snapshot for caps / positions carry-over
        head = pd.read_csv(current, nrows=1)
        if "value_source" not in head.columns:
            shutil.copy(current, tm_copy)
            print("Kept the last Transfermarkt snapshot as transfermarkt_players.csv")
    players = to_transfermarkt_layout(valued, wanted)
    players.to_csv(DATA_DIR / "players.csv", index=False)
    vh = hist[hist["fotmob_id"].isin(players["player_id"])]
    pd.DataFrame({"player_id": vh["fotmob_id"].astype(int), "date": vh["date"],
                  "market_value_in_eur": vh["value"], "current_club_id": vh["team_id"],
                  "player_club_domestic_competition_id": None}).to_csv(
        DATA_DIR / "player_valuations.csv.gz", index=False, compression="gzip")
    print(f"Wrote players.csv ({len(players):,} players) and player_valuations.csv.gz ({len(vh):,} values) from FotMob")
    return 0


if __name__ == "__main__":
    sys.exit(ingest(refetch_all="--all" in sys.argv))
