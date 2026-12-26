"""Club tactical-fit engine (patched for PostgreSQL).

Fixes vs. the original:
  - Club "style" used to be the minutes-weighted average of EVERY player at the club,
    so a CB's fit score was dragged around by the club's wingers and vice versa. Profiles
    are now built PER POSITION GROUP (GK / DEF / MID / ATT) and a player is compared to his
    own group's profile, not the whole-squad blend.
  - Squad labels go through common.canon_club first, so "Newcastle" / "Newcastle United" /
    "Newcastle United" (previously 3 separate "clubs" in club_profiles) collapse into one.
  - K-Means runs on attacking-mid-block features common to every group; archetype matching
    is unchanged (still a 1:1 greedy match to the theoretical profiles) but is now computed
    per position group so a "high-press CB corps" can be labelled independently of the
    club's attacking identity.
  - The fit score itself comes from src/club_fit.py (learned from real transfers); the
    profiles here only name a club's style and feed the Gaps tab.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from src import team_style
from src.club_fit import ClubFit, reasons, tier
from src.common import DATA_DIR, POS_GROUP, canon_club
from src.database import read_table, replace_tables

STYLE_FEATURES = [
    "prgp_per90", "prgc_per90", "xg_per90", "xag_per90",
    "sh_per90", "tkl_per90", "int_per90", "clr_per90",
    "blk_per90", "aer_won_per90",
]

# What each style asks of a unit, in standard deviations from the average club. pass / drb / rec / press: the names the app
# gives FotMob's passes, dribbles, balls won back and balls won high up, final3 / box: passes into the final third and touches
# in the box. prgp and prgc stop in 2024-25; they only
# still count in the k-means below, which names a style where there are no team stats.
ARCHETYPE_PROFILES = {
    "Positional Dominance & High Tilt": {
        "pass_per90": 1.4, "drb_per90": 0.6, "press_per90": 0.8, "final3_per90": 1.4, "box_per90": 1.2,
        "prgp_per90": 1.6, "prgc_per90": 1.6, "xg_per90": 1.2, "xag_per90": 1.2,
        "sh_per90": 1.0, "tkl_per90": -0.6, "int_per90": -0.6, "clr_per90": -1.4,
        "blk_per90": -1.2, "aer_won_per90": -0.4,
    },
    "Compact Low-Block & Resiliency": {
        "pass_per90": -1.2, "drb_per90": -0.4, "press_per90": -0.8, "rec_per90": 0.4, "final3_per90": -1.2, "box_per90": -1.0,
        "prgp_per90": -1.4, "prgc_per90": -1.4, "xg_per90": -1.0, "xag_per90": -1.0,
        "sh_per90": -1.0, "tkl_per90": 1.0, "int_per90": 1.0, "clr_per90": 1.6,
        "blk_per90": 1.6, "aer_won_per90": 1.2,
    },
    "Vertical Transition & Direct Counter": {
        "pass_per90": -0.4, "drb_per90": 0.6, "press_per90": 0.4, "rec_per90": 0.4, "final3_per90": -0.2, "box_per90": 0.8,
        "prgp_per90": -0.4, "prgc_per90": 0.8, "xg_per90": 0.6, "xag_per90": 0.2,
        "sh_per90": 1.2, "tkl_per90": 0.4, "int_per90": 0.4, "clr_per90": 0.2,
        "blk_per90": 0.0, "aer_won_per90": 0.6,
    },
    "Balanced Mid-Block & Pragmatic": {f: 0.0 for f in STYLE_FEATURES},
}
CLEAR = 0.6                    # standard deviations from the average club for a trait to count as the club's style


def archetype_of(z: pd.Series) -> str:
    """A club's style from its own team stats this season (src/team_style.py): who has the ball, where it is won back, how long
    the passes are. The same for the whole club, as it is the team that has a style and not its three midfielders."""
    if z["possession"] >= CLEAR:
        return "Positional Dominance & High Tilt"
    if z["long_share"] >= 0 and (z["high_wins"] >= CLEAR or (z["possession"] < 0 and z["xg_for"] >= CLEAR / 2)):
        return "Vertical Transition & Direct Counter"
    if z["possession"] <= -CLEAR:
        return "Compact Low-Block & Resiliency"
    return "Balanced Mid-Block & Pragmatic"

MIN_STINT_MINUTES = 400
MIN_GROUP_PLAYERS = 3          # a position group needs at least this many players to profile


def cosine_similarity(a, b) -> np.ndarray:
    """Row-wise cosine similarity, matching sklearn's (a zero-length row scores 0).
    Kept in numpy so the app doesn't need scikit-learn (and scipy) installed: only the
    pipeline's profile build uses scikit-learn, and it imports it there."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    na = np.linalg.norm(a, axis=1, keepdims=True); na[na == 0] = 1.0
    nb = np.linalg.norm(b, axis=1, keepdims=True); nb[nb == 0] = 1.0
    return (a / na) @ (b / nb).T


