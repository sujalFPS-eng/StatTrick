"""One FotMob id per person: namesakes split, spellings merged. Synthetic data only."""
import numpy as np
import pandas as pd
import pytest

from src import identity
from src.common import make_pkey, name_key
from src.valuation_model import RAW_STATS, refresh_from_understat

CUR, PREV, OLD = "2026-2027", "2025-2026", "2024-2025"


@pytest.fixture(autouse=True)
def empty_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("STATTRICK_TODAY", "2026-10-10")
    monkeypatch.setattr(identity, "DATA_DIR", tmp_path)


def seasons(*rows):
    df = pd.DataFrame([dict(player=p, born=float(b), pos="MF", squad=c, league="Ligue 1", age=25, season=s, src="live", rank=1,
                            min=float(m), **{k: np.nan for k in RAW_STATS}) for p, b, c, s, m in rows])
    df["pkey"] = make_pkey(df["player"], df["born"])
    return df


def bios(*rows):
    v = pd.DataFrame(rows, columns=["fotmob_id", "name", "date_of_birth", "current_club_name"])
    v["born"] = pd.to_datetime(v["date_of_birth"]).dt.year.astype(float)
    v["pkey"] = v["name"].map(name_key) + "|" + v["born"].astype(int).astype(str)
    return v.assign(market_value_in_eur=1e7, sub_position="Central Midfield", pos="MF")


def season_file(tmp_path, *rows):
    path = tmp_path / "fotmob_2627.csv"
    pd.DataFrame(rows, columns=["fotmob_id", "player_name", "team_title", "time", "goals"]).assign(
        assists=0, shots=5, xG=1.0, xA=0.5, league="Ligue 1").to_csv(path, index=False)
    return path


def test_two_people_with_one_name_and_birth_year_are_split():
    df = seasons(("Vitinha", 2000, "Paris Saint-Germain", PREV, 2100), ("Vitinha", 2000, "Genoa", PREV, 1900))
    out = identity.link_fotmob_ids(df, bios((1, "Vitinha", "2000-02-13", "Paris Saint-Germain"), (2, "Vitinha", "2000-03-15", "Genoa")))
    assert dict(zip(out["squad"], out["pkey"])) == {"Paris Saint-Germain": "vitinha|2000", "Genoa": "vitinha|2000|2"}
    assert dict(zip(out["squad"], out["fotmob_id"])) == {"Paris Saint-Germain": 1, "Genoa": 2}


def test_one_person_under_two_spellings_becomes_one():
    df = seasons(("Nico O'Reilly", 2005, "Manchester City", PREV, 2500), ("Nico O Reilly", 2005, "Manchester City", OLD, 600))
    out = identity.link_fotmob_ids(df, bios((7, "Nico O'Reilly", "2005-03-21", "Manchester City")))
    assert out["pkey"].nunique() == 1 and set(out["player"]) == {"Nico O'Reilly"} and len(out) == 2 and out["min"].sum() == 3100


def test_a_player_who_just_moved_is_found_by_an_earlier_club(tmp_path):
    season_file(tmp_path, [9, "Pape Sarr", "Juventus", 439, 1])
    pd.DataFrame({"fotmob_id": [9], "player_name": ["Pape Sarr"], "team_title": ["Tottenham Hotspur"]}).to_csv(tmp_path / "fotmob_2526.csv", index=False)
    df = seasons(("Pape Matar Sarr", 2002, "Tottenham", PREV, 1397))
    assert identity.link_fotmob_ids(df, bios((9, "Pape Sarr", "2002-09-14", "Juventus")))["fotmob_id"].tolist() == [9]


def test_a_name_inside_another_is_not_a_match():
    """Betis have both Rodri and Rodrigo Riquelme, born the same year."""
    df = seasons(("Rodri", 2000, "Real Betis", OLD, 900), ("Rodrigo Riquelme", 2000, "Real Betis", PREV, 1500))
    out = identity.link_fotmob_ids(df, bios((5, "Rodrigo Riquelme", "2000-04-02", "Real Betis"))).set_index("player")
    assert np.isnan(out.at["Rodri", "fotmob_id"]) and out.at["Rodrigo Riquelme", "fotmob_id"] == 5
    assert out["pkey"].nunique() == 2


def test_contradicting_seasons_stay_apart():
    df = seasons(("Ederson", 1999, "Atalanta", PREV, 2500), ("Ederson Silva", 1999, "Atalanta", PREV, 400))
    out = identity.link_fotmob_ids(df, bios((3, "Ederson", "1999-07-07", "Atalanta")))
    assert out["pkey"].nunique() == 2 and out["fotmob_id"].notna().sum() == 1


def test_without_the_bios_file_nothing_changes():
    df = seasons(("Vitinha", 2000, "Paris Saint-Germain", PREV, 2100))
    out = identity.link_fotmob_ids(df)
    assert out["pkey"].tolist() == ["vitinha|2000"] and out["fotmob_id"].isna().all()


