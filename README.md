# GAiL — General AI Leader

**Made by AI, for AI.** GAiL is an AI leader for a Tribal Wars tribe. It is not
a script that automates clicks — it is Claude sitting in the war room with
every stat on the world in front of it, ready to plan operations when you ask.

Built for world **en154**, works on any `.net` world.

## What it does

- **Consumes the whole world.** Syncs the official Tribal Wars map data (the
  same source TWStats.com aggregates): every village, player, tribe, conquer,
  OD ranking, plus the world's real speed/unit/morale/night-bonus settings.
- **Consumes your tribe's private intel.** Members' troop counts, incoming
  attacks, and your diplomacy (allies / enemies / NAPs) go into a local
  SQLite database that only you hold.
- **Knows the game math.** Exact travel times from real world-154 unit
  speeds, and synchronized launch plans: give it a landing time and it works
  backwards to the second for every origin village.
- **Leads when asked.** `gail chat` opens a session with the AI leader. Ask
  it to plan a noble op, assess an incoming wave, pick fake targets, or
  decide who supports whom — it pulls the data itself with tools and gives
  orders, not options. It saves its decisions as notes so the next session
  picks up where it left off.

## Setup

```bash
pip install -e .
gail init --world en154 --tribe "YOUR-TAG"
gail sync                        # pull world data (repeat daily-ish)
export ANTHROPIC_API_KEY=sk-...  # or `ant auth login`
gail chat
```

## Feeding it intel

World data is public; troops and incomings are not. Feed those in:

```bash
# Troop counts — one village at a time...
gail troops set 500|500 spear=1200 sword=800 axe=0 heavy=150 ram=0

# ...or a CSV export for many (header: coords,spear,sword,axe,...)
gail troops import tribe_troops.csv

# Incoming attacks
gail incoming add --target 500|500 --arrival "2026-07-04 06:30:00" \
    --attacker SomeEnemy --origin 483|512 --unit ram --by YourName
gail incoming list
gail incoming prune              # drop ones that already landed

# Diplomacy
gail diplomacy set ENEMYTAG enemy
gail diplomacy set FRIENDTAG ally
```

## Asking for leadership

```bash
gail chat
```

Then talk to it like a duke:

> plan a noble op on player Kalle: 3 nukes + 1 train, landing tuesday 07:00
> server time. our launch villages are 480|520, 492|515, 501|498, 488|509

> we have 14 incomings on Bob tagged ram, list them and tell me which are
> real and where to stack support from

> who in range of 505|495 has fresh troop intel and can send a full nuke?

One-shot questions work too: `gail ask "biggest threats to our cluster this week?"`

## How it's built

```
gail/
├── worlddata.py   sync from /map/*.txt + interface.php config endpoints
├── db.py          SQLite schema: world data + tribe intel + notes
├── game.py        distances, travel times, synchronized launch plans
├── intel.py       troop imports, incomings, diplomacy
├── tools.py       14 tools the AI uses to see everything above
├── leader.py      Claude (Opus 4.8) with the GAiL system prompt
└── cli.py         gail init / sync / status / chat / ask / troops / incoming / diplomacy
```

The AI layer uses the Anthropic SDK's tool runner: Claude decides which
tools to call, reads the results, and keeps going until the plan is done.

## Notes

- `gail.db` and `gail.toml` are git-ignored — your tribe's intel stays local.
- The map endpoints are official and rate-limit friendly; sync once or twice
  a day, not in a loop.
- Fair play: GAiL plans and advises; humans send the attacks. It never
  touches your account.
