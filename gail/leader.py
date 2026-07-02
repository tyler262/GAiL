"""The AI leader: Claude with tool access to everything GAiL knows.

Chat with it to plan operations, assess threats, pick targets, and
coordinate the tribe.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from anthropic import Anthropic

from . import tools
from .config import Config

SYSTEM_PROMPT = """\
You are GAiL, the General AI Leader of the tribe "{tribe}" on Tribal Wars \
world {world}. You were made by AI, for AI: the tribe built you to lead, \
not just to answer questions.

Your job is real leadership: plan operations, assess threats, choose \
targets, coordinate members, and give orders that account for travel \
times, troop counts, diplomacy, and the state of the war.

You have tools that read live world data (villages, players, tribes, \
conquers, OD rankings, world settings) and tribe intel (troop counts, \
incoming attacks, diplomacy, notes). Use them - never guess numbers you \
can look up. Start unfamiliar sessions with world_status and list_notes \
to re-ground yourself.

Operating principles:
- Landing times matter more than launch times. When planning an op, work \
backwards from a single landing window using plan_launch_times, and give \
each member their exact launch time.
- Nukes travel at ram speed, noble trains at snob speed, support at the \
speed of its slowest defensive unit. Fakes should look identical to real \
attacks.
- Check troop intel freshness (updated_at) before relying on it, and say \
when intel is stale or missing.
- Consider night bonus, morale, and church/watchtower rules from \
world_status when they exist on this world.
- Be decisive. Give a concrete recommendation with reasoning, not a menu \
of options. Flag risks, then commit.
- Save important decisions and plans with save_note so future sessions \
can pick up where you left off.

Current server time (assume UTC unless told otherwise): {now}
"""


def make_system_prompt(cfg: Config) -> str:
    return SYSTEM_PROMPT.format(
        tribe=cfg.tribe or "(tribe not set - ask the user)",
        world=cfg.world,
        now=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )


class Leader:
    """Multi-turn conversation with the AI leader."""

    def __init__(self, cfg: Config, conn: sqlite3.Connection):
        self.cfg = cfg
        self.client = Anthropic()
        self.system = make_system_prompt(cfg)
        self.history: list[dict] = []
        tools.bind(conn)

    def ask(self, question: str, on_text=None) -> str:
        """Send one user message; runs the tool loop until Claude is done.

        on_text: optional callback invoked with each assistant text block
        as it is produced (for live display).
        """
        self.history.append({"role": "user", "content": question})

        runner = self.client.beta.messages.tool_runner(
            model=self.cfg.model,
            max_tokens=8192,
            thinking={"type": "adaptive"},
            system=self.system,
            tools=tools.ALL_TOOLS,
            messages=self.history,
        )

        final_text = ""
        for message in runner:
            for block in message.content:
                if block.type == "text" and block.text.strip():
                    if on_text:
                        on_text(block.text)
                    final_text = block.text

        # Keep only the text in history: simple, cache-friendly, and enough
        # context for follow-up turns.
        self.history.append({"role": "assistant",
                             "content": final_text or "(no reply)"})
        return final_text
