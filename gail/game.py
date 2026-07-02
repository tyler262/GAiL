"""Game math: distances, travel times, synchronized launch plans.

Unit speeds come from the world's get_unit_info data (minutes per field,
already adjusted for world speed and unit speed modifiers). Travel time
is distance * speed, with distance the exact euclidean distance between
village coordinates. An army moves at the speed of its slowest unit.
"""

from __future__ import annotations

import math
import re
import sqlite3
from datetime import datetime, timedelta

COORD_RE = re.compile(r"(\d{1,3})\|(\d{1,3})")

# Fallback base speeds (min/field on a speed-1 world) if unit_info was not
# synced yet. Real values should always come from the world's unit_info.
DEFAULT_SPEEDS = {
    "spear": 18.0, "sword": 22.0, "axe": 18.0, "archer": 18.0,
    "spy": 9.0, "light": 10.0, "marcher": 10.0, "heavy": 11.0,
    "ram": 30.0, "catapult": 30.0, "knight": 10.0, "snob": 35.0,
}

TIME_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d.%m.%Y %H:%M:%S",
                "%d.%m.%Y %H:%M")


def parse_coords(text: str) -> tuple[int, int]:
    m = COORD_RE.search(text)
    if not m:
        raise ValueError(f"no coordinates found in {text!r} (expected e.g. 500|500)")
    return int(m.group(1)), int(m.group(2))


def parse_time(text: str) -> datetime:
    for fmt in TIME_FORMATS:
        try:
            return datetime.strptime(text.strip(), fmt)
        except ValueError:
            continue
    raise ValueError(f"cannot parse time {text!r}; use YYYY-MM-DD HH:MM:SS")


def distance(a: tuple[int, int], b: tuple[int, int]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def unit_speeds(conn: sqlite3.Connection) -> dict[str, float]:
    rows = conn.execute("SELECT unit, speed FROM unit_info").fetchall()
    if rows:
        return {r["unit"]: r["speed"] for r in rows}
    return dict(DEFAULT_SPEEDS)


def travel_seconds(dist: float, speed_min_per_field: float) -> int:
    return round(dist * speed_min_per_field * 60)


def travel_time(conn: sqlite3.Connection, origin: tuple[int, int],
                target: tuple[int, int], unit: str) -> timedelta:
    speeds = unit_speeds(conn)
    if unit not in speeds:
        raise ValueError(f"unknown unit {unit!r}; known: {', '.join(sorted(speeds))}")
    dist = distance(origin, target)
    return timedelta(seconds=travel_seconds(dist, speeds[unit]))


def format_td(td: timedelta) -> str:
    total = int(td.total_seconds())
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}"


def launch_plan(conn: sqlite3.Connection,
                origins: list[tuple[int, int]],
                target: tuple[int, int],
                unit: str,
                landing: datetime) -> list[dict]:
    """For each origin, when must the attack leave to land at `landing`."""
    plan = []
    for origin in origins:
        tt = travel_time(conn, origin, target, unit)
        plan.append({
            "origin": f"{origin[0]}|{origin[1]}",
            "target": f"{target[0]}|{target[1]}",
            "unit": unit,
            "distance": round(distance(origin, target), 2),
            "travel_time": format_td(tt),
            "launch_at": (landing - tt).strftime("%Y-%m-%d %H:%M:%S"),
            "lands_at": landing.strftime("%Y-%m-%d %H:%M:%S"),
        })
    plan.sort(key=lambda p: p["launch_at"])
    return plan
