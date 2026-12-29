"""Data files reach a running API without a restart. No database: synthetic files and stamps."""
import os
import time

import pandas as pd

from api import live_data, store as st
from src import publish_app_files as pub


def test_seed_copies_newer_repo_files_and_overlay_applies_newer_neon_files(tmp_path):
    repo, live = tmp_path / "data", tmp_path / "data" / ".live"
    repo.mkdir()
    (repo / "fotmob_2627.csv").write_text("old")
    assert live_data.seed(repo, live) == 1 and (live / "fotmob_2627.csv").read_text() == "old"
    later = time.time() + 60
    assert live_data.overlay([("fotmob_2627.csv", b"new", later), ("_published_at", b"", later),
                              ("../evil.csv", b"x", later)], live) == 1
    assert (live / "fotmob_2627.csv").read_text() == "new"
    assert not (tmp_path / "evil.csv").exists()
    # an older Neon copy never replaces a newer local file, and re-seeding keeps Neon's newer copy
    assert live_data.overlay([("fotmob_2627.csv", b"older", later - 3600)], live) == 0
    assert live_data.seed(repo, live) == 0 and (live / "fotmob_2627.csv").read_text() == "new"


def test_publish_picks_the_files_the_app_reads(tmp_path):
    for name in ["fotmob_2627.csv", "fotmob_ucl_2627.csv", "ballon_dor_history.csv", "model_metrics.json",
                 "players.csv", "master_scouting_db.csv"]:
        (tmp_path / name).write_text("x")
    names = [p.name for p in pub.files_to_publish(tmp_path)]
    assert names == ["ballon_dor_history.csv", "fotmob_2627.csv", "fotmob_ucl_2627.csv", "model_metrics.json"]


def test_store_reloads_when_the_pipeline_publishes(monkeypatch):
    loads = []

    def fake_reload():
        s = st.DataStore(players_raw=pd.DataFrame({"player": ["A"], "squad": ["X"], "league": ["L"],
                                                   "pos_clean": ["ST"], "last_season": ["2026-2027"]}))
        s.published_at, s.checked_at = stamps[-1], time.time()
        loads.append(s)
        return s

    stamps = [100.0]
    monkeypatch.setattr(st, "_reload", fake_reload)
    monkeypatch.setattr(live_data, "published_stamp", lambda: stamps[-1])
    st.set_store(None)
    first = st.get_store()
    assert st.get_store() is first                       # checked recently: no query, no reload
    first.checked_at -= st.STAMP_CHECK + 1
    assert st.get_store() is first
    st._refresher.join()
    assert st.get_store() is first and len(loads) == 1   # same stamp: no reload
    first.checked_at -= st.STAMP_CHECK + 1
    stamps.append(200.0)
    assert st.get_store() is first                       # nobody waits for the reload...
    st._refresher.join()
    assert st.get_store() is not first and len(loads) == 2      # ...and then everyone gets the new data


def test_a_failed_reload_keeps_the_old_data(monkeypatch):
    old = st.DataStore(players_raw=pd.DataFrame({"player": ["A"], "squad": ["X"], "league": ["L"], "pos_clean": ["ST"], "last_season": ["2026-2027"]}))
    st.set_store(old)
    old.loaded_at = old.checked_at = 0

    def broken():
        raise RuntimeError("Neon is down")
    monkeypatch.setattr(st, "_reload", broken)
    assert st.get_store() is old
    st._refresher.join()
    assert st.get_store() is old
    st.set_store(None)


def test_a_new_version_takes_over_only_when_it_works(monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy.exc import OperationalError
    from api import live_data, main
    noted, good = [], ["old"]
    monkeypatch.setattr(live_data, "_fit", {"ok": True})
    monkeypatch.setattr(live_data, "_good_commit", lambda: good[0])
    monkeypatch.setattr(live_data, "_remember", noted.append)
    api = TestClient(main.app)
    health = lambda: api.get("/health").status_code          # noqa: E731

    def boot(load):
        live_data._fit["ok"] = True
        live_data.on_trial()
        before = health()
        try:
            live_data.settle(load)
        except Exception:                                    # noqa: BLE001
            pass
        return before, health()

    def broken():
        raise KeyError("a column this version made up")

    def no_database():
        raise OperationalError("", {}, Exception("out"))

    monkeypatch.delenv("RENDER", raising=False)
    assert boot(broken) == (200, 200)                        # on your own computer it never matters
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("RENDER_GIT_COMMIT", "new")
    assert boot(broken) == (503, 503) and noted == []
    assert boot(no_database) == (503, 200) and noted == []
    assert boot(lambda: None) == (503, 200) and noted == ["new"]
    good[0] = "new"
    assert boot(broken) == (503, 200) and noted == ["new"]     # a restart: the data is to blame, not the version

    tries = []

    def second_time_lucky():
        tries.append(1)
        if len(tries) == 1:
            raise KeyError("half published")

    good[0] = "old"
    live_data.on_trial()
    monkeypatch.setattr(main, "get_store", second_time_lucky)
    monkeypatch.setattr(main, "warm", lambda _: None)
    main._preload(again=0)
    assert len(tries) == 2 and health() == 200
