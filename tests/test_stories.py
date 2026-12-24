"""Story ideas tests. Synthetic data only: every number in a hook must be the one in the data."""
import os

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ["STATTRICK_PRELOAD"] = "0"

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api import services, stories
from api.main import app
from api.store import DataStore, set_store
from src.similarity_engine import PlayerSimilarityEngine
from tests.test_api import make_players


def race():
    rows = [{"player_name": f"Regular {i}", "team_title": "X", "games": 10, "time": 800, "goals": 3, "g_plus_a": 5 + i % 3, "xG": 3.0, "xA": 2.0 + i % 3,
             "season": "2026-2027"} for i in range(25)]
    rows += [{"player_name": "Club1 ST10", "team_title": "Club1,Club2", "games": 11, "time": 900, "goals": 9, "g_plus_a": 14, "xG": 5.0, "xA": 1.5, "season": "2026-2027"},
             {"player_name": "Unlinked Man", "team_title": "X", "games": 9, "time": 700, "goals": 0, "g_plus_a": 1, "xG": 5.0, "xA": 1.0, "season": "2026-2027"},
             {"player_name": "Lucky Sub", "team_title": "X", "games": 10, "time": 300, "goals": 14, "g_plus_a": 15, "xG": 1.0, "xA": 0.5, "season": "2026-2027"}]
    return pd.DataFrame(rows)


@pytest.fixture()
def store(monkeypatch):
    monkeypatch.setattr("api.store.FORECASTS_ON", True)
    return make_store()


def make_store():
    raw = make_players()
    raw["last_season"] = "2026-27"
    i = raw.index[raw["player"] == "Club4 WINGER8"][0]
    raw.loc[i, ["age_clean", "actual_value_m", "predicted_value_m", "pred_value_low_m", "edge_z", "outside_band"]] = [20.0, 8.0, 32.0, 19.0, 9.0, 1]
    j = raw.index[raw["player"] == "Club5 WINGER8"][0]           # bigger gap, but on fewer minutes than the Screener asks for
    raw.loc[j, ["age_clean", "edge_z", "outside_band", "min"]] = [19.0, 12.0, 1, 1400.0]
    k = raw.index[raw["player"] == "Club6 CM6"][0]
    raw.loc[k, ["actual_value_m", "forecast_base_value_m", "forecast_value_m"]] = [60.0, 60.0, 30.0]
    raw["forecast_base_date"] = "2026-06-01"
    vh = pd.DataFrame({"pkey": raw.at[k, "pkey"], "date": pd.to_datetime(["2025-06-01", "2026-06-01"]), "value_m": [40.0, 60.0]})
    return DataStore(players_raw=raw, race=race(), value_history=vh, sim_engine=PlayerSimilarityEngine(df=raw))


def by_kind(store):
    return {s["kind"]: s for s in stories.build(store)}


def test_hooks_carry_the_data(store):
    s = by_kind(store)
    assert s["underpriced_u23"]["hook"] == "Club4 WINGER8 costs €8.0M. Our estimate: €32M."
    assert s["hot"]["hook"] == "Club1 ST10 has 14 goals and assists this season, from chances worth 6.5."
    assert s["hot"]["detail"].startswith("Club1, 11 games")        # listed as "Club1,Club2": our own record says where they play now
    assert s["hot"]["players"] == ["Club1 ST10"]
    assert s["cold"]["hook"] == "Unlinked Man has 1 assist and no goals this season, from chances worth 6.0."
    assert s["cold"]["players"] == [] and s["cold"]["link"] == "/ballon-dor"      # no page to link to
    names = {p["name"] for p in s["hot"]["chart"]["points"]}
    for k, hero in (("hot", "Club1 ST10"), ("cold", "Unlinked Man")):              # the chart marks the player the hook is about
        assert s[k]["chart"]["highlight"][0] == hero and hero in names
    assert s["faller"]["hook"] == "Club6 CM6 was priced at €60M in June 2026. Our forecast for June 2027: €30M."
    assert s["faller"]["chart"]["series"][0]["forecast"]["date"] == "2027-06-01"
    assert "riser" not in s                                                       # no value history to draw it from


