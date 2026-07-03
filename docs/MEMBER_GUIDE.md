# GAiL Scout — member guide (60 seconds, twice a week)

Your leadership uses GAiL to plan ops and coordinate defense. It already knows the
whole map — what it needs from *you* is the stuff only you can see: your troops,
buildings, and incomings.

## One-time setup

1. Get `GAiL-Scout.exe` and the **webhook URL** from your leader.
2. Put the exe anywhere (desktop is fine) and double-click it.
3. Enter your **player name** and paste the **webhook URL**. Saved automatically.

## Every time (about a minute)

1. Log into the game in your normal browser.
2. In Scout, click **Open page** on the first section — the right game overview opens.
3. On that game page press **Ctrl+A** (select all) then **Ctrl+C** (copy).
4. Scout parses it instantly and the section turns **✓ green**. Next section.
5. After the sections you have (skip Incomings if you have none), hit
   **📤 Send to tribe** — done.

Sections:

| Section | Game page it opens | Skip when |
|---|---|---|
| Troops at home | Overviews → Troops ("Own" tab) | never — this is the important one |
| Troops in other villages | same page, "In other villages" tab | you have no support out |
| Building levels | Overviews → Buildings | send at least occasionally |
| Incoming attacks | Overviews → Incomings | you have none |
| My commands | Overviews → Commands | nothing in transit |

## FAQ

**Is this safe / allowed?** Scout never touches your account: it has no login, sends
nothing to the game servers, and doesn't run anything inside the game. You copy pages
you're already looking at; Scout just reads your clipboard and packages the text.

**A section shows "!" instead of "✓"?** The parser didn't recognize the page layout.
Send anyway — the raw text is included and your leader's side can decode it.

**What do my leaders see?** Exactly what you copied: your troops, buildings,
incomings. It goes into the tribe's private planning database, nowhere else.
