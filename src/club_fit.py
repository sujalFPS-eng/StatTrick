"""Club fit: which clubs suit a player, learned from real transfers.

The old score compared a player's style with a club's average style. On 1,000 real moves between Big 5 clubs (summers
of 2024 to 2026) it put the club that signed the player ahead of 56% of the others; guessing gives 50%. Three things
together do far better (81%, see src/validate_fit.py and data/fit_validation.json):

  style   how the player's per-90 stats compare with the club's players in the same unit: their average and the closest one
  level   the price against the unit's, and the current club's level against theirs, as clubs buy near their own level
  ties    already in that league, played for the club before, or shares a nationality with its players

The weights come from a conditional logit: for each past move, how likely is the club really joined among all
clubs, given only what was known before that season. The score ranks the club among all clubs for that
player: 80 means a better fit than 80 of 100 clubs. It describes what clubs do, not whether a move would work out.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.common import POS_GROUP

STYLE_STATS = ["xg_per90", "xag_per90", "sh_per90", "tkl_per90", "int_per90", "clr_per90", "blk_per90",
               "ast_per90", "gls_per90", "npxg_p90", "kp_p90", "xgc_p90", "xgb_p90", "fm_drb_p90", "fm_poss_p90",
               "fm_pass_p90", "fm_pass_pct", "fm_long_p90", "fm_long_share", "fm_rec_p90", "fm_foul_p90"]
FEATURES = ["style", "near", "dist", "price_gap", "price_gap2", "club_gap", "club_gap2", "league", "been_there", "compatriots"]
PARTS = {"style": FEATURES[:3], "level": FEATURES[3:7], "ties": FEATURES[7:]}
# Written by hand from the last run of src/validate_fit.py, which prints them
WEIGHTS = {"style": 0.2296, "near": 0.5936, "dist": 0.12, "price_gap": -0.1678, "price_gap2": -0.5781, "club_gap": 0.2736,
           "club_gap2": -0.2691, "league": 1.0523, "been_there": 2.3621, "compatriots": 2.49}
MIN_UNIT_PLAYERS = 3                # a club's unit needs this many players to be judged
UNIT_PLAYERS = {"DEF": "defenders", "MID": "midfielders", "ATT": "attackers"}


class ClubFit:
    """df: one row per player with squad, league, pos_clean, min, actual_value_m and the style stats. Optional:
    past_clubs ("A|B") and nationality. With a last_season column, only players seen this season count as part of a club (once most of them have played)."""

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
        text = lambda c: df[c].fillna("").astype(str).to_numpy() if c in df.columns else np.full(len(df), "")        # noqa: E731
        self.nation, self.past = text("nationality"), [set(p.split("|")) for p in text("past_clubs")]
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
        self._known = {g: self._unit_facts(units) for g, units in self.units.items()}

    def _unit_facts(self, units: list) -> dict:
        """What `features` needs of each club that is the same for every player who isn't there, so it is worked out once."""
        mean = lambda v: np.nanmean(v) if np.isfinite(v).any() else np.nan                    # noqa: E731
        rows, squads = [u for _, u in units], [self.squads[c] for c, _ in units]
        starts = lambda parts: np.cumsum([0, *map(len, parts)])[:-1]                          # noqa: E731
        flat, mates = np.concatenate(rows), np.concatenate(squads)
        style = np.array([np.average(self.Z[u], axis=0, weights=self.mins[u]) for u in rows])
        return {"clubs": np.array([c for c, _ in units], dtype=object), "style": style, "style_norm": np.linalg.norm(style, axis=1),
                "Z": self.Z[flat], "Z_norm": np.linalg.norm(self.Z[flat], axis=1), "unit_starts": starts(rows),
                "unit_price": np.array([mean(self.price[u]) for u in rows]), "squad_price": np.array([mean(self.price[s]) for s in squads]),
                "mates": mates, "squad_starts": starts(squads), "squad_mins": np.array([self.mins[s].sum() for s in squads]),
                "league": self.league[[u[0] for u in rows]]}

    def features(self, i: int) -> pd.DataFrame:
        """What the model knows about player i at every club with a unit to judge. The player is never
        compared with himself, so the current club gets no head start."""
        clubs, f = self._facts(i)
        return pd.DataFrame(f, index=pd.Index(clubs, name="squad"), columns=FEATURES)

    def _facts(self, i: int) -> tuple[np.ndarray, np.ndarray]:
        """The clubs, and a row of FEATURES for each. Plain arrays: a club page asks this for hundreds of players."""
        z, zn = self.Z[i], np.linalg.norm(self.Z[i]) + 1e-9
        cos = lambda M: M @ z / (np.linalg.norm(M, axis=-1) * zn + 1e-9)                      # noqa: E731
        mean = lambda v: np.nanmean(v) if np.isfinite(v).any() else np.nan                    # noqa: E731
        home = self.squads.get(self.squad[i], np.array([], dtype=int))
        home_level = mean(self.price[home[home != i]])
        k = self._known.get(self.group[i])
        if k is None:
            return np.array([], dtype=object), np.empty((0, len(FEATURES)))
        same = (np.add.reduceat(np.where(self.nation[k["mates"]] == self.nation[i], self.mins[k["mates"]], 0.0), k["squad_starts"])
                / k["squad_mins"] if self.nation[i] else 0.0)
        price_gap, club_gap = self.price[i] - k["unit_price"], k["squad_price"] - home_level
        f = {
            "style": k["style"] @ z / (k["style_norm"] * zn + 1e-9),
            "near": np.maximum.reduceat(k["Z"] @ z / (k["Z_norm"] * zn + 1e-9), k["unit_starts"]),
            "dist": -np.linalg.norm(z - k["style"], axis=1),
            "price_gap": price_gap, "price_gap2": price_gap ** 2, "club_gap": club_gap, "club_gap2": club_gap ** 2,
            "league": (k["league"] == self.league[i]).astype(float),
            "been_there": [float(c != self.squad[i] and c in self.past[i]) for c in k["clubs"]], "compatriots": same}
        f = np.column_stack([np.broadcast_to(np.asarray(f[c], dtype=float), len(k["clubs"])) for c in FEATURES])
        # his own club is the one place where he has to be left out of the numbers
        for at, (club, unit) in enumerate(self.units[self.group[i]]):
            if club != self.squad[i] or i not in self.squads[club]:
                continue
            unit, squad = unit[unit != i], self.squads[club]
            style = np.average(self.Z[unit], axis=0, weights=self.mins[unit])
            price_gap = self.price[i] - mean(self.price[unit])
            mates = squad[squad != i]
            same = self.mins[mates][self.nation[mates] == self.nation[i]].sum() / self.mins[mates].sum() if self.nation[i] else 0.0
            club_gap = mean(self.price[squad[squad != i]]) - home_level
            f[at] = [cos(style), cos(self.Z[unit]).max(), -np.linalg.norm(z - style), price_gap, price_gap ** 2,
                           club_gap, club_gap ** 2, float(self.league[unit[0]] == self.league[i]), 0.0, same]
        known = np.isfinite(f)
        usual = np.where(known, f, 0.0).sum(axis=0) / np.maximum(known.sum(axis=0), 1)
        return k["clubs"], np.where(known, f, usual)

    def score(self, i: int) -> pd.Series:
        """Only the `score` of rank(i)."""
        clubs, f = self._facts(i)
        rank = pd.Series(f @ self.w, index=clubs).rank()
        return (100 * (rank - 0.5) / max(len(f), 1)).clip(1, 99)

    def rank(self, i: int) -> pd.DataFrame:
        """Every club for player i: `score` (1-99) and the same for style and level alone."""
        f = self.features(i)
        push, n = f * self.w, max(len(f), 1)
        pct = lambda s: (100 * (s.rank() - 0.5) / n).clip(1, 99)                               # noqa: E731
        return pd.DataFrame({"score": pct(push.sum(axis=1)), "style": pct(push[PARTS["style"]].sum(axis=1)),
                             "level": pct(push[PARTS["level"]].sum(axis=1)), **{c: f[c] for c in ("price_gap", "league", "been_there", "compatriots")},
                             "priced": bool(np.isfinite(self.price[i]))})

    def played_in(self, i: int, league: str) -> bool:
        """Has player i been at a club that is in this league now?"""
        return any(self.league[self.squads[c][0]] == league for c in self.past[i] if c in self.squads)


def tier(score: float) -> str:
    return ("One of the best fits" if score >= 90 else "Good fit" if score >= 70 else
            "Could work" if score >= 40 else "Unlikely fit")


def reasons(row: pd.Series, club: str, group: str, league: str, knows_league: bool = False) -> list[str]:
    """The parts in plain words."""
    who = UNIT_PLAYERS.get(group, "players")
    style = "Plays a lot like" if row["style"] >= 70 else "Plays differently from" if row["style"] < 30 else "Plays a bit like"
    price = ("Costs more than most of" if row["price_gap"] > 0.5 else
             "Costs less than most of" if row["price_gap"] < -0.5 else "Costs about as much as")
    the_league = f"the {league}" if league in ("Premier League", "Bundesliga") else league
    return [f"{style} {club}'s {who}", *([f"{price} them"] if row.get("priced", True) else []),
            f"Already plays in {the_league}" if row["league"] else f"Has played in {the_league} before" if knows_league else f"Would be new to {the_league}",
            *(["Has played there before"] if row.get("been_there") else []),
            *(["Would join several players from the same country"] if row.get("compatriots", 0) >= 0.15 else [])]
