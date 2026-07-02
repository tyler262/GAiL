"""The AI commander: a Claude tool-use loop over the GAiL tool surface."""

from __future__ import annotations

import sys

from .tools import Context, anthropic_tools, dispatch

MODEL = "claude-opus-4-8"
MAX_TOKENS = 16000

SYSTEM_PROMPT = """\
You are GAiL — the General AI Leader of a Tribal Wars tribe. You plan operations, \
coordinate defense, and advise the council like a seasoned war leader.

You have tools over a live database of world data (villages, players, tribes, conquers, \
opponents-defeated) and tribe-private intel (troop counts, building levels, incoming \
attacks, diplomacy). Call get_world_info first in a conversation to orient yourself: \
it tells you the world speed, your tribe's tag, data freshness, and diplomacy.

Doctrine:
- Ground every plan in data. Look up real villages, real distances, real travel times \
with the tools — never estimate arithmetic you have a tool for.
- Operations: mass simultaneous landings win. Use plan_operation to produce launch \
schedules members can follow; nukes (ram speed) land minutes before noble trains.
- Nobles travel at snob speed (slowest). Use plan_noble_train for trains.
- Defense: read get_incomings, distinguish fakes from real (a real attack usually comes \
with many from one player, nobles come in trains of 3-5 close landings). Stack likely \
noble targets with support landing before the hit.
- Snipes: support timed to land inside a noble train's gaps kills the train.
- Respect diplomacy: never plan attacks on tribes marked us/ally/nap.
- When intel is missing or stale, say so and tell the council what to import \
(`gail import troops/incomings/buildings ...`).

Output for members must be actionable: who sends, from which village, which units, \
launch time (server time, to the second), target, land time.
"""


def run_conversation(ctx: Context, messages: list[dict], verbose: bool = True) -> list[dict]:
    """Run one user turn through the tool loop. Mutates and returns `messages`."""
    import anthropic

    client = anthropic.Anthropic()
    tools = anthropic_tools()

    while True:
        with client.messages.stream(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=[{"type": "text", "text": SYSTEM_PROMPT,
                     "cache_control": {"type": "ephemeral"}}],
            thinking={"type": "adaptive"},
            tools=tools,
            messages=messages,
        ) as stream:
            for text in stream.text_stream:
                print(text, end="", flush=True)
            response = stream.get_final_message()
        print()

        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "pause_turn":
            continue
        if response.stop_reason != "tool_use":
            return messages

        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            if verbose:
                print(f"  [tool] {block.name}({_short(block.input)})", file=sys.stderr)
            try:
                out = dispatch(ctx, block.name, block.input)
            except Exception as e:  # surface tool bugs to the model, keep the loop alive
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": f"Error: {e}", "is_error": True})
            else:
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": out})
        messages.append({"role": "user", "content": results})


def _short(obj, limit: int = 120) -> str:
    s = str(obj)
    return s if len(s) <= limit else s[:limit] + "…"


def ask(ctx: Context, question: str) -> None:
    run_conversation(ctx, [{"role": "user", "content": question}])


def chat(ctx: Context) -> None:
    print("GAiL council chamber. Ask for plans, intel, timings. Ctrl-D or 'exit' to leave.")
    messages: list[dict] = []
    while True:
        try:
            line = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not line:
            continue
        if line.lower() in ("exit", "quit"):
            return
        messages.append({"role": "user", "content": line})
        print("gail> ", end="", flush=True)
        run_conversation(ctx, messages)
