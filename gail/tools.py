"""The GAiL tool surface — made by AI, for AI.

Every capability is defined once here and exposed two ways:
  * to the built-in Claude commander (`gail ask` / `gail chat`), and
  * over MCP (`gail mcp`) so any AI agent can plug in.

Each tool returns JSON-serializable data.
"""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass

from . import db as gdb
from .config import WorldConfig, UNIT_BASE_SPEED
from .planner import (distance, fmt_ts, noble_train, parse_coord, parse_ts,
                      plan_landing, travel_seconds)


@dataclass
class Context:
    conn: sqlite3.Connection
    config: WorldConfig


TOOLS: list[dict] = []


def tool(name: str, description: str, schema: dict):
    def deco(fn):
        TOOLS.append({
            "name": name,
            "description": description,
            "input_schema": {"type": "object",
                             "properties": schema.get("properties", {}),
                             "required": schema.get("required", [])},
            "fn": fn,
        })
        return fn
    return deco


def anthropic_tools() -> list[dict]:
    return [{k: t[k] for k in ("name", "description", "input_schema")} for t in TOOLS]


def dispatch(ctx: Context, name: str, tool_input: dict) -> str:
    for t in TOOLS:
        if t["name"] == name:
            result = t["fn"](ctx, **tool_input)
            return json.dumps(result, default=str)
    raise KeyError(f"Unknown tool: {name}")


# -- helpers ---------------------------------------------------------------

def _player_row(ctx: Context, name: str) -> sqlite3.Row | None:
    return ctx.conn.execute(
        "SELECT p.*, t.tag AS tribe_tag FROM players p "
        "LEFT JOIN tribes t ON t.id = p.tribe_id "
        "WHERE p.name = ? COLLATE NOCASE", (name,)).fetchone()


def _tribe_row(ctx: Context, tag: str) -> sqlite3.Row | None:
    return ctx.conn.execute(
        "SELECT * FROM tribes WHERE tag = ? COLLATE NOCASE OR name = ? COLLATE NOCASE",
        (tag, tag)).fetchone()


# -- world / entity lookups ------------------------------------------------

@tool("get_world_info",
      "Current world settings, data freshness, database row counts, and known diplomacy. "
      "Call this first to orient yourself.",
      {"properties": {}})
def get_world_info(ctx: Context):
    c = ctx.conn
    counts = {t: c.execute(f"SELECT COUNT(*) n FROM {t}").fetchone()["n"]
              for t in ("villages", "players", "tribes", "conquers", "troops",
                        "buildings", "incomings")}
    synced = gdb.get_meta(c, "synced:world")
    diplomacy = [dict(r) for r in c.execute("SELECT * FROM diplomacy")]
    return {
        "world": ctx.config.world,
        "world_speed": ctx.config.world_speed,
        "unit_speed": ctx.config.unit_speed,
        "my_tribe_tag": ctx.config.my_tribe_tag,
        "server_time_now": fmt_ts(time.time()),
        "last_world_sync": fmt_ts(int(synced)) if synced else "never — run `gail sync`",
        "row_counts": counts,
        "diplomacy": diplomacy,
        "unit_minutes_per_field_at_speed_1": UNIT_BASE_SPEED,
    }


@tool("search_players",
      "Search players by (partial) name. Returns id, name, tribe tag, villages, points, rank.",
      {"properties": {"query": {"type": "string", "description": "Partial or full player name"}},
       "required": ["query"]})
def search_players(ctx: Context, query: str):
    rows = ctx.conn.execute(
        "SELECT p.id, p.name, t.tag AS tribe, p.villages, p.points, p.rank "
        "FROM players p LEFT JOIN tribes t ON t.id = p.tribe_id "
        "WHERE p.name LIKE ? COLLATE NOCASE ORDER BY p.points DESC LIMIT 25",
        (f"%{query}%",)).fetchall()
    return [dict(r) for r in rows]


