"""Sync public world data from the Tribal Wars map endpoints.

These are the same official data files TWStats aggregates:

    /map/village.txt   id,name,x,y,player_id,points,rank
    /map/player.txt    id,name,ally_id,villages,points,rank
    /map/ally.txt      id,name,tag,members,villages,points,all_points,rank
    /map/conquer.txt   village_id,unix_timestamp,new_owner,old_owner
    /map/kill_all.txt  rank,player_id,kills   (also kill_att / kill_def)
    /interface.php?func=get_config     world settings XML
    /interface.php?func=get_unit_info  unit stats XML (speed = min/field)

Text fields in the map files are URL-encoded.
"""

from __future__ import annotations

import sqlite3
import xml.etree.ElementTree as ET
from urllib.parse import unquote_plus

import requests

from . import db

USER_AGENT = "GAiL/0.1 (tribe coordination tool)"


def _fetch(base_url: str, path: str) -> str:
    resp = requests.get(
        f"{base_url}{path}", headers={"User-Agent": USER_AGENT}, timeout=30
    )
    resp.raise_for_status()
    return resp.text


def _rows(text: str) -> list[list[str]]:
    return [line.split(",") for line in text.splitlines() if line.strip()]


# ---------- parsers (pure, unit-testable) ----------

def parse_villages(text: str) -> list[tuple]:
    out = []
    for f in _rows(text):
        out.append((int(f[0]), unquote_plus(f[1]), int(f[2]), int(f[3]),
                    int(f[4]), int(f[5])))
    return out


def parse_players(text: str) -> list[tuple]:
    out = []
    for f in _rows(text):
        out.append((int(f[0]), unquote_plus(f[1]), int(f[2]), int(f[3]),
                    int(f[4]), int(f[5])))
    return out


def parse_allies(text: str) -> list[tuple]:
    out = []
    for f in _rows(text):
        out.append((int(f[0]), unquote_plus(f[1]), unquote_plus(f[2]),
                    int(f[3]), int(f[4]), int(f[5]), int(f[6]), int(f[7])))
    return out


def parse_conquers(text: str) -> list[tuple]:
    out = []
    for f in _rows(text):
        out.append((int(f[0]), int(f[1]), int(f[2]), int(f[3])))
    return out


def parse_kills(text: str) -> list[tuple]:
    """kill_*.txt: rank, player_id, kills."""
    out = []
    for f in _rows(text):
        out.append((int(f[1]), int(f[0]), int(f[2])))  # player_id, rank, score
    return out


def parse_world_config(xml_text: str) -> dict[str, str]:
    """Flatten the get_config XML into dotted keys, e.g. 'speed', 'night.active'."""
    root = ET.fromstring(xml_text)
    flat: dict[str, str] = {}

    def walk(el: ET.Element, prefix: str) -> None:
        children = list(el)
        if not children:
            flat[prefix] = (el.text or "").strip()
            return
        for child in children:
            key = f"{prefix}.{child.tag}" if prefix else child.tag
            walk(child, key)

    for child in root:
        walk(child, child.tag)
    return flat


def parse_unit_info(xml_text: str) -> list[tuple]:
    """Returns (unit, speed_min_per_field, attack, carry) per unit."""
    root = ET.fromstring(xml_text)
    out = []
    for unit_el in root:
        def num(tag: str) -> float | None:
            el = unit_el.find(tag)
            if el is None or el.text is None:
                return None
            return float(el.text)

        speed = num("speed")
        if speed is None:
            continue
        attack = num("attack")
        carry = num("carry")
        out.append((unit_el.tag, speed,
                    int(attack) if attack is not None else None,
                    int(carry) if carry is not None else None))
    return out


# ---------- sync ----------

def sync_all(conn: sqlite3.Connection, base_url: str,
             progress=print) -> None:
    """Fetch every dataset and replace the local copy."""
    progress(f"Syncing world data from {base_url} ...")

    villages = parse_villages(_fetch(base_url, "/map/village.txt"))
    with conn:
        conn.execute("DELETE FROM villages")
        conn.executemany(
            "INSERT INTO villages(id, name, x, y, player_id, points) "
            "VALUES(?,?,?,?,?,?)",
            [(v[0], v[1], v[2], v[3], v[4], v[5]) for v in villages])
        db.mark_synced(conn, "villages")
    progress(f"  villages: {len(villages)}")

    players = parse_players(_fetch(base_url, "/map/player.txt"))
    with conn:
        conn.execute("DELETE FROM players")
        conn.executemany(
            "INSERT INTO players(id, name, ally_id, villages, points, rank) "
            "VALUES(?,?,?,?,?,?)", players)
        db.mark_synced(conn, "players")
    progress(f"  players: {len(players)}")

    allies = parse_allies(_fetch(base_url, "/map/ally.txt"))
    with conn:
        conn.execute("DELETE FROM allies")
        conn.executemany(
            "INSERT INTO allies(id, name, tag, members, villages, points, "
            "all_points, rank) VALUES(?,?,?,?,?,?,?,?)", allies)
        db.mark_synced(conn, "allies")
    progress(f"  tribes: {len(allies)}")

    conquers = parse_conquers(_fetch(base_url, "/map/conquer.txt"))
    with conn:
        conn.execute("DELETE FROM conquers")
        conn.executemany(
            "INSERT OR IGNORE INTO conquers(village_id, unix_time, new_owner, "
            "old_owner) VALUES(?,?,?,?)", conquers)
        db.mark_synced(conn, "conquers")
    progress(f"  conquers: {len(conquers)}")

    for kind, path in (("all", "/map/kill_all.txt"),
                       ("att", "/map/kill_att.txt"),
                       ("def", "/map/kill_def.txt")):
        kills = parse_kills(_fetch(base_url, path))
        with conn:
            conn.execute("DELETE FROM od_rankings WHERE kind = ?", (kind,))
            conn.executemany(
                "INSERT INTO od_rankings(kind, player_id, rank, score) "
                f"VALUES('{kind}',?,?,?)", kills)
        progress(f"  OD ({kind}): {len(kills)}")
    db.mark_synced(conn, "od_rankings")

    config = parse_world_config(_fetch(base_url, "/interface.php?func=get_config"))
    with conn:
        conn.execute("DELETE FROM world_config")
        conn.executemany(
            "INSERT INTO world_config(key, value) VALUES(?,?)",
            list(config.items()))
        db.mark_synced(conn, "world_config")
    progress(f"  world config: {len(config)} settings")

    units = parse_unit_info(_fetch(base_url, "/interface.php?func=get_unit_info"))
    with conn:
        conn.execute("DELETE FROM unit_info")
        conn.executemany(
            "INSERT INTO unit_info(unit, speed, attack, carry) VALUES(?,?,?,?)",
            units)
        db.mark_synced(conn, "unit_info")
    progress(f"  units: {len(units)}")
    progress("Sync complete.")
