"""The GAiL intel package format + parsers for copied game pages.

Members copy their in-game overview pages (Ctrl+A, Ctrl+C); these parsers turn
that raw text into structured rows. Page layouts vary by world settings and can
change, so every package also carries the raw text — the leader side can always
re-parse with newer parsers (`intel_packages.raw_json` in the DB).

Stdlib only: this module is bundled into the member Scout exe.
"""

import json
import re
from datetime import datetime, timezone

PACKAGE_KEY = "gail_intel"
PACKAGE_VERSION = 1

SECTIONS = ("troops", "support", "buildings", "incomings", "commands")

COORD = re.compile(r"\((\d{1,3})\|(\d{1,3})\)")
NUM = re.compile(r"(?<![\w.:|])\d{1,6}(?![\w.:|])")  # standalone ints; skips K55, 18:42, 500|499
DATE_TIME = re.compile(
    r"(?:(\d{1,2})[./](\d{1,2})[./]?(\d{2,4})?\s*)?(?:at\s+)?(\d{1,2}):(\d{2}):(\d{2})")

# Column orders in the Units overview, by how many unit columns the world has.
UNIT_PROFILES = {
    9:  ["spear", "sword", "axe", "spy", "light", "heavy", "ram", "catapult", "snob"],
    10: ["spear", "sword", "axe", "spy", "light", "heavy", "ram", "catapult", "knight", "snob"],
    11: ["spear", "sword", "axe", "archer", "spy", "light", "marcher", "heavy", "ram",
         "catapult", "snob"],
    12: ["spear", "sword", "axe", "archer", "spy", "light", "marcher", "heavy", "ram",
         "catapult", "knight", "snob"],
}

# Column orders in the Buildings overview, by column count.
BUILDING_PROFILES = {
    15: ["main", "barracks", "stable", "garage", "snob", "smithy", "place", "market",
         "wood", "stone", "iron", "farm", "storage", "hide", "wall"],
    16: ["main", "barracks", "stable", "garage", "snob", "smithy", "place", "statue",
         "market", "wood", "stone", "iron", "farm", "storage", "hide", "wall"],
    17: ["main", "barracks", "stable", "garage", "watchtower", "snob", "smithy", "place",
         "statue", "market", "wood", "stone", "iron", "farm", "storage", "hide", "wall"],
    18: ["main", "barracks", "stable", "garage", "church", "watchtower", "snob", "smithy",
         "place", "statue", "market", "wood", "stone", "iron", "farm", "storage", "hide",
         "wall"],
}


def _lines_with_coords(text: str):
    for line in text.splitlines():
        coords = COORD.findall(line)
        if coords:
            yield line, [(int(x), int(y)) for x, y in coords]


def _numbers_after_last_coord(line: str):
    last = None
    for m in COORD.finditer(line):
        last = m
    tail = line[last.end():]
    return [int(n) for n in NUM.findall(tail)]


def _pick_profile(rows_numbers, profiles):
    """Pick the column mapping that matches the most rows (rows may have trailing
    extras like points; try exact length first, then longest profile <= length)."""
    from collections import Counter
    lengths = Counter(len(nums) for nums in rows_numbers if nums)
    for length, _ in lengths.most_common():
        if length in profiles:
            return length, profiles[length]
    # fall back: longest profile that fits the most common row length
    if lengths:
        common = lengths.most_common(1)[0][0]
        for plen in sorted(profiles, reverse=True):
            if plen <= common:
                return plen, profiles[plen]
    return None, None


def parse_units_table(text: str, profiles=UNIT_PROFILES):
    """Shared shape of the Troops / Support overviews: village (x|y) + unit counts."""
    rows, numbers = [], []
    for line, coords in _lines_with_coords(text):
        nums = _numbers_after_last_coord(line)
        rows.append((coords[-1], nums))
        numbers.append(nums)
    plen, profile = _pick_profile(numbers, profiles)
    if not profile:
        return []
    out = []
    for (x, y), nums in rows:
        if len(nums) < plen:
            continue
        counts = nums[:plen]  # trailing extras (points etc.) are dropped
        out.append({"x": x, "y": y, "units": dict(zip(profile, counts))})
    return out