@tool("get_tribe",
      "Tribe overview by tag or name: stats plus full member list with points and village counts.",
      {"properties": {"tag": {"type": "string"}}, "required": ["tag"]})
def get_tribe(ctx: Context, tag: str):
    t = _tribe_row(ctx, tag)
    if not t:
        return {"error": f"No tribe matching {tag!r}. Try search via db_query on the tribes table."}
    members = [dict(r) for r in ctx.conn.execute(
        "SELECT id, name, villages, points, rank FROM players WHERE tribe_id=? "
        "ORDER BY points DESC", (t["id"],))]
    return {**dict(t), "member_list": members}


@tool("get_player_villages",
      "All villages of a player (by exact name), with coordinates and points.",
      {"properties": {"player": {"type": "string"}}, "required": ["player"]})
def get_player_villages(ctx: Context, player: str):
    p = _player_row(ctx, player)
    if not p:
        return {"error": f"No player named {player!r}. Use search_players first."}
    villages = [dict(r) for r in ctx.conn.execute(
        "SELECT id, name, x, y, points FROM villages WHERE player_id=? ORDER BY points DESC",
        (p["id"],))]
    return {"player": p["name"], "tribe": p["tribe_tag"], "points": p["points"],
            "villages": villages}


@tool("villages_near",
      "Villages within `radius` fields of a coordinate, optionally filtered to a tribe tag, "
      "a player name, or 'barbarian'. Sorted by distance.",
      {"properties": {
          "coord": {"type": "string", "description": "Center, e.g. '500|500'"},
          "radius": {"type": "number", "description": "Radius in fields (default 10)"},
          "owner": {"type": "string", "description": "Optional tribe tag, player name, or 'barbarian'"}},
       "required": ["coord"]})
def villages_near(ctx: Context, coord: str, radius: float = 10, owner: str = ""):
    cx, cy = parse_coord(coord)
    r = int(radius) + 1
    rows = ctx.conn.execute(
        "SELECT v.id, v.name, v.x, v.y, v.points, p.name AS player, t.tag AS tribe "
        "FROM villages v LEFT JOIN players p ON p.id = v.player_id "
        "LEFT JOIN tribes t ON t.id = p.tribe_id "
        "WHERE v.x BETWEEN ? AND ? AND v.y BETWEEN ? AND ?",
        (cx - r, cx + r, cy - r, cy + r)).fetchall()
    out = []
    for v in rows:
        d = distance((cx, cy), (v["x"], v["y"]))
        if d > radius:
            continue
        if owner:
            o = owner.lower()
            if o == "barbarian":
                if v["player"] is not None:
                    continue
            elif o not in ((v["player"] or "").lower(), (v["tribe"] or "").lower()):
                continue
        out.append({**dict(v), "distance": round(d, 2)})
    out.sort(key=lambda v: v["distance"])
    return out[:50]


@tool("recent_conquers",
      "Recent village conquers, optionally filtered to a tribe tag (as gainer or loser). "
      "Useful for reading front-line momentum.",
      {"properties": {
          "hours": {"type": "number", "description": "Look-back window in hours (default 48)"},
          "tribe": {"type": "string", "description": "Optional tribe tag filter"}}})
def recent_conquers(ctx: Context, hours: float = 48, tribe: str = ""):
    since = int(time.time() - hours * 3600)
    rows = ctx.conn.execute(
        "SELECT c.ts, v.name AS village, v.x, v.y, "
        "  np.name AS new_owner, nt.tag AS new_tribe, "
        "  op.name AS old_owner, ot.tag AS old_tribe "
        "FROM conquers c "
        "LEFT JOIN villages v ON v.id = c.village_id "
        "LEFT JOIN players np ON np.id = c.new_owner "
        "LEFT JOIN tribes nt ON nt.id = np.tribe_id "
        "LEFT JOIN players op ON op.id = c.old_owner "
        "LEFT JOIN tribes ot ON ot.id = op.tribe_id "
        "WHERE c.ts >= ? ORDER BY c.ts DESC LIMIT 200", (since,)).fetchall()
    out = []
    for r in rows:
        if tribe and tribe.lower() not in ((r["new_tribe"] or "").lower(),
                                           (r["old_tribe"] or "").lower()):
            continue
        out.append({**dict(r), "time": fmt_ts(r["ts"])})
    return out[:100]


