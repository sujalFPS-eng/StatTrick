"""Tactical similarity engine (patched).

Fixes vs. the original (#9 in the audit):
  - No more committed (N x N) similarity_matrix.parquet. It doubled in size every week and
    was heading straight for GitHub's 100MB file cap; a single row of cosine similarity is
    computed on demand in a few ms, so the whole precompute step (build_matrix.py) is gone.
  - Missing advanced stats (has_advanced == 0) are imputed with the POSITION-GROUP median,
    not zero. Zero-filling made every data-less player look like a defensive statue and
    collapse onto every other data-less player ("twins" - 97% of their #1 clone also had no
    data). A `data_confidence` score (share of core features that were observed, not
    imputed, for that specific pair) is returned so the UI can flag low-confidence clones.
  - Similarity blends cosine (shape) with a distance term (magnitude), so a super-sub with
    the right shot/goal *ratios* but 1/3 the volume no longer reads as a 98% clone.
  - Per-position feature weights (the README's claim, now actually implemented): passing
    metrics matter more for a fullback's clone than his aerial win rate, etc.

Sample size (Oct 2026):
  - The per-90s are already time-decayed (season weights in src/common.py), but a profile built on
    1,600 minutes used to count as much as one built on 9,000. Each per-90 is now shrunk toward the
    player's position-group average in proportion to how little evidence it rests on
    (empirical Bayes): shrunk = (n * rate + k * group_rate) / (n + k), with n = recency-weighted
    90s and k estimated per stat from the data (method of moments, Poisson noise).
  - "Confidence" now combines data coverage with sample size: the position-weighted share of the
    profile that is both observed AND reliable (n / (n + k)) for both players. The old
    coverage-only number is still returned as "Data Coverage".
  - Role volume (minutes per appearance) is a feature, a "Stability" score resamples every profile
    by its sample-size noise and counts how often a clone stays in the top 10, and the blend /
    position emphasis / role weight were tuned out of sample (see the constants below).

Newer stats (Dec 2026):
  - Progressive passes, progressive carries and aerial duels have no source after 2024-25, so they compared players
    on who they were two seasons ago. They are out.
  - In come non-penalty xG, key passes, xGChain and xGBuildup (Understat) and dribbles and possession won high up
    the pitch (FotMob): what a player does in build-up and with the ball at his feet.
  - Finding a player's 2026-27 season among 553 from his earlier ones: in the first ten for 23% before, 36% now.
  - FotMob's seasons since 2021-22 loaded, so dribbles and possession won no longer rest on two seasons: finding the
    2025-26 season among 1,170 went from 22% to 29%.
  - Keepers are compared with keepers only, on what keepers do (KEEPER_COLS) and on a keeper's scale. Their shots and
    goals are all 0.00, which used to make every two of them "alike in shots".

How teams play, and a learned distance (25 Dec 2026):
  - New stats from FotMob: passes and how many arrive, long passes, balls won back, fouls.
  - A player's numbers are partly his team's: in a side that has the ball, everyone passes more and clears less. How much,
    is measured per position and stat on past seasons (src/team_style.py), and 30% of it is taken out. Over three
    seasons that found a few more of the players who changed clubs (45.1% against 44.3%) and a few less overall (56.2% against
    56.5%): close to no difference. More than 30% hurt, as much of a team's style is the players themselves.
  - Which stats count, how they overlap, and what matters in each position are learned (src/train_similarity.py) from
    1,700 players a season: a player's profile should lie closest to his own next season. Learned on 2023-24 to 2025-26,
    checked once on 2026-27: his own season is in the first ten for 58% (36% before), for those who changed clubs 54% (30%).
  - The score reads: 100% the same numbers, 0% no closer to him than the middle player of his position. In between it is the
    share of that (squared) difference that is gone.
  - Another position counts as a difference too (_job), so a full-back who plays high gets full-backs first. The test
    above leaves that out: there it would give the answer away.

Where a player gets the ball (26 Dec 2026):
  - src/match_profile.py adds what the match pages know: touches in the box, passes into the final third, crosses, dribbles and
    headers tried and how many came off, and his place in the line-up. His own season is now in the first ten for 82%
    (58% before), for those who changed clubs 75% (54%). Chosen on 2025-26, checked once on 2026-27.
  - They bring headers won back too, which had no source after 2024-25.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

# Place your new imports DOWN HERE, after the future annotations and standard library imports
from src.common import DATA_DIR, POS_GROUP, read_json
from src.match_profile import MATCH_COLS, RATIOS
from src.team_style import TS_COLS

# Per-position feature emphasis. Any per90 column not listed gets WEIGHT_DEFAULT.
# Keys are matched by substring against the column name so both 'xg_per90' and any
# future 'npxg_per90' pick up the same weight.
POSITION_WEIGHTS: dict[str, dict[str, float]] = {
    "GK":       {"saves": 3.0, "psxg_net": 3.0, "clr": 0.5, "prgp": 0.3},
    "CB":       {"clr": 2.5, "blk": 2.0, "aer_won": 2.5, "int": 2.0, "tkl": 1.5, "prgp": 0.6, "xg": 0.3, "sh": 0.3},
    "FULLBACK": {"prgc": 2.0, "prgp": 2.0, "tkl": 1.5, "int": 1.5, "clr": 1.0, "xag": 1.0},
    "CDM":      {"tkl": 2.5, "int": 2.5, "prgp": 1.5, "blk": 1.5, "clr": 0.8, "xg": 0.4, "sh": 0.4},
    "CM":       {"prgp": 2.0, "prgc": 1.8, "tkl": 1.2, "int": 1.2, "xag": 1.2},
    "CAM":      {"xag": 2.5, "ast": 2.0, "prgp": 1.5, "sh": 1.2, "xg": 1.2, "tkl": 0.4, "int": 0.4},
    "WINGER":   {"xg": 2.0, "xag": 2.0, "prgc": 2.0, "sh": 1.5, "prgp": 1.0, "tkl": 0.4},
    "ST":       {"xg": 2.5, "gls": 2.0, "sh": 1.8, "aer_won": 1.2, "sot": 1.2, "prgp": 0.3},
}
WEIGHT_DEFAULT = 0.7
# Style stats the app doesn't list elsewhere: "_p90" columns written by src/valuation_model.py
STYLE_COLS = ["npxg_p90", "kp_p90", "xgc_p90", "xgb_p90", "fm_drb_p90", "fm_poss_p90",
              "fm_pass_p90", "fm_pass_pct", "fm_long_p90", "fm_long_share", "fm_rec_p90", "fm_foul_p90", *MATCH_COLS]
# The ones the app shows, and the name it knows them by
SHOWN = {"fm_drb_p90": "drb_per90", "fm_poss_p90": "press_per90", "fm_pass_p90": "pass_per90", "fm_long_p90": "long_per90",
         "fm_rec_p90": "rec_per90", "mt_box_touches": "box_per90", "mt_final_third_passes": "final3_per90"}
# What each position is about: only these explain why two players are alike
KEY_STATS = {
    "GK": ["saves_per90", "psxg_net_per90", "clr_per90"],
    "CB": ["clr_per90", "aer_won_per90", "blk_per90", "int_per90", "tkl_per90", "fm_pass_p90", "mt_final_third_passes", "fm_long_p90", "fm_rec_p90"],
    "FULLBACK": ["tkl_per90", "int_per90", "xag_per90", "fm_drb_p90", "mt_final_third_passes", "fm_pass_p90", "clr_per90", "fm_rec_p90"],
    "CDM": ["tkl_per90", "int_per90", "fm_rec_p90", "fm_pass_p90", "mt_final_third_passes", "fm_long_p90", "blk_per90", "xag_per90"],
    "CM": ["fm_pass_p90", "mt_final_third_passes", "tkl_per90", "fm_rec_p90", "xag_per90", "int_per90", "fm_drb_p90", "xg_per90"],
    "CAM": ["xag_per90", "mt_box_touches", "ast_per90", "sh_per90", "xg_per90", "fm_drb_p90", "fm_pass_p90", "fm_poss_p90"],
    "WINGER": ["fm_drb_p90", "mt_box_touches", "xag_per90", "xg_per90", "sh_per90", "fm_poss_p90", "ast_per90", "gls_per90"],
    "ST": ["gls_per90", "xg_per90", "sh_per90", "sot_per90", "mt_box_touches", "aer_won_per90", "xag_per90", "fm_drb_p90", "fm_poss_p90"],
}
MODEL_FILE = "similarity_model.json"             # written by src/train_similarity.py
NEAR_JOB, OTHER_JOB = 1.15, 1.9                  # squared difference: a position next door, and one with another job
NEAR_POSITIONS = {"CB": ("CDM",), "FULLBACK": (), "CDM": ("CM", "CB"), "CM": ("CDM", "CAM"), "CAM": ("CM", "WINGER", "ST"),
                  "WINGER": ("CAM", "ST"), "ST": ("WINGER", "CAM")}
# Nobody publishes these after 2024-25
DEAD_STATS = ("prgc", "prgp")
# How much each stat tells one player from another, on top of the position weights; 1 where not listed. Found by
# coordinate search on the 2023-24 and 2024-25 holdouts, rounded, then checked on 2025-26 and 2026-27.
STAT_WEIGHTS = {"gls": 0.55, "ast": 0.3, "xg": 2.5, "xag": 0.7, "sh": 1.4, "sot": 0.2, "tkl": 0.7, "blk": 1.4,
                "saves": 2.0, "psxg_net": 0.4, "npxg_p90": 2.5, "xgc_p90": 2.5, "xgb_p90": 1.4}
# Position emphasis and role weight were chosen in Oct 2026 with src/validate_clones.py --tune: grid search on the
# 2023-24 season, checked on 2024-25 (which the search never saw). Self-retrieval is best with no
# position emphasis and no role term at all (blend 0.2: test MRR 0.222, top-10 40.0%), because
# role and position weighting trade "is this the same player?" for "does he do this job?". The
# values used keep half the position emphasis and a light role term for that scouting intent at
# a small cost. The blend moved from 0.20 to 0.35 in Dec 2026, with the stat weights above.
MAGNITUDE_BLEND = 0.35   # 0 = pure cosine (shape only), 1 = pure distance (magnitude only)
POSITION_EMPHASIS = 0.5  # 0 = every stat weighted the same, 1 = POSITION_WEIGHTS as written
# Role volume: recency-weighted minutes per appearance (aggregate_players), so an impact sub and
# an everyday starter with similar per-90s are less likely to be clones. Not position-specific.
ROLE_COLS = ["min_per_app"]
ROLE_WEIGHT = 0.25
# What tells one keeper from another: shot-stopping, clearances and his part in the build-up
KEEPER_COLS = ("saves_per90", "psxg_net_per90", "clr_per90", "xgb_p90")
STABILITY_DRAWS = 40
STABILITY_POOL = 200     # how many of the closest players are resampled
STABILITY_TOP = 10       # stability = share of resamples in which a clone stays in the target's top 10

# Stats from the full event feed (FBref/Opta), which stops before the other stats do. Their
# evidence is the recency-weighted 90s times adv_minutes_share, not the whole career.
EVENT_FEED_STATS = {"prgc", "prgp", "tkl", "int", "clr", "blk", "psxg_net"}
# Not counts, so Poisson noise does not apply and k cannot be estimated from the data.
NON_COUNT_STATS = {"psxg_net", "min_per_app", "fm_pass_pct", "fm_long_share", *RATIOS}
K_FALLBACK_90S = 10.0             # prior strength in 90s when k cannot be estimated (= 900 minutes)
K_BOUNDS_90S = (1.0, 60.0)


def estimate_prior_strength(rate: pd.Series, n90: pd.Series, group: pd.Series) -> float:
    """Empirical-Bayes prior strength k (in 90s) for one per-90 stat.

    Across players, var(observed rate) = var(true rate) + E[sampling noise]. For a count stat the
    noise of a per-90 built on n 90s is about group_rate / n (Poisson). The true spread tau^2 is
    what is left, and k = group_rate / tau^2 is how many 90s of a player's own data it takes before
    his rate counts as much as his position's average. Stats with a lot of real spread between
    players get a small k; noisy, low-signal stats get a large one."""
    ok = rate.notna() & (n90 > 0)
    if ok.sum() < 30:
        return K_FALLBACK_90S
    r, n, g = rate[ok], n90[ok], group[ok]
    group_rate = (r * n).groupby(g).transform("sum") / n.groupby(g).transform("sum")
    noise = group_rate.clip(lower=0) / n
    tau2 = float(((r - group_rate) ** 2 - noise).mean())
    mean_rate = float(group_rate.mean())
    if mean_rate <= 0:
        return K_FALLBACK_90S
    if not np.isfinite(tau2) or tau2 <= 0:
        return K_BOUNDS_90S[1]                     # the spread is all noise: lean on the group
    return float(np.clip(mean_rate / tau2, *K_BOUNDS_90S))


def shrink_rates(raw: pd.DataFrame, n90: pd.DataFrame, group: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Shrink every observed per-90 toward its position-group average by sample size.
    Returns (shrunk rates, reliability n / (n + k) per cell, k per column). NaN stays NaN."""
    shrunk = raw.copy()
    reliability = pd.DataFrame(np.nan, index=raw.index, columns=raw.columns)
    ks = {}
    for col in raw.columns:
        stat = col.replace("_per90", "")
        rate, n = raw[col], n90[col]
        k = K_FALLBACK_90S if stat in NON_COUNT_STATS else estimate_prior_strength(rate, n, group)
        ks[col] = k
        ok = rate.notna() & (n > 0)
        if not ok.any():
            continue
        num = (rate.where(ok, 0.0) * n.where(ok, 0.0)).groupby(group).transform("sum")
        den = n.where(ok, 0.0).groupby(group).transform("sum")
        global_rate = float((rate[ok] * n[ok]).sum() / n[ok].sum())
        group_rate = (num / den.replace(0, np.nan)).fillna(global_rate)
        shrunk[col] = np.where(ok, (n * rate + k * group_rate) / (n + k), np.nan)
        reliability[col] = np.where(ok, n / (n + k), np.nan)
    return shrunk, reliability, ks


