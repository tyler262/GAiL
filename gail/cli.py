"""GAiL command-line interface."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import db, game, intel
from .config import load_config, write_config


def _conn(cfg):
    return db.connect(cfg.db)


def cmd_init(args) -> None:
    path = write_config(args.world, args.tribe)
    print(f"Wrote {path}")
    print("Next steps:")
    print("  1. gail sync                 # pull world data")
    print("  2. export ANTHROPIC_API_KEY  # or `ant auth login`")
    print("  3. gail chat                 # talk to your leader")


def cmd_sync(args) -> None:
    from . import worlddata
    cfg = load_config()
    worlddata.sync_all(_conn(cfg), cfg.base_url)


def cmd_status(args) -> None:
    cfg = load_config()
    conn = _conn(cfg)
    print(f"world: {cfg.world}   tribe: {cfg.tribe or '(not set)'}   db: {cfg.db}")
    status = db.sync_status(conn)
    if not status:
        print("No data synced yet - run `gail sync`.")
        return
    for dataset, when in sorted(status.items()):
        print(f"  {dataset:14s} synced {when} UTC")
    n_troops = conn.execute(
        "SELECT COUNT(DISTINCT village_id) AS n FROM troops").fetchone()["n"]
    n_inc = conn.execute("SELECT COUNT(*) AS n FROM incomings").fetchone()["n"]
    print(f"  intel: troop reports for {n_troops} villages, "
          f"{n_inc} incomings on record")


def cmd_chat(args) -> None:
    cfg = load_config()
    from .leader import Leader
    leader = Leader(cfg, _conn(cfg))
    print(f"GAiL - General AI Leader | world {cfg.world} | tribe "
          f"{cfg.tribe or '?'}")
    print("Ask for plans, threat assessments, target picks. "
          "Ctrl-D or 'quit' to exit.\n")
    while True:
        try:
            question = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not question:
            continue
        if question.lower() in ("quit", "exit"):
            break
        leader.ask(question, on_text=lambda t: print(f"\ngail> {t}\n"))


def cmd_ask(args) -> None:
    cfg = load_config()
    from .leader import Leader
    leader = Leader(cfg, _conn(cfg))
    print(leader.ask(args.question))


def cmd_troops(args) -> None:
    cfg = load_config()
    conn = _conn(cfg)
    if args.troops_cmd == "import":
        n = intel.import_troops_csv(conn, Path(args.file).read_text())
        print(f"Imported troop counts for {n} villages.")
    elif args.troops_cmd == "set":
        coords = game.parse_coords(args.coords)
        counts = {}
        for pair in args.counts:
            unit, _, val = pair.partition("=")
            counts[unit] = int(val)
        intel.set_troops(conn, coords, counts)
        print(f"Updated {args.coords}: {counts}")


def cmd_incoming(args) -> None:
    cfg = load_config()
    conn = _conn(cfg)
    if args.incoming_cmd == "add":
        rowid = intel.add_incoming(
            conn,
            target=game.parse_coords(args.target),
            arrival=args.arrival,
            origin=game.parse_coords(args.origin) if args.origin else None,
            attacker=args.attacker,
            unit_hint=args.unit,
            reported_by=args.by,
        )
        print(f"Recorded incoming #{rowid} on {args.target} at {args.arrival}")
    elif args.incoming_cmd == "list":
        rows = conn.execute(
            "SELECT i.arrival, v.x, v.y, i.attacker, i.unit_hint "
            "FROM incomings i JOIN villages v ON v.id = i.target_village_id "
            "ORDER BY i.arrival").fetchall()
        if not rows:
            print("No incomings on record.")
        for r in rows:
            print(f"  {r['arrival']}  -> {r['x']}|{r['y']}  "
                  f"from {r['attacker'] or '?'}  [{r['unit_hint'] or 'untagged'}]")
    elif args.incoming_cmd == "prune":
        n = intel.clear_expired_incomings(conn, db.utcnow())
        print(f"Removed {n} expired incomings.")


def cmd_diplomacy(args) -> None:
    cfg = load_config()
    conn = _conn(cfg)
    if args.diplomacy_cmd == "set":
        intel.set_stance(conn, args.tag, args.stance)
        print(f"{args.tag}: {args.stance}")
    elif args.diplomacy_cmd == "remove":
        intel.remove_stance(conn, args.tag)
        print(f"Removed stance for {args.tag}")
    elif args.diplomacy_cmd == "list":
        rows = conn.execute(
            "SELECT tag, stance FROM diplomacy ORDER BY stance, tag").fetchall()
        if not rows:
            print("No diplomacy recorded.")
        for r in rows:
            print(f"  {r['stance']:6s} {r['tag']}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="gail",
        description="GAiL - General AI Leader for Tribal Wars. "
                    "Made by AI, for AI.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("init", help="create gail.toml config")
    sp.add_argument("--world", default="en154", help="world subdomain (default en154)")
    sp.add_argument("--tribe", default="", help="your tribe tag")
    sp.set_defaults(func=cmd_init)

    sp = sub.add_parser("sync", help="pull world data from the game servers")
    sp.set_defaults(func=cmd_sync)

    sp = sub.add_parser("status", help="show data freshness")
    sp.set_defaults(func=cmd_status)

    sp = sub.add_parser("chat", help="interactive session with the AI leader")
    sp.set_defaults(func=cmd_chat)

    sp = sub.add_parser("ask", help="one-shot question to the AI leader")
    sp.add_argument("question")
    sp.set_defaults(func=cmd_ask)

    sp = sub.add_parser("troops", help="manage troop intel")
    tsub = sp.add_subparsers(dest="troops_cmd", required=True)
    t = tsub.add_parser("import", help="import CSV: coords,spear,sword,...")
    t.add_argument("file")
    t = tsub.add_parser("set", help="set counts for one village")
    t.add_argument("coords", help="e.g. 500|500")
    t.add_argument("counts", nargs="+", help="e.g. spear=100 axe=2000 ram=30")
    sp.set_defaults(func=cmd_troops)

    sp = sub.add_parser("incoming", help="manage incoming attack reports")
    isub = sp.add_subparsers(dest="incoming_cmd", required=True)
    i = isub.add_parser("add")
    i.add_argument("--target", required=True, help="e.g. 500|500")
    i.add_argument("--arrival", required=True, help="'YYYY-MM-DD HH:MM:SS' server time")
    i.add_argument("--origin", help="attacker village coords")
    i.add_argument("--attacker", help="attacker player name")
    i.add_argument("--unit", help="tagged slowest unit, e.g. ram / snob / axe")
    i.add_argument("--by", help="who reported it")
    isub.add_parser("list")
    isub.add_parser("prune", help="drop incomings that already landed")
    sp.set_defaults(func=cmd_incoming)

    sp = sub.add_parser("diplomacy", help="track allies / enemies / NAPs")
    dsub = sp.add_subparsers(dest="diplomacy_cmd", required=True)
    d = dsub.add_parser("set")
    d.add_argument("tag")
    d.add_argument("stance", choices=["ally", "enemy", "nap"])
    d = dsub.add_parser("remove")
    d.add_argument("tag")
    dsub.add_parser("list")
    sp.set_defaults(func=cmd_diplomacy)

    return p


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except Exception as e:  # surface clean errors, not tracebacks
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
