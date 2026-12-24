"""FotMob ingestion and its use as a stand-in source. Synthetic data only: no network, no database."""
import json

import numpy as np
import pandas as pd
import pytest

from src import ingest_fotmob as fm
from src import valuation_model as vm
from src.common import make_pkey


def row(pid, name, team, mins, games, value):
    return {"ParticiantId": pid, "ParticipantName": name, "TeamName": team,
            "MinutesPlayed": mins, "MatchesPlayed": games, "StatValue": value}


def test_per90_files_become_season_totals_and_totals_stay():
    per90 = fm.to_totals("total_tackle", "Tackles per 90", [row(1, "A", "X", 900, 10, 2.0)])
    total = fm.to_totals("expected_goals", "Expected goals (xG)", [row(1, "A", "X", 900, 10, 4.2)])
    rating = fm.to_totals("rating", "FotMob rating per 90", [row(1, "A", "X", 900, 10, 7.1)])
    assert per90[1][4] == pytest.approx(20.0)
    assert total[1][4] == pytest.approx(4.2)
    assert rating[1][4] == pytest.approx(7.1)


def test_player_missing_from_a_stat_file_has_zero():
    per_stat = {"goals": fm.to_totals("goals", "Top scorer", [row(1, "A", "X", 900, 10, 5)]),
                "tackles": fm.to_totals("total_tackle", "Tackles", [row(2, "B", "Y", 1800, 20, 30)])}
    df = fm.build_frame(per_stat, "Premier League", 2026).set_index("fotmob_id")
    assert df.at[1, "tackles"] == 0 and df.at[2, "goals"] == 0
    assert df.at[2, "time"] == 1800 and df.at[2, "games"] == 20
    assert set(df["season"]) == {"2026-2027"}


def test_season_id_comes_from_the_league_page():
    props = {"stats": {"seasonStatLinks": [{"Name": "2025/2026", "TournamentId": 27110},
                                           {"Name": "2026/2027", "TournamentId": 36781}]}}
    html = ('<script id="__NEXT_DATA__" type="application/json">'
            + json.dumps({"props": {"pageProps": props}}) + "</script>")
    assert fm.stat_season_path(fm.page_props(html), 2026) == "36781"
    assert fm.stat_season_path(fm.page_props(html), 2025) == "27110"
    assert fm.stat_season_path(fm.page_props(html), 2024) is None


def test_failed_league_keeps_last_weeks_rows(tmp_path):
    path = tmp_path / "fotmob_2627.csv"
    pd.DataFrame({"player_name": ["Old EPL", "Old Liga"], "league": ["Premier League", "La Liga"],
                  "time": [900, 900]}).to_csv(path, index=False)
    new = pd.DataFrame({"player_name": ["New EPL"], "league": ["Premier League"], "time": [1000]})
    out = fm.merge_with_previous({"Premier League": new, "La Liga": None}, path)
    assert sorted(out["player_name"]) == ["New EPL", "Old Liga"]


def fbref_row(player, born, season, minutes, **stats):
    r = {"player": player, "born": born, "pos": "DF", "squad": "Arsenal", "league": "Premier League",
         "age": 25, "min": minutes, "mp": np.nan, "season": season, "src": "live", "rank": 1}
    r.update({s: stats.get(s, np.nan) for s in vm.RAW_STATS})
    return r


def fotmob_file(path, rows):
    cols = ["player_name", "team_title", "time", "games", "goals", "assists", "shots", "xG", "xA",
            "tackles", "interceptions", "clearances", "league"]
    pd.DataFrame(rows, columns=cols).to_csv(path, index=False)
    return path


@pytest.fixture
def today(monkeypatch):
    monkeypatch.setenv("STATTRICK_TODAY", "2026-12-21")


def test_fotmob_fills_defensive_stats_fbref_no_longer_has(tmp_path, today):
    df = pd.DataFrame([fbref_row("William Saliba", 2001, "2025-2026", 3000, gls=2)])
    df["pkey"] = make_pkey(df["player"], df["born"])
    df["min_src"] = "fbref"
    f = fotmob_file(tmp_path / "fotmob_2526.csv",
                    [["William Saliba", "Arsenal", 3000, 34, 2, 1, 15, 1.8, 0.6, 45, 30, 120, "Premier League"]])
    f_ids = pd.read_csv(f).assign(fotmob_id=555); f_ids.to_csv(f, index=False)
    out = vm.attach_understat(df, [f]).iloc[0]
    assert out["fotmob_id"] == 555
    assert out["tkl"] == pytest.approx(45) and out["int"] == pytest.approx(30) and out["clr"] == pytest.approx(120)
    assert out["xg"] == pytest.approx(1.8) and out["xg_src"] == "fotmob"
    assert out["gls"] == 2                     # FBref's own values are never overwritten


