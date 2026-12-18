"""SQLite data layer. One short-lived connection per operation keeps threads simple."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator

from .config import DB_PATH, ensure_dirs

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    source_type TEXT DEFAULT 'txt',
    source_filename TEXT DEFAULT '',
    source_text TEXT NOT NULL,
    style TEXT DEFAULT '日漫热血',
    aspect_ratio TEXT DEFAULT '9:16',
    status TEXT DEFAULT 'ready',
    stage TEXT DEFAULT '',
    progress INTEGER DEFAULT 0,
    error TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS characters (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    idx INTEGER DEFAULT 0,
    name TEXT DEFAULT '',
    role TEXT DEFAULT '',
    description TEXT DEFAULT '',
    appearance TEXT DEFAULT '',
    voice TEXT DEFAULT '',
    color TEXT DEFAULT '#FF4D24',
    avatar_path TEXT,
    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS episodes (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    idx INTEGER DEFAULT 0,
    title TEXT DEFAULT '',
    synopsis TEXT DEFAULT '',
    status TEXT DEFAULT 'pending',
    video_path TEXT,
    cover_path TEXT,
    comic_path TEXT,
    srt_path TEXT,
    duration REAL DEFAULT 0,
    created_at TEXT,
    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS shots (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    episode_id TEXT NOT NULL,
    idx INTEGER DEFAULT 0,
    scene TEXT DEFAULT '',
    shot_size TEXT DEFAULT '',
    camera_motion TEXT DEFAULT '',
    narration TEXT DEFAULT '',
    dialogue TEXT DEFAULT '',
    speaker TEXT DEFAULT '',
    sfx TEXT DEFAULT '',
    image_prompt TEXT DEFAULT '',
    negative_prompt TEXT DEFAULT '',
    duration REAL DEFAULT 3.8,
    image_path TEXT,
    audio_path TEXT,
    status TEXT DEFAULT 'pending',
    error TEXT DEFAULT '',
    updated_at TEXT,
    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY(episode_id) REFERENCES episodes(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS providers (
    id TEXT PRIMARY KEY,
    name TEXT DEFAULT '',
    provider_key TEXT DEFAULT 'custom',
    role TEXT DEFAULT 'text',
    base_url TEXT DEFAULT '',
    api_key_enc TEXT DEFAULT '',
    model TEXT DEFAULT '',
    priority INTEGER DEFAULT 10,
    enabled INTEGER DEFAULT 1,
    extra TEXT DEFAULT '{}',
    status_ok INTEGER DEFAULT 0,
    status_message TEXT DEFAULT '',
    quota_summary TEXT DEFAULT '',
    quota_checked_at TEXT,
    last_check_at TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS quota_offers (
    id TEXT PRIMARY KEY,
    fingerprint TEXT UNIQUE,
    provider TEXT DEFAULT '',
    title TEXT DEFAULT '',
    category TEXT DEFAULT 'text',
    summary TEXT DEFAULT '',
    benefit TEXT DEFAULT '',
    eligibility TEXT DEFAULT '',
    claim_url TEXT DEFAULT '',
    source_url TEXT DEFAULT '',
    source_type TEXT DEFAULT 'official',
    evidence TEXT DEFAULT '',
    tags TEXT DEFAULT '[]',
    steps TEXT DEFAULT '[]',
    confidence REAL DEFAULT 0.8,
    score INTEGER DEFAULT 70,
    status TEXT DEFAULT 'new',
    risk_note TEXT DEFAULT '',
    is_live INTEGER DEFAULT 0,
    first_seen_at TEXT,
    last_checked_at TEXT
);
CREATE TABLE IF NOT EXISTS quota_runs (
    id TEXT PRIMARY KEY,
    status TEXT DEFAULT 'running',
    started_at TEXT,
    finished_at TEXT,
    stats TEXT DEFAULT '{}',
    logs TEXT DEFAULT '[]',
    error TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    type TEXT DEFAULT '',
    project_id TEXT,
    status TEXT DEFAULT 'queued',
    progress INTEGER DEFAULT 0,
    stage TEXT DEFAULT '',
    message TEXT DEFAULT '',
    result TEXT DEFAULT '{}',
    logs TEXT DEFAULT '[]',
    error TEXT DEFAULT '',
    cancel_requested INTEGER DEFAULT 0,
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE INDEX IF NOT EXISTS idx_characters_project ON characters(project_id);
CREATE INDEX IF NOT EXISTS idx_episodes_project ON episodes(project_id);
CREATE INDEX IF NOT EXISTS idx_shots_episode ON shots(episode_id);
CREATE INDEX IF NOT EXISTS idx_shots_project ON shots(project_id);
CREATE INDEX IF NOT EXISTS idx_providers_role ON providers(role);
"""


def _connect() -> sqlite3.Connection:
    ensure_dirs()
    conn = sqlite3.connect(DB_PATH, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_db() as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(SCHEMA)
        # Jobs/runs that were in flight when the process died cannot resume.
        db.execute(
            "UPDATE jobs SET status='failed', error='服务重启，任务已中断，请重新发起', updated_at=strftime('%Y-%m-%dT%H:%M:%S+08:00','now','+8 hours') WHERE status IN ('queued','running')"
        )
        db.execute(
            "UPDATE quota_runs SET status='failed', error='服务重启，扫描已中断' WHERE status='running'"
        )
        db.execute(
            "UPDATE projects SET status='ready', stage='', progress=0 WHERE status IN ('queued','running')"
        )


def rows_to_dicts(rows: Any) -> list[dict]:
    return [dict(r) for r in rows]


def row_to_dict(row: Any) -> dict | None:
    return dict(row) if row is not None else None


def get_setting(db: sqlite3.Connection, key: str, default: Any = None) -> Any:
    row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(db: sqlite3.Connection, key: str, value: str) -> None:
    db.execute(
        "INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )
