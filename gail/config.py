"""Configuration for GAiL.

Config lives in gail.toml in the current directory (or the path in the
GAIL_CONFIG env var). It holds the world, your tribe tag, and the DB path.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

CONFIG_ENV = "GAIL_CONFIG"
DEFAULT_CONFIG = "gail.toml"

CONFIG_TEMPLATE = """\
# GAiL configuration
world = "{world}"          # world subdomain, e.g. "en154" -> https://en154.tribalwars.net
tribe = "{tribe}"          # your tribe's tag as shown in game
db = "gail.db"             # SQLite database file for world data + intel
model = "claude-opus-4-8"  # Claude model that acts as the leader
"""


@dataclass
class Config:
    world: str = "en154"
    tribe: str = ""
    db: str = "gail.db"
    model: str = "claude-opus-4-8"
    path: Path | None = None

    @property
    def base_url(self) -> str:
        return f"https://{self.world}.tribalwars.net"


def config_path() -> Path:
    return Path(os.environ.get(CONFIG_ENV, DEFAULT_CONFIG))


def load_config() -> Config:
    path = config_path()
    if not path.exists():
        return Config(path=path)
    with open(path, "rb") as f:
        data = tomllib.load(f)
    return Config(
        world=data.get("world", "en154"),
        tribe=data.get("tribe", ""),
        db=data.get("db", "gail.db"),
        model=data.get("model", "claude-opus-4-8"),
        path=path,
    )


def write_config(world: str, tribe: str) -> Path:
    path = config_path()
    path.write_text(CONFIG_TEMPLATE.format(world=world, tribe=tribe))
    return path