def test_fresher_file_wins_per_season(tmp_path, monkeypatch):
    monkeypatch.setattr(vm, "DATA_DIR", tmp_path)
    pd.DataFrame({"time": [900, 900]}).to_csv(tmp_path / "understat_2627.csv", index=False)   # stale
    pd.DataFrame({"time": [1500, 1500]}).to_csv(tmp_path / "fotmob_2627.csv", index=False)
    pd.DataFrame({"time": [3000]}).to_csv(tmp_path / "understat_2526.csv", index=False)       # complete
    pd.DataFrame({"time": [2000]}).to_csv(tmp_path / "fotmob_2526.csv", index=False)
    assert [p.name for p in vm._understat_files()] == ["understat_2526.csv", "fotmob_2627.csv"]
    assert [p.name for p in vm._understat_files(every_source=True)] == [
        "understat_2526.csv", "fotmob_2526.csv", "fotmob_2627.csv", "understat_2627.csv"]


def test_coverage_flags_a_league_that_stopped_updating(tmp_path, monkeypatch, today):
    from src import data_coverage as dc
    monkeypatch.setattr(dc, "DATA_DIR", tmp_path)
    health = {lg: {"2026": {"saved_at": "2026-12-20T05:00Z"}} for lg in dc.LEAGUES}
    health["Serie A"]["2026"]["saved_at"] = "2026-11-02T05:00Z"
    (tmp_path / "fotmob_health.json").write_text(json.dumps(health))
    pd.DataFrame({"league": ["Serie A", "Premier League"], "games": [16, 17]}).to_csv(
        tmp_path / "fotmob_2627.csv", index=False)
    rows = {r["check"]: r for r in dc.check_live_stats(2026)}
    assert rows["Serie A match stats"]["status"] == "critical"
    assert rows["Premier League match stats"]["status"] == "ok"
    assert "matchday 17" in rows["Premier League match stats"]["detail"]


def test_renamed_stat_file_is_found_on_the_stats_page():
    html = ('<a href="https://data.fotmob.com/stats/47/season/36781/total_tackle.json"></a>'
            '<a href="https://data.fotmob.com/stats/47/season/36781/won_tackle_team.json"></a>'
            '<a href="https://data.fotmob.com/stats/47/season/27110/won_tackle.json"></a>')
    assert fm.linked_stat_files(html, 47, "36781") == ["total_tackle", "won_tackle_team"]


def test_standings_are_found_wherever_the_page_nests_them():
    def row(name, pts):
        return {"name": name, "played": 17, "pts": pts, "idx": 1}
    table = {"home": [row("Home table", 1)], "all": [row("Arsenal", 40), row("Chelsea", 34)]}
    props = {"details": {"name": "x"}, "table": [{"data": {"leagueId": 47, "table": table}}]}
    df = fm.teams_frame(fm.table_rows(props), "Premier League", 2026)
    assert list(df["team"]) == ["Arsenal", "Chelsea"] and list(df["position"]) == [1, 2]
    assert df["ppg"].iloc[0] == pytest.approx(40 / 17, abs=1e-3)
    assert fm.teams_frame(fm.table_rows({"details": {}}), "Premier League", 2026) is None
    assert fm.table_rows(None) == []


def test_a_player_below_fotmobs_minutes_cutoff_has_unknown_stats_not_zero(tmp_path):
    from src.valuation_model import _load_understat
    path = tmp_path / "fotmob_2627.csv"
    pd.DataFrame({"player_name": ["Rated", "Unrated"], "team_title": "X", "time": [900, 500], "goals": [0, 5], "xG": [0.0, 3.1],
                  "xA": 0.0, "shots": 0.0, "tackles": 0.0, "rating": [7.0, None]}).to_csv(path, index=False)
    _, u = _load_understat(path)
    assert u["tackles"].tolist()[0] == 0 and u.loc[1, ["shots", "tackles"]].isna().all()
    assert u["goals"].tolist() == [0, 5]


