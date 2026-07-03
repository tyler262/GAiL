"""Import tribe-shared intel: troop counts, incoming attacks, building levels.

All importers take CSV files with headers (see examples/) so members can fill
them from in-game overviews or their own exports.
"""

import csv
import json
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


def import_package(conn: sqlite3.Connection, pkg: dict, source: str = "file") -> dict:
    """Import a GAiL Scout intel package (see gail/intelformat.py).

    Data is replaced per member: their troop/support/building rows are updated,
    their old incomings/commands are cleared and re-inserted. The raw package is
    kept in intel_packages so it can be re-parsed after parser upgrades.
    """
    from . import intelformat

    pkg = intelformat.reparse_package(pkg)  # apply the newest parsers to raw text
    player = (pkg.get("player") or "unknown").strip()
    sections = pkg.get("sections") or {}
    now = _now()
    counts = {}

    for row in sections.get("troops", []):
        for unit, count in (row.get("units") or {}).items():
            conn.execute(
                "INSERT INTO troops(village_x,village_y,unit,count,updated_at) "
                "VALUES(?,?,?,?,?) ON CONFLICT(village_x,village_y,unit) DO UPDATE SET "
                "count = excluded.count, updated_at = excluded.updated_at",
                (row["x"], row["y"], unit, int(count), now))
        counts["troops"] = counts.get("troops", 0) + 1

    if "support" in sections:
        conn.execute("DELETE FROM support WHERE reporter = ?", (player,))
        for row in sections["support"]:
            for unit, count in (row.get("units") or {}).items():
                if int(count):
                    conn.execute(
                        "INSERT OR REPLACE INTO support"
                        "(village_x,village_y,unit,count,reporter,updated_at) "
                        "VALUES(?,?,?,?,?,?)",
                        (row["x"], row["y"], unit, int(count), player, now))
            counts["support"] = counts.get("support", 0) + 1

    for row in sections.get("buildings", []):
        for building, level in (row.get("levels") or {}).items():
            conn.execute(
                "INSERT INTO buildings(village_x,village_y,building,level,updated_at) "
                "VALUES(?,?,?,?,?) ON CONFLICT(village_x,village_y,building) DO UPDATE SET "
                "level = excluded.level, updated_at = excluded.updated_at",
                (row["x"], row["y"], building, int(level), now))
        counts["buildings"] = counts.get("buildings", 0) + 1

    if "incomings" in sections:
        conn.execute("DELETE FROM incomings WHERE reporter = ?", (player,))
        for row in sections["incomings"]:
            conn.execute(
                "INSERT INTO incomings(target_x,target_y,origin_x,origin_y,arrival,"
                "type,note,reporter,imported_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (row["target_x"], row["target_y"], row.get("origin_x"),
                 row.get("origin_y"), row["arrival"], row.get("type", "attack"),
                 row.get("note", ""), player, now))
            counts["incomings"] = counts.get("incomings", 0) + 1

    if "commands" in sections:
        conn.execute("DELETE FROM commands WHERE player = ?", (player,))
        for row in sections["commands"]:
            conn.execute(
                "INSERT INTO commands(player,origin_x,origin_y,target_x,target_y,"
                "arrival,kind,imported_at) VALUES(?,?,?,?,?,?,?,?)",
                (player, row.get("origin_x"), row.get("origin_y"), row["target_x"],
                 row["target_y"], row["arrival"], row.get("kind", "attack"), now))
            counts["commands"] = counts.get("commands", 0) + 1

    conn.execute(
        "INSERT INTO intel_packages(player,captured_at,world,sections,raw_json,"
        "source,imported_at) VALUES(?,?,?,?,?,?,?)",
        (player, pkg.get("captured_at", ""), pkg.get("world", ""),
         ",".join(sections.keys()), json.dumps(pkg), source, now))
    conn.commit()
    return {"player": player, "counts": counts}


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
