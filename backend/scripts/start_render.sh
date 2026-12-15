#!/usr/bin/env bash
# Run from backend/ after uv sync --frozen --no-dev. Secrets come from the service environment.
set -eu
export APP_ENV=jury DEMO_MODE=true SESSION_COOKIE_SECURE=true
export PUBLIC_API_URL="${PUBLIC_API_URL:-${RENDER_EXTERNAL_URL:?Missing Render service origin}}"
export CORS_ORIGINS="${PUBLIC_WEB_URL:?Missing Vercel origin}"
export CALL_BRAIN=script
exec .venv/bin/python -m uvicorn app.jury_preview:create_app --factory --host 0.0.0.0 \
    --port "${PORT:-10000}" --workers 1 --no-access-log
