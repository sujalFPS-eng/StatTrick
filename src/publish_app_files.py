"""Publish the data files the app reads to Neon, so a running API picks up each pipeline run.

Why: the older tabs read Neon tables, but the Ballon d'Or race, Stories, the methodology numbers and
the FotMob bios are computed from files in data/. A running API only saw new files after a git pull
and a restart. This stage copies those files into the Neon table `app_files` (name, content,
sha256, updated_at) and stamps the run as `_published_at`. The API checks that stamp every few
minutes, pulls any newer files into its own data folder and reloads (api/live_data.py).

Files: everything in data/ matching PATTERNS and under MAX_BYTES. A new data file the API needs
goes into PATTERNS. Unchanged files are skipped by hash.

Usage:
    python src/publish_app_files.py
"""
from __future__ import annotations

import hashlib
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text

from src.common import DATA_DIR

PATTERNS = ["*.json", "fotmob_*.csv", "fotmob_*.csv.gz", "understat_*.csv", "ballon_dor*.csv",
            "ucl_finals.csv", "national_tournaments.csv", "game_*.csv", "game_*.json", "game_*.json.gz", "stories*.csv", "stories*.json"]
MAX_BYTES = 10_000_000
STAMP = "_published_at"

DDL = """
CREATE TABLE IF NOT EXISTS app_files (
    name TEXT PRIMARY KEY,
    content BYTEA NOT NULL,
    sha256 TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
)"""
UPSERT = """
INSERT INTO app_files (name, content, sha256, updated_at) VALUES (:name, :content, :sha, :at)
ON CONFLICT (name) DO UPDATE SET content = EXCLUDED.content, sha256 = EXCLUDED.sha256,
                                 updated_at = EXCLUDED.updated_at"""


def files_to_publish(data_dir: Path = DATA_DIR) -> list[Path]:
    found = {p for pat in PATTERNS for p in data_dir.glob(pat) if p.is_file()}
    return sorted(p for p in found if p.stat().st_size <= MAX_BYTES)


def publish(engine, data_dir: Path = DATA_DIR) -> tuple[int, int]:
    """(files uploaded, files unchanged). One transaction, stamp last."""
    now = datetime.now(timezone.utc)
    uploaded = same = 0
    with engine.begin() as conn:
        conn.execute(text(DDL))
        known = dict(conn.execute(text("SELECT name, sha256 FROM app_files")).all())
        for path in files_to_publish(data_dir):
            content = path.read_bytes()
            sha = hashlib.sha256(content).hexdigest()
            if known.get(path.name) == sha:
                same += 1
                continue
            conn.execute(text(UPSERT), {"name": path.name, "content": content, "sha": sha, "at": now})
            uploaded += 1
        conn.execute(text(UPSERT), {"name": STAMP, "content": b"", "sha": now.isoformat(), "at": now})
    return uploaded, same


if __name__ == "__main__":
    from src.database import engine
    up, same = publish(engine)
    print(f"Published {up} changed data files to Neon app_files ({same} unchanged)")
