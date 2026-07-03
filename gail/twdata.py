"""Sync the game's official world-data endpoints into SQLite.

These are the public, ~hourly-updated files every stats site (TWStats included)
is built on:

    /map/village.txt   id,name,x,y,player,points,bonus
    /map/player.txt    id,name,tribe,villages,points,rank
    /map/ally.txt      id,name,tag,members,villages,points,all_points,rank
    /map/conquer.txt   village_id,unix_time,new_owner,old_owner
    /map/kill_att.txt  rank,player_id,kills      (same for kill_def / kill_all)

World settings come from interface.php (XML):

    /interface.php?func=get_config
    /interface.php?func=get_unit_info
"""

import sqlite3
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

import requests

from . import db
from .config import Config

USER_AGENT = "GAiL/0.1 (tribe coordination tool; respects hourly cadence)"

# Classic minutes-per-field at world speed 1 / unit speed 1.  Used only as a
# fallback when get_unit_info is unreachable; normally speeds come from the world.
FALLBACK_UNIT_SPEEDS = {
    "spear": 18.0, "sword": 22.0, "axe": 18.0, "archer": 18.0,
    "spy": 9.0, "light": 10.0, "marcher": 10.0, "heavy": 11.0,
    "ram": 30.0, "catapult": 30.0, "knight": 10.0, "snob": 35.0,
}


def _fetch(cfg: Config, path: str) -> str:
    url = f"{cfg.url}/{path.lstrip('/')}"
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
    resp.raise_for_status()
    return resp.text


def _rows(text: str):
    for line in text.splitlines():
        line = line.strip()
        if line:
            yield line.split(",")


def _unquote(s: str) -> str:
    return urllib.parse.unquote_plus(s)


def sync_villages(cfg: Config, conn: sqlite3.Connection) -> int:
    text = _fetch(cfg, "map/village.txt")
    conn.execute("DELETE FROM villages")
    n = 0
    for f in _rows(text):
        conn.execute(
            "INSERT OR REPLACE INTO villages(id,name,x,y,player_id,points,bonus) "
            "VALUES(?,?,?,?,?,?,?)",
            (int(f[0]), _unquote(f[1]), int(f[2]), int(f[3]), int(f[4]), int(f[5]),
             int(f[6]) if len(f) > 6 else 0),
        )
        n += 1
    return n


def sync_players(cfg: Config, conn: sqlite3.Connection) -> int:
    text = _fetch(cfg, "map/player.txt")
    conn.execute("DELETE FROM players")
    n = 0
    for f in _rows(text):
        conn.execute(
            "INSERT OR REPLACE INTO players(id,name,tribe_id,villages,points,rank) "
            "VALUES(?,?,?,?,?,?)",
            (int(f[0]), _unquote(f[1]), int(f[2]), int(f[3]), int(f[4]), int(f[5])),
        )
        n += 1
    return n


def sync_tribes(cfg: Config, conn: sqlite3.Connection) -> int:
    text = _fetch(cfg, "map/ally.txt")
    conn.execute("DELETE FROM tribes")
    n = 0
    for f in _rows(text):
        conn.execute(
            "INSERT OR REPLACE INTO tribes(id,name,tag,members,villages,points,all_points,rank) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (int(f[0]), _unquote(f[1]), _unquote(f[2]), int(f[3]), int(f[4]),
             int(f[5]), int(f[6]), int(f[7])),
        )
        n += 1
    return n


def sync_conquers(cfg: Config, conn: sqlite3.Connection) -> int:
    text = _fetch(cfg, "map/conquer.txt")
    n = 0
    for f in _rows(text):
        conn.execute(
            "INSERT OR IGNORE INTO conquers(village_id,unix_time,new_owner,old_owner) "
            "VALUES(?,?,?,?)",
            (int(f[0]), int(f[1]), int(f[2]), int(f[3])),
        )
        n += 1
    return n


def sync_kill_stats(cfg: Config, conn: sqlite3.Connection) -> int:
    n = 0
    for kind in ("att", "def", "all"):
        try:
            text = _fetch(cfg, f"map/kill_{kind}.txt")
        except requests.RequestException:
            continue  # some worlds don't publish all three
        conn.execute("DELETE FROM kill_stats WHERE kind = ?", (kind,))
        for f in _rows(text):
            conn.execute(
                "INSERT OR REPLACE INTO kill_stats(kind,rank,player_id,kills) VALUES(?,?,?,?)",
                (kind, int(f[0]), int(f[1]), int(f[2])),
            )
            n += 1
    return n


def sync_world_config(cfg: Config, conn: sqlite3.Connection) -> None:
    """Store world config + per-unit speeds (minutes per field, world-adjusted)."""
    try:
        config_xml = _fetch(cfg, "interface.php?func=get_config")
        db.set_meta(conn, "world_config_xml", config_xml)
        root = ET.fromstring(config_xml)
        for key in ("speed", "unit_speed"):
            el = root.find(key)
            if el is not None and el.text:
                db.set_meta(conn, f"config_{key}", el.text.strip())
    except (requests.RequestException, ET.ParseError):
        pass

    speeds = {}
    try:
        unit_xml = _fetch(cfg, "interface.php?func=get_unit_info")
        db.set_meta(conn, "unit_info_xml", unit_xml)
        root = ET.fromstring(unit_xml)
        for unit_el in root:
            speed_el = unit_el.find("speed")
            if speed_el is not None and speed_el.text:
                speeds[unit_el.tag] = float(speed_el.text)
    except (requests.RequestException, ET.ParseError):
        pass

    if not speeds:
        # Scale classic speeds by world settings if we got the config,
        # otherwise use classic values as-is.
        try:
            world_speed = float(db.get_meta(conn, "config_speed", "1") or 1)
            unit_modifier = float(db.get_meta(conn, "config_unit_speed", "1") or 1)
        except ValueError:
            world_speed = unit_modifier = 1.0
        factor = world_speed * unit_modifier or 1.0
        speeds = {u: s / factor for u, s in FALLBACK_UNIT_SPEEDS.items()}

    import json
    db.set_meta(conn, "unit_speeds", json.dumps(speeds))


def get_unit_speeds(conn: sqlite3.Connection) -> dict:
    import json
    raw = db.get_meta(conn, "unit_speeds", "")
    if raw:
        return json.loads(raw)
    return dict(FALLBACK_UNIT_SPEEDS)


def sync_all(cfg: Config, conn: sqlite3.Connection, log=print) -> None:
    started = time.time()
    log(f"Syncing world data from {cfg.url} ...")
    sync_world_config(cfg, conn)
    log("  world config + unit speeds ok")
    log(f"  tribes:   {sync_tribes(cfg, conn):>7}")
    log(f"  players:  {sync_players(cfg, conn):>7}")
    log(f"  villages: {sync_villages(cfg, conn):>7}")
    log(f"  conquers: {sync_conquers(cfg, conn):>7}")
    log(f"  kills:    {sync_kill_stats(cfg, conn):>7}")
    db.set_meta(conn, "last_sync_utc", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    conn.commit()
    log(f"Done in {time.time() - started:.1f}s -> {cfg.db_path}")