def _weight_vector(pos: str, feature_cols: list[str], emphasis: float = POSITION_EMPHASIS,
                   role_weight: float = ROLE_WEIGHT) -> np.ndarray:
    """Per-feature weights for a target at `pos`. emphasis scales how far the position table moves
    weights away from 1 (w = 1 + emphasis * (table - 1)); role columns get role_weight."""
    table = POSITION_WEIGHTS.get(str(pos).upper(), {})
    w = np.full(len(feature_cols), WEIGHT_DEFAULT)
    for i, col in enumerate(feature_cols):
        stat = col.replace("_per90", "")
        for key, val in table.items():
            if stat == key:
                w[i] = val
                break
    w = np.clip(1.0 + emphasis * (w - 1.0), 0.05, None)
    for i, col in enumerate(feature_cols):
        if col in ROLE_COLS:
            w[i] = role_weight
    return w


class LearnedDistance:
    """What src/train_similarity.py found. cols: the stats; mix: how they combine; weight: position -> what each combination
    counts for; team: position group -> stat -> what a team's style (TS_COLS) adds to it; share: how much of that is taken out."""

    def __init__(self, spec: dict):
        self.cols, self.share = list(spec["cols"]), float(spec["share"])
        self.mix = np.asarray(spec["mix"], dtype=float)
        self.weight = {p: np.asarray(w, dtype=float) for p, w in spec["weight"].items()}
        self.team = {g: {c: np.asarray(b, dtype=float) for c, b in by.items()} for g, by in spec["team"].items()}
        self.even = np.mean(list(self.weight.values()), axis=0)              # for a player without a position

    @classmethod
    def load(cls, path: Path | None = None) -> "LearnedDistance | None":
        spec = read_json(path or DATA_DIR / MODEL_FILE, default=None)
        return cls(spec) if spec else None

    def of(self, pos: str) -> np.ndarray:
        return self.weight.get(str(pos).upper(), self.even)

    def importance(self, pos: str) -> np.ndarray:
        """How much each stat counts for a position, 1 on average."""
        w = (self.mix ** 2) @ self.of(pos)
        return w / w.mean()

    def without_team(self, raw: pd.DataFrame, df: pd.DataFrame, share: float | None = None) -> pd.DataFrame:
        """The stats with a share of what the player's teams add to them taken out."""
        share = self.share if share is None else share
        if not set(TS_COLS) <= set(df.columns):
            return raw
        style = df[TS_COLS].apply(pd.to_numeric, errors="coerce").fillna(0.0).to_numpy()
        group, out = df["pos_clean"].astype(str).str.upper().map(POS_GROUP).fillna("MID").to_numpy(), raw.copy()
        for g, by in self.team.items():
            here = group == g
            for c, b in by.items():
                if c in out.columns and here.any():
                    out.loc[here, c] = out.loc[here, c] - share * (style[here] @ b)
        return out


