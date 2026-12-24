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
