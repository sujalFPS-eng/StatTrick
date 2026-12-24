"""Club fit: which clubs suit a player, learned from real transfers.

The old score compared a player's style with a club's average style. On 984 real moves between Big 5 clubs (summers
of 2024 to 2026) it put the club that signed the player ahead of 56% of the others; guessing gives 50%. Three things
together do far better (77%, see src/validate_fit.py and data/fit_validation.json):

  style   how the player's per-90 stats compare with the club's players in the same unit: their average and the closest one
  level   the price against the unit's, and the current club's level against theirs, as clubs buy near their own level
  league  whether the player is already in that league

The weights come from a conditional logit: for each past move, how likely is the club really joined among all
clubs, given only what was known before that season. The score ranks the club among all clubs for that
player: 80 means a better fit than 80 of 100 clubs. It describes what clubs do, not whether a move would work out.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.common import POS_GROUP

STYLE_STATS = ["xg_per90", "xag_per90", "sh_per90", "tkl_per90", "int_per90", "clr_per90", "blk_per90",
               "ast_per90", "gls_per90", "npxg_p90", "kp_p90", "xgc_p90", "xgb_p90"]
FEATURES = ["style", "near", "dist", "price_gap", "price_gap2", "club_gap", "club_gap2", "league"]
PARTS = {"style": FEATURES[:3], "level": FEATURES[3:7], "league": FEATURES[7:]}
# Written by hand from the last run of src/validate_fit.py, which prints them
WEIGHTS = {"style": 0.1381, "near": 0.585, "dist": 0.0786, "price_gap": -0.1122, "price_gap2": -0.5463,
           "club_gap": 0.3712, "club_gap2": -0.2993, "league": 1.4518}
MIN_UNIT_PLAYERS = 3                # a club's unit needs this many players to be judged
UNIT_PLAYERS = {"DEF": "defenders", "MID": "midfielders", "ATT": "attackers"}


class ClubFit:
    """df: one row per player with squad, league, pos_clean, min, actual_value_m and the style stats. With a
    last_season column, only players seen this season count as part of a club (once most of them have played)."""

    def __init__(self, df: pd.DataFrame, weights: dict | None = None):
        self.df = df = df.reset_index(drop=True)
        self.w = np.array([(WEIGHTS if weights is None else weights).get(f, 0.0) for f in FEATURES])
        num = lambda c: pd.to_numeric(df[c], errors="coerce") if c in df.columns else pd.Series(np.nan, index=df.index)  # noqa: E731
        self.group = df["pos_clean"].astype(str).str.upper().map(POS_GROUP).fillna("MID").to_numpy()
        X = pd.DataFrame({c: num(c) for c in STYLE_STATS})
        by = X.groupby(self.group)
        sd = by.transform("std")
        self.Z = ((X - by.transform("mean")) / sd.where(sd > 0)).fillna(0).clip(-3, 3).to_numpy()
        self.price = np.log1p(num("actual_value_m")).to_numpy()
        self.mins = num("min").fillna(0).clip(lower=1).to_numpy()
        self.squad, self.league = df["squad"].astype(str).to_numpy(), df["league"].astype(str).to_numpy()
        here = np.ones(len(df), dtype=bool)
        if "last_season" in df.columns:
            now = (df["last_season"].astype(str) == df["last_season"].dropna().astype(str).max()).to_numpy()
            here = now if now.mean() >= 0.5 else here
        now = pd.DataFrame({"squad": self.squad, "group": self.group})[here]
        self.squads = {s: g.index.to_numpy() for s, g in now.groupby("squad")}
        self.units = {}                                    # group -> [(club, its players in the group)]
        for (s, g), i in now.groupby(["squad", "group"]).groups.items():
            if len(i) >= MIN_UNIT_PLAYERS:
                self.units.setdefault(g, []).append((s, np.asarray(i)))

    def features(self, i: int) -> pd.DataFrame:
        """What the model knows about player i at every club with a unit to judge. The player is never
        compared with himself, so the current club gets no head start."""
        z, zn = self.Z[i], np.linalg.norm(self.Z[i]) + 1e-9
        cos = lambda M: M @ z / (np.linalg.norm(M, axis=-1) * zn + 1e-9)                      # noqa: E731
        mean = lambda v: np.nanmean(v) if np.isfinite(v).any() else np.nan                    # noqa: E731
        home = self.squads.get(self.squad[i], np.array([], dtype=int))
        home_level = mean(self.price[home[home != i]])
        rows = []
        for club, unit in self.units.get(self.group[i], []):
            unit, squad = unit[unit != i], self.squads[club]
            if not len(unit):
                continue
            style = np.average(self.Z[unit], axis=0, weights=self.mins[unit])
            price_gap = self.price[i] - mean(self.price[unit])
            club_gap = mean(self.price[squad[squad != i]]) - home_level
            rows.append((club, cos(style), cos(self.Z[unit]).max(), -np.linalg.norm(z - style), price_gap, price_gap ** 2,
                         club_gap, club_gap ** 2, float(self.league[unit[0]] == self.league[i])))
        f = pd.DataFrame(rows, columns=["squad", *FEATURES]).set_index("squad")
        return f.fillna(f.mean()).fillna(0.0)

    def rank(self, i: int) -> pd.DataFrame:
        """Every club for player i: `score` (1-99) and the same for style and level alone."""
        f = self.features(i)
        push, n = f * self.w, max(len(f), 1)
        pct = lambda s: (100 * (s.rank() - 0.5) / n).clip(1, 99)                               # noqa: E731
        return pd.DataFrame({"score": pct(push.sum(axis=1)), "style": pct(push[PARTS["style"]].sum(axis=1)),
                             "level": pct(push[PARTS["level"]].sum(axis=1)), "price_gap": f["price_gap"], "league": f["league"]})


def tier(score: float) -> str:
    return ("One of the best fits" if score >= 90 else "Good fit" if score >= 70 else
            "Could work" if score >= 40 else "Unlikely fit")


def reasons(row: pd.Series, club: str, group: str, league: str) -> list[str]:
    """The three parts in plain words."""
    who = UNIT_PLAYERS.get(group, "players")
    style = "Plays a lot like" if row["style"] >= 70 else "Plays differently from" if row["style"] < 30 else "Plays a bit like"
    price = ("Costs more than most of" if row["price_gap"] > 0.5 else
             "Costs less than most of" if row["price_gap"] < -0.5 else "Costs about as much as")
    the_league = f"the {league}" if league in ("Premier League", "Bundesliga") else league
    return [f"{style} {club}'s {who}", f"{price} them",
            f"Already plays in {the_league}" if row["league"] else f"Would be new to {the_league}"]