def test_no_forecast_stories_while_switched_off(store, monkeypatch):
    assert "faller" in by_kind(store)
    monkeypatch.setattr("api.store.FORECASTS_ON", False)
    s = by_kind(make_store())
    assert "underpriced_u23" in s and not {"riser", "faller"} & set(s)


def test_football_sense(store):
    s = by_kind(store)
    assert "Lucky Sub" not in {p["name"] for p in s["hot"]["chart"]["points"]}       # five full games before finishing counts
    if "clone" in s:
        assert store.row(s["clone"]["players"][1])["age_clean"] < stories.CLONE_MAX_AGE
        assert s["clone"]["chart"]["basis_position"] == store.row(s["clone"]["players"][0])["pos_clean"]


def test_underpriced_story_names_the_screeners_first(store):
    top = services.screener(store, max_age=22.99)["rows"][0]["player"]
    s = by_kind(store)["underpriced_u23"]
    assert s["players"] == [top] and s["chart"]["rows"][0]["name"] == top and "1,500+ league minutes" in s["detail"]


def test_no_story_claims_a_contract(store):
    assert not any("contract" in (s["hook"] + s["detail"]).lower() for s in stories.build(store))      # recorded in June, renewed since


def test_a_player_who_moved_since_the_valuation_says_so():
    moved = pd.Series({"squad": "Paris Saint-Germain", "priced_at": "Göztepe"})
    assert stories._priced_elsewhere(moved) == "Priced while at Göztepe, now at PSG."
    assert stories._priced_elsewhere(pd.Series({"squad": "Paris Saint-Germain", "priced_at": None})) is None


def test_every_story_is_complete(store):
    got = stories.build(store)
    assert len({s["id"] for s in got}) == len(got) >= 6
    for s in got:
        assert s["hook"] and s["detail"] and s["as_of"] and s["link"].startswith("/")
        assert s["chart"]["type"] in {"dumbbell", "scatter", "butterfly", "value", "bars", "swarm"}


def test_endpoint_computes_once_per_store(store, monkeypatch):
    calls = []
    build = stories.build
    monkeypatch.setattr(stories, "build", lambda s: calls.append(1) or build(s))
    set_store(store)
    client = TestClient(app)
    first = client.get("/stories").json()
    assert client.get("/stories").json() == first and calls == [1]
    assert first["stats_rounds"] == 11
    set_store(None)


def test_thin_data_skips_stories_instead_of_failing():
    assert stories.build(DataStore(players_raw=pd.DataFrame([{"player": "A", "squad": "B", "league": "L", "pos_clean": "CM"}]))) == []


def test_underpriced_story_skips_players_priced_at_another_club(store):
    first = by_kind(store)["underpriced_u23"]["players"][0]
    raw = store.players.copy()
    raw["tm_club_mismatch"] = (raw["player"] == first).astype(int)
    moved = DataStore(players_raw=raw, sim_engine=store.sim_engine, fit_engine=store.fit_engine, race=store.race)
    s = by_kind(moved).get("underpriced_u23")
    assert s is None or first not in s["players"]


def test_young_league_counts_only_players_still_at_the_club_they_were_priced_at(store):
    raw = store.players.copy()
    raw[["age_clean", "outside_band"]] = [30.0, 0]
    home, away = raw.index[raw["league"] == "Premier League"][:5], raw.index[raw["league"] == "La Liga"][:4]
    raw.loc[[*home, *away], ["age_clean", "outside_band"]] = [20.0, 1]
    raw["tm_club_mismatch"] = 0
    raw.loc[home[:4], "tm_club_mismatch"] = 1
    raw["tm_club"] = "Old Town"
    s = by_kind(DataStore(players_raw=raw))["young_league"]
    assert s["hook"].startswith("La Liga has 4") and "Premier League 1 of 1" in s["detail"]


def test_bargain_stories_leave_movers_out(store):
    for kind in ("underpriced_u23", "big_price_gap", "clone"):
        if not (s := by_kind(store).get(kind)):
            continue
        hero = s["players"][-1]
        raw = store.players.assign(tm_club_mismatch=(store.players["player"] == hero).astype(int), tm_club="Old Town")
        again = by_kind(DataStore(players_raw=raw, sim_engine=store.sim_engine)).get(kind)
        assert again is None or hero != again["players"][-1]