def test_national_tournaments_are_fetched_only_while_they_matter(tmp_path, monkeypatch):
    from datetime import date
    monkeypatch.setattr(fm, "DATA_DIR", tmp_path)
    (tmp_path / "national_tournaments.csv").write_text(
        "season,tournament,edition,fotmob_id,starts,ends\n2026-2027,Asian Cup,2027,290,2027-01-07,2027-02-05\n")
    due = lambda y, m, d: list(fm.national_due(2026, date(y, m, d)).get("tournament", []))   # noqa: E731
    assert due(2027, 1, 6) == [] and due(2027, 1, 7) == ["Asian Cup"] == due(2027, 2, 14) and due(2027, 3, 1) == []


def test_a_national_edition_never_picks_another_years_season():
    props = {"stats": {"seasonStatLinks": [{"Name": "2026", "TournamentId": 111}, {"Name": "2027", "TournamentId": 222}]}}
    assert fm.stat_season_path(props, 2026, "2027") == "222"
    assert fm.stat_season_path({"stats": {"seasonStatLinks": props["stats"]["seasonStatLinks"][:1]}}, 2026, "2027") is None


def test_a_wrong_competition_page_is_refused():
    ok = {"details": {"name": "Asian Cup"}}
    assert fm.page_is_for(ok, "Asian Cup") and not fm.page_is_for(ok, "Gold Cup")
    assert fm.page_is_for({"details": {"name": "UEFA Nations League A"}}, "Nations League Finals")
    assert fm.page_is_for({"details": {"name": "Copa America"}}, "Copa América")


def test_one_failed_tournament_keeps_the_others(tmp_path, monkeypatch):
    from datetime import date
    monkeypatch.setattr(fm, "DATA_DIR", tmp_path)
    monkeypatch.setattr(fm, "today", lambda: date(2027, 6, 25))
    (tmp_path / "national_tournaments.csv").write_text(
        "season,tournament,edition,fotmob_id,starts,ends\n2026-2027,Gold Cup,2027,298,2027-06-19,2027-07-11\n"
        "2026-2027,Nations League Finals,2027,9806,2027-06-09,2027-06-20\n")
    pd.DataFrame({"league": ["Asian Cup", "Gold Cup"], "player_name": ["A", "Old"], "goals": [1, 1]}).to_csv(
        tmp_path / "fotmob_national_2627.csv", index=False)
    got = {"Gold Cup": None, "Nations League Finals": pd.DataFrame({"league": ["Nations League Finals"], "player_name": ["B"], "goals": [6]})}
    def fetch(s, i, name, start, edition=None):
        if got[name] is None:
            raise ConnectionError("down")
        return got[name], {"saved": True}
    monkeypatch.setattr(fm, "fetch_competition", fetch)
    report = {}
    fm.ingest_national(None, 2026, report, "now")
    out = pd.read_csv(tmp_path / "fotmob_national_2627.csv").set_index("player_name")
    assert set(out.index) == {"A", "Old", "B"} and pd.isna(out.loc["B", "goals"]) and "down" in report["Gold Cup"]["2026"]["error"]


# ---------------------------------------------------------------------------- past seasons
def past_file(tmp_path, *rows, season="2018-2019"):
    label = season[2:4] + season[-2:]
    pd.DataFrame(rows, columns=["fotmob_id", "player_name", "team_title", "time", "goals"]).assign(
        assists=1, shots=9, games=20, rating=7.0, league="Bundesliga", season=season).to_csv(tmp_path / f"fotmob_{label}.csv", index=False)


def later_season(*rows):
    df = pd.DataFrame([{**fbref_row(name, born, "2021-2022", 2000.0), "fotmob_id": pid} for pid, name, born in rows])
    df["pkey"], df["min_src"], df["xg_src"] = make_pkey(df["player"], df["born"]), "fbref", None
    df[vm.EXTRA_COLS] = np.nan
    return df


@pytest.fixture
def transfermarkt_list(tmp_path, monkeypatch):
    monkeypatch.setattr(vm, "DATA_DIR", tmp_path)

    def write(*rows):
        pd.DataFrame(rows, columns=["name", "date_of_birth", "sub_position", "last_season"]).to_csv(
            tmp_path / "transfermarkt_players.csv", index=False)
    write()
    return write


NO_BIOS = pd.DataFrame(columns=["fotmob_id", "name", "born", "pos", "pkey"])


def test_past_seasons_join_the_player_they_belong_to(tmp_path, transfermarkt_list):
    past_file(tmp_path, [5, "Joshua W. Kimmich", "FC Bayern München", 1800, 2])
    out = vm.add_past_seasons(later_season((5.0, "Joshua Kimmich", 1995.0)), NO_BIOS)
    old = out[out["season"] == "2018-2019"].iloc[0]
    assert old["pkey"] == "joshua kimmich|1995" and old["squad"] == "Bayern Munich" and old["age"] == 23
    assert old["min"] == 1800 and old["gls"] == 2 and np.isnan(old["xg"]) and old["fm_rating"] == 7.0


