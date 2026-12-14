#!/usr/bin/env bash
# Start a local, isolated simulator. Does not edit .env or stop another server.
# Usage: backend/scripts/run_jury_preview.sh [port] (default: 8000).
set -euo pipefail
umask 077

backend_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
port="${1:-8000}"
if [[ $# -gt 1 || ! "$port" =~ ^[0-9]{1,5}$ ]] || ((10#$port < 1 || 10#$port > 65535)); then
  echo "Usage: $0 [port 1-65535]" >&2
  exit 2
fi
port="$((10#$port))"
preview_dir="${JURY_PREVIEW_DIR:-$backend_dir/data/jury-preview}"
mkdir -p "$preview_dir/uploads" "$preview_dir/backups"
preview_dir="$(cd -- "$preview_dir" && pwd -P)"

# Stable preview-only keys preserve links and keypad PINs across local restarts.
# The existing installation's secrets and PIN pepper are never read or changed.
for key_name in secret pin_pepper; do
  key_path="$preview_dir/$key_name.key"
  if [[ ! -s "$key_path" ]]; then
    python3 -c 'import secrets; print(secrets.token_urlsafe(48))' > "$key_path"
  fi
done
export SECRET_KEY="$(< "$preview_dir/secret.key")"
export PIN_PEPPER="$(< "$preview_dir/pin_pepper.key")"
export APP_ENV=dev DEMO_MODE=true WHATSAPP_PROVIDER=simulator TELEPHONY_PROVIDER=browser
export SCHEDULER_ENABLED=false DEMO_NIGHTLY_RESET=false CALL_BRAIN=script LYZR_DICTATION_ENABLED=false
export SARVAM_API_KEY='' GEMINI_API_KEY='' GEMINI_API_KEY_SECONDARY='' LYZR_API_KEY=''
export PLIVO_AUTH_ID='' PLIVO_AUTH_TOKEN='' PLIVO_NUMBER=''
export META_WA_TOKEN='' META_WA_PHONE_NUMBER_ID='' META_WA_APP_SECRET='' META_WA_VERIFY_TOKEN=''
export OPENWA_API_KEY='' OPENWA_SESSION_ID='' OPENWA_WEBHOOK_SECRET=''
export DATABASE_URL="sqlite:///$preview_dir/hgh.db" DATABASE_ADMIN_URL=''
export STORAGE_DIR="$preview_dir/uploads" BACKUP_DIR="$preview_dir/backups"
export PUBLIC_WEB_URL="${JURY_WEB_URL:-http://localhost:3000}"
export PUBLIC_API_URL="http://localhost:$port"
export CORS_ORIGINS="$PUBLIC_WEB_URL,http://localhost:3000,http://127.0.0.1:3000"
export SESSION_COOKIE_SECURE=false
cd "$backend_dir"
exec uv run --offline --no-sync python -m uvicorn app.jury_preview:create_app --factory --host 127.0.0.1 --port "$port"
