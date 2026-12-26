"""API tests. Synthetic data only: no database, no network.

The store is built from generated frames and swapped in with set_store(), so every endpoint
runs the same code path it runs on Render, minus the Neon read.
"""
import os

os.environ.setdefault("DATABASE_URL", "sqlite://")      # src.system_fit imports src.database at load time
os.environ["STATTRICK_PRELOAD"] = "0"                    # no background Neon read at app start

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import src.system_fit as system_fit
from api import services
from api.main import app
from api.store import DataStore, get_store, set_store, to_records
from src.common import canon_club, canon_label, club_aliases
from src.similarity_engine import PlayerSimilarityEngine

CLUBS = [f"Club{i}" for i in range(10)]
POS = ["GK", "CB", "CB", "FULLBACK", "FULLBACK", "CDM", "CM", "CAM", "WINGER", "WINGER", "ST"]
STATS = ["gls", "ast", "xg", "xag", "sh", "sot", "prgc", "prgp", "tkl", "int", "clr", "blk", "aer_won"]


def make_players(seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for club in CLUBS:
        for k, pos in enumerate(POS):
            value = float(rng.uniform(2, 90))
            row = {"player": f"{club} {pos}{k}", "pkey": f"{club.lower()}-{pos.lower()}{k}", "squad": club,
                   "league": "Premier League" if club < "Club5" else "La Liga", "pos_clean": pos,
                   "age_clean": float(rng.integers(18, 34)), "min": float(rng.uniform(1500, 9000)),
                   "contract_years_left": float(rng.choice([0.5, 1.0, 2.0, 3.5])),
                   "last_season": "2026-27" if rng.random() > 0.1 else "2025-26",
                   "actual_value_m": value, "predicted_value_m": value * float(rng.uniform(0.6, 1.6)),
                   "edge_z": float(rng.normal(0.5, 1)), "outside_band": int(rng.choice([-1, 0, 1])),
                   "match_method": "exact", "forecast_change_pct": float(rng.normal(0, 15))}
            why = dict(zip(["base", "age", "output", "experience", "league", "position"], rng.normal(0.3, 0.2, 6)))
            why["coverage"] = float(np.log1p(row["predicted_value_m"])) - sum(why.values())
            row.update({f"why_{k}": v for k, v in why.items()})
            row.update({"tm_sub_position": "Left-Back" if pos == "FULLBACK" else "Centre-Back",
                        "pred_value_low_m": 0.8 * row["predicted_value_m"], "pred_value_high_m": 1.3 * row["predicted_value_m"],
                        "adv_minutes_share": 0.8, "forecast_base_value_m": value, "forecast_low_m": 0.8 * value, "forecast_high_m": 1.2 * value,
                        "forecast_value_m": value * (1 + row["forecast_change_pct"] / 100)})
            row["surplus_value_m"] = row["predicted_value_m"] - value
            row["surplus_pct"] = 100 * row["surplus_value_m"] / value
            for s in STATS:
                row[f"{s}_per90"] = float(abs(rng.normal(1.0, 0.4)))
            row["saves_per90"] = float(rng.uniform(2, 4)) if pos == "GK" else np.nan
            row["psxg_net_per90"] = float(rng.normal(0, 0.2)) if pos == "GK" else np.nan
            rows.append(row)
    rows[0]["player"] = "Fermín López"               # accent search
    return pd.DataFrame(rows)


def club_profiles() -> pd.DataFrame:
    rows = []
    for club in CLUBS:
        for grp in ["GK", "DEF", "MID", "ATT"]:
            rows.append({"squad": club, "pos_group": grp, "tactical_archetype": "Balanced Mid-Block & Pragmatic",
                         **{f: 1.0 for f in system_fit.STYLE_FEATURES}})
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def client():
    players = make_players()
    mp = pytest.MonkeyPatch()
    mp.setattr(system_fit, "read_table", lambda name, columns=None: club_profiles())
    fit_engine = system_fit.SystemFitEngine(df=players)
    mp.undo()
    timeline = pd.DataFrame([
        {"pkey": players.at[1, "pkey"], "player": players.at[1, "player"], "season": s, "squad": sq, "min": m,
         "xg_per90": x}
        for s, sq, m, x in [("2024-25", "Club0", 2000, 0.1), ("2025-26", "Club0", 900, 0.2),
                            ("2025-26", "Club3", 1800, 0.5)]])
    vh = pd.DataFrame({"pkey": [players.at[1, "pkey"]] * 3,
                       "date": pd.to_datetime(["2025-01-01", "2025-07-01", "2026-01-01"]), "value_m": [5.0, 8.0, np.nan]})
    race = pd.DataFrame({"rank": [1, 2], "player_name": ["Fermin Lopez", "Someone Else"], "team_title": ["Club0", "X"],
                         "race_score": [90.0, 80.0], "team": [95.0, None], "season": ["2026-2027"] * 2})
    race_history = pd.DataFrame({"date": ["2026-12-14", "2026-12-14", "2026-12-21", "2026-12-21"],
                                 "rank": [2, 1, 1, 2], "player_name": ["Fermin Lopez", "Someone Else"] * 2,
                                 "race_score": [70.0, 75.0, 90.0, 80.0], "season": ["2026-2027"] * 4})
    store = DataStore(players_raw=players, timeline=timeline, value_history=vh,
                      sim_engine=PlayerSimilarityEngine(df=players), fit_engine=fit_engine,
                      metrics={"built_on": "2026-12-14"}, race=race, race_history=race_history)
    set_store(store)
    yield TestClient(app)
    set_store(None)


def test_health_does_not_need_data():
    set_store(None)
    assert TestClient(app).get("/health").json() == {"status": "ok"}


def test_public_answers_may_be_kept_by_the_cdn_but_games_and_errors_may_not(client):
    assert "stale-while-revalidate" in client.get("/meta").headers["cdn-cache-control"]
    for path in ("/health", "/players/Nobody%20At%20All", "/game/daily/calendar"):
        assert "cdn-cache-control" not in client.get(path).headers
    assert "cdn-cache-control" not in client.get("/meta", headers={"X-Curler-Token": "x"}).headers


def test_meta(client):
    m = client.get("/meta").json()
    assert m["players"] == len(CLUBS) * len(POS)
    assert m["current_season"] == "2026-27"
    assert "Club0" in m["profiled_clubs"] and "xg_per90" in m["stat_columns"]


def test_names_lists_everyone_for_the_site_map(client):
    n = client.get("/names").json()
    assert len(n["players"]) == client.get("/meta").json()["players"] and "Club1 CB1" in n["players"]
    assert n["clubs"] == client.get("/meta").json()["clubs"]


def test_search_ignores_accents_and_case(client):
    names = [r["player"] for r in client.get("/players", params={"q": "fermin"}).json()]
    assert names == ["Fermín López"]


def test_player_detail_and_unknown_player(client):
    d = client.get("/players/Club1 CB1").json()
    assert d["profile"]["squad"] == "Club1"
    assert len(d["radar"]) == 5
    assert all(s["percentile"] is None or 0 <= s["percentile"] <= 100 for s in d["stats"])
    # a keeper-only stat is unrecorded for a centre-back: null, not 'average'
    assert next(s for s in d["stats"] if s["stat"] == "saves_per90")["percentile"] is None
    assert client.get("/players/Nobody").status_code == 404


def test_clones_are_recruitable_and_explained(client):
    rows = client.get("/players/Club1 ST10/clones", params={"top_k": 4}).json()
    assert 0 < len(rows) <= 4
    active = {r["player"] for r in services.search_players(get_store(), limit=1000, active_only=True)}
    assert all(r["player"] in active for r in rows)
    assert all(0 <= r["similarity"] <= 100 for r in rows)
    assert "alike" in rows[0] and "differ" in rows[0]


def test_newcomers_are_marked_and_never_move_the_yardstick():
    df = make_players()
    before = services.percentile(df, "xg_per90", 1.0, "ST")
    extra = df[df["pos_clean"] == "ST"].assign(min=600.0, xg_per90=9.0)
    assert services.percentile(pd.concat([df, extra]), "xg_per90", 1.0, "ST") == before
    d = services.player_detail(get_store(), get_store().players["player"].iloc[0])
    assert d["few_minutes"] is False


def test_fit_and_form_and_value_history(client):
    f = client.get("/players/Club1 CM6/fit", params={"club": "Club2"}).json()
    assert 1 <= f["fit_score"] <= 99 and f["position_group"] == "MID"

    form = client.get("/players/Club0 CB1/form").json()
    assert [r["season"] for r in form] == ["2024-25", "2025-26"]
    mid_season = form[1]                                    # two stints combined by minutes
    assert mid_season["min"] == 2700
    assert mid_season["xg_per90"] == pytest.approx((0.2 * 900 + 0.5 * 1800) / 2700)
    assert mid_season["squad"] == "Club3 / Club0"

    vh = client.get("/players/Club0 CB1/value-history").json()
    assert [p["date"] for p in vh["points"]] == ["2025-01-01", "2025-07-01", "2026-01-01"]
    assert vh["points"][2]["value_m"] is None               # NaN is sent as null, not invalid JSON


def test_screener_filters(client):
    r = client.get("/screener", params={"rank_by": "surplus_pct", "max_age": 30, "min_score": 0,
                                        "only_outside_band": False, "position": ["ST", "WINGER"]}).json()
    assert r["rank_by"] == "surplus_pct" and r["matched"] == len(r["rows"])
    assert all(row["pos_clean"] in ("ST", "WINGER") and row["age_clean"] <= 30 for row in r["rows"])
    pct = [row["surplus_pct"] for row in r["rows"]]
    assert pct == sorted(pct, reverse=True)
    banded = client.get("/screener", params={"max_age": 40, "min_score": -10}).json()
    assert banded["rank_by"] == "edge_z"


def test_replace_respects_budget_and_club(client):
    r = client.get("/replace", params={"player": "Club2 WINGER8", "club": "Club2", "max_value": 60,
                                       "max_age": 40, "same_position": False}).json()
    assert r["club"] == "Club2"
    assert all(row["squad"] != "Club2" and row["actual_value_m"] <= 60 for row in r["rows"])
    assert len(r["rows"]) <= 15


def test_compare_radar(client):
    r = client.get("/compare", params={"player": ["Club1 ST10", "Club2 ST10"]}).json()
    assert r["basis_position"] == "ST"
    assert set(r["radar"]["percentiles"]) == {"Club1 ST10", "Club2 ST10"}
    assert len(r["players"]) == 2
    assert client.get("/compare", params={"player": ["Club1 ST10", "Nobody"]}).status_code == 404


def test_club_and_gaps(client):
    t = client.get("/clubs/Club3", params={"active_only": False}).json()
    assert t["summary"]["players"] == len(POS)
    values = [r["actual_value_m"] for r in t["rows"]]
    assert values == sorted(values, reverse=True)
    assert client.get("/clubs/Nowhere").status_code == 404

    g = client.get("/clubs/Club3/gaps", params={"max_age": 40}).json()
    assert g["status"] in ("ok", "no_gaps", "no_profile")
    for gap in g["gaps"]:
        assert gap["gap"] > 0 and all(c["squad"] != "Club3" for c in gap["candidates"])


def test_meta_says_how_far_the_data_reaches(client):
    m = client.get("/meta").json()
    assert m["values_as_of"] == "2026-01-01" and m["stats_rounds"] is None         # this race table has no games column


def test_player_why_multiplies_out_to_the_model_price(client):
    d = client.get("/players/Club1 CB1").json()
    assert np.expm1(sum(d["why"].values())) == pytest.approx(d["profile"]["predicted_value_m"])


def test_keeper_stats_need_a_keeper():
    raw = make_players()
    raw["saves_per90"] = raw["saves_per90"].fillna(0.0)                            # FBref gives outfielders 0, not blank
    store = DataStore(players_raw=raw)
    winger = {s["stat"]: s for s in services.player_detail(store, "Club1 WINGER8")["stats"]}
    keeper = {s["stat"]: s for s in services.player_detail(store, "Club1 GK0")["stats"]}
    assert winger["saves_per90"]["percentile"] is None and keeper["saves_per90"]["percentile"] is not None
    mixed = services.compare(store, ["Club1 WINGER8", "Club1 GK0"])["percentiles_all"]
    assert mixed["Club1 GK0"]["saves_per90"] is None                               # no wingers to rank a keeper's saves against


def test_compare_percentiles_all(client):
    r = client.get("/compare", params={"player": ["Club1 ST10", "Club2 WINGER8"]}).json()
    assert set(r["percentiles_all"]) == {"Club1 ST10", "Club2 WINGER8"}
    assert r["percentiles_all"]["Club1 ST10"]["saves_per90"] is None
    assert 0 <= r["percentiles_all"]["Club2 WINGER8"]["xg_per90"] <= 100


def test_team_and_gaps_additions(client):
    t = client.get("/clubs/Club3", params={"active_only": False}).json()
    assert {"Left-Back", "Centre-Back"} == {r["tm_sub_position"] for r in t["rows"]}
    g = client.get("/clubs/Club3/gaps").json()
    assert {m["pos_group"] for m in g["metrics"]} == {"GK", "DEF", "MID", "ATT"}
    assert set(g["metrics"][0]) == {"pos_group", "metric", "gap", "club_z", "target_z", "club_value", "peer_mean"}
    assert any(m["gap"] < 0 for m in g["metrics"])                                 # strengths too, not only gaps
    assert {m["pos_group"] for m in client.get("/clubs/Club3/gaps", params={"unit": "DEF"}).json()["metrics"]} == {"DEF"}


def test_race_names_link_by_first_name_and_surname_start():
    link = services._name_linker(["Kylian Mbappé", "João Pedro", "Joao Pedro Silva", "Pedro Neto", "Vitinha"])
    assert link("Kylian Mbappe-Lottin") == "Kylian Mbappé"
    assert link("Joao Pedro") == "João Pedro"                                      # exact beats longer
    assert link("Joao Pedro Santos") == "João Pedro"
    assert link("Pedro Gomes") is None and link("Vitinha Ferreira") is None


def people(**cols):
    """Forty centre-backs and forty keepers, plus whatever columns a test cares about."""
    raw = pd.DataFrame([{"player": f"{pos} {i}", "pkey": f"{pos}{i}", "squad": f"Club{i % 5}", "league": "L", "pos_clean": pos, "age_clean": 25.0, "min": 3000.0, "last_season": "2026-27",
                         "actual_value_m": 5.0, "predicted_value_m": 5.0, "adv_minutes_share": 1.0, "clr_per90": 3.0 + i / 100, "gls_per90": 0.0, "xg_per90": 0.0, "psxg_net_per90": i / 100, "saves_per90": 3.0}
                        for pos in ("CB", "GK") for i in range(40)])
    return raw.assign(**cols)


def test_thin_detailed_stats_are_blank_everywhere():
    raw = people()
    raw.loc[0, ["clr_per90", "adv_minutes_share"]] = [90.0, 0.0003]                # one clearance in one recorded minute
    store = DataStore(players_raw=raw)
    d = services.player_detail(store, "CB 0")
    clr = next(s for s in d["stats"] if s["stat"] == "clr_per90")
    assert clr["value"] is None and clr["percentile"] is None and d["detail_minutes"] == 1 and d["detail_min_required"] == 450
    assert store.players["clr_per90"].max() < 4 and raw["clr_per90"].max() == 90    # the engines' raw table is untouched
    # the seasons know better than the share: aerials are recorded in one season only
    tl = pd.DataFrame([{"pkey": "CB1", "season": "2024-2025", "squad": "Club1", "min": 200, "clr_per90": 3.0}, {"pkey": "CB1", "season": "2025-2026", "squad": "Club1", "min": 2800, "clr_per90": np.nan}])
    assert pd.isna(DataStore(players_raw=raw, timeline=tl).row("CB 1")["clr_per90"])


def test_impossible_goals_prevented_is_blank():
    raw = people()
    raw.loc[raw["player"] == "GK 3", "psxg_net_per90"] = -1.4
    store = DataStore(players_raw=raw)
    assert pd.isna(store.row("GK 3")["psxg_net_per90"]) and store.row("GK 4")["psxg_net_per90"] == 0.04


def test_keepers_are_not_ranked_on_goals_and_zero_is_no_strength():
    store = DataStore(players_raw=people())
    pct = lambda p: {s["stat"]: s["percentile"] for s in services.player_detail(store, p)["stats"]}      # noqa: E731
    assert pct("GK 1")["gls_per90"] is None and pct("GK 39")["psxg_net_per90"] == 100
    assert pct("CB 1")["gls_per90"] == 50                                         # level with every other centre-back, not 100th
    assert "gls_per90" not in services.radar_metrics("GK", store.players.columns)


def test_keeper_against_outfield_has_no_verdict(client):
    r = client.get("/compare", params={"player": ["Club1 WINGER8", "Club1 GK0"]}).json()
    assert r["comparable"] is False and r["radar"]["stats"] == [] and set(r["percentiles_all"]["Club1 GK0"].values()) == {None}
    assert client.get("/compare", params={"player": ["Club2 GK0", "Club1 GK0"]}).json()["comparable"] is True


def test_one_person_listed_twice_is_merged():
    raw = people(tm_match_name=[f"T{i}" for i in range(80)], dob="2000-01-01")
    raw.loc[0, ["player", "pkey", "tm_match_name", "last_season", "min"]] = ["Andrew Robertson", "andrew", "Andrew Robertson", "2025-26", 9000.0]
    raw.loc[1, ["player", "pkey", "tm_match_name", "min", "clr_per90", "adv_minutes_share"]] = ["Andy Robertson", "andy", "Andrew Robertson", 9500.0, np.nan, 0.0]
    tl = pd.DataFrame([{"pkey": k, "season": s, "squad": "L", "min": 3000, "clr_per90": c} for k, s, c in
                       [("andrew", "2024-2025", 2.0), ("andy", "2024-2025", np.nan), ("andy", "2026-2027", np.nan)]])
    vh = pd.DataFrame({"pkey": ["andrew"], "date": pd.to_datetime(["2026-06-01"]), "value_m": [7.0]})
    store = DataStore(players_raw=raw, timeline=tl, value_history=vh)
    assert len(store.players) == 79 and store.merged_names == {"Andrew Robertson": "Andy Robertson"}
    d = services.player_detail(store, "Andrew Robertson")                          # old links keep working
    assert d["profile"]["player"] == "Andy Robertson" and next(s for s in d["stats"] if s["stat"] == "clr_per90")["value"] == 3.0
    assert [(r["season"], r["clr_per90"]) for r in services.form(store, "Andy Robertson")] == [("2024-2025", 2.0), ("2026-2027", None)]
    assert len(services.value_history(store, "Andy Robertson")["points"]) == 1
    assert [r["player"] for r in services.search_players(store, "andrew rob")] == ["Andy Robertson"]


def test_search_folds_letters_and_offers_close_spellings():
    raw = people()
    raw.loc[[0, 1, 2, 3], "player"] = ["Rasmus Højlund", "Kenan Yıldız", "Đorđe Petrović", "Nico O’Reilly"]
    store = DataStore(players_raw=raw)
    find = lambda q: [r["player"] for r in services.search_players(store, q)]      # noqa: E731
    assert find("Hojlund") == ["Rasmus Højlund"] and find("yildiz") == ["Kenan Yıldız"] and find("Dorde") == ["Đorđe Petrović"]
    assert find("oreilly") == find("O'Reilly") == find("o reilly") == ["Nico O’Reilly"]
    assert find("Hoilund") == ["Rasmus Højlund"] and find("zzzzzz") == []
    assert services.player_detail(store, "rasmus hojlund")["profile"]["player"] == "Rasmus Højlund"


def test_names_in_either_order_and_clubs_by_any_name():
    raw = people()
    raw.loc[[0, 1, 2], "player"] = ["Lee Kang-in", "Lee Jae-sung", "Vitinha (Paris S-G)"]
    raw.loc[[0, 1, 2, 3], "squad"] = ["Paris S-G", "Nott'ham Forest", "Racing de Santander", "Dep. A Coruña"]
    raw["player"] = raw["player"].map(canon_label)
    store = DataStore(players_raw=raw)
    find = lambda q: [r["player"] for r in services.search_players(store, q)]      # noqa: E731
    assert find("Kang In Lee") == find("kang-in lee") == find("Lee Kang In") == ["Lee Kang-in"] and store.find("Kang In Lee") == "Lee Kang-in"
    assert find("in kang zz") == [] and store.find("in") is None
    assert store.find("Vitinha (Paris S-G)") == "Vitinha (Paris Saint-Germain)"       # links and saved lists from before
    for typed, club in [("psg", "Paris Saint-Germain"), ("Paris S-G", "Paris Saint-Germain"), ("nottm forest", "Nottingham Forest"), ("Racing Sant", "Racing Santander"), ("Deportivo La Coruña", "Deportivo A Coruña")]:
        assert store.club(typed) == club
    raw.loc[4, "squad"] = "Paris FC"
    both = DataStore(players_raw=raw)
    assert both.club("Paris FC") == "Paris FC" and both.club("Paris Saint-Germain FC") == both.club("paris") == "Paris Saint-Germain" and both.club("fc") is None
    assert "man utd" in services.meta(store)["club_aliases"]["Manchester United"]


def test_every_other_club_name_leads_to_one_label():
    for label, others in club_aliases().items():
        assert canon_club(label) == label and all(canon_club(o) == label for o in others)


def test_player_and_club_names_in_any_case(client):
    assert client.get("/players/club1 cb1").json()["profile"]["player"] == "Club1 CB1"
    assert client.get("/players/fermin lopez/form").status_code == 200
    assert client.get("/clubs/club3").json()["club"] == "Club3" == client.get("/clubs/CLUB3/gaps").json()["club"]
    assert client.get("/clubs/Nowhere/gaps").status_code == 404


def test_a_handful_of_players_is_not_a_squad():
    raw = people()
    raw.loc[:4, "squad"] = "Hull City"
    store = DataStore(players_raw=raw)
    t, g = services.team(store, "Hull City"), services.gaps(store, "Hull City")
    assert t["thin"] and t["summary"]["players"] == 5 and services.team(store, "Club1")["thin"] is False
    assert g["thin"] and g["players"] == 5 and g["status"] == "thin" and g["gaps"] == g["metrics"] == []


def test_gaps_say_whose_stats_they_use(client):
    assert "other clubs" in client.get("/clubs/Club3/gaps", params={"active_only": False}).json()["basis_note"]


def test_lookalikes_on_thin_data_are_dropped():
    raw = make_players()
    raw.loc[raw["player"] == "Club1 CB1", ["min", "adv_minutes_share"]] = [100.0, 0.0]
    store = DataStore(players_raw=raw, sim_engine=PlayerSimilarityEngine(df=raw))
    assert all(r["confidence"] >= services.MIN_CONFIDENCE for r in services.clones(store, "Club1 CB2", 10))
    r = services.replace(store, "Club1 CB1", max_value=200, max_age=40)
    assert services.clones(store, "Club1 CB1") == [] and r["thin"] and r["rows"] == []


def test_race_names_the_build_up_part_for_what_it_is():
    race = pd.DataFrame({"rank": [1, 2], "player_name": ["A", "Nico O&#039;Reilly"], "team_title": ["X", "Y"], "race_score": [89.1, 88.7], "team": [None, None],
                         "rating": [np.nan, np.nan], "part_allround": [100.0, 70.0], "part_output": [90.0, 100.0]})
    r = services.ballon_dor(DataStore(players_raw=people(), race=race))
    part = next(p for p in r["parts"] if p["key"] == "allround")
    assert part["label"] == "Build-up involvement" and "xG chain" in part["note"]
    assert r["points_known"] == 30 and r["lead"] == pytest.approx(0.4) and r["rows"][1]["player_name"] == "Nico O'Reilly"
    rated = services.ballon_dor(DataStore(players_raw=people(), race=race.assign(rating=[8.0, 7.5])))
    assert next(p for p in rated["parts"] if p["key"] == "allround")["label"] == "All-round play"


def test_leaderboard_endpoint_needs_no_player(client):
    r = client.get("/studio/data", params={"chart": "top", "stat": "xg_per90", "position": ["ST", "WINGER"], "limit": 5}).json()
    assert r["chart"] == "top" and len(r["rows"]) == 5 and {x["pos_clean"] for x in r["rows"]} <= {"ST", "WINGER"}


def test_studio_data_defaults_and_stat_limit(client):
    r = client.get("/studio/data", params={"player": "Club1 WINGER8", "chart": "pizza"}).json()
    assert r["chart"] == "pizza" and len(r["stats"]) == 11 and "prgp_per90" not in r["stats"]          # the test table has no passes yet
    assert client.get("/studio/data", params={"player": "Club1 WINGER8", "stat": ["xg_per90"] * 19}).status_code == 422


def test_to_records_is_json_safe():
    df = pd.DataFrame({"a": [np.nan, np.inf, 1.5], "b": [np.int64(2), np.int64(3), np.int64(4)]})
    assert to_records(df) == [{"a": None, "b": 2}, {"a": None, "b": 3}, {"a": 1.5, "b": 4}]


def test_ballon_dor(client):
    r = client.get("/ballon-dor").json()
    assert r["season"] == "2026-2027" and r["team_data"] is True and r["ucl_data"] is False
    assert {"key", "aspect", "label", "points", "has_data", "note"} <= set(r["parts"][0])
    assert r["league_weights"]["Premier League"] == 1 and len(r["track_record"]["seasons"]) == 5
    nat = r["national"]
    assert nat["trophies"]["World Cup"] == 1 and nat["points"] == 27
    assert {t["name"]: t["counted"] for t in nat["this_season"]}["Asian Cup"] is False
    first, second = r["rows"]
    assert first["stattrick_player"] == "Fermín López"          # matched despite the missing accents
    assert second["stattrick_player"] is None
    assert first["previous_rank"] == 2 and second["previous_rank"] == 1
    assert [p["race_score"] for p in r["history"][0]["points"]] == [70.0, 90.0]


def test_ballon_dor_without_data():
    set_store(DataStore(players_raw=make_players()))
    r = TestClient(app).get("/ballon-dor").json()
    assert r["rows"] == [] and r["season"] is None
    set_store(None)


# -- players priced at another club, and where race players play now ---------------------------------------
@pytest.fixture()
def movers():
    raw = make_players()
    raw["last_season"], raw["tm_club_mismatch"], raw["tm_club"] = "2026-27", 0, None
    i = raw.index[raw["pos_clean"] == "ST"][:2]
    raw.loc[i, ["age_clean", "min", "edge_z", "outside_band", "tm_club_mismatch"]] = [21.0, 3000.0, 9.0, 1, 1]
    raw.loc[i, "tm_club"] = ["1. Fußballclub Heidenheim 1846", "Olympique Club3"]
    raw["past_clubs"] = ""
    raw.loc[i, "past_clubs"] = ["Heidenheim|Club5", "Club3"]              # the page is older than the move
    set_store(DataStore(players_raw=raw))
    yield TestClient(app), raw.loc[i, "player"].tolist()
    set_store(None)


def test_screener_hides_movers_unless_asked(movers):
    client, moved = movers
    stay, all_ = (client.get("/screener", params={"limit": 200, "stayed": s}).json() for s in (True, False))
    assert stay == client.get("/screener", params={"limit": 200}).json()
    assert all(r["priced_at"] is None for r in stay["rows"]) and stay["matched"] == len(stay["rows"])
    assert all_["matched"] == stay["matched"] + 2 and stay["moved"] == all_["moved"] == 2
    assert {r["player"]: r["priced_at"] for r in all_["rows"] if r["priced_at"]} == dict(zip(moved, ["Heidenheim", "Club3"]))


def test_priced_at_travels_with_the_player(movers):
    client, (one, _) = movers
    assert client.get(f"/players/{one}").json()["profile"]["priced_at"] == "Heidenheim"
    assert client.get("/compare", params={"player": [one, "Club9 CM6"]}).json()["players"][0]["priced_at"] == "Heidenheim"
    rows = client.get("/clubs/Club0").json()["rows"]
    assert {r["player"] for r in rows if r["priced_at"]} == {one}


def test_a_player_who_left_is_at_todays_club():
    """FotMob's page says where a player is now; our stats say where he was. He used to be shown the wrong way round."""
    raw = make_players().assign(last_season="2026-27", tm_club_mismatch=0, tm_club=None, past_clubs="")
    gone, home, still = raw["player"].iloc[:3]
    old = raw.set_index("player")["squad"]
    raw.loc[:1, "tm_club_mismatch"] = 1
    raw.loc[0, ["tm_club", "last_season"]] = ["Trabzonspor", "2025-26"]
    raw.loc[1, "tm_club"] = "Club7"
    s = DataStore(players_raw=raw)
    row = s.row(gone)
    assert (row["squad"], row["league"], row["left_club"], row["priced_at"]) == ("Trabzonspor", "", old[gone], None)
    assert old[gone] in row["past_clubs"]
    assert s.row(home)["squad"] == "Club7" and s.row(home)["league"] and s.row(home)["left_club"] == old[home]
    assert pd.isna(s.row(still)["left_club"])
    m = services.meta(s)
    assert "Trabzonspor" not in m["clubs"] and "" not in m["leagues"] and s.club("Trabzonspor") is None
    again = DataStore(players_raw=s.players)
    assert again.row(gone)["left_club"] == old[gone] and again.row(gone)["squad"] == "Trabzonspor"


def test_a_nickname_is_found_with_the_surname():
    raw = make_players().assign(tm_match_name=None)
    raw.loc[3, ["player", "tm_match_name"]] = ["Cucho", "Juan Hernández"]
    s = DataStore(players_raw=raw)
    for q in ("cucho", "cucho hernandez", "juan hernandez"):
        assert services.search_players(s, q)[0]["player"] == "Cucho"


def test_a_player_without_a_price_has_a_page():
    raw = make_players().assign(last_season="2026-27")
    name = raw["player"].iloc[0]
    raw.loc[0, [c for c in raw.columns if c.endswith("_value_m") or c in ("surplus_pct", "edge_z", "outside_band")]] = None
    set_store(DataStore(players_raw=raw))
    try:
        client = TestClient(app)
        d = client.get(f"/players/{name}").json()
        assert d["profile"]["predicted_value_m"] is None and d["stats"]
        assert client.get("/players", params={"q": name}).status_code == 200
        assert name not in {r["player"] for r in client.get("/screener", params={"limit": 200, "min_score": -99}).json()["rows"]}
        assert client.get(f"/clubs/{raw['squad'].iloc[0]}").json()["summary"]["unpriced"] >= 1
    finally:
        set_store(None)


def test_a_race_player_with_two_clubs_is_shown_where_they_play_now():
    store = DataStore(players_raw=make_players())
    got = services.clubs_now(store, pd.Series(["Club1 ST10", None, None]), pd.Series(["Club7,Club1", "club2,Elsewhere", "Club4"]))
    assert got.tolist() == ["Club1", "Club2 / Elsewhere", "Club4"]


def test_players_matched_by_fotmob_id_count_as_sure_matches():
    """The weekly run now writes match_method "fotmob_id"; accepting only "exact" would empty the Screener."""
    raw = make_players()
    wide = dict(max_age=40, min_score=-9, only_outside_band=False)
    want = services.screener(DataStore(players_raw=raw), **wide)["matched"]
    assert want and services.screener(DataStore(players_raw=raw.assign(match_method="fotmob_id")), **wide)["matched"] == want
    assert services.screener(DataStore(players_raw=raw.assign(match_method="fuzzy")), **wide)["matched"] == 0


def test_forecasts_are_hidden_while_switched_off():
    """Tables in Neon can still hold forecasts from before the switch."""
    raw = make_players()
    assert "forecast_value_m" in raw
    s = DataStore(players_raw=raw)
    assert not [c for c in s.players if c.startswith("forecast_")]
    assert services.meta(s)["forecast_for"] is None
    assert "forecast" not in services.methodology()["model_metrics"]
    wide = dict(max_age=40, min_score=-9, only_outside_band=False)
    assert services.screener(s, **wide, only_rising=True)["matched"] == services.screener(s, **wide)["matched"]


def test_forecasts_are_dated_and_dropped_once_the_price_has_moved_on(monkeypatch):
    monkeypatch.setattr("api.store.FORECASTS_ON", True)
    raw = make_players().head(3).assign(actual_value_m=[10.0, 11.0, 20.0], forecast_base_value_m=10.0, forecast_value_m=12.1,
                                        forecast_base_date="2026-06-01", forecast_change_pct=21.0)
    p = DataStore(players_raw=raw).players
    assert p["forecast_change_pct"].round(1).tolist()[:2] == [21.0, 10.0]       # from today's price, not June's
    assert pd.isna(p["forecast_value_m"].iloc[2]) and pd.isna(p["forecast_change_pct"].iloc[2])
    assert p["forecast_for"].iloc[0] == "2027-06-01"


def test_club_labels_keep_the_name_and_second_teams_stay_second():
    from api.store import short_club
    ours = {services.search_key(c): c for c in ("Bayern Munich", "Heidenheim", "Monaco")}
    for name in ("PSV Eindhoven", "AEK Athens", "PAOK Thessaloniki", "CSKA Sofia", "LA Galaxy", "Racing Club", "CF América", "United FC"):
        assert short_club(name, ours) == name
    assert short_club("1. Fußballclub Heidenheim 1846", ours) == "Heidenheim"
    assert short_club("Bayern München II", ours) == "Bayern Munich II"


def test_range_share_is_measured_among_players_priced_alike():
    n = 200
    price = np.arange(1.0, n + 1)
    df = pd.DataFrame({"actual_value_m": price, "pred_value_low_m": price - 1, "pred_value_high_m": price + 1})
    df.loc[160:, "pred_value_high_m"] = df.loc[160:, "actual_value_m"] - np.tile([0.5, -0.5], 20)      # half of the dearest fifth are above it
    assert services.range_share(df, 10.0) == 1.0 and services.range_share(df, 190.0) == 0.5
    assert services.range_share(df, None) is None


def test_a_player_page_has_this_seasons_totals(monkeypatch):
    from api import lists
    season = pd.DataFrame({"fotmob_id": [7, 7, 8, 9], "player_name": ["Ana One", "Ana One", "Ben Two", "Ben Two"], "team_title": ["A", "B", "Arsenal", "Leeds"], "games": [3, 4, 5, 6],
                           "goals": [1, 2, 0, 9], "assists": [0, 1, 2, 9], "saves": [None, None, 11, 0]})
    monkeypatch.setattr(lists, "season_files", lambda ucl=False: {"2026-2027": "x.csv"})
    monkeypatch.setattr(lists, "season_totals", lambda s, ucl=False: season)
    store = type("S", (), {"current_season": "2026-2027", "names": {}})()
    row = lambda **k: pd.Series({"player": "Ana One", "fotmob_id": 7.0, "squad": "B", "pos_clean": "ST", **k})      # noqa: E731
    assert services.this_season(store, row()) == {"season": "2026-2027", "clubs": 2, "games": 7, "goals": 3, "assists": 1}          # two clubs, added up
    ben = services.this_season(store, row(player="Ben Two", fotmob_id=None, squad="Arsenal", pos_clean="GK"))                       # no id: the namesake at this club
    assert (ben["games"], ben["saves"]) == (5, 11)
    assert services.this_season(store, row(fotmob_id=99.0)) is None


def test_a_squad_is_compared_with_clubs_at_its_price_level():
    """Estimates run low for expensive players: a big club whose estimate falls as short as its peers' is not overpriced."""
    rows = [{"squad": f"C{i}", "actual_value_m": 10.0 + i, "predicted_value_m": (10.0 + i) * (0.8 if i > 14 else 1.0)} for i in range(30) for _ in range(12)]
    df = pd.DataFrame(rows)
    big = services.usual_estimate(df, "C29")
    assert big["share"] == pytest.approx(0.8) and big["usual_share"] == pytest.approx(0.8) and abs(big["difference_m"]) < 1e-6
    df.loc[df["squad"] == "C29", "predicted_value_m"] *= 0.5
    assert services.usual_estimate(df, "C29")["difference_m"] < -100
    assert services.usual_estimate(df.head(5), "C0") is None


def test_the_last_transfer_is_the_newest_past_one(tmp_path, monkeypatch):
    monkeypatch.setattr(services, "DATA_DIR", tmp_path)
    assert services.last_transfer(pd.Series({"fotmob_id": 7})) is None
    (tmp_path / "fotmob_transfers.csv").write_text(
        "fotmob_id,name,date,from_club,to_club,kind,fee_eur,market_value_eur\n7,A,2026-07-01,Chelsea,Lyon,fee,145000000,1\n"
        "7,A,2026-01-01,Ajax,Chelsea,loan,,1\n7,A,2999-01-01,Lyon,Roma,free,,1\n")
    got = services.last_transfer(pd.Series({"fotmob_id": 7.0, "squad": "Lyon"}))
    assert (got["to_club"], got["kind"], got["fee_m"]) == ("Lyon", "fee", 145.0)
    assert services.last_transfer(pd.Series({"fotmob_id": None})) is None


def test_a_club_is_only_shown_players_it_could_get(tmp_path, monkeypatch):
    monkeypatch.setattr(services, "DATA_DIR", tmp_path)
    squad = lambda club, league, top, i0: [{"player": f"{club}{i}", "fotmob_id": i0 + i, "squad": club, "league": league, "active_now": True,     # noqa: E731
                                            "actual_value_m": max(top - 4 * i, 1)} for i in range(11)]
    df = pd.DataFrame(squad("Us", "A", 60, 0) + squad("Rival", "A", 60, 100) + squad("Next", "A", 40, 400) + squad("Giant", "B", 90, 200) + squad("Small", "A", 18, 300))
    got = services.within_reach(df, "Us")
    assert "Giant0" not in got and "Giant7" not in got and "Giant10" in got              # its eight dearest stay; the 50M one could move
    assert not any(p.startswith("Rival") for p in got) and "Small0" in got               # as big in the same league: nobody
    assert "Next0" not in got and "Next9" in got                                          # half as big in the same league: its stars stay
    (tmp_path / "fotmob_transfers.csv").write_text("fotmob_id,name,date,from_club,to_club,kind,fee_eur,market_value_eur\n300,x,2026-08-01,Us,Small,fee,9000000,1\n")
    assert "Small0" not in services.within_reach(df, "Us") and "Small1" in services.within_reach(df, "Us")
    (tmp_path / "fotmob_transfers.csv").write_text("fotmob_id,name,date,from_club,to_club,kind,fee_eur,market_value_eur\n"
                                                   f"301,x,{pd.Timestamp.now() - pd.Timedelta(days=90):%Y-%m-%d},Else,Small,free,,1\n")
    assert "Small1" not in services.within_reach(df, "Us") and "Small0" in services.within_reach(df, "Us")      # he has just signed there


def test_a_move_he_has_moved_on_from_is_not_his_last(tmp_path, monkeypatch):
    monkeypatch.setattr(services, "DATA_DIR", tmp_path)
    (tmp_path / "fotmob_transfers.csv").write_text("fotmob_id,name,date,from_club,to_club,kind,fee_eur,market_value_eur\n"
                                                   f"1,x,{pd.Timestamp.now() - pd.Timedelta(days=90):%Y-%m-%d},Liverpool,Free agent,free,,1\n"
                                                   f"2,y,{pd.Timestamp.now() - pd.Timedelta(days=2):%Y-%m-%d},Tottenham,Trabzonspor,fee,10000000,1\n"
                                                   f"3,z,{pd.Timestamp.now() - pd.Timedelta(days=90):%Y-%m-%d},Roma,Inter,fee,10000000,1\n")
    assert services.last_transfer(pd.Series({"fotmob_id": 1, "squad": "Trabzonspor"})) is None
    assert services.last_transfer(pd.Series({"fotmob_id": 2, "squad": "Tottenham"}))["to_club"] == "Trabzonspor"      # the page follows later
    assert services.last_transfer(pd.Series({"fotmob_id": 3, "squad": "Inter Milan"}))["fee_m"] == 10
