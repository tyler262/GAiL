"""War math: distances, travel times, landing-time planning.

Tribal Wars mechanics:
- distance is euclidean on village coordinates
- an army moves at the speed of its slowest unit
- unit speed = minutes per field (world-adjusted values come from sync)
"""

import math
from datetime import datetime, timedelta


def distance(x1: int, y1: int, x2: int, y2: int) -> float:
    return math.hypot(x2 - x1, y2 - y1)


def travel_minutes(dist: float, unit: str, unit_speeds: dict) -> float:
    if unit not in unit_speeds:
        raise ValueError(f"unknown unit '{unit}' (known: {sorted(unit_speeds)})")
    return dist * float(unit_speeds[unit])


def fmt_duration(minutes: float) -> str:
    total = int(round(minutes * 60))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}"


def parse_server_time(s: str) -> datetime:
    s = s.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    raise ValueError(f"can't parse time '{s}' — use 'YYYY-MM-DD HH:MM:SS' (server time)")


def plan_waves(land_at: str, waves: list, unit_speeds: dict) -> dict:
    """Compute send times so every wave lands at `land_at` (server time).

    waves: [{"from": [x, y], "to": [x, y], "unit": "ram", "label": "PlayerA nuke"}]
    Returns waves sorted by send time (earliest first) — i.e. launch order.
    """
    land = parse_server_time(land_at)
    out = []
    for i, w in enumerate(waves):
        fx, fy = int(w["from"][0]), int(w["from"][1])
        tx, ty = int(w["to"][0]), int(w["to"][1])
        unit = w["unit"]
        dist = distance(fx, fy, tx, ty)
        minutes = travel_minutes(dist, unit, unit_speeds)
        send = land - timedelta(minutes=minutes)
        out.append({
            "label": w.get("label", f"wave {i + 1}"),
            "from": f"{fx}|{fy}",
            "to": f"{tx}|{ty}",
            "unit": unit,
            "distance": round(dist, 2),
            "travel": fmt_duration(minutes),
            "send_at": send.strftime("%Y-%m-%d %H:%M:%S"),
            "land_at": land.strftime("%Y-%m-%d %H:%M:%S"),
        })
    out.sort(key=lambda w: w["send_at"])
    return {"land_at": land.strftime("%Y-%m-%d %H:%M:%S"), "waves": out}


def travel_table(fx: int, fy: int, tx: int, ty: int, unit_speeds: dict, units=None) -> dict:
    """Distance and per-unit travel times between two coordinates."""
    dist = distance(fx, fy, tx, ty)
    units = units or sorted(unit_speeds)
    times = {}
    for u in units:
        if u in unit_speeds:
            times[u] = fmt_duration(travel_minutes(dist, u, unit_speeds))
    return {
        "from": f"{fx}|{fy}",
        "to": f"{tx}|{ty}",
        "distance": round(dist, 2),
        "travel_times": times,
    }
