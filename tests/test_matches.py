"""Match pages -> one row per player and match, kept in one file per month."""
import pandas as pd

from src import ingest_matches as im


def page(match_id=7, day="2026-08-15", players=22):
    stat = lambda key, value, total=None: {"key": key, "stat": {"value": value, **({"total": total} if total is not None else {})}}      # noqa: E731
    one = lambda i: {"id": i, "name": f"P{i}", "teamId": 1 + i % 2, "teamName": "AB"[i % 2], "stats": [                                   # noqa: E731
        {"stats": {"Minutes played": stat("minutes_played", 90 if i < 21 else 0), "Touches": stat("touches", 50 + i),
                   "Accurate crosses": stat("accurate_crosses", 1, 4), "Shotmap": {"key": None, "stat": {"value": 1}}}}]}
    return {"general": {"matchId": str(match_id), "matchTimeUTCDate": f"{day}T14:00:00.000Z", "homeTeam": {"id": 1}},
            "content": {"playerStats": {str(i): one(i) for i in range(players)}, "lineup": {"homeTeam": {"starters": [{"id": 2, "positionId": 38}]}}}}


def test_a_row_for_everyone_who_played():
    rows = im.match_rows(page(), "7", "Serie A", 2026)
    assert len(rows) == 21                                        # the one with 0 minutes stayed on the bench
    p2 = next(r for r in rows if r["fotmob_id"] == 2)
    assert (p2["touches"], p2["crosses"], p2["crosses_tried"]) == (52, 1, 4)
    assert (p2["home"], p2["started"], p2["slot"], p2["season"]) == (1, 1, 38, "2026-2027")
    assert next(r for r in rows if r["fotmob_id"] == 3)["slot"] is None


def test_a_page_of_another_match_is_not_read():
    """An address of two clubs shows their newest match, not the one asked for."""
    assert im.match_rows(page(match_id=8), "7", "Serie A", 2026) == [] == im.match_rows(None, "7", "Serie A", 2026)


def test_only_matches_played_to_the_end():
    game = lambda i, day, **s: {"id": i, "status": {"utcTime": day, "finished": True, **s}}                          # noqa: E731
    props = {"fixtures": {"allMatches": [game(1, "2026-08-20"), game(2, "2026-08-15"), game(3, "2026-08-16", finished=False),
                                         game(4, "2026-08-16", awarded=True), game(5, "2026-08-16", cancelled=True)]}}
    assert [m for m, _ in im.finished(props)] == ["2", "1"] and im.finished(None) == []


def test_one_file_a_month_and_nothing_twice(tmp_path, monkeypatch):
    monkeypatch.setattr(im, "FOLDER", tmp_path / "matches")
    assert im.loaded() == set()
    im.save(im.match_rows(page(7, "2026-08-15"), "7", "Serie A", 2026) + im.match_rows(page(9, "2026-09-01"), "9", "Serie A", 2026))
    before = (tmp_path / "matches" / "2609.csv.gz").read_bytes()
    im.save(im.match_rows(page(8, "2026-08-16"), "8", "Serie A", 2026) + im.match_rows(page(7, "2026-08-15"), "7", "Serie A", 2026))
    assert sorted(f.name for f in (tmp_path / "matches").iterdir()) == ["2608.csv.gz", "2609.csv.gz"]
    aug = pd.read_csv(tmp_path / "matches" / "2608.csv.gz")
    assert len(aug) == 42 and list(aug.columns) == im.COLS and im.loaded() == {"7", "8", "9"}
    assert (tmp_path / "matches" / "2609.csv.gz").read_bytes() == before
