"""Tools the AI leader uses to see the world.

Each function is exposed to Claude via the SDK tool runner. They read the
local SQLite database (world data synced from the map endpoints + intel
submitted by members) and return compact JSON.
"""

from __future__ import annotations

import json
import sqlite3

from anthropic import beta_tool

from . import db as db_module
from . import game, intel

# Set by leader.py before the tool runner starts.
_conn: sqlite3.Connection | None = None


def bind(conn: sqlite3.Connection) -> None:
    global _conn
    _conn = conn


def conn() -> sqlite3.Connection:
    if _conn is None:
        raise RuntimeError("tools not bound to a database")
    return _conn


def _j(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)


def _player_row(r: sqlite3.Row) -> dict:
    c = conn()
    ally = c.execute("SELECT tag FROM allies WHERE id = ?", (r["ally_id"],)).fetchone()
    od = {
        row["kind"]: {"rank": row["rank"], "score": row["score"]}
        for row in c.execute(
            "SELECT kind, rank, score FROM od_rankings WHERE player_id = ?",
            (r["id"],))
    }
    return {
        "name": r["name"], "tribe": ally["tag"] if ally else None,
        "villages": r["villages"], "points": r["points"], "rank": r["rank"],
        "opponents_defeated": od,
    }


@beta_tool
def world_status() -> str:
    """Get world settings, unit speeds, dataset sizes, and when each dataset was last synced. Call this first to understand the world you are leading on."""
    c = conn()
    counts = {
        t: c.execute(f"SELECT COUNT(*) AS n FROM {t}").fetchone()["n"]
        for t in ("villages", "players", "allies", "conquers", "troops", "incomings")
    }
    config = {
        r["key"]: r["value"]
        for r in c.execute(
            "SELECT key, value FROM world_config WHERE key IN "
            "('speed', 'unit_speed', 'moral', 'night.active', "
            "'game.church', 'game.watchtower', 'snob.max_dist')")
    }
    return _j({
        "world_config": config,
        "unit_speeds_min_per_field": game.unit_speeds(c),
        "dataset_sizes": counts,
        "last_synced": db_module.sync_status(c),
    })


@beta_tool
def find_player(name: str) -> str:
    """Look up a player by name (case-insensitive, partial match allowed). Returns profile, tribe, rank, and opponents-defeated stats.

    Args:
        name: Player name or part of it.
    """
    c = conn()
    rows = c.execute(
        "SELECT * FROM players WHERE name LIKE ? ORDER BY points DESC LIMIT 5",
        (f"%{name}%",)).fetchall()
    if not rows:
        return _j({"error": f"no player matching {name!r}"})
    return _j([_player_row(r) for r in rows])


@beta_tool
def find_tribe(tag: str) -> str:
    """Look up a tribe by tag or name (partial match). Returns tribe stats, diplomatic stance, and full member list sorted by points.

    Args:
        tag: Tribe tag or name, or part of it.
    """
    c = conn()
    r = c.execute(
        "SELECT * FROM allies WHERE tag LIKE ? OR name LIKE ? "
        "ORDER BY points DESC LIMIT 1", (f"%{tag}%", f"%{tag}%")).fetchone()
    if r is None:
        return _j({"error": f"no tribe matching {tag!r}"})
    stance = c.execute(
        "SELECT stance FROM diplomacy WHERE tag = ?", (r["tag"],)).fetchone()
    members = [
        {"name": m["name"], "points": m["points"], "villages": m["villages"],
         "rank": m["rank"]}
        for m in c.execute(
            "SELECT * FROM players WHERE ally_id = ? ORDER BY points DESC",
            (r["id"],))
    ]
    return _j({
        "tag": r["tag"], "name": r["name"], "rank": r["rank"],
        "members": r["members"], "villages": r["villages"],
        "points": r["points"], "all_points": r["all_points"],
        "stance": stance["stance"] if stance else "unknown",
        "member_list": members,
    })


@beta_tool
def player_villages(name: str) -> str:
    """List all villages of a player (exact name match), with coordinates and points.

    Args:
        name: Exact player name.
    """
    c = conn()
    p = c.execute("SELECT * FROM players WHERE name = ? COLLATE NOCASE",
                  (name,)).fetchone()
    if p is None:
        return _j({"error": f"no player named {name!r}"})
    villages = [
        {"name": v["name"], "coords": f"{v['x']}|{v['y']}", "points": v["points"]}
        for v in c.execute(
            "SELECT * FROM villages WHERE player_id = ? ORDER BY points DESC",
            (p["id"],))
    ]
    return _j({"player": p["name"], "village_count": len(villages),
               "villages": villages})


