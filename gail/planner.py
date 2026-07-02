"""Game math: distances, travel times, launch schedules, noble trains.

All times are computed in server time as unix timestamps; formatting helpers
render them as `YYYY-MM-DD HH:MM:SS`.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone

from .config import WorldConfig, normalize_unit

COORD_RE = re.compile(r"(\d{1,3})\|(\d{1,3})")


def parse_coord(s: str) -> tuple[int, int]:
    """Accept '500|500', '500 500', or '(500|500) village name'."""
    m = COORD_RE.search(s)
    if not m:
        raise ValueError(f"No coordinates found in {s!r} (expected e.g. '500|500')")
    return int(m.group(1)), int(m.group(2))


def distance(a: tuple[int, int], b: tuple[int, int]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def travel_seconds(config: WorldConfig, origin: tuple[int, int],
                   target: tuple[int, int], unit: str) -> int:
    """Travel time for the given (slowest) unit, rounded to whole seconds."""
    unit = normalize_unit(unit)
    fields = distance(origin, target)
    return round(fields * config.minutes_per_field(unit) * 60)


def launch_ts(config: WorldConfig, origin: tuple[int, int],
              target: tuple[int, int], unit: str, land_ts: int) -> int:
    return land_ts - travel_seconds(config, origin, target, unit)


def fmt_ts(ts: int | float) -> str:
    return datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def parse_ts(s: str) -> int:
    """Parse 'YYYY-MM-DD HH:MM[:SS]' as server (UTC) time."""
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return int(datetime.strptime(s.strip(), fmt).replace(tzinfo=timezone.utc).timestamp())
        except ValueError:
            continue
    raise ValueError(f"Could not parse time {s!r} (use 'YYYY-MM-DD HH:MM:SS')")


def plan_landing(config: WorldConfig, waves: list[dict], land_ts: int) -> list[dict]:
    """Compute a synchronized launch schedule.

    Each wave: {"origin": "500|500", "target": "510|512", "unit": "ram",
                optional "label": str, optional "land_offset_s": int}
    Returns waves sorted by launch time with launch/land timestamps filled in.
    """
    plan = []
    for w in waves:
        origin = parse_coord(w["origin"])
        target = parse_coord(w["target"])
        unit = normalize_unit(w["unit"])
        wave_land = land_ts + int(w.get("land_offset_s", 0))
        launch = launch_ts(config, origin, target, unit, wave_land)
        secs = travel_seconds(config, origin, target, unit)
        plan.append({
            "label": w.get("label", ""),
            "origin": f"{origin[0]}|{origin[1]}",
            "target": f"{target[0]}|{target[1]}",
            "unit": unit,
            "distance_fields": round(distance(origin, target), 2),
            "travel_time": f"{secs // 3600}:{secs % 3600 // 60:02d}:{secs % 60:02d}",
            "launch_ts": launch,
            "launch_time": fmt_ts(launch),
            "land_ts": wave_land,
            "land_time": fmt_ts(wave_land),
        })
    plan.sort(key=lambda p: p["launch_ts"])
    return plan


def noble_train(config: WorldConfig, origin: tuple[int, int], target: tuple[int, int],
                land_ts: int, nobles: int = 4, gap_s: int = 1,
                escort_unit: str = "snob") -> list[dict]:
    """Plan a noble train: `nobles` waves landing `gap_s` seconds apart."""
    waves = [
        {"origin": f"{origin[0]}|{origin[1]}", "target": f"{target[0]}|{target[1]}",
         "unit": escort_unit, "label": f"noble {i + 1}/{nobles}", "land_offset_s": i * gap_s}
        for i in range(nobles)
    ]
    return plan_landing(config, waves, land_ts)
