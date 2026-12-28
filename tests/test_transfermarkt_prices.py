import pandas as pd
import pytest

from src import transfermarkt_prices as tp


@pytest.fixture
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(tp, "VALUES", tmp_path / "v.csv")
    monkeypatch.setattr(tp, "HISTORY", tmp_path / "h.csv.gz")
    monkeypatch.setattr(tp, "today", lambda: pd.Timestamp("2026-12-28").date())
    return tmp_path


def copy():
    return pd.DataFrame({"player_id": [11, 12, 13, 14], "name": ["Kylian Mbappé", "Vítor Ferreira", "Somebody Else", "Banned Player"],
                         "date_of_birth": ["1998-12-20", "2000-02-13", "2001-01-01", "1999-09-09"], "market_value_eur": [200e6, 140e6, 5e6, 0],
                         "market_value_date": ["2026-07-22", "2026-10-01", "2026-06-01", "2026-06-01"],
                         "previous_market_value_eur": [180e6, 110e6, None, 1e6], "previous_market_value_date": ["2026-03-01", "2026-06-01", None, "2025-06-01"]})


OURS = pd.DataFrame({"fotmob_id": [1, 2, 4], "name": ["Kylian Mbappe", "Vitor Machado Ferreira", "Banned Player"],
                     "date_of_birth": ["1998-12-20", "2000-02-13", "1999-09-09"]})


def test_players_are_matched_by_name_and_birth_date(files):
    assert tp.link(copy(), OURS) == {11: 1, 12: 2, 14: 4}
    assert tp.link(copy(), OURS.assign(date_of_birth="1990-01-01")) == {}


def test_the_average_uses_whichever_price_there_is(files):
    tp.write(copy(), "2026-11-19", OURS)
    got = tp.average(pd.Series([1, 2, 3, 4]), pd.Series([120e6, None, 7e6, 2e6]))
    assert list(got) == [160e6, 140e6, 7e6, 2e6]                     # nobody is worth 0: that is a missing price


def test_an_old_copy_stops_counting(files):
    tp.write(copy(), "2025-11-19", OURS)
    assert tp.average(pd.Series([1]), pd.Series([120e6]))[0] == 120e6


def test_the_history_ends_at_the_price_on_the_page(files):
    tp.write(copy(), "2026-11-19", OURS)
    f = pd.DataFrame({"fotmob_id": [1, 1, 1, 9], "date": ["2026-01-01", "2026-04-01", "2026-08-01", "2026-04-01"], "value": [100e6, 110e6, 120e6, 3e6]})
    h = tp.average_history(f)
    line = h[h["fotmob_id"] == 1]
    assert list(line["date"]) == ["2026-03-01", "2026-04-01", "2026-07-22", "2026-08-01"]       # starts when both have a price
    assert list(line["value"]) == [140e6, 145e6, 155e6, 160e6]
    assert list(h.loc[h["fotmob_id"] == 9, "value"]) == [3e6]


def test_a_copy_that_looks_wrong_is_refused():
    assert not tp.sound(copy())
    big = pd.concat([copy()] * 600, ignore_index=True).assign(market_value_eur=5e6)
    assert not tp.sound(big) and tp.sound(big.assign(market_value_eur=[2e8] + [5e6] * (len(big) - 1)))
