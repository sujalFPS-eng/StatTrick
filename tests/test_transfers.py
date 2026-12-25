"""Transfers and dated copies of the stats. No network."""
from datetime import date, timedelta

import pandas as pd

from src import snapshot_stats
from src.ingest_transfers import COLS, club_ids, find_moves, merge, to_frame


def move(**k):
    return {"playerId": 1, "name": "A", "transferDate": "2026-08-01T10:00:00Z", "fromClub": "X", "toClub": "Y", "fee": {"feeText": "fee", "value": 5e6},
            "contractExtension": False, "onLoan": False, "marketValue": 4e6, **k}


def test_moves_are_found_and_named_for_what_they_are():
    page = {"data": {"Players in": [move(), move(playerId=2, fee={"feeText": "free transfer"})], "Players out": [move(playerId=3, onLoan=True), move(playerId=4, fee=None)],
                     "Contract extension": [move(playerId=5, contractExtension=True)]}}
    f = to_frame(find_moves(page)).set_index("fotmob_id")
    assert f["kind"].to_dict() == {1: "fee", 2: "free", 3: "loan", 4: "undisclosed"} and f.at[1, "fee_eur"] == 5e6


def test_a_move_is_kept_once_and_its_fee_is_not_lost():
    first = merge(pd.DataFrame(columns=COLS), to_frame([move(fee=None)]))
    later = merge(first, to_frame([move(marketValue=9e6, transferDate="2026-08-03T10:00:00Z")]))
    again = merge(later, to_frame([move(fee=None)]))
    for d in (later, again):
        assert len(d) == 1 and d.at[0, "fee_eur"] == 5e6 and d.at[0, "kind"] == "fee" and d.at[0, "market_value_eur"] == 4e6
    assert len(merge(again, to_frame([move(transferDate="2027-08-01T10:00:00Z")]))) == 2                # back again a year later


def test_club_ids_come_from_the_table():
    assert club_ids([{"all": [{"id": 9825, "name": "Arsenal", "pts": 40, "played": 17}]}, {"id": 47}]) == {9825}


def test_what_a_player_did_in_the_last_week(tmp_path):
    day = date(2026, 12, 21)                                                                  # a Monday
    f = lambda t, g: pd.DataFrame({"fotmob_id": [1, 2], "player_name": ["A", "B"], "team_title": "X", "league": "L", "time": [t, 90], "goals": [g, 0]})      # noqa: E731
    for back, (t, g) in {60: (100, 0), 56: (180, 1), 8: (900, 5), 0: (990, 7)}.items():
        snapshot_stats.save(day - timedelta(days=back), f(t, g), tmp_path)
    assert len(list(tmp_path.glob("*.gz"))) == 3                                              # of the old ones only the Monday stays
    week = snapshot_stats.since(7, tmp_path)
    assert week["fotmob_id"].tolist() == [1] and week.at[0, "goals"] == 2 and week.at[0, "time"] == 90 and week.at[0, "days"] == 8
    assert snapshot_stats.since(300, tmp_path) is None
