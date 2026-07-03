# GAiL — General AI Leader

**Made by AI, for AI.**

GAiL is an AI leadership copilot for a Tribal Wars tribe. It consumes everything that
matters for coordinating players — village locations, player and tribe stats, conquers,
kill stats, world settings, plus the private intel your tribe shares (troop counts,
incoming attacks, building levels) — and puts an AI (Claude) on top of it with real
tools, so you can *ask it to plan operations* instead of clicking through spreadsheets.

The design philosophy: don't hard-code strategy into scripts. Build a clean data layer
and a small set of precise tools (SQL over all the data, travel-time math, synchronized
landing planner), then let the AI do the leading.

```
┌─────────────────────────────────────────────────────────────┐
│  you: "Plan a noble op on BigBad's cluster around 512|488,  │
│        landing Saturday 07:00. Who has nukes in range?"     │
├─────────────────────────────────────────────────────────────┤
│  GAiL (Claude) ── tools ──►  sql()          read everything │
│                              travel_time()  war math        │
│                              plan_landing() send times      │
│                              server_time()  now             │
├─────────────────────────────────────────────────────────────┤
│  SQLite  ◄── sync (official world data, same feeds TWStats  │
│              uses) + imports (troops / incomings / builds)  │
└─────────────────────────────────────────────────────────────┘
```

## Data sources

1. **Official world data endpoints** (public, updated ~hourly by InnoGames — these are
   the same feeds TWStats.com is built on, but going to the source is faster and always
   current): `map/village.txt`, `map/player.txt`, `map/ally.txt`, `map/conquer.txt`,
   `map/kill_att.txt`, `map/kill_def.txt`, `map/kill_all.txt`, and the world/unit config
   from `interface.php`.
2. **Tribe-shared intel** (private — the game doesn't publish it, so your members
   export/paste it): troop counts per village, incoming attacks, building levels.
   Imported from simple CSV files (see `examples/`).
3. **Diplomacy** you declare: which tribes are allies, NAPs, enemies.

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...     # for the AI leader

python -m gail init --world en154       # or us154, de154, ... (world 154)
python -m gail sync                     # pull world data into gail_data/gail.db
```

`init` writes `gail.json`. Edit it to set your tribe tag and the server's UTC offset:

```json
{
  "world": "en154",
  "my_tribe": "TAG",
  "server_utc_offset_hours": 1
}
```

## Everyday use

```bash
# keep the map fresh (safe to run on a cron/hourly)
python -m gail sync

# declare diplomacy
python -m gail diplomacy set BigBad enemy
python -m gail diplomacy set Friends ally
python -m gail diplomacy list

# import tribe intel (see examples/ for the CSV formats)
python -m gail import troops examples/troops.csv
python -m gail import incomings examples/incomings.csv
python -m gail import buildings examples/buildings.csv

# quick human-facing summary
python -m gail status

# poke the database yourself
python -m gail sql "SELECT name, points FROM players ORDER BY points DESC LIMIT 10"
```

## Ask the AI Leader

```bash
# one-shot question
python -m gail ask "Which enemy players border our cluster and how strong are they?"

# interactive war room (REPL, keeps conversation context)
python -m gail ask

# operation planning mode (same as ask, with a planning-focused briefing)
python -m gail plan "Noble op on BigBad around 512|488, land Saturday 07:00 server time"
```

GAiL answers with real data: it writes its own SQL against the synced world +
tribe-intel database, computes travel times from the live world config, and uses the
landing planner to output exact send times per player/village so a whole operation
lands in the same second-window.

Example things to ask:

- "Who in our tribe can defend 502|491 before the incoming lands at 18:42?"
- "Rank BigBad's members by ODA — who are the fighters?"
- "We have 6 incomings tagged — cross-reference origins, is this one player or a group op?"
- "Plan fakes from our east flank to screen the real op."

## Import formats (what members share)

**troops.csv** — one row per village. Coordinates plus any unit columns present
(`spear, sword, axe, archer, spy, light, marcher, heavy, ram, catapult, knight, snob`):

```csv
x,y,spear,sword,axe,light,ram,catapult,snob
501,499,2000,2000,0,0,0,20,0
502,498,0,0,6800,2900,250,50,1
```

**incomings.csv** — what the target player sees:

```csv
target_x,target_y,origin_x,origin_y,arrival,type,note
501,499,489,478,2026-07-05 18:42:11,attack,tagged as ram train
```

**buildings.csv** — long format, one row per building:

```csv
x,y,building,level
501,499,wall,20
501,499,smithy,20
```

## For AI, by AI

The AI-facing surface is deliberately small and sharp:

| tool | what it does |
|---|---|
| `sql` | read-only SELECT over the whole database (schema is in the system prompt) |
| `travel_time` | distance + per-unit travel times between two coordinates, from live world config |
| `plan_landing` | given a landing time and waves (source → target, slowest unit), returns exact send times |
| `server_time` | current server time |

That's the whole contract. Everything else — target selection, wave composition,
who-covers-whom, fake screens, snipe timings — is reasoning, and reasoning is the AI's
job. Adding a new capability for the AI usually means adding a table, not a feature.

## Notes

- The world data endpoints are rate-limited by InnoGames; `sync` fetches each file once
  per run. Hourly syncing is polite and plenty.
- GAiL never touches your game account and sends nothing to the game — it only reads
  public endpoints and files you feed it. Check your world's rules on external tools;
  planning aids operating on public data + manually shared info are the same category
  as TWStats/spreadsheets.
- The database is plain SQLite at `gail_data/gail.db` — open it with anything.
