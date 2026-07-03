# Discord intel pipeline — 5-minute setup

Members' Scout posts data packages into a private channel; GAiL reads them out
automatically. You need two things: a **webhook** (lets Scouts post) and a
**bot token** (lets GAiL read).

## 1. Make the channel

Create a private channel in your tribe's Discord, e.g. `#gail-intel`.
Only members who submit intel need access.

## 2. Webhook (members → channel)

1. Channel settings → **Integrations → Webhooks → New Webhook**
2. Name it `GAiL Scout`, copy the **Webhook URL**
3. Paste that URL into GAiL **Settings → Webhook URL (for members)** — and give the
   same URL to your members; they paste it into Scout once.

> The webhook can only *post* into that one channel. Even if it leaks, nobody can
> read anything with it — worst case is spam in the channel, then you regenerate it.

## 3. Bot (channel → GAiL)

1. Go to https://discord.com/developers/applications → **New Application** → name it `GAiL`
2. **Bot** tab → **Reset Token** → copy the token → paste into GAiL
   **Settings → Bot token**
3. Still in the Bot tab, disable "Public Bot" (nobody else can add it)
4. **Installation** tab (or OAuth2 → URL Generator): scope `bot`,
   permissions **View Channels** + **Read Message History** → open the generated
   invite URL and add the bot to your server
5. In `#gail-intel` channel permissions, make sure the bot role can view the channel
6. Enable **Developer Mode** in your Discord settings (App Settings → Advanced),
   right-click `#gail-intel` → **Copy Channel ID** → paste into GAiL
   **Settings → Intel channel ID**

## 4. Done — test it

- Run Scout, capture a page, hit **Send to tribe** → a `📦 intel from ...` message
  appears in the channel.
- In GAiL, Intel tab → **Ingest from Discord now** → the package shows up under
  Member packages, and the AI can see the data immediately.
- From now on, every **Sync** (and the server's auto-sync) also ingests new packages.

## Security notes

- The **bot token** stays in your `gail.json` (leader/server only) — never share it.
- The **webhook URL** is semi-public within the tribe; regenerate it if a member
  leaves on bad terms (Channel settings → Integrations → your webhook → regenerate,
  then hand members the new URL).
