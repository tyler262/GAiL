"""SQLite storage for world data and tribe intel."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS villages (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    x INTEGER NOT NULL,
    y INTEGER NOT NULL,
    player_id INTEGER NOT NULL,
    points INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_villages_coords ON villages(x, y);
CREATE INDEX IF NOT EXISTS idx_villages_player ON villages(player_id);

CREATE TABLE IF NOT EXISTS players (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    ally_id INTEGER NOT NULL,
    villages INTEGER NOT NULL,
    points INTEGER NOT NULL,
    rank INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_players_ally ON players(ally_id);

CREATE TABLE IF NOT EXISTS allies (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    tag TEXT NOT NULL,
    members INTEGER NOT NULL,
    villages INTEGER NOT NULL,
    points INTEGER NOT NULL,
    all_points INTEGER NOT NULL,
    rank INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS conquers (
    village_id INTEGER NOT NULL,
    unix_time INTEGER NOT NULL,
    new_owner INTEGER NOT NULL,
    old_owner INTEGER NOT NULL,
    PRIMARY KEY (village_id, unix_time)
);

CREATE TABLE IF NOT EXISTS od_rankings (
    kind TEXT NOT NULL,          -- 'all' | 'att' | 'def'
    player_id INTEGER NOT NULL,
    rank INTEGER NOT NULL,
    score INTEGER NOT NULL,
    PRIMARY KEY (kind, player_id)
);

CREATE TABLE IF NOT EXISTS world_config (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS unit_info (
    unit TEXT PRIMARY KEY,
    speed REAL NOT NULL,         -- minutes per field on this world
    attack INTEGER,
    carry INTEGER
);

CREATE TABLE IF NOT EXISTS sync_meta (
    dataset TEXT PRIMARY KEY,
    synced_at TEXT NOT NULL
);

-- intel submitted by tribe members --

CREATE TABLE IF NOT EXISTS troops (
    village_id INTEGER NOT NULL,
    unit TEXT NOT NULL,
    count INTEGER NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (village_id, unit)
);

CREATE TABLE IF NOT EXISTS incomings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_village_id INTEGER NOT NULL,
    arrival TEXT NOT NULL,       -- server time, ISO format
    origin_village_id INTEGER,
    attacker TEXT,
    unit_hint TEXT,              -- tagged slowest unit, e.g. 'ram', 'noble'
    reported_by TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS diplomacy (
    tag TEXT PRIMARY KEY,
    stance TEXT NOT NULL         -- 'ally' | 'enemy' | 'nap'
);

CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    author TEXT,
    text TEXT NOT NULL
);
"""


def connect(path: str = "gail.db") -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def mark_synced(conn: sqlite3.Connection, dataset: str) -> None:
    conn.execute(
        "INSERT INTO sync_meta(dataset, synced_at) VALUES(?, ?) "
        "ON CONFLICT(dataset) DO UPDATE SET synced_at = excluded.synced_at",
        (dataset, utcnow()),
    )


def sync_status(conn: sqlite3.Connection) -> dict[str, str]:
    return {
        r["dataset"]: r["synced_at"]
        for r in conn.execute("SELECT dataset, synced_at FROM sync_meta")
    }
