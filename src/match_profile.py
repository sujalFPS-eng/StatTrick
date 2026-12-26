"""Where a player gets the ball and what he does there, by season, from the match files (src/ingest_matches.py).

The season files say how much a player does. They don't say where, or how often he tries and fails. The matches do: touches
in the other team's box, passes into the final third, crosses, dribbles and headers tried, and his place in the line-up.

Finding a player's season among everyone's from his earlier ones (src/train_similarity.py), first ten, without and with these:
2024-25 57% and 77%, 2025-26 52% and 79%, 2026-27 58% and 82%. For players who changed clubs: 46% and 68%, 40% and 68%, 54% and 75%.
"""
from __future__ import annotations

import pandas as pd

from src.common import DATA_DIR

FOLDER = DATA_DIR / "matches"
# per 90 minutes: our column -> the match files' stat
PER_90 = {"mt_touches": "touches", "mt_box_touches": "box_touches", "mt_final_third_passes": "final_third_passes",
          "mt_crosses_tried": "crosses_tried", "mt_dribbles_tried": "dribbles_tried", "mt_dispossessed": "dispossessed",
          "mt_fouls_won": "fouls_won", "mt_ground_duels": "ground_duels", "mt_headers_tried": "headers",
          "mt_headed_clearances": "headed_clearances", "mt_dribbled_past": "dribbled_past", "mt_corners": "corners",
          "mt_offsides": "offsides", "mt_xgot": "xgot", "mt_big_chances": "big_chances"}
# shares: (part, whole, how many of the usual share to start from, the usual share), so 1 of 1 doesn't read as always
SHARES = {"mt_dribble_pct": ("dribbles", "dribbles_tried", 10, .45), "mt_header_pct": ("headers_won", "headers", 15, .5),
          "mt_duel_pct": ("ground_duels_won", "ground_duels", 20, .5), "mt_long_pct": ("long_passes", "long_tried", 10, .45),
          "mt_cross_pct": ("crosses", "crosses_tried", 10, .25), "mt_xg_shot": ("npxg", "shots", 5, .1)}
# his usual place in the line-up: how far up, how far from the middle, and which side (FotMob's slots, src/positions.py)
PLACES = ("mt_line", "mt_wide", "mt_side")
MIN_PLACED = 200                # minutes in matches he started, to have a usual place
RATIOS = (*SHARES, "mt_final_third_share", "mt_box_share", *PLACES)
MATCH_COLS = [*PER_90, *RATIOS]


def matches() -> pd.DataFrame:
    """Every row of the match files, or an empty table."""
    need = ["fotmob_id", "season", "minutes", "slot", "passes", *PER_90.values(), *(c for s in SHARES.values() for c in s[:2])]
    need = list(dict.fromkeys(need))
    files = sorted(FOLDER.glob("*.csv.gz"))
    return pd.concat([pd.read_csv(f, usecols=need) for f in files], ignore_index=True) if files else pd.DataFrame(columns=need)


def season_profiles(m: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per fotmob_id and season_start: MATCH_COLS, and headers_won (a total)."""
    m = matches() if m is None else m.copy()
    if m.empty:
        return pd.DataFrame(columns=["fotmob_id", "season_start", *MATCH_COLS, "headers_won"])
    m["season_start"] = m["season"].str[:4].astype(int)
    stats = [c for c in m.columns if c not in ("fotmob_id", "season", "season_start", "slot")]
    m[stats] = m[stats].fillna(0)                             # FotMob leaves out what a player didn't do
    placed = m["slot"].notna()
    line, across = m["slot"] // 10, m["slot"] % 10 - 5
    m["_placed"] = m["minutes"].where(placed, 0)
    for c, v in zip(PLACES, (line, across.abs(), across)):
        m[c] = v * m["_placed"]
    g = m.groupby(["fotmob_id", "season_start"])[[*stats, "_placed", *PLACES]].sum().reset_index()
    out = g[["fotmob_id", "season_start", "headers_won"]].copy()
    for c, stat in PER_90.items():
        out[c] = g[stat] / (g["minutes"] / 90)
    for c, (part, whole, start, usual) in SHARES.items():
        out[c] = (g[part] + start * usual) / (g[whole] + start)
    out["mt_final_third_share"] = g["final_third_passes"] / g["passes"].clip(lower=20)
    out["mt_box_share"] = g["box_touches"] / g["touches"].clip(lower=50)
    for c in PLACES:
        out[c] = g[c] / g["_placed"].where(g["_placed"] > MIN_PLACED)
    out["_minutes"] = g["minutes"]
    return out


def attach(ps: pd.DataFrame) -> pd.DataFrame:
    """ps: one row per player, season and club, with fotmob_id, season_start, min. Adds MATCH_COLS, and headers won in the
    seasons no other source has them. Someone with two clubs in a season gets that season's average at both."""
    p = season_profiles()
    if "fotmob_id" not in ps.columns or p.empty:
        return ps.assign(**{c: float("nan") for c in MATCH_COLS})
    ids = pd.to_numeric(ps["fotmob_id"], errors="coerce")
    q = p.set_index(["fotmob_id", "season_start"]).reindex(pd.MultiIndex.from_arrays([ids, ps["season_start"]]))
    ps = ps.assign(**{c: q[c].to_numpy() for c in MATCH_COLS})
    won = pd.Series((q["headers_won"] / q["_minutes"]).to_numpy(), index=ps.index) * ps["min"]
    ps["aer_won"] = ps["aer_won"].fillna(won)
    return ps
