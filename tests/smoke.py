"""Offline smoke test: exercises db, importers, analysis, and the AI tool handlers
(without calling the API). Run: python tests/smoke.py
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gail import analysis, db, importers
from gail.config import Config


def main():
    tmp = Path(tempfile.mkdtemp())
    cfg = Config(world="en154", my_tribe="GAIL", data_dir=str(tmp))
    conn = db.connect(cfg.db_path)

    # Fake world data (what sync would populate)
    conn.execute("INSERT INTO tribes VALUES (1,'Our Tribe','GAIL',5,30,300000,320000,3)")
    conn.execute("INSERT INTO tribes VALUES (2,'Bad Guys','EVIL',8,50,500000,510000,1)")
    conn.execute("INSERT INTO players VALUES (10,'Alice',1,3,30000,40)")
    conn.execute("INSERT INTO players VALUES (20,'Mallory',2,4,45000,25)")
    conn.execute("INSERT INTO villages VALUES (100,'AliceCap',501,499,10,9500,0)")
    conn.execute("INSERT INTO villages VALUES (101,'Alice2',502,498,10,8100,0)")
    conn.execute("INSERT INTO villages VALUES (200,'MalCap',512,488,20,10200,0)")
    conn.execute("INSERT INTO diplomacy VALUES ('EVIL','enemy')")
    db.set_meta(conn, "unit_speeds", json.dumps(
        {"axe": 18.0, "light": 10.0, "ram": 30.0, "snob": 35.0, "spear": 18.0}))
    conn.commit()

    # Importers
    ex = Path(__file__).resolve().parent.parent / "examples"
    assert importers.import_troops(conn, str(ex / "troops.csv")) == 3
    assert importers.import_incomings(conn, str(ex / "incomings.csv")) == 3
    assert importers.import_buildings(conn, str(ex / "buildings.csv")) == 5
    axe = conn.execute(
        "SELECT count FROM troops WHERE village_x=502 AND village_y=498 AND unit='axe'"
    ).fetchone()["count"]
    assert axe == 6800, axe

    # Analysis math
    speeds = {"axe": 18.0, "ram": 30.0, "snob": 35.0}
    d = analysis.distance(501, 499, 512, 488)
    assert 15.55 < d < 15.57, d
    t = analysis.travel_minutes(d, "ram", speeds)
    assert 466 < t < 467, t  # ~7h46m
    assert analysis.fmt_duration(t).startswith("7:4")

    plan = analysis.plan_waves(
        "2026-07-05 07:00:00",
        [
            {"from": [501, 499], "to": [512, 488], "unit": "ram", "label": "Alice nuke"},
            {"from": [502, 498], "to": [512, 488], "unit": "snob", "label": "Alice train"},
        ],
        speeds,
    )
    assert len(plan["waves"]) == 2
    # Snob is slower -> must be sent first
    assert plan["waves"][0]["unit"] == "snob", plan
    for w in plan["waves"]:
        assert w["send_at"] < "2026-07-05 07:00:00"

    # AI tool handlers (offline — no API key/calls needed for these)
    from gail.ai import GailAI
    ai = object.__new__(GailAI)  # skip __init__ (which builds an Anthropic client)
    ai.cfg = cfg
    ai.conn = db.connect(cfg.db_path, readonly=True)
    ai.unit_speeds = speeds

    out = json.loads(ai._tool_sql(
        "SELECT p.name, v.x, v.y FROM villages v JOIN players p ON p.id=v.player_id "
        "JOIN tribes t ON t.id=p.tribe_id WHERE t.tag='EVIL'"))
    assert out["rows"] == [{"name": "Mallory", "x": 512, "y": 488}], out

    denied = json.loads(ai._tool_sql("DELETE FROM villages"))
    assert "error" in denied
    denied2 = json.loads(ai._tool_sql("SELECT 1; DROP TABLE villages"))
    assert "error" in denied2

    tt = json.loads(ai._tool_travel_time(501, 499, 512, 488, units=["ram"]))
    assert tt["travel_times"]["ram"].startswith("7:4"), tt

    pl = json.loads(ai._tool_plan_landing("2026-07-05 07:00:00", [
        {"from": [501, 499], "to": [512, 488], "unit": "ram"}]))
    assert pl["waves"][0]["send_at"] < "2026-07-05 07:00:00", pl

    st = json.loads(ai._tool_server_time())
    assert "server_time" in st

    # System prompt builds and contains the schema + diplomacy
    ai.client = None
    ai.messages = []
    system = ai._build_system()
    assert "CREATE TABLE" in system and "EVIL" in system

    # ── intel packages: parse copied-page text, build, import ──────────────
    from gail import intelformat as itf

    troops_page = (
        "Village\tspear\tsword\taxe\tspy\tlight\theavy\tram\tcat\tsnob\n"
        "AliceCap (501|499) K49\t2000\t2000\t0\t120\t0\t300\t0\t20\t0\n"
        "Alice2 (502|498) K49\t0\t0\t6800\t80\t2900\t0\t250\t50\t1\n")
    rows = itf.parse_troops(troops_page)
    assert len(rows) == 2 and rows[1]["units"]["axe"] == 6800, rows

    inc_page = ("Attack on AliceCap (501|499)\tAliceCap (501|499)\t"
                "MalCap (512|488)\tMallory\ttoday at 18:42:11\n")
    incs = itf.parse_incomings(inc_page)
    assert incs[0]["target_x"] == 501 and incs[0]["origin_x"] == 512, incs
    assert incs[0]["arrival"].endswith("18:42:11")

    cmd_page = "Attack on MalCap (512|488)\t05.07.2026 07:00:00\n"
    cmds = itf.parse_commands(cmd_page)
    assert cmds[0]["target_x"] == 512 and cmds[0]["arrival"] == "2026-07-05 07:00:00", cmds

    pkg = itf.build_package("en154", "Alice",
                            {"troops": rows, "incomings": incs, "commands": cmds},
                            raw={"troops": troops_page})
    assert itf.is_package(pkg)
    result = importers.import_package(conn, pkg, source="file")
    assert result["player"] == "Alice" and result["counts"]["troops"] == 2, result
    n = conn.execute("SELECT COUNT(*) n FROM intel_packages").fetchone()["n"]
    assert n == 1
    rep = conn.execute("SELECT reporter FROM incomings WHERE origin_x=512").fetchone()
    assert rep["reporter"] == "Alice"
    # re-import replaces (per member), doesn't duplicate
    importers.import_package(conn, pkg, source="file")
    n = conn.execute("SELECT COUNT(*) n FROM commands WHERE player='Alice'").fetchone()["n"]
    assert n == 1, n

    # ── auth: users, passwords, tokens, budgets ─────────────────────────────
    from gail import auth
    assert not auth.enabled(conn)
    auth.add_user(conn, "Tyler", "secretpass99", is_admin=True, daily_budget_usd=20)
    auth.add_user(conn, "coleader", "alsosecret1", daily_budget_usd=3)
    assert auth.enabled(conn)
    assert auth.verify_password(conn, "tyler", "secretpass99")["is_admin"] == 1
    assert auth.verify_password(conn, "tyler", "wrong") is None
    token = auth.make_token(conn, "coleader")
    assert auth.check_token(conn, token)["username"] == "coleader"
    assert auth.check_token(conn, token + "x") is None
    user = dict(conn.execute("SELECT * FROM users WHERE username='coleader'").fetchone())
    assert 2.9 < auth.budget_left(conn, user) <= 3.0
    auth.record_usage(conn, "coleader", {"input_tokens": 200000, "output_tokens": 80000})
    assert auth.budget_left(conn, user) < 1.0  # 200k in + 80k out = ~$3
    try:
        auth.add_user(conn, "x", "short")
        assert False, "short password accepted"
    except ValueError:
        pass

    print("smoke: all assertions passed")


if __name__ == "__main__":
    main()