class PlayerSimilarityEngine:
    def __init__(self, data_path=None, df: pd.DataFrame | None = None, shrink: bool = True,
                 blend: float = MAGNITUDE_BLEND, emphasis: float = POSITION_EMPHASIS,
                 role_weight: float = ROLE_WEIGHT, stat_weights: dict | None = None,
                 skip: tuple = DEAD_STATS, learned: LearnedDistance | None | bool = True):
        """learned: the distance to use, True for the one in data/. Without it, or when the table lacks its stats (built before
        they existed), the hand-tuned weights below do the job."""
        self.stat_weights = STAT_WEIGHTS if stat_weights is None else stat_weights
        self.blend, self.emphasis, self.role_weight = blend, emphasis, role_weight
        if df is None:
            from src.database import read_table          # lazy, so tests and validation can pass a frame
            df = read_table("players_master")
        self.df = df.copy()
        self.df.columns = [c.lower() for c in self.df.columns]
        self.df = self.df.dropna(subset=["player"]).drop_duplicates(subset=["player"]).reset_index(drop=True)

        self.feature_cols = ([c for c in self.df.columns if c.endswith("per90") and c.replace("_per90", "") not in skip]
                             + [c for c in STYLE_COLS if c in self.df.columns]
                             + [c for c in ROLE_COLS if c in self.df.columns])
        learned = LearnedDistance.load() if learned is True else learned or None
        self.learned = learned if learned and "pos_clean" in self.df.columns and set(learned.cols) <= set(self.feature_cols) else None
        if self.learned:
            self.feature_cols = self.learned.cols
        elif learned is not None:
            self.feature_cols = [c for c in self.feature_cols if c not in STYLE_COLS[6:]]      # the old weights never saw them
        self.raw = self.df[self.feature_cols].apply(pd.to_numeric, errors="coerce")
        own = self.learned.without_team(self.raw, self.df) if self.learned else self.raw
        self.observed = self.raw.notna().to_numpy()                       # True = real data, not imputed
        pos = self.df["pos_clean"] if "pos_clean" in self.df.columns else pd.Series("", index=self.df.index)
        pos = pos.fillna("").astype(str)

        # Evidence behind each per-90, in recency-weighted 90s. eff_min is written by the pipeline;
        # older tables only have career minutes, which overstate the evidence a little (no decay).
        mins_col = "eff_min" if "eff_min" in self.df.columns else "min"
        has_minutes = mins_col in self.df.columns
        n90_all = (pd.to_numeric(self.df[mins_col], errors="coerce").fillna(0.0) / 90.0 if has_minutes
                   else pd.Series(0.0, index=self.df.index))
        adv_share = (pd.to_numeric(self.df["adv_minutes_share"], errors="coerce").fillna(1.0).clip(0, 1)
                     if "adv_minutes_share" in self.df.columns else pd.Series(1.0, index=self.df.index))
        self.n90 = pd.DataFrame({c: n90_all * adv_share if c.replace("_per90", "") in EVENT_FEED_STATS else n90_all
                                 for c in self.feature_cols})

        if shrink and has_minutes:
            self.rates, rel, self.prior_strength = shrink_rates(own, self.n90, pos)
            self.reliability = rel.fillna(0.0).to_numpy()
        else:                                             # no minutes to judge sample size by
            self.rates, self.prior_strength = own, {}
            self.reliability = self.observed.astype(float)

        # Impute by POSITION-GROUP median (falls back to global median for tiny/empty groups),
        # so a data-less player reads as "roughly average for his position", not "does nothing".
        group_median = self.rates.groupby(pos).transform("median")
        global_median = self.rates.median()
        filled = self.rates.fillna(group_median).fillna(global_median).fillna(0.0)

        mu, sigma = filled.mean(), filled.std().replace(0, 1.0)
        self.Z = ((filled - mu) / sigma).to_numpy(dtype="float32")
        self.keeper = (pos == "GK").to_numpy()
        if self.keeper.any():
            own = filled[self.keeper]
            self.Z[self.keeper] = ((own - own.mean()) / own.std().replace(0, 1.0).fillna(1.0)).to_numpy(dtype="float32")
        # resampling noise for the stability score, in z units: a stat known from few minutes (low
        # reliability) or not recorded at all can move by up to a full standard deviation
        self.noise_sd = np.sqrt(1.0 - np.clip(self.reliability, 0.0, 1.0)).astype("float32")
        self._apart: dict[int, float] = {}
        self._name_to_row = {name: i for i, name in enumerate(self.df["player"])}

    # -- internals -----------------------------------------------------------------
    def _row(self, player: str) -> int | None:
        return self._name_to_row.get(player)

    def _weights(self, i: int) -> np.ndarray:
        pos = self.df.at[i, "pos_clean"] if "pos_clean" in self.df.columns else ""
        if self.learned:
            return self.learned.importance(pos)
        own = np.array([self.stat_weights.get(c.replace("_per90", ""), 1.0) for c in self.feature_cols])
        w = own * _weight_vector(pos, self.feature_cols, self.emphasis, self.role_weight)
        return np.where([c in KEEPER_COLS for c in self.feature_cols], w, 0.0) if self.keeper[i] else w

    def _similarity(self, Z: np.ndarray, i: int, w: np.ndarray) -> np.ndarray:
        """Row i against every row of Z: the learned distance, or a blend of profile shape (cosine) and level (distance)."""
        if self.learned:
            pos = str(self.df.at[i, "pos_clean"]).upper()
            return 1.0 - (self._distance(Z @ self.learned.mix, i, pos) / self._usual_distance(i, pos)) ** 2
        return self._blended(Z, i, w)

    def _blended(self, Z: np.ndarray, i: int, w: np.ndarray) -> np.ndarray:
        sw = np.sqrt(w)
        zi = Z[i] * sw
        Zw = Z * sw
        dot = Zw @ zi
        norm_i = np.linalg.norm(zi)
        norms = np.linalg.norm(Zw, axis=1)
        cosine = np.divide(dot, norms * norm_i, out=np.zeros_like(dot), where=(norms * norm_i) > 0)
        dist = np.linalg.norm(Zw - zi, axis=1)
        dist_sim = 1.0 / (1.0 + dist / max(np.sqrt(w.sum()), 1e-6))     # in (0, 1], scale-free
        return (1 - self.blend) * ((cosine + 1) / 2) + self.blend * dist_sim

    def _distance(self, mixed: np.ndarray, i, pos: str) -> np.ndarray:
        return np.sqrt(((mixed - mixed[i]) ** 2 @ self.learned.of(pos)).clip(min=0))

    def _usual_distance(self, i: int, pos: str) -> float:
        """How far this player is from the middle player of his position: the 0% of the score. Measured from him, as a star
        is far from everybody and his closest match would read 0% on a scale made for average players."""
        if i not in self._apart:
            at = np.flatnonzero((self.df["pos_clean"].astype(str).str.upper() == pos).to_numpy())
            at = at if len(at) >= 10 else np.flatnonzero(self.keeper == self.keeper[i])
            d = self._distance(self.Z @ self.learned.mix, i, pos)[at[at != i]]
            self._apart[i] = max(float(np.median(d)), 1e-6) if len(d) else 1.0
        return self._apart[i]

    def _job(self, i: int) -> np.ndarray:
        """What to multiply the difference by for another position: the stats don't show where on the pitch they were made."""
        mine, theirs = str(self.df.at[i, "pos_clean"]).upper(), self.df["pos_clean"].astype(str).str.upper()
        return np.where(theirs == mine, 1.0, np.where(theirs.isin(NEAR_POSITIONS.get(mine, ())), NEAR_JOB, OTHER_JOB))

    def _scored(self, i: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Position-weighted similarity of row i against every other row, plus per pair:
        coverage   - share of the weighted feature mass that was OBSERVED for both players
        confidence - the same share, discounted by how reliable (sample size) each stat is for
                     both players: sum(w * sqrt(rel_i * rel_j)) / sum(w)."""
        w = self._weights(i)
        score = np.where(self.keeper == self.keeper[i], self._similarity(self.Z, i, w), -np.inf)

        obs_i = self.observed[i].astype(float)
        coverage = (self.observed.astype(float) * obs_i * w).sum(axis=1) / max(w.sum(), 1e-6)
        confidence = (np.sqrt(self.reliability * self.reliability[i]) * w).sum(axis=1) / max(w.sum(), 1e-6)
        return score, coverage, confidence

    def stability(self, i: int, mask: np.ndarray, draws: int = STABILITY_DRAWS,
                  top: int = STABILITY_TOP, seed: int = 0) -> np.ndarray:
        """Share of resampled datasets in which each player stays among row i's `top` closest.
        Each draw adds noise to every profile in proportion to how little data it rests on
        (noise_sd), so a clone that only ranks high because of a thin sample drops out often."""
        rng = np.random.default_rng(seed)
        w = self._weights(i)
        hits = np.zeros(len(self.df))
        top = min(top, int(mask.sum()) - 1)
        if top < 1:
            return hits
        far = (1.0 - self._similarity(self.Z, i, w)) * (self._job(i) if self.learned else 1.0)
        far[~mask | (np.arange(len(far)) == i)] = np.inf
        # only the closest can end up in the top ten, and resampling everybody took seconds on the free server
        near = np.argsort(far, kind="stable")[:min(max(STABILITY_POOL, top), int(mask.sum()) - 1)]
        rows = np.append(near, i)
        Z, noise = self.Z[rows], self.noise_sd[rows]
        job = self._job(i)[near] if self.learned else 1.0
        for _ in range(draws):
            Zb = Z + rng.standard_normal(Z.shape).astype("float32") * noise
            if self.learned:
                off = self._distance(Zb @ self.learned.mix, -1, str(self.df.at[i, "pos_clean"]).upper())[:-1] ** 2 * job
            else:
                off = -self._blended(Zb, -1, w)[:-1]
            hits[near[np.argsort(off, kind="stable")[:top]]] += 1
        return hits / draws

    def explain(self, target_player: str, other_player: str, n: int = 3) -> dict | None:
        """Why are these two similar, and where do they differ? Uses only stats the app shows that were
        recorded for BOTH players, weighted the same way as the similarity score for the target's
        position. Returns {'alike': [...], 'differ': [...]} of (column, target value, other value)."""
        i, j = self._row(target_player), self._row(other_player)
        if i is None or j is None:
            return None
        w = self._weights(i)
        both = self.observed[i] & self.observed[j]
        gap = np.abs(self.Z[i] - self.Z[j])
        hidden = set(STYLE_COLS) - set(SHOWN)
        about = KEY_STATS.get(str(self.df.at[i, "pos_clean"]).upper()) if self.learned else None
        if str(self.df.at[i, "pos_clean"]) != "GK":                      # two wingers with no saves say nothing
            hidden |= {"saves_per90", "psxg_net_per90"}
        rows = [(k, gap[k], w[k]) for k in range(len(self.feature_cols))
                if both[k] and w[k] > 0 and self.feature_cols[k] not in hidden and (about is None or self.feature_cols[k] in about)]
        if not rows:
            return {"alike": [], "differ": []}
        name = lambda k: SHOWN.get(self.feature_cols[k], self.feature_cols[k])                              # noqa: E731
        val = lambda k: (name(k), float(self.raw.iat[i, k]), float(self.raw.iat[j, k]))   # noqa: E731
        # alike: closest among the stats that matter most for this position. A keeper has so few that the three
        # would always be the same three, so his must be close as well.
        key = [r for r in rows if r[1] < 0.5] if self.keeper[i] or about else [r for r in rows if r[2] >= 1.0]
        key = key or sorted(rows, key=lambda r: r[1])[:1 if self.keeper[i] else None]
        alike = [val(k) for k, _, _ in sorted(key, key=lambda r: r[1])[:n]]
        differ = [val(k) for k, g, _ in sorted(rows, key=lambda r: -r[1] * r[2])[:n] if g >= 0.5]
        return {"alike": alike, "differ": differ}

    # -- public API ------------------------------------------------------------------
    def find_similar_players(self, target_player: str, top_n: int = 5, same_position: bool = False,
                             with_stability: bool = True):
        i = self._row(target_player)
        if i is None:
            return None

        score, coverage, confidence = self._scored(i)
        score[i] = -np.inf

        mask = self.keeper == self.keeper[i]
        if same_position and "pos_clean" in self.df.columns:
            mask &= (self.df["pos_clean"] == self.df.at[i, "pos_clean"]).to_numpy()
        if self.learned:
            score = 1.0 - (1.0 - score) * self._job(i)
        order = np.argsort(-np.where(mask, score, -np.inf), kind="stable")[:min(top_n, max(int(mask.sum()) - 1, 0))]

        cols = [c for c in ["player", "squad", "pos_clean", "age_clean"] if c in self.df.columns]
        out = self.df.loc[order, cols].copy()
        out["Similarity Score"] = [f"{max(score[j], 0) * 100:.1f}%" for j in order]
        out["Confidence"] = [f"{confidence[j] * 100:.0f}%" for j in order]
        out["Data Coverage"] = [f"{coverage[j] * 100:.0f}%" for j in order]
        if with_stability:
            stab = self.stability(i, mask)
            out["Stability"] = [f"{stab[j] * 100:.0f}%" for j in order]
        out.rename(columns={"player": "Player", "squad": "Club", "pos_clean": "Position",
                            "age_clean": "Age"}, inplace=True)
        return out.reset_index(drop=True)


if __name__ == "__main__":
    eng = PlayerSimilarityEngine()
    sample = eng.df["player"].iloc[0]
    print(f"Smoke test - clones of {sample}:")
    print(eng.find_similar_players(sample, top_n=5))
