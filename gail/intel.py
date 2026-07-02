"""Tribe intel: member-submitted troop counts, incoming attacks, diplomacy.

This is the private data the public map files can't give you. Members
export it from in-game screens; officers feed it to GAiL here.
"""

from __future__ import annotations

import csv
import io
import sqlite3

from . import db, game

UNITS = ("spear", "sword", "axe", "archer", "spy", "light", "marcher",
         "heavy", "ram", "catapult", "knight", "snob", "militia")


def village_id_at(conn: sqlite3.Connection, coords: tuple[int, int]) -> int:
    row = conn.execute(
        "SELECT id FROM villages WHERE x = ? AND y = ?", coords
    ).fetchone()
    if row is None:
        raise ValueError(f"no village at {coords[0]}|{coords[1]} - run `gail sync` first")
    return row["id"]


def set_troops(conn: sqlite3.Connection, coords: tuple[int, int],
               counts: dict[str, int]) -> None:
    vid = village_id_at(conn, coords)
    now = db.utcnow()
    with conn:
        for unit, count in counts.items():
            if unit not in UNITS:
                raise ValueError(f"unknown unit {unit!r}; known: {', '.join(UNITS)}")
            conn.execute(
                "INSERT INTO troops(village_id, unit, count, updated_at) "
                "VALUES(?,?,?,?) ON CONFLICT(village_id, unit) DO UPDATE "
                "SET count = excluded.count, updated_at = excluded.updated_at",
                (vid, unit, count, now))


def import_troops_csv(conn: sqlite3.Connection, text: str) -> int:
    """Import troop counts from CSV.

    Expected header: coords,spear,sword,axe,...  (any subset of units).
    Example row: 500|500,100,50,2000,0,20,600,0,0,30,10,0,1
    """
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None or "coords" not in reader.fieldnames:
        raise ValueError("CSV needs a header row with a 'coords' column")
    n = 0
    for row in reader:
        coords = game.parse_coords(row["coords"])
        counts = {u: int(row[u]) for u in UNITS if row.get(u, "").strip() != ""}
        set_troops(conn, coords, counts)
        n += 1
    return n


def add_incoming(conn: sqlite3.Connection, target: tuple[int, int],
                 arrival: str, origin: tuple[int, int] | None = None,
                 attacker: str | None = None, unit_hint: str | None = None,
                 reported_by: str | None = None) -> int:
    target_id = village_id_at(conn, target)
    origin_id = village_id_at(conn, origin) if origin else None
    arrival_dt = game.parse_time(arrival)
    with conn:
        cur = conn.execute(
            "INSERT INTO incomings(target_village_id, arrival, "
            "origin_village_id, attacker, unit_hint, reported_by, created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (target_id, arrival_dt.strftime("%Y-%m-%d %H:%M:%S"), origin_id,
             attacker, unit_hint, reported_by, db.utcnow()))
    return cur.lastrowid


def clear_expired_incomings(conn: sqlite3.Connection, now: str) -> int:
    with conn:
        cur = conn.execute("DELETE FROM incomings WHERE arrival < ?", (now,))
    return cur.rowcount


def set_stance(conn: sqlite3.Connection, tag: str, stance: str) -> None:
    if stance not in ("ally", "enemy", "nap"):
        raise ValueError("stance must be ally, enemy, or nap")
    with conn:
        conn.execute(
            "INSERT INTO diplomacy(tag, stance) VALUES(?,?) "
            "ON CONFLICT(tag) DO UPDATE SET stance = excluded.stance",
            (tag, stance))


def remove_stance(conn: sqlite3.Connection, tag: str) -> None:
    with conn:
        conn.execute("DELETE FROM diplomacy WHERE tag = ?", (tag,))
