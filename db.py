"""SQLite persistence layer for API job tracking."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

DB_PATH = Path(__file__).parent / "wp_scrapper.db"

_local = threading.local()


def _get_conn() -> sqlite3.Connection:
    """Return a thread-local SQLite connection."""
    if not hasattr(_local, "conn") or _local.conn is None:
        _local.conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        _local.conn.row_factory = sqlite3.Row
        _local.conn.execute("PRAGMA journal_mode=WAL")
    return _local.conn


def init_db() -> None:
    """Create the jobs table if it doesn't exist."""
    conn = _get_conn()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS jobs (
            id          TEXT PRIMARY KEY,
            status      TEXT NOT NULL DEFAULT 'queued',
            config      TEXT NOT NULL,
            progress    TEXT,
            stats       TEXT,
            error       TEXT,
            created_at  TEXT NOT NULL,
            updated_at  TEXT NOT NULL
        )
        """
    )
    conn.commit()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def create_job(job_id: str, config_dict: dict) -> dict:
    conn = _get_conn()
    now = _now()
    conn.execute(
        "INSERT INTO jobs (id, status, config, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        (job_id, "queued", json.dumps(config_dict), now, now),
    )
    conn.commit()
    return get_job(job_id)


def get_job(job_id: str) -> Optional[dict]:
    conn = _get_conn()
    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if row is None:
        return None
    return _row_to_dict(row)


def list_jobs(limit: int = 50, offset: int = 0) -> list[dict]:
    conn = _get_conn()
    rows = conn.execute(
        "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ? OFFSET ?",
        (limit, offset),
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


def update_job_status(job_id: str, status: str, **kwargs) -> None:
    conn = _get_conn()
    sets = ["status = ?", "updated_at = ?"]
    params: list = [status, _now()]

    if "progress" in kwargs:
        sets.append("progress = ?")
        params.append(json.dumps(kwargs["progress"]) if kwargs["progress"] else None)
    if "stats" in kwargs:
        sets.append("stats = ?")
        params.append(json.dumps(kwargs["stats"]) if kwargs["stats"] else None)
    if "error" in kwargs:
        sets.append("error = ?")
        params.append(kwargs["error"])

    params.append(job_id)
    conn.execute(f"UPDATE jobs SET {', '.join(sets)} WHERE id = ?", params)
    conn.commit()


def delete_job(job_id: str) -> bool:
    conn = _get_conn()
    cursor = conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
    conn.commit()
    return cursor.rowcount > 0


def _row_to_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    for field in ("config", "progress", "stats"):
        if d.get(field):
            d[field] = json.loads(d[field])
    return d
