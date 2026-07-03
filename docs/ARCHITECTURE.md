# GAiL — How it works

Flow diagrams for the whole system. (GitHub renders these automatically.)

## 1. The big picture

```mermaid
flowchart LR
    subgraph sources [Data sources]
        TW["Game world data<br/>(public, hourly)<br/>villages · players · tribes<br/>conquers · kill stats · world config"]
        SCOUT["Members' GAiL-Scout.exe<br/>troops · support · buildings<br/>incomings · commands"]
        LEADER_IN["Leadership<br/>tribe tag · allies/enemies"]
    end

    DISCORD["#gail-intel channel<br/>(private Discord)"]

    subgraph gail [GAiL - leader's PC or tribe server]
        SYNC["Sync + Discord ingest<br/>(scheduled on server)"]
        DB[("SQLite database<br/>gail_data/gail.db")]
        TOOLS["AI tools<br/>sql · travel_time<br/>plan_landing · server_time"]
        UI["War Room UI<br/>login + per-user AI budgets"]
    end

    CLAUDE["Claude<br/>(the AI leader)"]

    TW --> SYNC --> DB
    SCOUT -->|webhook| DISCORD -->|bot token| SYNC
    LEADER_IN -->|Settings + Diplomacy tabs| DB
    UI <-->|chat| CLAUDE
    CLAUDE <-->|tool calls| TOOLS <--> DB
    CLAUDE -->|marching orders, defense plans| UI
```

## 1b. Member intel pipeline (Scout)

```mermaid
sequenceDiagram
    actor M as Member
    participant B as Their browser (logged in)
    participant S as GAiL-Scout.exe
    participant D as Discord #gail-intel
    participant G as GAiL (leader/server)

    M->>S: click "Open page" (e.g. Troops)
    S->>B: opens the in-game overview
    M->>B: Ctrl+A, Ctrl+C
    S->>S: clipboard watcher parses the copy → ✓
    Note over S: repeat per section (~60s total)
    M->>S: "Send to tribe"
    S->>D: package posted via webhook<br/>(parsed rows + raw text)
    G->>D: on every sync: read new messages (bot)
    G->>G: import → troops / support / buildings /<br/>incomings / commands tables
```

Scout never logs in and never calls the game servers — it only reads what the member
copied from pages they were already viewing, which keeps members clear of the game's
external-tool rules.

## 1c. Who can use the AI (and where the key lives)

```mermaid
flowchart LR
    KEY["Anthropic API key<br/>(gail.json on the server — only there)"]
    subgraph server [Tribe server - $5/mo VPS]
        GAIL["GAiL war room<br/>HTTPS via Caddy"]
        BUDGET["per-account daily budgets<br/>(blocks overspend, resets 00:00 UTC)"]
    end
    L["You (admin account)"] -->|password| GAIL
    C1["Co-leader accounts"] -->|password| GAIL
    M["Members"] -.->|no login, no key —<br/>they only submit intel via Scout| GAIL
    GAIL --- BUDGET
    KEY --- GAIL
```

## 2. Asking the AI leader a question

```mermaid
sequenceDiagram
    actor L as Leader (browser)
    participant G as GAiL server (local)
    participant C as Claude
    participant D as SQLite DB

    L->>G: "Who can defend 502|498 before 18:42?"
    G->>C: question + briefing (tribe, diplomacy, schema, unit speeds)
    loop until Claude has what it needs
        C->>G: tool call (e.g. sql: incomings on 502|498)
        G->>D: read-only query
        D-->>G: rows
        G-->>C: results
        C->>G: tool call (travel_time from each member village)
        G-->>C: distances + times per unit
    end
    C-->>G: answer, streamed word by word
    G-->>L: "PlayerB (2 fields, spears land 17:50) and PlayerC... send now."
```

## 3. Planning an operation

```mermaid
flowchart TD
    A["Leader: 'Noble op on BigBad's cluster<br/>around 512|488, land Saturday 07:00'"] --> B
    B["Claude scouts the data (sql):<br/>enemy villages in area, points, wall levels,<br/>our members in range, their troop intel"] --> C
    C["Claude picks targets + launch villages<br/>(reasons stated: range, nukes available,<br/>noble counts, ODA of defenders)"] --> D
    D["plan_landing tool:<br/>exact send time per wave so<br/>everything lands together"] --> E
    E["Marching orders, per player,<br/>in launch order — copy-paste<br/>into tribe forum / Discord"]
    C -->|"intel missing (no troop data for X)"| F["Tells leadership exactly<br/>what to import"]
```

## 4. How GAiL knows friend from foe

```mermaid
flowchart TD
    subgraph you [Declared by leadership — the source of truth]
        T["Settings tab:<br/>my tribe = 'TAG'"]
        DIP["Diplomacy tab:<br/>Friends = ally · Buddies = NAP<br/>BigBad = enemy"]
    end
    subgraph inferred [Suggested by the AI - never assumed]
        CONQ["conquer history:<br/>who is taking villages from whom"]
        INC["your imported incomings:<br/>whose players are attacking us"]
    end
    T --> BRIEF["AI briefing<br/>(system prompt)"]
    DIP --> BRIEF
    CONQ -.->|"'X looks hostile — declare them?'"| DIP
    INC -.-> DIP
    BRIEF --> CLAUDE["Claude treats declared relations as law"]
```

The game publishes **no diplomacy data** — a tribe's allies/enemies aren't in any
public feed (TWStats doesn't have them either). So:

1. **Your tribe**: you set the tag once in Settings (picked from the synced tribe list).
2. **Allies / NAPs / enemies**: leadership declares them in the Diplomacy tab. Takes
   about a minute and it's the same list you already keep in your head.
3. **The AI can propose updates**: it sees conquers and your incomings, so it will say
   "tribe X has taken 6 villages from us this week and 4 of your incomings originate
   from their players — declare them enemy?" — but it never acts on guesses.

## 5. Component map (code)

```mermaid
flowchart LR
    subgraph entry [Entry points]
        EXE["GAiL.exe / gail_app.py<br/>(double-click)"]
        CLI["python -m gail<br/>(power users)"]
    end
    EXE --> WEB["gail/web.py<br/>local HTTP server + JSON API"]
    CLI --> CLIM["gail/cli.py"]
    WEB --> UIHTML["gail/webui.py<br/>embedded single-page UI"]
    WEB & CLIM --> AI["gail/ai.py<br/>Claude + tool loop"]
    WEB & CLIM --> TWD["gail/twdata.py<br/>world-data sync"]
    WEB & CLIM --> IMP["gail/importers.py<br/>CSV intel imports"]
    AI --> AN["gail/analysis.py<br/>distance · travel · landing math"]
    TWD & IMP & AI --> DBM["gail/db.py → SQLite"]
    CFG["gail/config.py<br/>gail.json"] --- WEB & CLIM & AI
```
