"""Pull member intel packages from the tribe's Discord channel.

Members' Scout exe posts packages as `.gailintel.json` attachments via a
webhook. This module reads the channel with a bot token (Read Message History
permission), downloads new attachments, and imports them. The last-seen message
id is stored in meta, so each run only fetches what's new — no 24/7 process.

Setup guide: docs/DISCORD.md
"""

import json
import sqlite3

import requests

from . import db, importers
from .config import Config

API = "https://discord.com/api/v10"


def ingest(cfg: Config, conn: sqlite3.Connection, log=print) -> dict:
    if not (cfg.discord_bot_token and cfg.discord_channel_id):
        return {"imported": 0, "skipped": 0,
                "error": "Discord bot token / channel id not set (Settings)"}

    headers = {"Authorization": f"Bot {cfg.discord_bot_token}",
               "User-Agent": "GAiL/0.1"}
    after = db.get_meta(conn, "discord_last_message_id", "")
    imported, skipped = 0, 0
    newest_id = after

    while True:
        params = {"limit": 100}
        if after:
            params["after"] = after
        resp = requests.get(f"{API}/channels/{cfg.discord_channel_id}/messages",
                            headers=headers, params=params, timeout=30)
        if resp.status_code == 401:
            return {"imported": imported, "skipped": skipped,
                    "error": "Discord says the bot token is invalid"}
        if resp.status_code == 403:
            return {"imported": imported, "skipped": skipped,
                    "error": "Bot lacks access to that channel (invite it + "
                             "grant View Channel and Read Message History)"}
        resp.raise_for_status()
        messages = resp.json()
        if not messages:
            break
        # Discord returns newest-first; process oldest-first for sane ordering.
        messages.sort(key=lambda m: int(m["id"]))
        for msg in messages:
            newest_id = max(newest_id or "0", msg["id"], key=int)
            for att in msg.get("attachments", []):
                if not att["filename"].endswith((".gailintel.json", ".gailintel")):
                    continue
                if att.get("size", 0) > 10_000_000:
                    skipped += 1
                    continue
                try:
                    blob = requests.get(att["url"], timeout=30).text
                    pkg = json.loads(blob)
                    if not pkg.get("gail_intel"):
                        skipped += 1
                        continue
                    result = importers.import_package(conn, pkg, source="discord")
                    imported += 1
                    log(f"  intel from {result['player']}: {result['counts']}")
                except (requests.RequestException, ValueError, KeyError) as e:
                    skipped += 1
                    log(f"  skipped attachment {att['filename']}: {e}")
        after = messages[-1]["id"]
        if len(messages) < 100:
            break

    if newest_id and newest_id != db.get_meta(conn, "discord_last_message_id", ""):
        db.set_meta(conn, "discord_last_message_id", newest_id)
        conn.commit()
    return {"imported": imported, "skipped": skipped}