# -- tribe intel -----------------------------------------------------------

@tool("get_troops",
      "Member-reported troop counts. Filter by village coord or player name; empty = all reports.",
      {"properties": {
          "coord": {"type": "string", "description": "Optional village coordinate"},
          "player": {"type": "string", "description": "Optional player name"}}})
def get_troops(ctx: Context, coord: str = "", player: str = ""):
    sql = "SELECT * FROM troops"
    args: tuple = ()
    if coord:
        x, y = parse_coord(coord)
        sql += " WHERE x=? AND y=?"
        args = (x, y)
    elif player:
        sql += " WHERE player = ? COLLATE NOCASE"
        args = (player,)
    rows = [dict(r) for r in ctx.conn.execute(sql + " LIMIT 300", args)]
    for r in rows:
        r["updated"] = fmt_ts(r.pop("updated_at"))
    return rows


@tool("get_buildings",
      "Member-reported building levels for a village coordinate (or all reports if omitted).",
      {"properties": {"coord": {"type": "string"}}})
def get_buildings(ctx: Context, coord: str = ""):
    sql, args = "SELECT * FROM buildings", ()
    if coord:
        x, y = parse_coord(coord)
        sql, args = sql + " WHERE x=? AND y=?", (x, y)
    rows = [dict(r) for r in ctx.conn.execute(sql + " LIMIT 300", args)]
    for r in rows:
        r["updated"] = fmt_ts(r.pop("updated_at"))
    return rows


@tool("get_incomings",
      "Incoming attacks on tribe members that have not landed yet, soonest first.",
      {"properties": {
          "target": {"type": "string", "description": "Optional target coordinate filter"}}})
def get_incomings(ctx: Context, target: str = ""):
    sql = "SELECT * FROM incomings WHERE arrival_ts >= ?"
    args: list = [int(time.time())]
    if target:
        x, y = parse_coord(target)
        sql += " AND target_x=? AND target_y=?"
        args += [x, y]
    rows = [dict(r) for r in ctx.conn.execute(sql + " ORDER BY arrival_ts LIMIT 300", args)]
    for r in rows:
        r["arrival"] = fmt_ts(r.pop("arrival_ts"))
        r.pop("updated_at", None)
    return rows


# -- planning math ---------------------------------------------------------

@tool("travel_time",
      "Travel time between two coordinates for a unit (army speed = slowest unit). "
      "Returns duration and, if land_time given, the launch time.",
      {"properties": {
          "origin": {"type": "string", "description": "e.g. '500|500'"},
          "target": {"type": "string"},
          "unit": {"type": "string", "description": "spear/sword/axe/archer/spy/light/marcher/heavy/ram/catapult/knight/snob"},
          "land_time": {"type": "string", "description": "Optional 'YYYY-MM-DD HH:MM:SS' server time"}},
       "required": ["origin", "target", "unit"]})
def travel_time(ctx: Context, origin: str, target: str, unit: str, land_time: str = ""):
    o, t = parse_coord(origin), parse_coord(target)
    secs = travel_seconds(ctx.config, o, t, unit)
    out = {
        "distance_fields": round(distance(o, t), 2),
        "unit": unit,
        "duration": f"{secs // 3600}:{secs % 3600 // 60:02d}:{secs % 60:02d}",
        "duration_seconds": secs,
    }
    if land_time:
        land = parse_ts(land_time)
        out["land_time"] = fmt_ts(land)
        out["launch_time"] = fmt_ts(land - secs)
    return out


