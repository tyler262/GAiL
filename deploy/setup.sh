#!/usr/bin/env bash
# GAiL server setup — Ubuntu/Debian VPS (e.g. Hetzner CX11 / DigitalOcean basic).
# Run as root on a fresh server:
#   bash setup.sh yourdomain.example.com
# Without a domain (bare IP, HTTP only — fine for testing, use a domain for real):
#   bash setup.sh
set -euo pipefail

DOMAIN="${1:-}"
APP_DIR=/opt/gail
REPO_URL="${GAIL_REPO:-https://github.com/tyler262/GAiL.git}"

echo "== packages"
apt-get update -qq
apt-get install -y -qq python3 python3-pip python3-venv git curl

echo "== app"
if [ ! -d "$APP_DIR" ]; then
  git clone "$REPO_URL" "$APP_DIR"
else
  git -C "$APP_DIR" pull
fi
python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install -q -r "$APP_DIR/requirements.txt"

echo "== systemd service"
cp "$APP_DIR/deploy/gail.service" /etc/systemd/system/gail.service
systemctl daemon-reload
systemctl enable --now gail

if [ -n "$DOMAIN" ]; then
  echo "== HTTPS via Caddy for $DOMAIN"
  if ! command -v caddy >/dev/null; then
    apt-get install -y -qq debian-keyring debian-archive-keyring apt-transport-https
    curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key \
      | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
    curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt \
      > /etc/apt/sources.list.d/caddy-stable.list
    apt-get update -qq && apt-get install -y -qq caddy
  fi
  printf '%s {\n    reverse_proxy 127.0.0.1:8765\n}\n' "$DOMAIN" > /etc/caddy/Caddyfile
  systemctl restart caddy
  URL="https://$DOMAIN"
else
  echo "!! No domain given — GAiL is on plain HTTP. Don't type real passwords over"
  echo "!! the open internet long-term; point a domain at this server and re-run."
  sed -i 's/--host 127.0.0.1/--host 0.0.0.0/' /etc/systemd/system/gail.service
  systemctl daemon-reload
  systemctl restart gail
  URL="http://$(curl -s ifconfig.me):8765"
fi

echo
echo "=================================================================="
echo " GAiL is running:  $URL"
echo
echo " NEXT STEPS (do these now):"
echo "   1. Create YOUR admin account (login becomes required after this):"
echo "      cd $APP_DIR && .venv/bin/python -m gail user add yourname --admin --budget 20"
echo "   2. Log in at $URL -> Settings: world, tribe, API key, Discord"
echo "      bot token + channel, and set Auto sync to 60 minutes."
echo "   3. Add co-leader accounts in Settings -> War-room accounts."
echo
echo " Update GAiL later:   cd $APP_DIR && git pull && systemctl restart gail"
echo " Logs:                journalctl -u gail -f"
echo "=================================================================="
