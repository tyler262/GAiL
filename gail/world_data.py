"""Fetch and parse public Tribal Wars world data.

Every Tribal Wars world publishes its map data as plain-text files — the same
source TWStats scrapes:

    /map/village.txt   id,name,x,y,player_id,points,rank
    /map/player.txt    id,name,tribe_id,villages,points,rank
    /map/ally.txt      id,name,tag,members,villages,points,all_points,rank
    /map/conquer.txt   village_id,unix_ts,new_owner,old_owner
    /map/kill_att.txt  rank,player_id,kills   (opponents defeated as attacker)
    /map/kill_def.txt  rank,player_id,kills
    /map/kill_sup.txt  rank,player_id,kills
    /map/kill_all.txt  rank,player_id,kills

World settings come from /interface.php?func=get_config (XML).
Names in the txt files are URL-encoded ('+' for space).
"""

from __future__ import annotations

import sqlite3
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from .config import WorldConfig
from . import db as gdb

USER_AGENT = "GAiL/0.1 (tribe coordination tool)"


class FetchError(RuntimeError):
    pass


def fetch_text(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, OSError) as e:
        raise FetchError(f"Could not fetch {url}: {e}") from e


def _decode(name: str) -> str:
    return urllib.parse.unquote_plus(name)


# -- parsers (pure functions, tested against fixtures) -------------------

def parse_villages(text: str) -> list[tuple]:
    """-> (id, name, x, y, player_id, points)"""
    out = []
    for line in text.splitlines():
        if not line.strip():
            continue
        vid, name, x, y, player, points, *_ = line.split(",")
        out.append((int(vid), _decode(name), int(x), int(y), int(player), int(points)))
    return out


def parse_players(text: str) -> list[tuple]:
    """-> (id, name, tribe_id, villages, points, rank)"""
    out = []
    for line in text.splitlines():
        if not line.strip():
            continue
        pid, name, tribe, villages, points, rank = line.split(",")
        out.append((int(pid), _decode(name), int(tribe), int(villages), int(points), int(rank)))
    return out


def parse_tribes(text: str) -> list[tuple]:
    """-> (id, name, tag, members, villages, points, all_points, rank)"""
    out = []
    for line in text.splitlines():
        if not line.strip():
            continue
        tid, name, tag, members, villages, points, all_points, rank = line.split(",")
        out.append((int(tid), _decode(name), _decode(tag), int(members),
                    int(villages), int(points), int(all_points), int(rank)))
    return out


def parse_conquers(text: str) -> list[tuple]:
    """-> (village_id, ts, new_owner, old_owner)"""
    out = []
    for line in text.splitlines():
        if not line.strip():
            continue
        vid, ts, new_owner, old_owner = line.split(",")
        out.append((int(vid), int(ts), int(new_owner), int(old_owner)))
    return out


def parse_kills(text: str) -> list[tuple]:
    """-> (rank, player_id, kills)"""
    out = []
    for line in text.splitlines():
        if not line.strip():
            continue
        rank, pid, kills = line.split(",")
        out.append((int(rank), int(pid), int(kills)))
    return out


def parse_world_config(xml_text: str) -> dict:
    """Extract world speed settings from get_config XML."""
    root = ET.fromstring(xml_text)
    def num(path: str, default: float = 1.0) -> float:
        el = root.find(path)
        return float(el.text) if el is not None and el.text else default
    return {
        "world_speed": num("speed"),
        "unit_speed": num("unit_speed"),
    }


# -- sync -----------------------------------------------------------------

def sync(conn: sqlite3.Connection, config: WorldConfig, verbose: bool = True) -> dict:
    """Download all world data and refresh the database. Returns row counts."""
    base = config.base_url
    counts: dict[str, int] = {}

    def log(msg: str) -> None:
        if verbose:
            print(msg)

    # World settings (speed) — best effort
    try:
        cfg = parse_world_config(fetch_text(f"{base}/interface.php?func=get_config"))
        config.world_speed = cfg["world_speed"]
        config.unit_speed = cfg["unit_speed"]
        log(f"world config: speed={config.world_speed} unit_speed={config.unit_speed}")
    except (FetchError, ET.ParseError) as e:
        log(f"warning: could not fetch world config ({e}); keeping existing speeds")

    villages = parse_villages(fetch_text(f"{base}/map/village.txt"))
    players = parse_players(fetch_text(f"{base}/map/player.txt"))
    tribes = parse_tribes(fetch_text(f"{base}/map/ally.txt"))
    conquers = parse_conquers(fetch_text(f"{base}/map/conquer.txt"))

    with conn:
        conn.execute("DELETE FROM villages")
        conn.executemany(
            "INSERT INTO villages(id, name, x, y, player_id, points) VALUES (?,?,?,?,?,?)",
            villages)
        conn.execute("DELETE FROM players")
        conn.executemany(
            "INSERT INTO players(id, name, tribe_id, villages, points, rank) VALUES (?,?,?,?,?,?)",
            players)
        conn.execute("DELETE FROM tribes")
        conn.executemany(
            "INSERT INTO tribes(id, name, tag, members, villages, points, all_points, rank) "
            "VALUES (?,?,?,?,?,?,?,?)", tribes)
        conn.executemany(
            "INSERT OR IGNORE INTO conquers(village_id, ts, new_owner, old_owner) VALUES (?,?,?,?)",
            conquers)

    counts.update(villages=len(villages), players=len(players),
                  tribes=len(tribes), conquers=len(conquers))

    # Opponents-defeated rankings — best effort per file
    for kind in ("att", "def", "sup", "all"):
        try:
            kills = parse_kills(fetch_text(f"{base}/map/kill_{kind}.txt"))
        except FetchError:
            continue
        with conn:
            conn.execute("DELETE FROM opponents_defeated WHERE kind=?", (kind,))
            conn.executemany(
                "INSERT INTO opponents_defeated(player_id, kind, rank, kills) VALUES (?,?,?,?)",
                [(pid, kind, rank, k) for rank, pid, k in kills])
        counts[f"kill_{kind}"] = len(kills)

    gdb.mark_synced(conn, "world")
    log("sync complete: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    return counts