@tool("plan_operation",
      "Build a synchronized launch schedule: several waves from different origins all landing "
      "at (or offset from) one land time. Waves: [{origin, target, unit, label?, land_offset_s?}]. "
      "Returns waves sorted by launch time — this is the send list for members.",
      {"properties": {
          "waves": {"type": "array", "items": {"type": "object", "properties": {
              "origin": {"type": "string"}, "target": {"type": "string"},
              "unit": {"type": "string"}, "label": {"type": "string"},
              "land_offset_s": {"type": "integer"}},
              "required": ["origin", "target", "unit"]}},
          "land_time": {"type": "string", "description": "'YYYY-MM-DD HH:MM:SS' server time"}},
       "required": ["waves", "land_time"]})
def plan_operation(ctx: Context, waves: list, land_time: str):
    return plan_landing(ctx.config, waves, parse_ts(land_time))


@tool("plan_noble_train",
      "Plan a noble train: N noble waves landing gap_s seconds apart on one target.",
      {"properties": {
          "origin": {"type": "string"}, "target": {"type": "string"},
          "land_time": {"type": "string"},
          "nobles": {"type": "integer", "description": "default 4"},
          "gap_s": {"type": "integer", "description": "seconds between landings, default 1"}},
       "required": ["origin", "target", "land_time"]})
def plan_noble_train(ctx: Context, origin: str, target: str, land_time: str,
                     nobles: int = 4, gap_s: int = 1):
    return noble_train(ctx.config, parse_coord(origin), parse_coord(target),
                       parse_ts(land_time), nobles=nobles, gap_s=gap_s)


@tool("find_closest_attackers",
      "Villages of a tribe closest to a target coordinate — candidate launch points for an op. "
      "Includes travel time for the given unit.",
      {"properties": {
          "target": {"type": "string"},
          "tribe": {"type": "string", "description": "Attacking tribe tag (default: my tribe)"},
          "unit": {"type": "string", "description": "default 'ram' (nuke speed)"},
          "count": {"type": "integer", "description": "default 15"}},
       "required": ["target"]})
def find_closest_attackers(ctx: Context, target: str, tribe: str = "",
                           unit: str = "ram", count: int = 15):
    tag = tribe or ctx.config.my_tribe_tag
    if not tag:
        return {"error": "No tribe given and my_tribe_tag not configured "
                         "(set it with `gail config --tribe TAG`)."}
    t = _tribe_row(ctx, tag)
    if not t:
        return {"error": f"No tribe matching {tag!r}."}
    tx, ty = parse_coord(target)
    rows = ctx.conn.execute(
        "SELECT v.name, v.x, v.y, v.points, p.name AS player FROM villages v "
        "JOIN players p ON p.id = v.player_id WHERE p.tribe_id=?", (t["id"],)).fetchall()
    out = []
    for v in rows:
        d = distance((tx, ty), (v["x"], v["y"]))
        secs = travel_seconds(ctx.config, (v["x"], v["y"]), (tx, ty), unit)
        out.append({"player": v["player"], "village": v["name"],
                    "coord": f"{v['x']}|{v['y']}", "points": v["points"],
                    "distance": round(d, 2),
                    "travel_time": f"{secs // 3600}:{secs % 3600 // 60:02d}:{secs % 60:02d}"})
    out.sort(key=lambda v: v["distance"])
    return out[:count]


@tool("db_query",
      "Escape hatch: run a read-only SELECT against the GAiL database. Tables: villages(id,name,"
      "x,y,player_id,points), players(id,name,tribe_id,villages,points,rank), tribes(id,name,tag,"
      "members,villages,points,all_points,rank), conquers(village_id,ts,new_owner,old_owner), "
      "opponents_defeated(player_id,kind,rank,kills), troops, buildings, incomings, diplomacy.",
      {"properties": {"sql": {"type": "string"}}, "required": ["sql"]})
def db_query(ctx: Context, sql: str):
    try:
        return gdb.readonly_query(ctx.conn, sql)
    except (ValueError, sqlite3.Error) as e:
        return {"error": str(e)}
