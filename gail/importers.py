"""Import tribe-shared intel: troop counts, incoming attacks, building levels.

All importers take CSV files with headers (see examples/) so members can fill
them from in-game overviews or their own exports.
"""

import csv
import sqlite3
from datetime import datetime, timezone

UNITS = ("spear", "sword", "axe", "archer", "spy", "light", "marcher",
         "heavy", "ram", "catapult", "knight", "snob")

BUILDINGS = ("main", "barracks", "stable", "garage", "church", "church_f", "watchtower",
             "snob", "smithy", "place", "statue", "market", "wood", "stone", "iron",
             "farm", "storage", "hide", "wall")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def import_troops(conn: sqlite3.Connection, path: str) -> int:
    """CSV: x,y,<unit columns...> — one row per village, any subset of units."""
    n = 0
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            x, y = int(row["x"]), int(row["y"])
            for unit in UNITS:
                if unit in row and str(row[unit]).strip() != "":
                    conn.execute(
                        "INSERT INTO troops(village_x,village_y,unit,count,updated_at) "
                        "VALUES(?,?,?,?,?) "
                        "ON CONFLICT(village_x,village_y,unit) DO UPDATE SET "
                        "count = excluded.count, updated_at = excluded.updated_at",
                        (x, y, unit, int(row[unit]), _now()),
                    )
            n += 1
    conn.commit()
    return n


def import_incomings(conn: sqlite3.Connection, path: str, replace: bool = False) -> int:
    """CSV: target_x,target_y,origin_x,origin_y,arrival,type,note

    arrival is server time, 'YYYY-MM-DD HH:MM:SS'. With replace=True the
    current incoming list is cleared first (typical when re-pasting the full
    overview).
    """
    if replace:
        conn.execute("DELETE FROM incomings")
    n = 0
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            conn.execute(
                "INSERT INTO incomings(target_x,target_y,origin_x,origin_y,arrival,type,note,imported_at) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (
                    int(row["target_x"]), int(row["target_y"]),
                    int(row["origin_x"]) if row.get("origin_x") else None,
                    int(row["origin_y"]) if row.get("origin_y") else None,
                    row["arrival"].strip(),
                    (row.get("type") or "attack").strip(),
                    (row.get("note") or "").strip(),
                    _now(),
                ),
            )
            n += 1
    conn.commit()
    return n


def import_buildings(conn: sqlite3.Connection, path: str) -> int:
    """CSV long format: x,y,building,level — or wide format: x,y,<building cols>."""
    n = 0
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        long_format = "building" in fields and "level" in fields
        for row in reader:
            x, y = int(row["x"]), int(row["y"])
            if long_format:
                items = [(row["building"].strip(), int(row["level"]))]
            else:
                items = [(b, int(row[b])) for b in BUILDINGS
                         if b in row and str(row[b]).strip() != ""]
            for building, level in items:
                conn.execute(
                    "INSERT INTO buildings(village_x,village_y,building,level,updated_at) "
                    "VALUES(?,?,?,?,?) "
                    "ON CONFLICT(village_x,village_y,building) DO UPDATE SET "
                    "level = excluded.level, updated_at = excluded.updated_at",
                    (x, y, building, level, _now()),
                )
                n += 1
    conn.commit()
    return n
