"""FotMob player-page values -> Transfermarkt-layout players.csv. Synthetic pages, no network."""
import json

import pandas as pd
import pytest

from src import ingest_fotmob_values as fv


def page(name="Jan Oblak", value=12080769, contract="2028-06-30", pos="Keeper"):
    data = {"props": {"pageProps": {"data": {
        "name": name,
        "birthDate": {"utcTime": "1993-01-07T00:00:00.000Z"},
        "contractEnd": {"utcTime": f"{contract}T00:00:00.000Z"},
        "primaryTeam": {"teamId": 9906, "teamName": "Atlético Madrid"},
        "positionDescription": {"primaryPosition": {"label": pos}},
        "marketValues": {"values": [
            {"date": "2014-12-31T00:00:00+00:00", "value": 7340000, "teamId": 9906,
             "lowerBound": 5500000, "upperBound": 9170000},
            {"date": "2026-11-30T00:00:00+00:00", "value": 12500000, "teamId": 9906,
             "lowerBound": 10000000, "upperBound": 15000000}]},
        "playerInformation": [
            {"value": {"numberValue": value, "fallback": "€12.1m"}, "title": "Market value",
             "translationKey": "transfer_value"}],
    }}}}
    ld = '{"@context":"https://schema.org","@type":"Person","name":"%s"}' % name
    return (f'<script type="application/ld+json">{ld}</script>'
            f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>')


def test_player_page_gives_value_contract_position_and_history():
    row, hist = fv.parse_player_page(page())
    assert row["name"] == "Jan Oblak" and row["market_value_in_eur"] == 12080769
    assert row["date_of_birth"] == "1993-01-07" and row["contract_expiration_date"] == "2028-06-30"
    assert row["sub_position"] == "Goalkeeper" and row["current_club_name"] == "Atlético Madrid"
    assert (row["value_low"], row["value_high"], row["value_date"]) == (10000000, 15000000, "2026-11-30")
    assert hist == [("2014-12-31", 7340000.0, 9906), ("2026-11-30", 12500000.0, 9906)]


def test_page_without_data_is_none():
    assert fv.parse_player_page("<html>We will come back soon</html>") is None


def test_weekly_batch_is_new_players_plus_stalest_quarter():
    wanted = pd.DataFrame({"fotmob_id": range(1, 9)})
    cache = pd.DataFrame({"fotmob_id": range(1, 7),
                          "fetched_at": ["2026-12-0%d" % d for d in (6, 1, 5, 2, 4, 3)]})
    assert fv.pick_batch(wanted, cache, False) == [7, 8, 2, 4]
    assert fv.pick_batch(wanted, cache, True) == list(range(1, 9))


def test_layout_matches_transfermarkt_and_keeps_caps(tmp_path, monkeypatch):
    monkeypatch.setattr(fv, "DATA_DIR", tmp_path)
    monkeypatch.setenv("STATTRICK_TODAY", "2026-12-21")
    pd.DataFrame({"name": ["Jan Oblak"], "date_of_birth": ["1993-01-07 00:00:00"],
                  "international_caps": [70], "sub_position": ["Goalkeeper"]}).to_csv(
        tmp_path / "transfermarkt_players.csv", index=False)
    row, _ = fv.parse_player_page(page(pos="Unknown"))
    cache = pd.DataFrame([{"fotmob_id": 177126, **row}])
    wanted = pd.DataFrame({"fotmob_id": [177126], "league": ["La Liga"], "start": [2026]})
    out = fv.to_transfermarkt_layout(cache, wanted).iloc[0]
    from src.ingest_valuations import REQUIRED_COLUMNS
    assert REQUIRED_COLUMNS <= set(out.index)
    assert out["current_club_domestic_competition_id"] == "ES1" and out["last_season"] == 2026
    assert out["international_caps"] == 70 and out["sub_position"] == "Goalkeeper"


def test_value_model_links_players_by_fotmob_id_before_names():
    from src import valuation_model as vm
    players = pd.DataFrame({"pkey": ["gabriel|1997"], "player": ["Gabriel Magalhães"], "born": [1997],
                            "squad": ["Arsenal"], "career_squads": [["Arsenal"]], "fotmob_id": [1234.0]})
    tm = pd.DataFrame({"player_id": [1234, 99], "name": ["Gabriel", "Gabriel Magalhães"],
                       "current_club_name": ["Arsenal", "Lille"], "date_of_birth": ["1997-12-19", "1997-05-01"],
                       "market_value_in_eur": [73.9e6, 1e6], "last_season": [2026, 2026],
                       "contract_expiration_date": ["2029-06-30", None], "sub_position": ["Centre-Back", None],
                       "international_caps": [None, None], "value_source": ["fotmob", "fotmob"]})
    tm["nkey"] = tm["name"].map(vm.name_key)
    tm["dob"] = pd.to_datetime(tm["date_of_birth"]); tm["dob_year"] = tm["dob"].dt.year
    tm["market_value_m"] = tm["market_value_in_eur"] / 1e6
    tm["contract_exp"] = pd.to_datetime(tm["contract_expiration_date"])
    m = vm.match_transfermarkt(players, tm).iloc[0]
    assert m["match_method"] == "fotmob_id" and m["actual_value_m"] == pytest.approx(73.9)


def test_trophies_and_shirt_number():
    data = {"trophies": {"playerTrophies": [{"teamName": "Liverpool", "tournaments": [
                {"leagueName": "Premier League", "seasonsWon": ["2024/2025", "2019/2020"], "seasonsRunnerUp": ["2021/2022"]},
                {"leagueName": "Europa League", "seasonsWon": [], "seasonsRunnerUp": ["2015/2016"]}]}], "coachTrophies": []},
            "playerInformation": [{"value": {"numberValue": 4, "fallback": 4}, "title": "Shirt", "translationKey": "shirt"}]}
    html = '<script id="__NEXT_DATA__" type="application/json">%s</script>'
    assert fv.parse_facts(html % json.dumps(data)) == {"shirt": 4, "trophies": [["Liverpool", "Premier League", ["2024/2025", "2019/2020"]]]}
    assert fv.parse_facts(html % json.dumps({**data, "trophies": {"playerTrophies": []}}))["trophies"] == []
    assert fv.parse_facts(page()) == {"shirt": None, "trophies": None}            # no section: unknown, not "never won anything"


def test_players_read_before_trophies_were_kept_are_fetched_once():
    wanted = pd.DataFrame({"fotmob_id": range(1, 9)})
    cache = pd.DataFrame({"fotmob_id": range(1, 9), "fetched_at": ["2026-12-0%d" % d for d in range(1, 9)]})
    assert fv.pick_batch(wanted, cache, False, {"3": {}, "4": {}}) == [1, 2, 5, 6, 7, 8]
    assert fv.pick_batch(wanted, cache, False, {str(i): {} for i in range(1, 9)}) == [1, 2]
