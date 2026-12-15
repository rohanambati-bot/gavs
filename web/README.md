# Har Gram Hisab — web app

Next.js 16 (App Router, Tailwind v4). The jeweller's screens live in `app/(owner)`; the karigar's
pages (no login) in `app/p`, `app/k`, `app/r`, `app/phone` and `app/check`. HTTP requests to `/api/*`
are proxied to the FastAPI backend (`API_URL`, read when Next.js starts in development
and when the production app is built). Use `../scripts/run_local_demo.sh` to start both
local demo services together after installing their dependencies.

```bash
npm install
npm run dev          # web only, expects a separate backend on :8000
npm test             # unit + component tests (Vitest)
npm run test:e2e     # production build + Playwright against a fresh backend on :8100
npm run lint && npm run typecheck
```

### Split hosting

When building on Vercel with a Render backend, set both `API_URL` and
`NEXT_PUBLIC_API_ORIGIN` to the backend HTTPS origin (for example,
`https://your-service.onrender.com`). Rebuild after changing these values.
The public variable must contain only the origin. It directs token-authorized
keypad calls to Render over WSS. Leave it unset for local development.

Owner requests and live updates continue through the same-origin rewrite.
Set the backend's `PUBLIC_WEB_URL` to the frontend HTTPS origin and enable
`SESSION_COOKIE_SECURE`. The demo button waits for a successful health check
before requesting a new practice session on split hosting.

See the repository [README](../README.md) and [docs/](../docs) for the full picture.

Browser tests need `uv` on PATH and permission to bind localhost sockets. Run
`npm run e2e` (or `npm run test:e2e`): the runner builds into the ignored `build/`
directory, clears only that directory's Turbopack cache, and gives both the build
and the test server the same API target. It leaves the demo's `.next/` untouched.
Tests still use web port **3100** and API port **8100**; the demo remains on
**3000/8000**. Turbopack also binds an ephemeral loopback port for its CSS worker;
restricting that socket can produce `binding to a port: Operation not permitted`.
Run in an environment that permits local sockets; no privileged port is needed.
The backend starts with `uv run python -m uvicorn`, so an old console-script
shebang from a moved checkout cannot prevent it starting. Live message/call
providers and AI keys are disabled by the test runner and Playwright config.
