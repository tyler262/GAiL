"""MCP server exposing the GAiL tool surface to any AI agent.

Run with `gail mcp`. Register in an MCP client (Claude Code, Claude Desktop,
or any other agent) as a stdio server:

    {"mcpServers": {"gail": {"command": "gail", "args": ["mcp"]}}}

This is the "for AI" half of GAiL: the same tools the built-in commander uses
are available to whatever AI your tribe points at them.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import db as gdb
from .config import WorldConfig
from .tools import TOOLS, Context, dispatch


def serve(data_dir: Path) -> None:
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError:
        raise SystemExit(
            "The MCP server needs the 'mcp' package. Install with: pip install 'gail[mcp]'"
        )

    ctx = Context(conn=gdb.connect(data_dir), config=WorldConfig.load(data_dir))
    server = FastMCP(
        "gail",
        instructions=(
            "GAiL — General AI Leader tools for a Tribal Wars tribe. "
            "Call get_world_info first to learn world speed, tribe tag, and data freshness."
        ),
    )

    def make_handler(tool_name: str):
        def handler(tool_input: dict | None = None) -> str:
            return dispatch(ctx, tool_name, tool_input or {})
        return handler

    for t in TOOLS:
        # FastMCP infers schemas from signatures; we pass ours explicitly by
        # wrapping dispatch and attaching the JSON schema as documentation.
        schema_doc = json.dumps(t["input_schema"], indent=2)
        handler = make_handler(t["name"])
        handler.__name__ = t["name"]
        handler.__doc__ = f"{t['description']}\n\nInput schema:\n{schema_doc}"
        server.add_tool(handler, name=t["name"], description=handler.__doc__)

    server.run()
