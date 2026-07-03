"""Configuration: which world, where data lives, tribe identity."""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_FILE = "gail.json"
DATA_DIR = "gail_data"

# Market prefix -> game domain. The world id is e.g. "en154" = market "en", world 154.
MARKET_DOMAINS = {
    "en": "tribalwars.net",
    "us": "tribalwars.us",
    "uk": "tribalwars.co.uk",
    "de": "die-staemme.de",
    "nl": "tribalwars.nl",
    "pt": "tribalwars.com.pt",
    "br": "tribalwars.com.br",
    "pl": "plemiona.pl",
    "fr": "guerretribale.fr",
    "es": "guerrastribales.es",
    "it": "tribals.it",
    "cz": "divokekmeny.cz",
    "se": "tribalwars.se",
    "gr": "fyletikesmaxes.gr",
    "ru": "voynaplemyon.com",
    "hu": "klanhaboru.hu",
    "ro": "triburile.ro",
    "tr": "klanlar.org",
}


@dataclass
class Config:
    world: str = "en154"
    my_tribe: str = ""  # your tribe's tag, e.g. "GAiL"
    server_utc_offset_hours: float = 0.0
    base_url: str = ""  # override; otherwise derived from world
    data_dir: str = DATA_DIR
    anthropic_api_key: str = ""  # optional; env ANTHROPIC_API_KEY also works
    discord_bot_token: str = ""   # leader side: reads the intel channel
    discord_channel_id: str = ""  # the #gail-intel channel id
    discord_webhook_url: str = ""  # what members paste into Scout (kept for reference)
    auto_sync_minutes: int = 0    # >0 = background world sync + Discord ingest (server mode)
    listen_host: str = "127.0.0.1"  # set to 0.0.0.0 only behind HTTPS on a server
    diplomacy: dict = field(default_factory=dict)  # kept in DB; here only for reference

    @property
    def url(self) -> str:
        if self.base_url:
            return self.base_url.rstrip("/")
        market = "".join(c for c in self.world if c.isalpha()) or "en"
        domain = MARKET_DOMAINS.get(market, "tribalwars.net")
        return f"https://{self.world}.{domain}"

    @property
    def db_path(self) -> Path:
        return Path(self.data_dir) / "gail.db"


def load(path: str = CONFIG_FILE) -> Config:
    cfg = Config()
    p = Path(path)
    if p.exists():
        raw = json.loads(p.read_text())
        for key in ("world", "my_tribe", "server_utc_offset_hours", "base_url", "data_dir",
                    "anthropic_api_key", "discord_bot_token", "discord_channel_id",
                    "discord_webhook_url", "auto_sync_minutes", "listen_host"):
            if key in raw:
                setattr(cfg, key, raw[key])
    if os.environ.get("GAIL_WORLD"):
        cfg.world = os.environ["GAIL_WORLD"]
    return cfg


def save(cfg: Config, path: str = CONFIG_FILE) -> None:
    Path(path).write_text(
        json.dumps(
            {
                "world": cfg.world,
                "my_tribe": cfg.my_tribe,
                "server_utc_offset_hours": cfg.server_utc_offset_hours,
                "base_url": cfg.base_url,
                "data_dir": cfg.data_dir,
                "anthropic_api_key": cfg.anthropic_api_key,
                "discord_bot_token": cfg.discord_bot_token,
                "discord_channel_id": cfg.discord_channel_id,
                "discord_webhook_url": cfg.discord_webhook_url,
                "auto_sync_minutes": cfg.auto_sync_minutes,
                "listen_host": cfg.listen_host,
            },
            indent=2,
        )
        + "\n"
    )
