#!/usr/bin/env bash
# One-time (and re-runnable) setup of the public demo on a fresh Ubuntu 24.04 server, as root:
#   sudo bash setup.sh hgh-demo.duckdns.org rohan/lyzr-calls-ui-p1
# Installs Caddy, Node 22 and uv; creates the hgh user and folders; builds the web app; installs and starts the
# services. It never writes a secret: you fill /etc/hgh/backend.env by hand afterwards.
set -euo pipefail

HOST="${1:?usage: setup.sh <host name> [git branch]}"
BRANCH="${2:-main}"
REPO="${HGH_REPO:-https://github.com/rohanambati-bot/gavs.git}"   # a private repo needs a deploy key instead

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y curl git gnupg debian-keyring debian-archive-keyring apt-transport-https

if ! command -v caddy >/dev/null; then
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update && apt-get install -y caddy
fi
if ! command -v node >/dev/null; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | bash - && apt-get install -y nodejs
fi
if ! command -v uv >/dev/null; then
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin INSTALLER_NO_MODIFY_PATH=1 sh
fi

id hgh >/dev/null 2>&1 || useradd --system --create-home --home-dir /opt/hgh --shell /usr/sbin/nologin hgh
install -d -o hgh -g hgh /var/lib/hgh /var/lib/hgh/uploads /var/lib/hgh/backups /var/lib/hgh/uv-cache
install -d -m 700 /etc/hgh

if [ ! -d /opt/hgh/app/.git ]; then
  sudo -u hgh git clone --branch "$BRANCH" "$REPO" /opt/hgh/app
else
  sudo -u hgh git -C /opt/hgh/app fetch origin && sudo -u hgh git -C /opt/hgh/app checkout "$BRANCH" \
    && sudo -u hgh git -C /opt/hgh/app pull --ff-only
fi

cd /opt/hgh/app/backend
sudo -u hgh env UV_CACHE_DIR=/var/lib/hgh/uv-cache uv sync --frozen --no-dev
install -d -o hgh -g hgh /opt/hgh/app/backend/data

cd /opt/hgh/app/web
sudo -u hgh npm ci
sudo -u hgh env API_URL=http://127.0.0.1:8000 npm run build

if [ ! -f /etc/hgh/backend.env ]; then
  sed "s/HGH_HOST/$HOST/g" /opt/hgh/app/deploy/backend.env.template > /etc/hgh/backend.env
  chmod 600 /etc/hgh/backend.env
fi
sed "s/HGH_HOST/$HOST/" /opt/hgh/app/deploy/Caddyfile > /etc/caddy/Caddyfile
install -m 644 /opt/hgh/app/deploy/hgh-backend.service /opt/hgh/app/deploy/hgh-web.service /etc/systemd/system/

systemctl daemon-reload
systemctl enable --now hgh-backend hgh-web
systemctl reload caddy || systemctl restart caddy

echo
echo "Done. Next: edit /etc/hgh/backend.env (SECRET_KEY, PIN_PEPPER, LYZR_* lines), then:"
echo "  systemctl restart hgh-backend && curl -s https://$HOST/api/health"