def parse_troops(text: str):
    return parse_units_table(text, UNIT_PROFILES)


def parse_support(text: str):
    return parse_units_table(text, UNIT_PROFILES)


def parse_buildings(text: str):
    rows = parse_units_table(text, BUILDING_PROFILES)
    return [{"x": r["x"], "y": r["y"], "levels": r["units"]} for r in rows]


def _parse_arrival(line: str, now=None):
    now = now or datetime.now()
    m = DATE_TIME.search(line)
    if not m:
        return None
    day, month, year, hh, mm, ss = m.groups()
    lower = line.lower()
    if day and month:
        y = int(year) if year else now.year
        if y < 100:
            y += 2000
        base = datetime(y, int(month), int(day))
    elif "tomorrow" in lower:
        base = datetime(now.year, now.month, now.day)
        from datetime import timedelta
        base += timedelta(days=1)
    else:  # "today at", or bare time
        base = datetime(now.year, now.month, now.day)
    return base.replace(hour=int(hh), minute=int(mm), second=int(ss)) \
               .strftime("%Y-%m-%d %H:%M:%S")


def _kind_of(line: str, default="attack"):
    lower = line.lower()
    for kind in ("return", "support", "attack"):
        if kind in lower:
            return kind
    return default


def parse_incomings(text: str, now=None):
    """Incomings overview rows. Column order is Destination, Origin — a command
    label may add a third coord, so we take the last two: (..., destination, origin)."""
    out = []
    for line, coords in _lines_with_coords(text):
        arrival = _parse_arrival(line, now)
        if not arrival:
            continue
        if len(coords) >= 2:
            (tx, ty), (ox, oy) = coords[-2], coords[-1]
        else:
            (tx, ty), (ox, oy) = coords[-1], (None, None)
        out.append({"target_x": tx, "target_y": ty, "origin_x": ox, "origin_y": oy,
                    "arrival": arrival, "type": _kind_of(line), "note": ""})
    return out


def parse_commands(text: str, now=None):
    """Own commands overview: label with target coord + arrival; origin if present."""
    out = []
    for line, coords in _lines_with_coords(text):
        arrival = _parse_arrival(line, now)
        if not arrival:
            continue
        if len(coords) >= 2:
            (ox, oy), (tx, ty) = coords[-1], coords[-2]
        else:
            (tx, ty), (ox, oy) = coords[-1], (None, None)
        out.append({"origin_x": ox, "origin_y": oy, "target_x": tx, "target_y": ty,
                    "arrival": arrival, "kind": _kind_of(line)})
    return out


PARSERS = {
    "troops": parse_troops,
    "support": parse_support,
    "buildings": parse_buildings,
    "incomings": parse_incomings,
    "commands": parse_commands,
}


def build_package(world: str, player: str, sections: dict, raw: dict) -> dict:
    return {
        PACKAGE_KEY: PACKAGE_VERSION,
        "world": world,
        "player": player,
        "captured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sections": {k: v for k, v in sections.items() if v},
        "raw": raw,
    }


def is_package(obj) -> bool:
    return isinstance(obj, dict) and obj.get(PACKAGE_KEY) == PACKAGE_VERSION


def loads_package(data: str):
    obj = json.loads(data)
    if not is_package(obj):
        raise ValueError("not a GAiL intel package")
    return obj


def reparse_package(pkg: dict) -> dict:
    """Re-run current parsers over the package's raw text (for parser upgrades)."""
    sections = dict(pkg.get("sections") or {})
    for name, text in (pkg.get("raw") or {}).items():
        if name in PARSERS and text:
            parsed = PARSERS[name](text)
            if parsed:
                sections[name] = parsed
    pkg = dict(pkg)
    pkg["sections"] = sections
    return pkg