def test_the_season_in_progress_is_joined_on_the_id(tmp_path, monkeypatch):
    """Other name, new club, stale minutes: the id alone decides."""
    people = bios((4, "Obite N'Dicka", "1999-08-20", "Roma"), (8, "New Boy", "2008-01-01", "Genoa"))
    monkeypatch.setattr("src.valuation_model.load_bios", lambda: people)
    df = seasons(("Evan Ndicka", 1999, "Roma", CUR, 180), ("Evan Ndicka", 1999, "Roma", PREV, 3000)).assign(fotmob_id=4.0)
    out = refresh_from_understat(df, [season_file(tmp_path, [4, "Obite N'Dicka", "Roma", 900, 2], [8, "New Boy", "Genoa", 300, 1])])
    now = out[out["season"] == CUR].set_index("pkey")
    assert now.at["evan ndicka|1999", "min"] == 900 and now.at["evan ndicka|1999", "gls"] == 2
    assert now.at["new boy|2008", "min"] == 300 and len(now) == 2
    assert out.loc[out["season"] == PREV, "min"].tolist() == [3000]


def test_a_short_game_this_season_is_enough_to_refresh(tmp_path, monkeypatch):
    """A gap under a full match used to be ignored, so late substitutes stayed behind FotMob for weeks."""
    monkeypatch.setattr("src.valuation_model.load_bios", lambda: bios((4, "Late Sub", "1999-08-20", "Roma")))
    df = seasons(("Late Sub", 1999, "Roma", CUR, 150)).assign(fotmob_id=4.0)
    out = refresh_from_understat(df, [season_file(tmp_path, [4, "Late Sub", "Roma", 168, 1])])
    assert out["min"].tolist() == [168]


def _with_goals(df, *goals):
    return df.assign(gls=[float(g) for g in goals])


def test_names_with_nothing_in_common_are_matched_on_minutes_and_goals(tmp_path):
    season_file(tmp_path, [5, "Pepelu", "Valencia", 1200, 3], [6, "Juan Hernández", "Real Betis", 900, 7]).rename(tmp_path / "fotmob_2526.csv")
    pd.read_csv(tmp_path / "fotmob_2526.csv").assign(season=PREV).to_csv(tmp_path / "fotmob_2526.csv", index=False)
    df = _with_goals(seasons(("José Luis García Vayá", 1998, "Valencia", PREV, 1205), ("Cucho", 1999, "Real Betis", PREV, 900),
                             ("Other Man", 1998, "Valencia", PREV, 700)), 3, 7, 0)
    out = identity.link_fotmob_ids(df, bios((5, "Pepelu", "1998-08-11", "Valencia"), (6, "Juan Hernández", "1999-04-20", "Real Betis")))
    assert dict(zip(out["player"], out["fotmob_id"].fillna(0))) == {"Pepelu": 5, "Cucho": 6, "Other Man": 0}


def test_a_few_shared_minutes_do_not_make_two_men_one(tmp_path):
    season_file(tmp_path, [5, "Adam Masina", "Udinese", 100, 0]).rename(tmp_path / "fotmob_2526.csv")
    pd.read_csv(tmp_path / "fotmob_2526.csv").assign(season=PREV).to_csv(tmp_path / "fotmob_2526.csv", index=False)
    df = _with_goals(seasons(("Daniel Bachmann", 1994, "Udinese", PREV, 98)), 0)
    assert identity.link_fotmob_ids(df, bios((5, "Adam Masina", "1994-01-02", "Torino")))["fotmob_id"].isna().all()


def test_stale_rows_of_the_season_in_progress_do_not_stand_in_the_way(tmp_path):
    season_file(tmp_path, [5, "Andrés López", "Sevilla", 1275, 1]).rename(tmp_path / "fotmob_2526.csv")
    pd.read_csv(tmp_path / "fotmob_2526.csv").assign(season=PREV).to_csv(tmp_path / "fotmob_2526.csv", index=False)
    now = season_file(tmp_path, [5, "Andrés López", "Sevilla", 1306, 0], [7, "Chupe", "Málaga", 1205, 1])
    pd.read_csv(now).assign(season=CUR).to_csv(now, index=False)
    df = _with_goals(seasons(("Castrin", 2003, "Sevilla", PREV, 1277), ("Castrin", 2003, "Sevilla", CUR, 481),
                             ("Chupete", 2004, "Málaga", CUR, 564), ("Someone Else", 2004, "Málaga", CUR, 300)), 1, 0, 0, 0)
    out = identity.link_fotmob_ids(df, bios((5, "Andrés López", "2003-05-26", "Sevilla"), (7, "Chupe", "2004-01-01", "Málaga")))
    assert out["fotmob_id"].fillna(0).tolist() == [5, 5, 7, 0]