def test_a_past_player_with_a_doubtful_identity_is_left_out(tmp_path, transfermarkt_list):
    transfermarkt_list(["Danilo", "1991-07-15", "Right-Back", 2025], ["Danilo", "1984-05-10", "Centre-Back", 2024],
                       ["Hilton", "1977-09-13", "Centre-Back", 2020], ["Marlon", "1995-09-07", "Centre-Back", 2024],
                       ["Marlon", "2005-01-01", "Centre-Back", 2024], ["Naldo", "1982-09-10", "Centre-Back", 2012])
    past_file(tmp_path, [1, "Danilo", "Juventus", 900, 0], [2, "Hilton", "Montpellier", 900, 0], [3, "Marlon", "Sassuolo", 900, 0],
              [4, "Naldo", "FC Schalke 04", 900, 0], [6, "Nobody Knows", "Lazio", 900, 0])
    old = vm.add_past_seasons(later_season((5.0, "Joshua Kimmich", 1995.0)), NO_BIOS).query("season == '2018-2019'")
    assert dict(zip(old["player"], old["born"])) == {"Hilton": 1977, "Marlon": 1995}      # two Danilos; Naldo had retired


def test_a_namesake_with_another_id_keeps_his_own_seasons(tmp_path, transfermarkt_list):
    transfermarkt_list(["Vitinha", "2000-03-15", "Centre-Forward", 2026])
    past_file(tmp_path, [8, "Vitinha", "Marseille", 900, 0])
    out = vm.add_past_seasons(later_season((5.0, "Vitinha", 2000.0)), NO_BIOS)
    assert len(out) == 1


def test_files_with_goals_only_stay_out_of_the_models(tmp_path, transfermarkt_list):
    past_file(tmp_path, [5, "Joshua Kimmich", "Stuttgart", 900, 0], season="2014-2015")
    assert len(vm.add_past_seasons(later_season((5.0, "Joshua Kimmich", 1995.0)), NO_BIOS)) == 1


def test_profiles_cover_the_last_seasons_but_remember_every_club():
    old, new = (fbref_row("A", 1995.0, s, 900.0, gls=g) for s, g in (("2016-2017", 9.0), ("2025-2026", 1.0)))
    ps = pd.DataFrame([{**old, "squad": "Lyon"}, new])
    ps["pkey"], ps["season_start"] = "a|1995", [2016, 2025]
    for s in vm.RAW_STATS:
        ps[f"{s}_per90"] = ps[s] / (ps["min"] / 90)
    a = vm.aggregate_players(ps, 2026).iloc[0]
    assert a["min"] == 900 and a["n_seasons"] == 1 and a["gls_per90"] == pytest.approx(0.1) and a["career_squads"] == ["Arsenal", "Lyon"]


def _competition(monkeypatch, start, *available):
    monkeypatch.setattr(fm, "find_season_path", lambda *a: "1")
    monkeypatch.setattr(fm, "_fill_renamed", lambda s, c, st, p, missing, *a: missing)

    class Answer:
        def __init__(self, stat):
            self.status_code = 200 if stat in available else 403

        def json(self):
            return {"TopLists": [{"Title": "x", "StatList": [row(i, f"P{i}", "X", 900, 10, 1) for i in range(1, 161)]}]}
    monkeypatch.setattr(fm, "_get", lambda s, url: Answer(url.rsplit("/", 1)[-1].removesuffix(".json")))
    return fm.fetch_competition(None, 47, "Premier League", start)


def test_only_old_seasons_may_come_without_xg(monkeypatch):
    df, health = _competition(monkeypatch, 2017, "goals", "total_scoring_att")
    assert len(df) == 160 and health["detailed"] and "xG" not in df.columns
    assert _competition(monkeypatch, 2023, "goals", "total_scoring_att")[0] is None
    assert not _competition(monkeypatch, 2012, "goals")[1]["detailed"]


def test_an_xg_file_with_hardly_anyone_in_it_is_not_xg():
    df = pd.DataFrame({"goals": [60, 50], "xG": [0.0, 4.0], "xA": [0.0, 1.0], "goals_prevented": [0, 0], "shots": [90, 80]})
    assert list(fm.without_hollow_xg(df).columns) == ["goals", "shots"]
    assert list(fm.without_hollow_xg(df.assign(xG=[55.0, 48.0])).columns) == list(df.columns)
