"""GAiL command line: sync, import intel, declare diplomacy, ask the AI leader."""

import argparse
import json
import sys

from . import config as config_mod
from . import db, importers, twdata


def cmd_init(args):
    cfg = config_mod.load()
    if args.world:
        cfg.world = args.world
    if args.tribe:
        cfg.my_tribe = args.tribe
    config_mod.save(cfg)
    conn = db.connect(cfg.db_path)
    conn.commit()
    print(f"Initialized. world={cfg.world} url={cfg.url} db={cfg.db_path}")
    print("Edit gail.json to set my_tribe and server_utc_offset_hours, then run: python -m gail sync")


def cmd_sync(args):
    cfg = config_mod.load()
    conn = db.connect(cfg.db_path)
    twdata.sync_all(cfg, conn)


def cmd_import(args):
    cfg = config_mod.load()
    conn = db.connect(cfg.db_path)
    if args.kind == "troops":
        n = importers.import_troops(conn, args.file)
        print(f"Imported troops for {n} villages.")
    elif args.kind == "incomings":
        n = importers.import_incomings(conn, args.file, replace=args.replace)
        print(f"Imported {n} incomings{' (replaced old list)' if args.replace else ''}.")
    elif args.kind == "buildings":
        n = importers.import_buildings(conn, args.file)
        print(f"Imported {n} building levels.")


def cmd_diplomacy(args):
    cfg = config_mod.load()
    conn = db.connect(cfg.db_path)
    if args.action == "set":
        relation = args.relation.lower()
        if relation not in ("ally", "nap", "enemy"):
            sys.exit("relation must be ally, nap or enemy")
        conn.execute(
            "INSERT INTO diplomacy(tribe_tag, relation) VALUES(?, ?) "
            "ON CONFLICT(tribe_tag) DO UPDATE SET relation = excluded.relation",
            (args.tag, relation),
        )
        conn.commit()
        print(f"{args.tag} -> {relation}")
    elif args.action == "unset":
        conn.execute("DELETE FROM diplomacy WHERE tribe_tag = ?", (args.tag,))
        conn.commit()
        print(f"{args.tag} cleared")
    else:  # list
        rows = conn.execute("SELECT tribe_tag, relation FROM diplomacy ORDER BY relation, tribe_tag").fetchall()
        if not rows:
            print("No diplomacy declared. Use: python -m gail diplomacy set <TAG> enemy|ally|nap")
        for r in rows:
            print(f"  {r['relation']:<6} {r['tribe_tag']}")


def cmd_status(args):
    cfg = config_mod.load()
    conn = db.connect(cfg.db_path)
    print(f"world: {cfg.world}   tribe: {cfg.my_tribe or '(unset)'}   db: {cfg.db_path}")
    print(f"last sync (UTC): {db.get_meta(conn, 'last_sync_utc', 'never')}")
    for t in ("tribes", "players", "villages", "conquers", "troops", "incomings", "buildings"):
        n = conn.execute(f"SELECT COUNT(*) n FROM {t}").fetchone()["n"]
        print(f"  {t:<10} {n:>8}")
    if cfg.my_tribe:
        row = conn.execute(
            "SELECT t.tag, t.members, t.villages, t.points, t.rank FROM tribes t WHERE t.tag = ?",
            (cfg.my_tribe,),
        ).fetchone()
        if row:
            print(f"  [{row['tag']}] rank {row['rank']}, {row['members']} members, "
                  f"{row['villages']} villages, {row['points']:,} points")


def cmd_sql(args):
    cfg = config_mod.load()
    conn = db.connect(cfg.db_path, readonly=True)
    try:
        cur = conn.execute(args.query)
        rows = cur.fetchall()
    except Exception as e:
        sys.exit(f"SQL error: {e}")
    if rows:
        cols = rows[0].keys()
        print("\t".join(cols))
        for r in rows:
            print("\t".join(str(r[c]) for c in cols))
    print(f"({len(rows)} rows)")


PLAN_PREAMBLE = (
    "Leadership requests an operation plan. Work it end to end: scout the data, pick "
    "targets with reasons, choose launch villages, verify range and troop availability "
    "from our intel, then produce exact send times with plan_landing. Deliver "
    "copy-pasteable marching orders per player, in launch order, plus risks and what "
    "intel is missing.\n\nObjective: "
)


def _run_ai(first_message: str | None, plan_mode: bool = False):
    cfg = config_mod.load()
    if not cfg.db_path.exists():
        sys.exit("No database yet — run: python -m gail init && python -m gail sync")
    from .ai import GailAI  # imported lazily so data commands work without the SDK

    on_text = lambda t: print(t, end="", flush=True)
    on_tool = lambda name, args: print(f"\n  [{name}] {json.dumps(args)[:160]}", flush=True)

    ai = GailAI(cfg)
    if first_message:
        msg = (PLAN_PREAMBLE + first_message) if plan_mode else first_message
        ai.ask(msg, on_text=on_text, on_tool=on_tool)
        print()
        if not sys.stdin.isatty():
            return
    else:
        print("GAiL war room. Ask anything; empty line or Ctrl-D to leave.\n")

    while True:
        try:
            line = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not line:
            return
        print()
        ai.ask(line, on_text=on_text, on_tool=on_tool)
        print()


