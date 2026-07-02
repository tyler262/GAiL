# GAiL — General AI Leader

**An AI war leader for your Tribal Wars tribe. Made by AI, for AI.**

GAiL ingests everything that matters for coordinating a tribe — village
locations, player and tribe stats, conquers, opponents-defeated rankings,
member-reported troop counts, building levels, incoming attacks, and
diplomacy — and puts an AI on top of it that you can ask to plan operations.

It is not a script that automates one task. It is a **tool surface for AI**:
the same tools power the built-in Claude commander (`gail ask` / `gail chat`)
and an MCP server (`gail mcp`) that any AI agent can connect to.

```
                         ┌──────────────────────────┐
  world data (public) ──▶│                          │◀── gail ask / gail chat
  en154 /map/*.txt       │   SQLite + game math     │        (built-in Claude commander)
                         │   (distances, timings,   │
  tribe intel (private)─▶│    launch schedules)     │◀── gail mcp
  troops / incomings /   │                          │        (any AI agent via MCP)
  buildings / diplomacy  └──────────────────────────┘
```

## Where the data comes from

Every Tribal Wars world publishes its map data as plain text — the same source
TWStats uses. For world 154 that's `https://en154.tribalwars.net/map/`:
`village.txt`, `player.txt`, `ally.txt`, `conquer.txt`, `kill_att/def/sup/all.txt`,
plus world settings from `interface.php?func=get_config`. `gail sync` pulls all
of it into a local SQLite database.

What *isn't* public — troop counts, building levels, incoming attacks — is the
intel your members hold. They export it from the game and you import it with
`gail import`. That combination is what no scraper can give you and what makes
the AI's plans real.

## Setup

```sh
pip install -e .            # or: pip install -e '.[mcp]' for the MCP server
gail config --world en154 --tribe YOURTAG
gail sync                   # download world data (repeat daily / before planning)
export ANTHROPIC_API_KEY=sk-ant-...   # for gail ask / gail chat
```

## Feeding it intel

CSV imports (header row optional, `-` reads stdin):

```sh
gail import troops troops.csv
#   coords,player,spear,sword,axe,archer,spy,light,marcher,heavy,ram,catapult,knight,snob
#   500|500,JonSnow,5000,5000,7000,0,50,3000,0,0,250,50,1,2

gail import incomings incs.csv
#   target,origin,attacker,defender,arrival,tagged_as,notes
#   500|500,510|510,Mance,JonSnow,2026-07-06 04:12:33,noble,4-wave train

gail import buildings buildings.csv
#   coords,player,hq,barracks,stable,workshop,academy,smithy,rally,market,
#   timber,clay,iron,farm,warehouse,wall,watchtower,church

gail import diplomacy diplo.csv
#   tag,relation,notes        (relation: us / ally / nap / enemy)
```

## Asking the leader

```sh
gail ask "Plan an op on Mance for Saturday 18:00 server time. Nukes land \
          5 minutes before a 4-noble train on his capital."
gail chat        # interactive council session
```

The AI has tools for player/tribe lookups, radius searches, recent conquers,
troop/building/incoming intel, travel-time math, synchronized launch
schedules, noble trains, closest-attacker selection, and a read-only SQL
escape hatch. Its output is a send list members can follow: who launches,
from where, which units, at what second.

Quick lookups without the AI:

```sh
gail info Mance                 # player search
gail info WILD                  # tribe overview
gail info "512|507"             # what's at this coordinate
gail dist "500|500" "512|507" --unit ram --land "2026-07-05 18:00:00"
```

## For AI: the MCP server

Expose the whole tool surface to any MCP-capable agent (Claude Code, Claude
Desktop, or your own):

```json
{ "mcpServers": { "gail": { "command": "gail", "args": ["mcp"] } } }
```

An agent should call `get_world_info` first — it reports world speed, your
tribe tag, data freshness, and diplomacy so the AI orients itself before
planning.

## Development

```sh
pip install -e '.[dev]'
pytest
```

Layout: `gail/world_data.py` (fetch + parse public data), `gail/intel.py`
(member intel imports), `gail/planner.py` (game math), `gail/tools.py` (the
shared AI tool registry), `gail/ai.py` (Claude commander loop),
`gail/mcp_server.py` (MCP), `gail/cli.py`.

## Notes & fair play

GAiL only reads the officially published world files and data your own members
contribute. It automates *thinking and coordination*, not in-game actions —
members still send their own attacks. Check your world's rules on external
tools as they apply to your usage.
