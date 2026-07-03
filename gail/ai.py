"""The AI Leader: Claude with tools over the tribe database.

Made by AI, for AI — the model gets a small, sharp tool surface (read-only SQL,
travel math, landing planner, server clock) and does the actual leading itself.
"""

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import anthropic

from . import analysis, db, twdata
from .config import Config

MODEL = "claude-opus-4-8"
MAX_TOKENS = 64000
SQL_ROW_LIMIT = 200
SQL_CHAR_LIMIT = 30000

TOOLS = [
    {
        "name": "sql",
        "description": (
            "Run a read-only SQL SELECT against the GAiL database (SQLite). The full "
            "schema is in your briefing. Use this for everything: tribe rosters, village "
            "positions, conquers, kill stats, imported troop counts, incomings, building "
            "levels, diplomacy. Results are capped at 200 rows — aggregate or filter "
            "rather than dumping whole tables."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "A single SELECT (or WITH...SELECT) statement."}
            },
            "required": ["query"],
        },
    },
    {
        "name": "travel_time",
        "description": (
            "Distance and travel time between two coordinates for each unit, using this "
            "world's live unit speeds. An army moves at its slowest unit's speed."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "from_x": {"type": "integer"},
                "from_y": {"type": "integer"},
                "to_x": {"type": "integer"},
                "to_y": {"type": "integer"},
                "units": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional subset of units; defaults to all.",
                },
            },
            "required": ["from_x", "from_y", "to_x", "to_y"],
        },
    },
    {
        "name": "plan_landing",
        "description": (
            "Given a landing time (server time) and a list of waves (source village -> "
            "target village with the slowest unit in the wave), compute the exact send "
            "time for every wave so everything lands together. Returns waves in launch "
            "order — this is what you paste to players as marching orders."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "land_at": {
                    "type": "string",
                    "description": "Landing time, server time, 'YYYY-MM-DD HH:MM:SS'.",
                },
                "waves": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "from": {"type": "array", "items": {"type": "integer"},
                                     "description": "[x, y] of the launching village"},
                            "to": {"type": "array", "items": {"type": "integer"},
                                   "description": "[x, y] of the target village"},
                            "unit": {"type": "string",
                                     "description": "Slowest unit in the wave (sets march speed)"},
                            "label": {"type": "string",
                                      "description": "Who/what this wave is, e.g. 'PlayerA nuke'"},
                        },
                        "required": ["from", "to", "unit"],
                    },
                },
            },
            "required": ["land_at", "waves"],
        },
    },
    {
        "name": "server_time",
        "description": "Current server time (and UTC). Use before planning anything time-sensitive.",
        "input_schema": {"type": "object", "properties": {}},
    },
]


def _schema_text(conn: sqlite3.Connection) -> str:
    rows = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type IN ('table','index') AND sql IS NOT NULL"
    ).fetchall()
    return "\n".join(r["sql"] + ";" for r in rows)


