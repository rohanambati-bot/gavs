#!/usr/bin/env bash
# Run the local simulator and its matching loopback web server together.
set -euo pipefail

repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
python="$repo_dir/backend/.venv/bin/python"
web_port="${1:-3000}"
api_port="${2:-8000}"
if [[ $# -gt 2 ]]; then
  echo "Usage: $0 [web port] [API port]" >&2
  exit 2
fi

for port in "$web_port" "$api_port"; do
  if [[ ! "$port" =~ ^[0-9]{1,5}$ ]] || ((10#$port < 1 || 10#$port > 65535)); then
    echo "Use port numbers between 1 and 65535." >&2
    exit 2
  fi
done
web_port="$((10#$web_port))"
api_port="$((10#$api_port))"
if [[ "$web_port" == "$api_port" ]]; then
  echo "Use different ports for the web and API servers." >&2
  exit 2
fi

if [[ ! -x "$python" || ! -f "$repo_dir/web/node_modules/next/dist/bin/next" ]]; then
  echo "Install dependencies first. Run (cd backend && uv sync --frozen) and (cd web && npm ci)." >&2
  exit 1
fi

"$python" - "$web_port" "$api_port" <<'PY'
import socket
import sys

for port in map(int, sys.argv[1:]):
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError as error:
            sys.exit(f"Cannot bind 127.0.0.1:{port}: {error.strerror}. Choose free ports.")
PY

api_pid=""
web_pid=""
cleanup() {
  for pid in "$web_pid" "$api_pid"; do
    if [[ -n "$pid" ]]; then
      kill "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
    fi
  done
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

wait_for_simulator() {
  local origin="$1" pid="$2"
  for ((attempt = 0; attempt < 240; attempt++)); do
    if ! kill -0 "$pid" 2>/dev/null; then
      echo "Server at $origin exited before the demo was ready. See the output above." >&2
      return 1
    fi
    if curl --noproxy '*' --fail --silent --max-time 2 "$origin/api/health" | "$python" -c '
import json
import sys

try:
    health = json.load(sys.stdin)
except ValueError:
    sys.exit(1)

expected = {"ok": True, "demo": True, "whatsapp": "simulator", "telephony": "browser",
            "speech": False, "llm": False, "lyzr": False}
sys.exit(not isinstance(health, dict) or any(health.get(key) != value for key, value in expected.items()))
'; then
      return 0
    fi
    sleep 0.5
  done
  echo "Simulator health check did not pass at $origin/api/health. See the output above." >&2
  return 1
}

web_origin="http://localhost:$web_port"
api_origin="http://127.0.0.1:$api_port"
JURY_PREVIEW_DIR="${JURY_PREVIEW_DIR:-$repo_dir/backend/data/local-demo}" \
  JURY_WEB_URL="$web_origin" "$repo_dir/backend/scripts/run_jury_preview.sh" "$api_port" &
api_pid=$!
wait_for_simulator "$api_origin" "$api_pid"

(
  cd "$repo_dir/web"
  export API_URL="$api_origin" NEXT_TELEMETRY_DISABLED=1 NEXT_PUBLIC_LYZR_HELPLINE_NUMBER='' \
    HGH_WEB_BUILD_DIR=.next-local-demo
  node node_modules/next/dist/bin/next build
  exec node node_modules/next/dist/bin/next start --hostname 127.0.0.1 --port "$web_port"
) &
web_pid=$!
wait_for_simulator "http://127.0.0.1:$web_port" "$web_pid"

curl --noproxy '*' --fail --silent --max-time 15 "http://127.0.0.1:$web_port/welcome" >/dev/null
echo "Local demo ready at $web_origin/welcome (simulator on $api_origin). Press Ctrl+C to stop both servers."
while kill -0 "$api_pid" 2>/dev/null && kill -0 "$web_pid" 2>/dev/null; do
  sleep 1
done
stopped_pid="$api_pid"
if kill -0 "$api_pid" 2>/dev/null; then
  stopped_pid="$web_pid"
fi
status=0
wait "$stopped_pid" || status=$?
echo "A local demo server exited with status $status." >&2
exit "$((status == 0 ? 1 : status))"
