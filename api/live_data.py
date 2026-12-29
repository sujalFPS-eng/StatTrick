"""Keep the API's data files current without a git pull or a restart.

The pipeline publishes the data files the app reads to the Neon table `app_files`
(src/publish_app_files.py). When the API runs as a server (api.main), it reads its data files from
data/.live/ instead of data/: a copy of the repo's files, overlaid with any newer file from Neon.
api.store checks the `_published_at` stamp every few minutes and, when a run has published, refreshes
this folder and reloads everything, so every tab moves to the new stats by itself.

activate() must run before anything imports src.common (it sets STATTRICK_DATA_DIR), which is why
api.main calls it first. Tests and the pipeline never call it and keep using data/.
"""
from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

log = logging.getLogger("stattrick.api")

ROOT = Path(__file__).resolve().parents[1]
REPO_DATA = ROOT / "data"
LIVE_DIR = REPO_DATA / ".live"
STAMP = "_published_at"


def activate() -> None:
    """Serve data files from data/.live (seeded from data/ now; Neon is overlaid on each load)."""
    if os.getenv("STATTRICK_LIVE_DATA", "1") == "0":
        return
    seed()
    os.environ.setdefault("STATTRICK_DATA_DIR", str(LIVE_DIR))


def active() -> bool:
    return os.getenv("STATTRICK_DATA_DIR") == str(LIVE_DIR)


def seed(repo: Path = REPO_DATA, live: Path = LIVE_DIR) -> int:
    """Copy each repo data file that is newer than the live copy (a git pull still wins locally)."""
    live.mkdir(parents=True, exist_ok=True)
    copied = 0
    for src in repo.iterdir():
        if not src.is_file() or src.suffix == ".html":      # saved FBref pages, for the pipeline only
            continue
        dst = live / src.name
        if not dst.exists() or src.stat().st_mtime > dst.stat().st_mtime:
            shutil.copy2(src, dst)
            copied += 1
    return copied


def stale(name: str, ts: float, live: Path = LIVE_DIR) -> bool:
    """Whether Neon's copy of a file, last changed at ts, is newer than ours."""
    if name.startswith("_") or "/" in name or "\\" in name:
        return False
    dst = live / name
    return not dst.exists() or dst.stat().st_mtime < ts


def overlay(rows, live: Path = LIVE_DIR) -> int:
    """Write each (name, content, updated_at epoch) newer than the live copy. Returns files written."""
    written = 0
    for name, content, ts in rows:
        if not stale(name, ts, live):
            continue
        dst = live / name
        tmp = dst.with_suffix(dst.suffix + ".tmp")
        tmp.write_bytes(bytes(content))
        os.replace(tmp, dst)
        os.utime(dst, (ts, ts))
        written += 1
    return written


def published_stamp():
    """When the pipeline last published (epoch seconds), or None (no table yet, no database)."""
    try:
        from sqlalchemy import text
        from src.database import engine
        with engine.connect() as conn:
            row = conn.execute(text("SELECT EXTRACT(EPOCH FROM updated_at) FROM app_files WHERE name = :n"),
                               {"n": STAMP}).first()
        return float(row[0]) if row else None
    except Exception:                                                     # noqa: BLE001
        return None


def refresh():
    """Seed from the repo, overlay newer files from Neon. Returns the published stamp (or None)."""
    if not active():
        return None
    seed()
    try:
        from sqlalchemy import bindparam, text
        from src.database import engine
        with engine.connect() as conn:
            stamps = conn.execute(text("SELECT name, EXTRACT(EPOCH FROM updated_at) FROM app_files")).all()
            newer = [r[0] for r in stamps if stale(r[0], float(r[1]))]           # only fetch what changed
            rows = conn.execute(text("SELECT name, content, EXTRACT(EPOCH FROM updated_at) FROM app_files WHERE name IN :n")
                                .bindparams(bindparam("n", expanding=True)), {"n": newer}).all() if newer else []
        n = overlay([(r[0], r[1], float(r[2])) for r in rows])
        if n:
            log.info("Pulled %d newer data files from Neon", n)
    except Exception:                                                     # noqa: BLE001
        log.info("No published data files in Neon yet; using the repo's")
    return published_stamp()


# ---------------------------------------------------------------- is this version fit to take over?
# Render sends visitors to a new version only once /health says yes, and otherwise keeps the old one running (after 15
# minutes it gives up on the new one). So a version that can't load the data never replaces one that can.
GOOD = "_good_commit"
_fit = {"ok": True}


def on_trial() -> None:
    """Called at boot on Render: not fit until settle() says so."""
    if os.getenv("RENDER") and os.getenv("RENDER_GIT_COMMIT"):
        _fit["ok"] = False


def fit() -> bool:
    return _fit["ok"]


def settle(load) -> None:
    """Load the data and decide. This version is fit when it loads, when it has loaded before (then the data is to blame
    and an older version wouldn't do better) and when only the database is out (the games work without it)."""
    commit = os.getenv("RENDER_GIT_COMMIT", "")
    if not _fit["ok"] and _good_commit() == commit:             # a restart, not a new version
        _fit["ok"] = True
    try:
        load()
    except Exception as e:
        from sqlalchemy.exc import InterfaceError, OperationalError, TimeoutError as NoConnection
        if isinstance(e, (OperationalError, InterfaceError, NoConnection)):
            _fit["ok"] = True
        elif not _fit["ok"]:
            log.error("This version can't load the data, so it doesn't take over")
        raise
    if not _fit["ok"]:
        _fit["ok"] = True
        _remember(commit)


def _good_commit() -> str | None:
    try:
        from sqlalchemy import text
        from src.database import engine
        with engine.connect() as conn:
            return conn.execute(text("SELECT sha256 FROM app_files WHERE name = :n"), {"n": GOOD}).scalar()
    except Exception:                                                     # noqa: BLE001
        return None


def _remember(commit: str) -> None:
    try:
        from datetime import datetime, timezone
        from sqlalchemy import text
        from src.database import engine
        from src.publish_app_files import UPSERT
        with engine.begin() as conn:
            conn.execute(text(UPSERT), {"name": GOOD, "content": b"", "sha": commit, "at": datetime.now(timezone.utc)})
    except Exception:                                                     # noqa: BLE001
        log.warning("Couldn't note that this version works")
