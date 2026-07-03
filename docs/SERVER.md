# Running GAiL on a server (co-leader access)

One shared war room at a URL: co-leaders log in with accounts, the API key stays on
the server, everyone sees the same live database, and sync + Discord ingest run on a
schedule without anyone's PC being on.

## What you need

- A small VPS: Hetzner CX11 (~€4/mo) or DigitalOcean basic (~$6/mo), **Ubuntu 22.04+**
- Optionally a (sub)domain pointed at the server's IP — this gives you HTTPS,
  which you want before typing real passwords
- Your Anthropic API key, Discord bot token + channel id

## Install (one command)

SSH in as root and run:

```bash
curl -fsSL https://raw.githubusercontent.com/tyler262/GAiL/main/deploy/setup.sh | bash -s -- gail.yourdomain.com
```

(or clone the repo and `bash deploy/setup.sh gail.yourdomain.com`). The script
installs GAiL as a systemd service and Caddy for automatic HTTPS.

## After install — in order

1. **Create your admin account** (this switches login on; do it before sharing the URL):
   ```bash
   cd /opt/gail && .venv/bin/python -m gail user add yourname --admin --budget 20
   ```
2. Log in → **Settings**: world (`en154`), your tribe tag, server UTC offset,
   **Anthropic API key**, Discord **bot token** + **channel id**, and
   **Auto sync = 60** minutes.
3. Hit **Sync world data** once to seed the database.
4. Add co-leaders in **Settings → War-room accounts** — pick their daily AI budget
   (a few dollars/day is plenty; heavy op-planning nights, raise yours).

## Keeping your key + wallet safe

- The key lives only in `/opt/gail/gail.json` (root-only file on your server).
  Co-leaders authenticate with username/password and never see it.
- Every account has a **daily budget** (USD, resets midnight UTC). GAiL blocks
  further questions once it's spent and shows each user what they've used.
- Belt-and-braces: set a monthly **spend limit** on the key itself at
  console.anthropic.com → Billing → Limits. If the server were ever compromised,
  that caps the damage; then rotate the key.

## Day-2 operations

| Task | Command |
|---|---|
| Update GAiL | `cd /opt/gail && git pull && systemctl restart gail` |
| Watch logs | `journalctl -u gail -f` |
| List accounts | `cd /opt/gail && .venv/bin/python -m gail user list` |
| Reset a password | `... python -m gail user add name` (re-adding overwrites) |
| Back up everything | copy `/opt/gail/gail.json` + `/opt/gail/gail_data/` |
