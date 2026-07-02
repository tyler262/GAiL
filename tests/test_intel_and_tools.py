import json
import time
from pathlib import Path

import pytest

from gail import db as gdb
from gail.config import WorldConfig
from gail.intel import (clear_stale_incomings, import_diplomacy, import_incomings,
                        import_troops)
from gail.planner import fmt_ts
from gail.tools import Context, dispatch


@pytest.fixture
def ctx(tmp_path: Path) -> Context:
    conn = gdb.connect(tmp_path)
    # Small world: two tribes, three players, a few villages.
    conn.executemany("INSERT INTO tribes VALUES (?,?,?,?,?,?,?,?)", [
        (1, "Night Watch", "NW", 2, 3, 30000, 31000, 1),
        (2, "Wildlings", "WILD", 1, 1, 9000, 9000, 2),
    ])
    conn.executemany("INSERT INTO players VALUES (?,?,?,?,?,?)", [
        (10, "JonSnow", 1, 2, 20000, 1),
        (11, "Sam", 1, 1, 10000, 3),
        (20, "Mance", 2, 1, 9000, 4),
    ])
    conn.executemany("INSERT INTO villages VALUES (?,?,?,?,?,?)", [
        (100, "Castle Black", 500, 500, 10, 10000),
        (101, "Winterfell", 505, 500, 10, 10000),
        (102, "Citadel", 501, 501, 11, 10000),
        (200, "Beyond the Wall", 510, 510, 20, 9000),
        (300, "Abandoned", 502, 499, 0, 300),
    ])
    conn.commit()
    return Context(conn=conn, config=WorldConfig(my_tribe_tag="NW"))


def call(ctx, name, **kwargs):
    return json.loads(dispatch(ctx, name, kwargs))


def test_import_troops_and_get(ctx):
    csv = "coords,player,spear,sword,axe\n500|500,JonSnow,100,200,7000\n"
    assert import_troops(ctx.conn, csv) == 1
    rows = call(ctx, "get_troops", coord="500|500")
    assert rows[0]["axe"] == 7000
    assert rows[0]["snob"] == 0


def test_import_incomings_and_stale_cleanup(ctx):
    future = fmt_ts(time.time() + 3600)
    past = "2020-01-01 00:00:00"
    csv = (f"target,origin,attacker,defender,arrival,tagged_as,notes\n"
           f"500|500,510|510,Mance,JonSnow,{future},noble,train inc\n"
           f"505|500,510|510,Mance,JonSnow,{past},fake,\n")
    assert import_incomings(ctx.conn, csv) == 2
    assert clear_stale_incomings(ctx.conn) == 1
    inc = call(ctx, "get_incomings")
    assert len(inc) == 1 and inc[0]["tagged_as"] == "noble"


def test_diplomacy_rejects_bad_relation(ctx):
    with pytest.raises(ValueError):
        import_diplomacy(ctx.conn, "WILD,frenemy\n")
    assert import_diplomacy(ctx.conn, "WILD,enemy,at war since day 1\n") == 1
    info = call(ctx, "get_world_info")
    assert info["diplomacy"][0]["relation"] == "enemy"


def test_get_tribe_and_members(ctx):
    t = call(ctx, "get_tribe", tag="nw")  # case-insensitive
    assert t["tag"] == "NW"
    assert [m["name"] for m in t["member_list"]] == ["JonSnow", "Sam"]


def test_villages_near_filters(ctx):
    barbs = call(ctx, "villages_near", coord="500|500", radius=5, owner="barbarian")
    assert [v["name"] for v in barbs] == ["Abandoned"]
    enemy = call(ctx, "villages_near", coord="500|500", radius=20, owner="WILD")
    assert [v["name"] for v in enemy] == ["Beyond the Wall"]


def test_find_closest_attackers_defaults_to_my_tribe(ctx):
    out = call(ctx, "find_closest_attackers", target="510|510", unit="ram", count=5)
    # distances from 510|510: 505|500 = 11.18, 501|501 = 12.73, 500|500 = 14.14
    assert [v["coord"] for v in out] == ["505|500", "501|501", "500|500"]
    assert all(v["player"] in ("JonSnow", "Sam") for v in out)


def test_db_query_readonly(ctx):
    rows = call(ctx, "db_query", sql="SELECT name FROM players ORDER BY points DESC")
    assert rows[0]["name"] == "JonSnow"
    err = call(ctx, "db_query", sql="DELETE FROM players")
    assert "error" in err
    # players table untouched
    assert ctx.conn.execute("SELECT COUNT(*) n FROM players").fetchone()["n"] == 3


def test_plan_operation_tool(ctx):
    plan = call(ctx, "plan_operation",
                waves=[{"origin": "500|500", "target": "510|510", "unit": "ram"},
                       {"origin": "505|500", "target": "510|510", "unit": "axe",
                        "label": "follow-up", "land_offset_s": 2}],
                land_time="2026-07-10 18:00:00")
    assert len(plan) == 2
    assert plan[0]["launch_ts"] <= plan[1]["launch_ts"]