@beta_tool
def villages_near(coords: str, radius: float, stance: str = "any") -> str:
    """Find villages within a radius of coordinates, optionally filtered by diplomatic stance of the owner's tribe.

    Args:
        coords: Center coordinates like '500|500'.
        radius: Max distance in fields.
        stance: Filter - 'enemy', 'ally', 'nap', 'barbarian', or 'any'.
    """
    c = conn()
    x, y = game.parse_coords(coords)
    r = int(radius) + 1
    rows = c.execute(
        "SELECT v.*, p.name AS player_name, a.tag AS tribe_tag, d.stance "
        "FROM villages v "
        "LEFT JOIN players p ON p.id = v.player_id "
        "LEFT JOIN allies a ON a.id = p.ally_id "
        "LEFT JOIN diplomacy d ON d.tag = a.tag "
        "WHERE v.x BETWEEN ? AND ? AND v.y BETWEEN ? AND ?",
        (x - r, x + r, y - r, y + r)).fetchall()
    out = []
    for v in rows:
        dist = game.distance((x, y), (v["x"], v["y"]))
        if dist > radius:
            continue
        v_stance = "barbarian" if v["player_id"] == 0 else (v["stance"] or "unknown")
        if stance != "any" and v_stance != stance:
            continue
        out.append({
            "coords": f"{v['x']}|{v['y']}", "name": v["name"],
            "points": v["points"], "owner": v["player_name"],
            "tribe": v["tribe_tag"], "stance": v_stance,
            "distance": round(dist, 1),
        })
    out.sort(key=lambda o: o["distance"])
    return _j({"center": coords, "radius": radius, "found": len(out),
               "villages": out[:80]})


@beta_tool
def travel_time(origin: str, target: str, units: str = "all") -> str:
    """Compute travel time between two villages for one or more unit types, using this world's real speed settings.

    Args:
        origin: Origin coordinates like '480|520'.
        target: Target coordinates like '500|500'.
        units: Comma-separated unit names (e.g. 'ram,snob,light'), or 'all'.
    """
    c = conn()
    o = game.parse_coords(origin)
    t = game.parse_coords(target)
    speeds = game.unit_speeds(c)
    names = list(speeds) if units == "all" else [u.strip() for u in units.split(",")]
    dist = game.distance(o, t)
    times = {}
    for u in names:
        if u not in speeds:
            times[u] = f"unknown unit (known: {', '.join(sorted(speeds))})"
        else:
            times[u] = game.format_td(game.travel_time(c, o, t, u))
    return _j({"origin": origin, "target": target,
               "distance_fields": round(dist, 2), "travel_times": times})


@beta_tool
def plan_launch_times(origins: str, target: str, unit: str,
                      landing_time: str) -> str:
    """Compute the exact launch time for each origin village so all attacks land together at the given time. Sorted by launch time (earliest first). Army speed is set by its slowest unit - pass that unit.

    Args:
        origins: Semicolon-separated origin coordinates, e.g. '480|520;490|510;501|499'.
        target: Target coordinates like '500|500'.
        unit: Slowest unit in each army (e.g. 'ram' for nukes, 'snob' for noble trains).
        landing_time: Desired landing time in server time, 'YYYY-MM-DD HH:MM:SS'.
    """
    c = conn()
    origin_list = [game.parse_coords(o) for o in origins.split(";") if o.strip()]
    plan = game.launch_plan(c, origin_list, game.parse_coords(target), unit,
                            game.parse_time(landing_time))
    return _j({"landing_time": landing_time, "unit": unit, "plan": plan})


@beta_tool
def get_troops(player_or_coords: str) -> str:
    """Get reported troop counts, either for one village ('500|500') or all villages of a player (by name). This is member-submitted intel and may be stale - check updated_at.

    Args:
        player_or_coords: Village coordinates like '500|500', or a player name.
    """
    c = conn()
    try:
        x, y = game.parse_coords(player_or_coords)
        where, params = "v.x = ? AND v.y = ?", (x, y)
    except ValueError:
        where, params = ("v.player_id = (SELECT id FROM players WHERE "
                         "name = ? COLLATE NOCASE)", (player_or_coords,))
    rows = c.execute(
        f"SELECT v.x, v.y, v.name, t.unit, t.count, t.updated_at "
        f"FROM troops t JOIN villages v ON v.id = t.village_id WHERE {where}",
        params).fetchall()
    if not rows:
        return _j({"error": f"no troop intel for {player_or_coords!r}"})
    by_village: dict[str, dict] = {}
    for r in rows:
        key = f"{r['x']}|{r['y']}"
        v = by_village.setdefault(
            key, {"coords": key, "village": r["name"], "units": {},
                  "updated_at": r["updated_at"]})
        v["units"][r["unit"]] = r["count"]
        v["updated_at"] = max(v["updated_at"], r["updated_at"])
    return _j(list(by_village.values()))


