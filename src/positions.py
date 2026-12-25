"""Where a player plays, from FotMob's games per position.

FotMob's own "main position" is the single slot with the most games. Federico Valverde has 18 games at right-back and 36
spread over five midfield slots, and comes out a right-back. Here the slots are added up by area of the pitch first. And
FotMob calls both men of a midfield pair defensive midfielders: `settle_pairs` tells the one who holds from the one who joins in.
"""
from __future__ import annotations

import pandas as pd

HOLDS = ["tkl_per90", "int_per90", "clr_per90", "blk_per90"]
JOINS_IN = ["xag_per90", "sh_per90", "xg_per90"]
CLEARLY_JOINS_IN = 0.0                # below this he isn't the holding one, whoever is next to him
BETWEEN, GAP = 0.6, 1.0               # up to BETWEEN it takes a team-mate who holds by GAP more
PAIR_MINUTES = 900                    # for a team-mate to count as the other half
MIN_MIDFIELDERS = 50
CLEARLY = 1.2                         # times the games


def slot(code) -> str | None:
    """FotMob's slot number, a row and a place in it counted from the right (32 right-back, 64 holding midfield, 105
    striker), as Transfermarkt's name for it. The outer places of a midfield row, and of
    the holding row, are wing-backs."""
    code = int(code)
    if code == 11:
        return "Goalkeeper"
    row, place = divmod(code, 10)
    side = "Right" if place < 5 else "Left"
    if row == 3:
        return "Centre-Back" if 3 <= place <= 7 else f"{side}-Back"
    if place in (1, 9) or (row in (5, 6) and place in (2, 8)):
        return f"{side}-Back"
    middle = 3 <= place <= 7                     # in the front row 103 and 107 are the wide men of a front three
    if row in (5, 6):
        return "Defensive Midfield"
    if row == 7:
        return "Central Midfield" if middle else f"{side} Midfield"
    if row == 8:
        return "Attacking Midfield" if 4 <= place <= 6 else f"{side} Winger"
    return None if row < 9 else "Centre-Forward" if middle and place not in (3, 7) else f"{side} Winger"


AREA = {"Goalkeeper": "goal", "Centre-Back": "centre-back", "Left-Back": "full-back", "Right-Back": "full-back",
        "Defensive Midfield": "midfield", "Central Midfield": "midfield", "Attacking Midfield": "midfield",
        "Left Midfield": "wing", "Right Midfield": "wing", "Left Winger": "wing", "Right Winger": "wing", "Centre-Forward": "striker"}


def main_position(games: dict) -> str | None:
    """{slot number: games} -> the position he plays most. FotMob's slot with the most games stands, unless another area of the
    pitch has clearly more in all its slots together. A striker has to be one clearly: near a tie he is a winger who also leads the line."""
    by = pd.Series({k: float(v or 0) for k, v in games.items()}, dtype=float)
    names = pd.Series({k: slot(k) for k in by.index}, dtype=object).dropna()
    if names.empty or not by[names.index].sum() > 0:
        return None
    main = names[by[names.index].idxmax()]
    played = by[names.index].groupby(names).sum()
    areas = played.groupby(AREA).sum()
    here, most = areas[AREA[main]], areas.drop(AREA[main])
    rival = most.idxmax() if len(most) else None
    if rival is None or not (most[rival] >= CLEARLY * here or (AREA[main] == "striker" and rival == "wing" and most[rival] * CLEARLY > here)):
        return str(main)
    return str(played[[AREA[n] == rival for n in played.index]].idxmax())


def settle_pairs(df: pd.DataFrame) -> pd.Series:
    """tm_sub_position with some of FotMob's defensive midfielders turned into central ones: those who clearly shoot and create
    more than they win back, and those next to a team-mate who holds much more. Compared with all midfielders."""
    out = df["tm_sub_position"].copy()
    mid = df[out.isin(["Defensive Midfield", "Central Midfield", "Attacking Midfield"])]
    yard = mid[pd.to_numeric(mid["min"], errors="coerce") >= 1500]
    if len(yard) < MIN_MIDFIELDERS or not {*HOLDS, *JOINS_IN} <= set(df.columns):
        return out
    z = lambda c: (mid[c].astype(float) - yard[c].astype(float).mean()) / yard[c].astype(float).std()        # noqa: E731
    holds = sum(map(z, HOLDS)) / len(HOLDS) - sum(map(z, JOINS_IN)) / len(JOINS_IN)
    deep = mid[out[mid.index].eq("Defensive Midfield")]
    regular = deep[pd.to_numeric(deep["min"], errors="coerce") >= PAIR_MINUTES]
    most = holds[regular.index].groupby(regular["squad"]).max()
    h = holds[deep.index]
    joins = (h < CLEARLY_JOINS_IN) | ((h < BETWEEN) & (deep["squad"].map(most) - h >= GAP))
    out[joins.index[joins.to_numpy()]] = "Central Midfield"
    return out
