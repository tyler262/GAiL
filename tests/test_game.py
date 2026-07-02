from datetime import datetime, timedelta

import pytest

from gail import game


def test_parse_coords():
    assert game.parse_coords("500|500") == (500, 500)
    assert game.parse_coords("Village name (483|512) K54") == (483, 512)
    with pytest.raises(ValueError):
        game.parse_coords("not coords")


def test_parse_time_formats():
    assert game.parse_time("2026-07-04 06:30:00") == datetime(2026, 7, 4, 6, 30)
    assert game.parse_time("04.07.2026 06:30") == datetime(2026, 7, 4, 6, 30)


def test_distance():
    assert game.distance((500, 500), (503, 504)) == 5.0


def test_travel_time_uses_world_speeds(conn):
    # ram: 30 min/field, distance 5 fields -> 150 minutes
    tt = game.travel_time(conn, (500, 500), (503, 504), "ram")
    assert tt == timedelta(minutes=150)


def test_travel_time_unknown_unit(conn):
    with pytest.raises(ValueError, match="unknown unit"):
        game.travel_time(conn, (500, 500), (501, 500), "dragon")


def test_launch_plan_lands_together(conn):
    landing = datetime(2026, 7, 7, 7, 0, 0)
    plan = game.launch_plan(
        conn, [(480, 520), (492, 515), (505, 495)], (500, 500), "ram", landing)
    assert all(p["lands_at"] == "2026-07-07 07:00:00" for p in plan)
    # verify launch + travel == landing for each entry
    for p in plan:
        launch = datetime.strptime(p["launch_at"], "%Y-%m-%d %H:%M:%S")
        h, m, s = (int(x) for x in p["travel_time"].split(":"))
        assert launch + timedelta(hours=h, minutes=m, seconds=s) == landing
    # sorted earliest launch first (farthest origin leaves first)
    launches = [p["launch_at"] for p in plan]
    assert launches == sorted(launches)


def test_format_td():
    assert game.format_td(timedelta(hours=2, minutes=5, seconds=7)) == "2:05:07"
