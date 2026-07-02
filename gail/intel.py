"""Tribe-private intel: troop counts, building levels, incoming attacks.

This is the data no public source has — members export it from the game and
import it here. Formats supported:

troops CSV     coords,player,spear,sword,axe,archer,spy,light,marcher,heavy,
               ram,catapult,knight,snob   (header row optional; missing
               trailing columns default to 0)
buildings CSV  coords,player,hq,barracks,stable,workshop,academy,smithy,
               rally,market,timber,clay,iron,farm,warehouse,wall,watchtower,church
incomings CSV  target,origin,attacker,defender,arrival,tagged_as,notes
               (arrival as 'YYYY-MM-DD HH:MM:SS' server time)
diplomacy CSV  tag,relation[,notes]   relation in us/ally/nap/enemy
"""

from __future__ import annotations

import csv
import io
import sqlite3
import time

from .planner import parse_coord, parse_ts

TROOP_COLS = ["spear", "sword", "axe", "archer", "spy", "light",
              "marcher", "heavy", "ram", "catapult", "knight", "snob"]
BUILDING_COLS = ["hq", "barracks", "stable", "workshop", "academy", "smithy",
                 "rally", "market", "timber", "clay", "iron", "farm",
                 "warehouse", "wall", "watchtower", "church"]


def _rows(text: str, coord_first: bool = True) -> list[list[str]]:
    reader = csv.reader(io.StringIO(text))
    rows = [[c.strip() for c in row] for row in reader if any(c.strip() for c in row)]
    if not rows:
        return rows
    first = rows[0][0].lower()
    if coord_first:
        # Coordinate-keyed files: a header cell has no digits.
        if not any(ch.isdigit() for ch in first):
            rows = rows[1:]
    elif first in ("tag", "tribe", "tribe_tag"):
        rows = rows[1:]
    return rows


def import_troops(conn: sqlite3.Connection, text: str) -> int:
    now = int(time.time())
    n = 0
    with conn:
        for row in _rows(text):
            x, y = parse_coord(row[0])
            player = row[1] if len(row) > 1 else ""
            counts = [int(c or 0) for c in row[2:2 + len(TROOP_COLS)]]
            counts += [0] * (len(TROOP_COLS) - len(counts))
            conn.execute(
                f"INSERT OR REPLACE INTO troops(x, y, player, {', '.join(TROOP_COLS)}, updated_at) "
                f"VALUES ({', '.join('?' * (len(TROOP_COLS) + 4))})",
                (x, y, player, *counts, now))
            n += 1
    return n


def import_buildings(conn: sqlite3.Connection, text: str) -> int:
    now = int(time.time())
    n = 0
    with conn:
        for row in _rows(text):
            x, y = parse_coord(row[0])
            player = row[1] if len(row) > 1 else ""
            levels = [int(c) if c else None for c in row[2:2 + len(BUILDING_COLS)]]
            levels += [None] * (len(BUILDING_COLS) - len(levels))
            conn.execute(
                f"INSERT OR REPLACE INTO buildings(x, y, player, {', '.join(BUILDING_COLS)}, updated_at) "
                f"VALUES ({', '.join('?' * (len(BUILDING_COLS) + 4))})",
                (x, y, player, *levels, now))
            n += 1
    return n


def import_incomings(conn: sqlite3.Connection, text: str) -> int:
    now = int(time.time())
    n = 0
    with conn:
        for row in _rows(text):
            row += [""] * (7 - len(row))
            target, origin, attacker, defender, arrival, tagged_as, notes = row[:7]
            tx, ty = parse_coord(target)
            ox, oy = (None, None)
            if origin:
                ox, oy = parse_coord(origin)
            conn.execute(
                "INSERT INTO incomings(target_x, target_y, origin_x, origin_y, attacker, "
                "defender, arrival_ts, tagged_as, notes, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (tx, ty, ox, oy, attacker, defender, parse_ts(arrival),
                 tagged_as or "unknown", notes, now))
            n += 1
    return n


def import_diplomacy(conn: sqlite3.Connection, text: str) -> int:
    valid = {"us", "ally", "nap", "enemy"}
    n = 0
    with conn:
        for row in _rows(text, coord_first=False):
            tag = row[0]
            relation = (row[1] if len(row) > 1 else "").lower()
            if relation not in valid:
                raise ValueError(f"Bad relation {relation!r} for {tag!r}; use one of {sorted(valid)}")
            notes = row[2] if len(row) > 2 else ""
            conn.execute(
                "INSERT OR REPLACE INTO diplomacy(tribe_tag, relation, notes) VALUES (?,?,?)",
                (tag, relation, notes))
            n += 1
    return n


def clear_stale_incomings(conn: sqlite3.Connection) -> int:
    """Delete incomings that have already landed."""
    with conn:
        cur = conn.execute("DELETE FROM incomings WHERE arrival_ts < ?", (int(time.time()),))
    return cur.rowcount
