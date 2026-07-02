"""SQLite storage for world data and tribe intel."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from .config import DEFAULT_DATA_DIR

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);

-- Public world data (from the server's /map/*.txt endpoints)
CREATE TABLE IF NOT EXISTS players (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    tribe_id INTEGER,
    villages INTEGER,
    points INTEGER,
    rank INTEGER
);

CREATE TABLE IF NOT EXISTS tribes (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    tag TEXT NOT NULL,
    members INTEGER,
    villages INTEGER,
    points INTEGER,
    all_points INTEGER,
    rank INTEGER
);

CREATE TABLE IF NOT EXISTS villages (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    x INTEGER NOT NULL,
    y INTEGER NOT NULL,
    player_id INTEGER,          -- 0 = barbarian
    points INTEGER
);
CREATE INDEX IF NOT EXISTS idx_villages_player ON villages(player_id);
CREATE INDEX IF NOT EXISTS idx_villages_coords ON villages(x, y);

CREATE TABLE IF NOT EXISTS conquers (
    village_id INTEGER NOT NULL,
    ts INTEGER NOT NULL,
    new_owner INTEGER NOT NULL,
    old_owner INTEGER NOT NULL,
    PRIMARY KEY (village_id, ts, new_owner)
);

CREATE TABLE IF NOT EXISTS opponents_defeated (
    player_id INTEGER NOT NULL,
    kind TEXT NOT NULL,         -- 'att' | 'def' | 'sup' | 'all'
    rank INTEGER,
    kills INTEGER,
    PRIMARY KEY (player_id, kind)
);

-- Tribe-private intel (submitted by members; not publicly scrapeable)
CREATE TABLE IF NOT EXISTS troops (
    x INTEGER NOT NULL,
    y INTEGER NOT NULL,
    player TEXT,
    spear INTEGER DEFAULT 0, sword INTEGER DEFAULT 0, axe INTEGER DEFAULT 0,
    archer INTEGER DEFAULT 0, spy INTEGER DEFAULT 0, light INTEGER DEFAULT 0,
    marcher INTEGER DEFAULT 0, heavy INTEGER DEFAULT 0, ram INTEGER DEFAULT 0,
    catapult INTEGER DEFAULT 0, knight INTEGER DEFAULT 0, snob INTEGER DEFAULT 0,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY (x, y)
);

CREATE TABLE IF NOT EXISTS buildings (
    x INTEGER NOT NULL,
    y INTEGER NOT NULL,
    player TEXT,
    hq INTEGER, barracks INTEGER, stable INTEGER, workshop INTEGER,
    academy INTEGER, smithy INTEGER, rally INTEGER, market INTEGER,
    timber INTEGER, clay INTEGER, iron INTEGER, farm INTEGER,
    warehouse INTEGER, wall INTEGER, watchtower INTEGER, church INTEGER,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY (x, y)
);

CREATE TABLE IF NOT EXISTS incomings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_x INTEGER NOT NULL,
    target_y INTEGER NOT NULL,
    origin_x INTEGER,
    origin_y INTEGER,
    attacker TEXT,
    defender TEXT,
    arrival_ts INTEGER NOT NULL, -- unix time the attack lands (server time)
    tagged_as TEXT,              -- e.g. 'nuke', 'noble', 'fake', 'unknown'
    notes TEXT,
    updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_incomings_arrival ON incomings(arrival_ts);

CREATE TABLE IF NOT EXISTS diplomacy (
    tribe_tag TEXT PRIMARY KEY,
    relation TEXT NOT NULL,      -- 'us' | 'ally' | 'nap' | 'enemy'
    notes TEXT
);
"""


def connect(data_dir: Path = DEFAULT_DATA_DIR) -> sqlite3.Connection:
    data_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(data_dir / "gail.db")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )
    conn.commit()


def get_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row["value"] if row else None


def mark_synced(conn: sqlite3.Connection, what: str) -> None:
    set_meta(conn, f"synced:{what}", str(int(time.time())))


def readonly_query(conn: sqlite3.Connection, sql: str, limit: int = 200) -> list[dict]:
    """Run a read-only SELECT for the AI's db_query tool."""
    stripped = sql.strip().rstrip(";").strip()
    if not stripped.lower().startswith(("select", "with")):
        raise ValueError("Only SELECT queries are allowed.")
    # sqlite authorizer blocks anything that isn't a read.
    def authorizer(action, *_args):
        if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION):
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    conn.set_authorizer(authorizer)
    try:
        rows = conn.execute(stripped).fetchmany(limit)
        return [dict(r) for r in rows]
    finally:
        conn.set_authorizer(None)