@beta_tool
def tribe_troop_summary(tag: str) -> str:
    """Sum all reported troops across a tribe - the tribe's total offensive/defensive capacity on paper. Only counts villages with submitted intel.

    Args:
        tag: Tribe tag.
    """
    c = conn()
    rows = c.execute(
        "SELECT t.unit, SUM(t.count) AS total, COUNT(DISTINCT t.village_id) AS nv "
        "FROM troops t JOIN villages v ON v.id = t.village_id "
        "JOIN players p ON p.id = v.player_id "
        "JOIN allies a ON a.id = p.ally_id "
        "WHERE a.tag = ? GROUP BY t.unit", (tag,)).fetchall()
    if not rows:
        return _j({"error": f"no troop intel for tribe {tag!r}"})
    return _j({"tribe": tag,
               "villages_reporting": max(r["nv"] for r in rows),
               "totals": {r["unit"]: r["total"] for r in rows}})


@beta_tool
def list_incomings() -> str:
    """List all reported incoming attacks on tribe members, sorted by arrival time. Includes target, attacker, and tagged unit type where known."""
    c = conn()
    rows = c.execute(
        "SELECT i.*, tv.x AS tx, tv.y AS ty, tv.name AS tname, "
        "tp.name AS defender, ov.x AS ox, ov.y AS oy "
        "FROM incomings i "
        "JOIN villages tv ON tv.id = i.target_village_id "
        "LEFT JOIN players tp ON tp.id = tv.player_id "
        "LEFT JOIN villages ov ON ov.id = i.origin_village_id "
        "ORDER BY i.arrival").fetchall()
    return _j([{
        "target": f"{r['tx']}|{r['ty']}", "village": r["tname"],
        "defender": r["defender"], "arrival": r["arrival"],
        "origin": f"{r['ox']}|{r['oy']}" if r["ox"] is not None else None,
        "attacker": r["attacker"], "tagged_as": r["unit_hint"],
        "reported_by": r["reported_by"],
    } for r in rows])


@beta_tool
def recent_conquers(hours: int = 24, tribe_tag: str = "") -> str:
    """List recent village conquers on the world, optionally only those involving a specific tribe (gained or lost).

    Args:
        hours: Look back this many hours.
        tribe_tag: If set, only conquers where the new or old owner belongs to this tribe.
    """
    import time as _time
    c = conn()
    since = int(_time.time()) - hours * 3600
    rows = c.execute(
        "SELECT c.*, v.name AS vname, v.x, v.y, "
        "np.name AS new_name, na.tag AS new_tribe, "
        "op.name AS old_name, oa.tag AS old_tribe "
        "FROM conquers c "
        "JOIN villages v ON v.id = c.village_id "
        "LEFT JOIN players np ON np.id = c.new_owner "
        "LEFT JOIN allies na ON na.id = np.ally_id "
        "LEFT JOIN players op ON op.id = c.old_owner "
        "LEFT JOIN allies oa ON oa.id = op.ally_id "
        "WHERE c.unix_time >= ? ORDER BY c.unix_time DESC", (since,)).fetchall()
    out = []
    for r in rows:
        if tribe_tag and tribe_tag not in (r["new_tribe"], r["old_tribe"]):
            continue
        out.append({
            "village": f"{r['vname']} ({r['x']}|{r['y']})",
            "taken_by": r["new_name"], "taker_tribe": r["new_tribe"],
            "lost_by": r["old_name"] or "barbarian",
            "loser_tribe": r["old_tribe"], "unix_time": r["unix_time"],
        })
    return _j({"hours": hours, "count": len(out), "conquers": out[:100]})


@beta_tool
def list_diplomacy() -> str:
    """List all tribes with a recorded diplomatic stance (ally / enemy / nap)."""
    c = conn()
    rows = c.execute(
        "SELECT d.tag, d.stance, a.name, a.points, a.members, a.rank "
        "FROM diplomacy d LEFT JOIN allies a ON a.tag = d.tag "
        "ORDER BY d.stance, a.rank").fetchall()
    return _j([dict(r) for r in rows])


@beta_tool
def save_note(text: str, author: str = "GAiL") -> str:
    """Save a persistent note (op plans, observations, decisions) for future sessions.

    Args:
        text: The note content.
        author: Who wrote it.
    """
    c = conn()
    with c:
        c.execute("INSERT INTO notes(created_at, author, text) VALUES(?,?,?)",
                  (db_module.utcnow(), author, text))
    return _j({"saved": True})


@beta_tool
def list_notes(limit: int = 20) -> str:
    """Read the most recent saved notes (plans, observations, decisions from earlier sessions).

    Args:
        limit: Max notes to return.
    """
    c = conn()
    rows = c.execute(
        "SELECT created_at, author, text FROM notes ORDER BY id DESC LIMIT ?",
        (limit,)).fetchall()
    return _j([dict(r) for r in rows])


ALL_TOOLS = [
    world_status, find_player, find_tribe, player_villages, villages_near,
    travel_time, plan_launch_times, get_troops, tribe_troop_summary,
    list_incomings, recent_conquers, list_diplomacy, save_note, list_notes,
]
