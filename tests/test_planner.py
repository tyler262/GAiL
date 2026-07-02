from gail.config import WorldConfig
from gail.planner import (distance, fmt_ts, noble_train, parse_coord, parse_ts,
                          plan_landing, travel_seconds)


CFG = WorldConfig(world_speed=1.0, unit_speed=1.0)


def test_parse_coord():
    assert parse_coord("500|500") == (500, 500)
    assert parse_coord("(482|517) K54 village") == (482, 517)


def test_distance():
    assert distance((500, 500), (503, 504)) == 5.0


def test_travel_seconds_ram_speed1():
    # 10 fields at 30 min/field on speed 1 = 300 minutes
    assert travel_seconds(CFG, (500, 500), (510, 500), "ram") == 300 * 60


def test_travel_respects_world_speed():
    fast = WorldConfig(world_speed=2.0, unit_speed=1.5)
    # effective speed 3.0 -> 30/3 = 10 min per field
    assert travel_seconds(fast, (500, 500), (510, 500), "ram") == 100 * 60


def test_unit_alias():
    assert travel_seconds(CFG, (500, 500), (505, 500), "noble") == \
        travel_seconds(CFG, (500, 500), (505, 500), "snob")


def test_parse_and_format_ts_roundtrip():
    ts = parse_ts("2026-07-10 18:00:00")
    assert fmt_ts(ts) == "2026-07-10 18:00:00"


def test_plan_landing_sorted_by_launch_and_synced():
    land = parse_ts("2026-07-10 18:00:00")
    waves = [
        {"origin": "500|500", "target": "520|520", "unit": "ram", "label": "far nuke"},
        {"origin": "518|519", "target": "520|520", "unit": "ram", "label": "near nuke"},
    ]
    plan = plan_landing(CFG, waves, land)
    # Farther origin must launch first; both land at the same second.
    assert plan[0]["label"] == "far nuke"
    assert plan[0]["land_ts"] == plan[1]["land_ts"] == land
    assert plan[0]["launch_ts"] < plan[1]["launch_ts"]


def test_noble_train_gaps():
    land = parse_ts("2026-07-10 18:00:00")
    train = noble_train(CFG, (500, 500), (505, 505), land, nobles=4, gap_s=1)
    assert len(train) == 4
    lands = [w["land_ts"] for w in train]
    assert lands == [land, land + 1, land + 2, land + 3]
    # same origin/target/unit -> launches also 1s apart
    launches = [w["launch_ts"] for w in train]
    assert launches[1] - launches[0] == 1