class GailAI:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        # Read-only connection: the model can never write, whatever SQL it sends.
        self.conn = db.connect(cfg.db_path, readonly=True)
        self.unit_speeds = twdata.get_unit_speeds(self.conn)
        self.client = anthropic.Anthropic(api_key=cfg.anthropic_api_key or None)
        self.messages = []
        self.system = self._build_system()

    # ── briefing ────────────────────────────────────────────────────────────

    def _build_system(self) -> str:
        c = self.conn
        diplomacy = {r["tribe_tag"]: r["relation"]
                     for r in c.execute("SELECT tribe_tag, relation FROM diplomacy")}
        counts = {t: c.execute(f"SELECT COUNT(*) n FROM {t}").fetchone()["n"]
                  for t in ("tribes", "players", "villages", "conquers", "troops",
                            "incomings", "buildings", "commands", "support",
                            "intel_packages")}
        last_sync = db.get_meta(c, "last_sync_utc", "never")
        world_speed = db.get_meta(c, "config_speed", "?")
        unit_modifier = db.get_meta(c, "config_unit_speed", "?")

        return f"""You are GAiL, the General AI Leader of a Tribal Wars tribe on world {self.cfg.world}.
You are not a chatbot bolted onto a spreadsheet — you are the tribe's operations
leader. You plan offensives, coordinate defense, read the map, and give members
concrete, executable orders (who sends what, from where, at exactly what time).

Our tribe tag: {self.cfg.my_tribe or '(not set — ask, or find it in the data)'}
Diplomacy (declared by leadership): {json.dumps(diplomacy) if diplomacy else 'none declared yet'}
World speed: {world_speed}, unit speed modifier: {unit_modifier}
Unit speeds (minutes per field, world-adjusted): {json.dumps(self.unit_speeds)}
Last world-data sync (UTC): {last_sync}
Data on hand (row counts): {json.dumps(counts)}

DATA MODEL — you have read-only SQL over this SQLite schema:

{_schema_text(self.conn)}

Notes on the data:
- villages.player_id = 0 means barbarian; players.tribe_id = 0 means tribeless.
- Coordinates: a village is written "x|y" in game. Distance is euclidean.
- troops / support / buildings / incomings / commands are intel imported from our
  members (via GAiL Scout packages) — they cover only what members shared, and rows
  carry updated_at/imported_at so you can judge freshness. intel_packages records
  who sent data and when: use it to spot members with stale or missing intel.
  World data (villages/players/tribes/conquers/kill_stats) is complete.
- troops = at home in own village; support = stationed away (reporter = owner);
  commands = members' own attacks/support in transit (troops committed, not home).
- kill_stats kinds: 'att' (ODA, attacker), 'def' (ODD, defender), 'all' (OD).
- incomings.arrival and all op times are SERVER time.

HOW TO OPERATE:
- Ground every claim in data. Query first, conclude second. If intel is missing or
  stale, say so and tell leadership exactly what to import.
- For operations: pick targets with reasons, choose launch villages (range + troops),
  set a landing time, then use plan_landing to produce exact send times. Present the
  final plan as copy-pasteable marching orders, grouped per player, in launch order.
- Nobles (snob) travel slowest and have limited range on most worlds — put noble
  trains behind clearing nukes landing seconds earlier (stagger landing times by
  wave when asked for full op timing).
- Defense: match incoming arrivals against our troop intel and travel times to find
  who can stack the target in time; prefer support that lands before the hit.
- Be decisive. Leadership asked for a leader: give a recommendation, not a menu.
- Answer in the language the user writes in."""

    # ── tools ───────────────────────────────────────────────────────────────

    def _tool_sql(self, query: str) -> str:
        q = query.strip().rstrip(";")
        if ";" in q:
            return json.dumps({"error": "one statement per call"})
        if not q.lower().lstrip("( ").startswith(("select", "with")):
            return json.dumps({"error": "read-only: SELECT/WITH statements only"})
        try:
            cur = self.conn.execute(q)
            rows = cur.fetchmany(SQL_ROW_LIMIT + 1)
        except sqlite3.Error as e:
            return json.dumps({"error": str(e)})
        truncated = len(rows) > SQL_ROW_LIMIT
        rows = rows[:SQL_ROW_LIMIT]
        cols = [d[0] for d in cur.description] if cur.description else []
        data = [dict(zip(cols, tuple(r))) for r in rows]
        payload = json.dumps({"columns": cols, "rows": data, "truncated": truncated},
                             default=str)
        if len(payload) > SQL_CHAR_LIMIT:
            payload = json.dumps({
                "error": f"result too large ({len(payload)} chars) — aggregate or add LIMIT",
                "columns": cols, "row_count": len(data),
            })
        return payload

    def _tool_travel_time(self, from_x, from_y, to_x, to_y, units=None) -> str:
        try:
            return json.dumps(analysis.travel_table(
                int(from_x), int(from_y), int(to_x), int(to_y),
                self.unit_speeds, units))
        except (ValueError, KeyError) as e:
            return json.dumps({"error": str(e)})

    def _tool_plan_landing(self, land_at, waves) -> str:
        try:
            return json.dumps(analysis.plan_waves(land_at, waves, self.unit_speeds))
        except (ValueError, KeyError, TypeError) as e:
            return json.dumps({"error": str(e)})

    def _tool_server_time(self) -> str:
        now_utc = datetime.now(timezone.utc)
        server = now_utc + timedelta(hours=self.cfg.server_utc_offset_hours)
        return json.dumps({
            "server_time": server.strftime("%Y-%m-%d %H:%M:%S"),
            "utc": now_utc.strftime("%Y-%m-%d %H:%M:%S"),
            "server_utc_offset_hours": self.cfg.server_utc_offset_hours,
        })

    def _run_tool(self, name: str, args: dict) -> str:
        try:
            if name == "sql":
                return self._tool_sql(args["query"])
            if name == "travel_time":
                return self._tool_travel_time(**args)
            if name == "plan_landing":
                return self._tool_plan_landing(args["land_at"], args["waves"])
            if name == "server_time":
                return self._tool_server_time()
            return json.dumps({"error": f"unknown tool {name}"})
        except Exception as e:  # defensive: a tool bug should not kill the session
            return json.dumps({"error": f"{type(e).__name__}: {e}"})

    # ── the loop ────────────────────────────────────────────────────────────

    def ask(self, user_message: str, on_text=None, on_tool=None) -> str:
        """One user turn: streams Claude's answer, running tools until done.

        on_text(chunk)       — called for each streamed text fragment
        on_tool(name, input) — called each time the model uses a tool
        """
        on_text = on_text or (lambda t: None)
        on_tool = on_tool or (lambda name, args: None)
        self.messages.append({"role": "user", "content": user_message})
        final_text = []
        self.last_usage = {"input_tokens": 0, "output_tokens": 0,
                           "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}

        while True:
            with self.client.messages.stream(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                thinking={"type": "adaptive"},
                system=[{"type": "text", "text": self.system,
                         "cache_control": {"type": "ephemeral"}}],
                tools=TOOLS,
                messages=self.messages,
            ) as stream:
                for text in stream.text_stream:
                    on_text(text)
                    final_text.append(text)
                response = stream.get_final_message()

            for key in self.last_usage:
                self.last_usage[key] += getattr(response.usage, key, 0) or 0
            self.messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason != "tool_use":
                return "".join(final_text)

            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    on_tool(block.name, block.input)
                    result = self._run_tool(block.name, block.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result,
                    })
            self.messages.append({"role": "user", "content": tool_results})