def match_clusters_to_archetypes(centroids: pd.DataFrame, active_features: list) -> dict:
    names = list(ARCHETYPE_PROFILES.keys())
    ref = np.array([[ARCHETYPE_PROFILES[n].get(f, 0.0) for f in active_features] for n in names])
    cm = centroids.reindex(columns=active_features, fill_value=0.0).values
    sim = cosine_similarity(cm, ref)

    coords = sorted(((sim[r, c], r, c) for r in range(sim.shape[0]) for c in range(sim.shape[1])),
                    key=lambda x: -x[0])
    labels, used_c, used_a = {}, set(), set()
    for _, r, c in coords:
        if r not in used_c and c not in used_a:
            labels[r] = names[c]
            used_c.add(r); used_a.add(c)
        if len(labels) == min(sim.shape):
            break
    return labels


class SystemFitEngine:
    def __init__(self, db_path=None, club_styles_path=None, force_rebuild: bool = False,
                 df: pd.DataFrame | None = None):
        self.db_path = Path(db_path) if db_path else DATA_DIR / "master_scouting_db.csv"
        self.club_styles_path = Path(club_styles_path) if club_styles_path else DATA_DIR / "club_tactical_profiles.parquet"

        # 1. Read directly from Postgres (or use a frame the caller already loaded)
        self.df_players = read_table("players_master") if df is None else df.copy()
        self.df_players.columns = [c.lower() for c in self.df_players.columns]
        self.df_players = (self.df_players.dropna(subset=["player"])
                            .drop_duplicates(subset=["player"]).reset_index(drop=True))
        self.df_players["pos_group"] = self.df_players.get("pos_clean", "CM").map(
            lambda p: POS_GROUP.get(str(p).upper(), "MID"))

        self.feature_stats = {}
        for feat in STYLE_FEATURES:
            s = pd.to_numeric(self.df_players.get(feat), errors="coerce") if feat in self.df_players.columns else pd.Series(dtype=float)
            mean, std = s.mean(), s.std()
            self.feature_stats[feat] = (float(mean) if pd.notna(mean) else 0.0,
                                        float(std) if pd.notna(std) and std > 1e-5 else 1.0)

        # Per-position-group stats. Z-scoring a centre-back against the all-positions mean made
        # every defender look alike (and every fit score a function of position, not style).
        self.group_stats = {}
        for grp, g in self.df_players.groupby("pos_group"):
            st_ = {}
            for feat in STYLE_FEATURES:
                s = pd.to_numeric(g[feat], errors="coerce") if feat in g.columns else pd.Series(dtype=float)
                mean, std = s.mean(), s.std()
                st_[feat] = (float(mean) if pd.notna(mean) else 0.0,
                             float(std) if pd.notna(std) and std > 1e-5 else 1.0)
            self.group_stats[grp] = st_

        named = self.df_players.assign(squad=self.df_players["squad"].astype(str).map(canon_club))
        self.club_fit = ClubFit(named)
        self._ranks: dict[int, pd.DataFrame] = {}
        self._scores: dict[int, dict[str, float]] = {}

        # 2. Check Postgres for club profiles, rebuild if missing or forced
        if not force_rebuild:
            try:
                self.club_profiles = read_table("club_profiles")
            except ValueError:  # Table doesn't exist yet
                self.club_profiles = self.build_and_save_profiles()
        else:
            self.club_profiles = self.build_and_save_profiles()

    # ------------------------------------------------------------------
    def build_and_save_profiles(self) -> pd.DataFrame:
        # Pipeline-only, so imported here: the app never builds profiles and skips scikit-learn.
        from sklearn.cluster import KMeans
        from sklearn.preprocessing import StandardScaler
        df = self.df_players.copy()
        active = [f for f in STYLE_FEATURES if f in df.columns and pd.to_numeric(df[f], errors="coerce").std() > 1e-4]
        qual = df[pd.to_numeric(df["min"], errors="coerce") >= MIN_STINT_MINUTES].copy()

        counts = qual.groupby(["squad", "pos_group"])["player"].transform("count")
        qual = qual[counts >= MIN_GROUP_PLAYERS].copy()

        records = []
        for (squad, league, group), g in qual.groupby(["squad", "league", "pos_group"]):
            mins = pd.to_numeric(g["min"], errors="coerce").fillna(0)
            total = mins.sum()
            if total <= 0:
                continue
            row = {"squad": squad, "league": league, "pos_group": group, "n_players": len(g)}
            for feat in active:
                vals = pd.to_numeric(g[feat], errors="coerce")
                w = mins[vals.notna()]
                v = vals.dropna()
                row[feat] = float((v * w).sum() / w.sum()) if w.sum() > 0 else np.nan
            records.append(row)

        if not records:
            return pd.DataFrame([{"squad": "Unknown", "league": "Unknown", "pos_group": "MID",
                                  "tactical_archetype": "Balanced Mid-Block & Pragmatic"}])

        club = pd.DataFrame(records).dropna(subset=active, how="all")
        out_parts = []
        for group, g in club.groupby("pos_group"):
            feats = g[active].dropna(axis=1, how="all")
            local_active = list(feats.columns)
            if len(g) < 4 or not local_active:
                g = g.copy(); g["cluster_id"] = 0
                g["tactical_archetype"] = "Balanced Mid-Block & Pragmatic"
                out_parts.append(g); continue
            X = StandardScaler().fit_transform(g[local_active].fillna(g[local_active].mean()))
            k = min(4, len(g))
            km = KMeans(n_clusters=k, random_state=42, n_init=20).fit(X)
            g = g.copy()
            g["cluster_id"] = km.labels_
            centroids = pd.DataFrame(km.cluster_centers_, columns=local_active)
            labels = match_clusters_to_archetypes(centroids, local_active)
            g["tactical_archetype"] = g["cluster_id"].map(labels).fillna("Balanced Mid-Block & Pragmatic")
            out_parts.append(g)

        club_agg = pd.concat(out_parts, ignore_index=True)
        styles = team_style.now(team_style.scores(team_style.load()))
        known = club_agg["squad"].map(canon_club).isin(styles.index)
        club_agg.loc[known, "tactical_archetype"] = [archetype_of(styles.loc[canon_club(s)]) for s in club_agg.loc[known, "squad"]]

        print("Uploading club_profiles to Neon Postgres...")
        replace_tables({"club_profiles": club_agg})
        return club_agg

    # ------------------------------------------------------------------
    def rank_clubs(self, player_name: str) -> pd.DataFrame:
        """Every club ranked for one player, see ClubFit.rank. Kept, as pages ask for the same players again."""
        i = int(self.df_players.index[self.df_players["player"] == player_name][0])
        if i not in self._ranks:
            self._ranks[i] = self.club_fit.rank(i)
        return self._ranks[i]

    def fit_scores(self, player_names: list[str], target_squad: str) -> list[float | None]:
        """Only the fit_score of calculate_system_fit, for a list of players: a fraction of the work."""
        rows = {p: (i, g) for i, (p, g) in enumerate(zip(self.df_players["player"], self.df_players["pos_group"]))}
        club = canon_club(target_squad).lower()
        out = []
        for name in player_names:
            i, group = rows.get(name, (None, "GK"))
            if group != "GK" and i not in self._scores:                 # kept: the next club asks for the same players
                self._scores[i] = {c.lower(): round(float(s), 1) for c, s in self.club_fit.score(i).items()}
            out.append(None if group == "GK" else self._scores[i].get(club))
        return out

    def calculate_system_fit(self, player_name: str, target_squad: str) -> dict:
        p = self.df_players[self.df_players["player"] == player_name]
        if p.empty:
            return {"fit_score": None, "archetype": "Unknown", "tier": "Unknown", "target_squad": target_squad,
                    "reasons": [], "best_clubs": []}
        group = p.iloc[0]["pos_group"]
        if group == "GK":                  # clubs have one or two keepers to compare with, and the model never saw one
            return {"fit_score": None, "archetype": "No profile", "tier": "Club fit doesn't cover goalkeepers",
                    "target_squad": target_squad, "position_group": group, "reasons": [], "best_clubs": []}
        ranks = self.rank_clubs(player_name)
        home = canon_club(str(p.iloc[0]["squad"]))
        club = next((c for c in ranks.index if c.lower() == canon_club(target_squad).lower()), None)
        # the best of the others: neither where he is nor the club being looked at
        best = ranks.drop(index=[home, club], errors="ignore").sort_values("score", ascending=False).index[:3].tolist()
        out = {"target_squad": club or target_squad, "position_group": group, "best_clubs": best}
        if club is None:
            return {**out, "fit_score": None, "archetype": "No profile", "reasons": [],
                    "tier": "Too few players in this position at this club to judge"}
        s = self.club_profiles[(self.club_profiles["squad"].str.lower() == club.lower())
                               & (self.club_profiles["pos_group"] == group)]
        row = ranks.loc[club]
        league = self.club_fit.league[self.club_fit.squads[club][0]]
        return {**out, "fit_score": round(float(row["score"]), 1), "tier": tier(row["score"]),
                "archetype": s.iloc[0].get("tactical_archetype", "Unknown") if len(s) else "No profile",
                "reasons": reasons(row, club, group, league, self.club_fit.played_in(int(p.index[0]), league))}


if __name__ == "__main__":
    eng = SystemFitEngine(force_rebuild=True)
    print(f"Position-grouped club profiles built: {len(eng.club_profiles)} rows, "
          f"{eng.club_profiles['squad'].nunique()} clubs, "
          f"{eng.club_profiles.groupby('pos_group').size().to_dict()}")