def cmd_ui(args):
    from .web import serve
    serve(port=args.port, open_browser=not args.no_browser, host=args.host)


def cmd_user(args):
    from . import auth
    cfg = config_mod.load()
    conn = db.connect(cfg.db_path)
    if args.action == "add":
        import getpass
        password = args.password or getpass.getpass(f"password for {args.username}: ")
        auth.add_user(conn, args.username, password, is_admin=args.admin,
                      daily_budget_usd=args.budget)
        print(f"user '{args.username}' saved ({'admin' if args.admin else 'member'}, "
              f"${args.budget}/day). Login is now required in the war room.")
    elif args.action == "remove":
        auth.remove_user(conn, args.username)
        print(f"user '{args.username}' removed")
    else:  # list
        for r in conn.execute("SELECT username,is_admin,daily_budget_usd FROM users"):
            print(f"  {r['username']:<16} {'admin' if r['is_admin'] else 'member':<7} "
                  f"${r['daily_budget_usd']}/day")


def cmd_ingest(args):
    from . import discord_ingest
    cfg = config_mod.load()
    conn = db.connect(cfg.db_path)
    print(discord_ingest.ingest(cfg, conn))


def cmd_ask(args):
    _run_ai(" ".join(args.question) if args.question else None)


def cmd_plan(args):
    _run_ai(" ".join(args.objective), plan_mode=True)


def main(argv=None):
    p = argparse.ArgumentParser(prog="gail", description="GAiL — General AI Leader for Tribal Wars")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("init", help="create gail.json and the database")
    sp.add_argument("--world", help="world id, e.g. en154 / us154 / de154")
    sp.add_argument("--tribe", help="your tribe's tag")
    sp.set_defaults(func=cmd_init)

    sp = sub.add_parser("sync", help="pull world data (villages, players, tribes, conquers, kills, config)")
    sp.set_defaults(func=cmd_sync)

    sp = sub.add_parser("import", help="import tribe intel from CSV")
    sp.add_argument("kind", choices=["troops", "incomings", "buildings"])
    sp.add_argument("file")
    sp.add_argument("--replace", action="store_true",
                    help="(incomings) clear the old list before importing")
    sp.set_defaults(func=cmd_import)

    sp = sub.add_parser("diplomacy", help="declare allies/NAPs/enemies")
    sp.add_argument("action", choices=["set", "unset", "list"])
    sp.add_argument("tag", nargs="?", help="tribe tag")
    sp.add_argument("relation", nargs="?", help="ally | nap | enemy")
    sp.set_defaults(func=cmd_diplomacy)

    sp = sub.add_parser("status", help="data freshness and tribe summary")
    sp.set_defaults(func=cmd_status)

    sp = sub.add_parser("sql", help="run a query against the database yourself")
    sp.add_argument("query")
    sp.set_defaults(func=cmd_sql)

    sp = sub.add_parser("ask", help="talk to the AI leader (no args = interactive war room)")
    sp.add_argument("question", nargs="*")
    sp.set_defaults(func=cmd_ask)

    sp = sub.add_parser("plan", help="ask the AI leader for a full operation plan")
    sp.add_argument("objective", nargs="+")
    sp.set_defaults(func=cmd_plan)

    sp = sub.add_parser("ui", help="open the GAiL war room in your browser (no terminal needed)")
    sp.add_argument("--port", type=int, default=8765)
    sp.add_argument("--host", default=None, help="bind address (default from gail.json)")
    sp.add_argument("--no-browser", action="store_true")
    sp.set_defaults(func=cmd_ui)

    sp = sub.add_parser("user", help="manage war-room accounts (server mode)")
    sp.add_argument("action", choices=["add", "remove", "list"])
    sp.add_argument("username", nargs="?")
    sp.add_argument("--password", help="omit to be prompted")
    sp.add_argument("--admin", action="store_true")
    sp.add_argument("--budget", type=float, default=3.0, help="daily AI budget in USD")
    sp.set_defaults(func=cmd_user)

    sp = sub.add_parser("ingest", help="pull member intel packages from Discord now")
    sp.set_defaults(func=cmd_ingest)

    args = p.parse_args(argv)

    if args.cmd == "user" and args.action in ("add", "remove") and not args.username:
        p.error(f"user {args.action} needs a username")

    if args.cmd == "diplomacy":
        if args.action == "set" and (not args.tag or not args.relation):
            p.error("diplomacy set needs: <TAG> <ally|nap|enemy>")
        if args.action == "unset" and not args.tag:
            p.error("diplomacy unset needs: <TAG>")

    args.func(args)


if __name__ == "__main__":
    main()
