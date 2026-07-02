"""GAiL command-line interface."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import db as gdb
from .config import DEFAULT_DATA_DIR, WorldConfig, world_url


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="gail",
        description="GAiL — General AI Leader for Tribal Wars tribe coordination.")
    p.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR,
                   help=f"data directory (default {DEFAULT_DATA_DIR})")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("config", help="show or update world configuration")
    sp.add_argument("--world", help="world code, e.g. en154")
    sp.add_argument("--tribe", help="your tribe's tag")

    sub.add_parser("sync", help="download world data (villages, players, tribes, conquers, OD)")

    sp = sub.add_parser("import", help="import tribe intel from CSV")
    sp.add_argument("kind", choices=["troops", "buildings", "incomings", "diplomacy"])
    sp.add_argument("file", help="CSV file path, or '-' for stdin")

    sp = sub.add_parser("info", help="quick lookup of a player, tribe, or coordinate")
    sp.add_argument("query")

    sp = sub.add_parser("dist", help="travel time between two coordinates")
    sp.add_argument("origin")
    sp.add_argument("target")
    sp.add_argument("--unit", default="ram")
    sp.add_argument("--land", help="land time 'YYYY-MM-DD HH:MM:SS' (server time)")

    sp = sub.add_parser("ask", help="ask the AI commander one question")
    sp.add_argument("question", nargs="+")

    sub.add_parser("chat", help="interactive session with the AI commander")
    sub.add_parser("mcp", help="run the MCP server (expose GAiL tools to any AI agent)")

    args = p.parse_args(argv)
    data_dir: Path = args.data_dir
    config = WorldConfig.load(data_dir)

    if args.cmd == "config":
        changed = False
        if args.world:
            config.world = args.world
            config.base_url = world_url(args.world)
            changed = True
        if args.tribe:
            config.my_tribe_tag = args.tribe
            changed = True
        if changed:
            config.save(data_dir)
        print(f"world:      {config.world}")
        print(f"base_url:   {config.base_url}")
        print(f"speed:      world={config.world_speed} unit={config.unit_speed}")
        print(f"my tribe:   {config.my_tribe_tag or '(not set — gail config --tribe TAG)'}")
        print(f"data dir:   {data_dir}")
        return 0

    conn = gdb.connect(data_dir)

    if args.cmd == "sync":
        from . import world_data
        try:
            world_data.sync(conn, config)
        except world_data.FetchError as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        config.save(data_dir)
        return 0

    if args.cmd == "import":
        from . import intel
        text = sys.stdin.read() if args.file == "-" else Path(args.file).read_text()
        importer = {"troops": intel.import_troops,
                    "buildings": intel.import_buildings,
                    "incomings": intel.import_incomings,
                    "diplomacy": intel.import_diplomacy}[args.kind]
        n = importer(conn, text)
        print(f"imported {n} {args.kind} rows")
        if args.kind == "incomings":
            cleared = intel.clear_stale_incomings(conn)
            if cleared:
                print(f"cleared {cleared} already-landed incomings")
        return 0

    from .tools import Context, dispatch
    ctx = Context(conn=conn, config=config)

    if args.cmd == "info":
        import json
        q = args.query
        if "|" in q:
            print(json.dumps(json.loads(dispatch(ctx, "villages_near",
                                                 {"coord": q, "radius": 0.5})), indent=2))
        else:
            tribe = json.loads(dispatch(ctx, "get_tribe", {"tag": q}))
            if "error" not in tribe:
                tribe["member_list"] = tribe["member_list"][:15]
                print(json.dumps(tribe, indent=2))
            else:
                print(json.dumps(json.loads(dispatch(ctx, "search_players", {"query": q})),
                                 indent=2))
        return 0

    if args.cmd == "dist":
        import json
        payload = {"origin": args.origin, "target": args.target, "unit": args.unit}
        if args.land:
            payload["land_time"] = args.land
        print(json.dumps(json.loads(dispatch(ctx, "travel_time", payload)), indent=2))
        return 0

    if args.cmd == "ask":
        from .ai import ask
        ask(ctx, " ".join(args.question))
        return 0

    if args.cmd == "chat":
        from .ai import chat
        chat(ctx)
        return 0

    if args.cmd == "mcp":
        from .mcp_server import serve
        serve(data_dir)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
