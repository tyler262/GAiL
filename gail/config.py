"""World configuration for GAiL.

Holds the world identifier, server URL, world speed settings, and unit data.
Persisted as JSON next to the database so `gail sync` can update speeds from
the server's own config endpoint.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path

# Base minutes-per-field for each unit on a speed-1 world.
# Effective minutes per field = base / (world_speed * unit_speed_modifier).
UNIT_BASE_SPEED: dict[str, float] = {
    "spear": 18.0,
    "sword": 22.0,
    "axe": 18.0,
    "archer": 18.0,
    "spy": 9.0,
    "light": 10.0,
    "marcher": 10.0,
    "heavy": 11.0,
    "ram": 30.0,
    "catapult": 30.0,
    "knight": 10.0,
    "snob": 35.0,
}

# Common aliases players use so the AI/CLI can be forgiving about names.
UNIT_ALIASES: dict[str, str] = {
    "sp": "spear", "spearman": "spear",
    "sw": "sword", "swordsman": "sword",
    "ax": "axe",
    "ar": "archer",
    "scout": "spy",
    "lc": "light", "lcav": "light", "light cavalry": "light",
    "ma": "marcher", "mounted archer": "marcher",
    "hc": "heavy", "hcav": "heavy", "heavy cavalry": "heavy",
    "cat": "catapult",
    "paladin": "knight", "pally": "knight",
    "noble": "snob", "nobleman": "snob",
}

DEFAULT_DATA_DIR = Path.home() / ".gail"


def normalize_unit(name: str) -> str:
    key = name.strip().lower()
    if key in UNIT_BASE_SPEED:
        return key
    if key in UNIT_ALIASES:
        return UNIT_ALIASES[key]
    raise ValueError(
        f"Unknown unit {name!r}. Known units: {', '.join(sorted(UNIT_BASE_SPEED))}"
    )


@dataclass
class WorldConfig:
    world: str = "en154"
    base_url: str = "https://en154.tribalwars.net"
    # Filled in from /interface.php?func=get_config on sync; 1.0 until then.
    world_speed: float = 1.0
    unit_speed: float = 1.0
    # Tribe context: our own tribe tag plus diplomacy shortcuts.
    my_tribe_tag: str = ""

    @property
    def effective_speed(self) -> float:
        return self.world_speed * self.unit_speed

    def minutes_per_field(self, unit: str) -> float:
        unit = normalize_unit(unit)
        return UNIT_BASE_SPEED[unit] / self.effective_speed

    # -- persistence ---------------------------------------------------

    @classmethod
    def path(cls, data_dir: Path) -> Path:
        return data_dir / "config.json"

    @classmethod
    def load(cls, data_dir: Path = DEFAULT_DATA_DIR) -> "WorldConfig":
        p = cls.path(data_dir)
        if p.exists():
            data = json.loads(p.read_text())
            known = {f.name for f in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
            return cls(**{k: v for k, v in data.items() if k in known})
        return cls()

    def save(self, data_dir: Path = DEFAULT_DATA_DIR) -> None:
        data_dir.mkdir(parents=True, exist_ok=True)
        self.path(data_dir).write_text(json.dumps(asdict(self), indent=2))


def world_url(world: str) -> str:
    """Derive the server URL from a world code like 'en154' or 'us70'."""
    market = "".join(c for c in world if c.isalpha())
    domain = {
        "en": "tribalwars.net",
        "us": "tribalwars.us",
        "uk": "tribalwars.co.uk",
    }.get(market, "tribalwars.net")
    return f"https://{world}.{domain}"
