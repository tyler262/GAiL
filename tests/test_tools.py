import json

import pytest

from gail import intel, tools


@pytest.fixture(autouse=True)
def bound(conn):
    tools.bind(conn)
    yield
    tools.bind(None)


def call(tool, **kwargs):
    """Invoke the underlying function of a @beta_tool."""
    return json.loads(tool.call(kwargs))


def test_world_status(conn):
    out = call(tools.world_status)
    assert out["dataset_sizes"]["villages"] == 5
    assert out["unit_speeds_min_per_field"]["ram"] == 30.0


def test_find_player(conn):
    out = call(tools.find_player, name="kall")
    assert out[0]["name"] == "Kalle"
    assert out[0]["tribe"] == "NI!"


def test_find_tribe_includes_members_and_stance(conn):
    intel.set_stance(conn, "NI!", "enemy")
    out = call(tools.find_tribe, tag="NI!")
    assert out["stance"] == "enemy"
    assert out["member_list"][0]["name"] == "Kalle"


def test_player_villages(conn):
    out = call(tools.player_villages, name="Kalle")
    assert out["village_count"] == 2
    assert {v["coords"] for v in out["villages"]} == {"483|512", "505|495"}


def test_villages_near_stance_filter(conn):
    intel.set_stance(conn, "NI!", "enemy")
    out = call(tools.villages_near, coords="500|500", radius=25.0, stance="enemy")
    assert {v["coords"] for v in out["villages"]} == {"483|512", "505|495"}
    barbs = call(tools.villages_near, coords="500|500", radius=5.0,
                 stance="barbarian")
    assert barbs["villages"][0]["coords"] == "500|500"


def test_travel_time_tool(conn):
    out = call(tools.travel_time, origin="500|500", target="503|504",
               units="ram,light")
    assert out["distance_fields"] == 5.0
    assert out["travel_times"]["ram"] == "2:30:00"
    assert out["travel_times"]["light"] == "0:50:00"


def test_plan_launch_times(conn):
    out = call(tools.plan_launch_times,
               origins="480|520;492|515", target="500|500", unit="ram",
               landing_time="2026-07-07 07:00:00")
    assert len(out["plan"]) == 2
    assert all(p["lands_at"] == "2026-07-07 07:00:00" for p in out["plan"])


def test_troops_and_summary(conn):
    intel.set_troops(conn, (483, 512), {"axe": 6000, "ram": 220})
    out = call(tools.get_troops, player_or_coords="Kalle")
    assert out[0]["units"]["axe"] == 6000
    summary = call(tools.tribe_troop_summary, tag="NI!")
    assert summary["totals"] == {"axe": 6000, "ram": 220}


def test_list_incomings(conn):
    intel.add_incoming(conn, (480, 520), "2026-07-04 06:30:00",
                       origin=(483, 512), attacker="Kalle", unit_hint="ram")
    out = call(tools.list_incomings)
    assert out[0]["target"] == "480|520"
    assert out[0]["defender"] == "OurDuke"
    assert out[0]["origin"] == "483|512"


def test_notes_roundtrip(conn):
    call(tools.save_note, text="Op Hammerfall planned for Tuesday")
    out = call(tools.list_notes)
    assert out[0]["text"] == "Op Hammerfall planned for Tuesday"
