"""SQLite data layer. One file, plain schema — open it with anything."""

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

-- ── public world data (synced from the game's map/ endpoints) ──────────────

CREATE TABLE IF NOT EXISTS tribes (
    id          INTEGER PRIMARY KEY,
    name        TEXT,
    tag         TEXT,
    members     INTEGER,
    villages    INTEGER,
    points      INTEGER,
    all_points  INTEGER,
    rank        INTEGER
);

CREATE TABLE IF NOT EXISTS players (
    id        INTEGER PRIMARY KEY,
    name      TEXT,
    tribe_id  INTEGER,          -- 0 = tribeless
    villages  INTEGER,
    points    INTEGER,
    rank      INTEGER
);

CREATE TABLE IF NOT EXISTS villages (
    id         INTEGER PRIMARY KEY,
    name       TEXT,
    x          INTEGER,
    y          INTEGER,
    player_id  INTEGER,         -- 0 = barbarian
    points     INTEGER,
    bonus      INTEGER
);
CREATE INDEX IF NOT EXISTS idx_villages_xy ON villages(x, y);
CREATE INDEX IF NOT EXISTS idx_villages_player ON villages(player_id);

CREATE TABLE IF NOT EXISTS conquers (
    village_id INTEGER,
    unix_time  INTEGER,
    new_owner  INTEGER,
    old_owner  INTEGER,
    PRIMARY KEY (village_id, unix_time)
);

CREATE TABLE IF NOT EXISTS kill_stats (
    kind   TEXT,                -- 'att' | 'def' | 'all'
    rank   INTEGER,
    player_id INTEGER,
    kills  INTEGER,
    PRIMARY KEY (kind, player_id)
);

-- ── tribe intel (imported from members) ────────────────────────────────────

CREATE TABLE IF NOT EXISTS troops (
    village_x  INTEGER,
    village_y  INTEGER,
    unit       TEXT,
    count      INTEGER,
    updated_at TEXT,
    PRIMARY KEY (village_x, village_y, unit)
);

CREATE TABLE IF NOT EXISTS incomings (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    target_x   INTEGER,
    target_y   INTEGER,
    origin_x   INTEGER,
    origin_y   INTEGER,
    arrival    TEXT,             -- 'YYYY-MM-DD HH:MM:SS' server time
    type       TEXT,             -- 'attack' | 'support' | 'fake?' etc.
    note       TEXT,
    imported_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_incomings_target ON incomings(target_x, target_y);

CREATE TABLE IF NOT EXISTS buildings (
    village_x INTEGER,
    village_y INTEGER,
    building  TEXT,
    level     INTEGER,
    updated_at TEXT,
    PRIMARY KEY (village_x, village_y, building)
);

CREATE TABLE IF NOT EXISTS commands (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    player     TEXT,              -- whose command (reporter)
    origin_x   INTEGER, origin_y INTEGER,
    target_x   INTEGER, target_y INTEGER,
    arrival    TEXT,              -- server time
    kind       TEXT,              -- 'attack' | 'support' | 'return'
    imported_at TEXT
);

CREATE TABLE IF NOT EXISTS support (
    village_x  INTEGER,           -- village where the support is stationed
    village_y  INTEGER,
    unit       TEXT,
    count      INTEGER,
    reporter   TEXT,              -- member who owns/reported these troops
    updated_at TEXT,
    PRIMARY KEY (village_x, village_y, unit, reporter)
);

CREATE TABLE IF NOT EXISTS intel_packages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    player      TEXT,
    captured_at TEXT,
    world       TEXT,
    sections    TEXT,             -- comma list of what was included
    raw_json    TEXT,             -- full package (re-parseable later)
    source      TEXT,             -- 'discord' | 'file'
    imported_at TEXT
);

-- ── leadership state ────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS diplomacy (
    tribe_tag TEXT PRIMARY KEY,
    relation  TEXT               -- 'ally' | 'nap' | 'enemy'
);

-- ── multi-user (server mode) ────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS users (
    username   TEXT PRIMARY KEY,
    pass_hash  TEXT,
    salt       TEXT,
    is_admin   INTEGER DEFAULT 0,
    daily_budget_usd REAL DEFAULT 3.0,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS ai_usage (
    username      TEXT,
    day           TEXT,           -- 'YYYY-MM-DD' (UTC)
    input_tokens  INTEGER DEFAULT 0,
    output_tokens INTEGER DEFAULT 0,
    cost_usd      REAL DEFAULT 0,
    PRIMARY KEY (username, day)
);
"""

# Columns added after the first release; applied to pre-existing databases.
MIGRATIONS = [
    "ALTER TABLE incomings ADD COLUMN reporter TEXT",
]


def connect(db_path: Path, readonly: bool = False) -> sqlite3.Connection:
    db_path = Path(db_path)
    if readonly:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    else:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db_path)
        conn.executescript(SCHEMA)
        for stmt in MIGRATIONS:
            try:
                conn.execute(stmt)
            except sqlite3.OperationalError:
                pass  # already applied
    conn.row_factory = sqlite3.Row
    return conn


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def get_meta(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default
