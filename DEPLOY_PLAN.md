# Submission demo deployment plan

Reconciled on `sai/submission-main` from `origin/main@739fb5f`. This is a plan,
not a deployment or a claim that hosting is free. No cloud resources are created.

## Current layout

Follow [deploy/README.md](deploy/README.md) for the maintained setup commands and
[docs/PRODUCTION_REVIEW.md](docs/PRODUCTION_REVIEW.md) before using real shop data.
One host runs Next.js and FastAPI behind Caddy. `/api/*`, including WebSockets and
SSE, goes directly to FastAPI; other requests go to Next.js. Build the web app
with `API_URL=http://127.0.0.1:8000`. Use a stable HTTPS host rather than a quick
tunnel for judging. The previous Vercel/EC2 split is superseded by this layout.

Persist the database, uploads, backups, signing secret and PIN pepper across
restarts. Keep secrets in the host's protected environment file, never Git.
SQLite is the documented single-host demo option. Review the existing PostgreSQL
checks and restricted runtime-role instructions if choosing PostgreSQL instead.

## Submission defaults: no external messages or calls

Use the committed [demo environment template](deploy/backend.env.template):

```dotenv
DEMO_MODE=true
TELEPHONY_PROVIDER=browser
WHATSAPP_PROVIDER=simulator
SCHEDULER_ENABLED=false
```

`WHATSAPP_PROVIDER` is the OpenWA switch. The default in
`backend/app/config.py`, the example environment, the deployment template and
Playwright's isolated backend is `simulator`. OpenWA remains available only
through an explicit `WHATSAPP_PROVIDER=openwa` override and its required settings.
Existing shell or `.env` values can override defaults: check `/api/health` reports
`whatsapp: simulator` and `telephony: browser` before sharing the demo.
Do not enable OpenWA, Meta, Plivo, a scheduler or paid/live API calls as part of
this submission reconciliation. Vobiz was removed on main; do not restore its
adapter or old webhook URLs. Keep speech/AI caps in place; blank provider keys
when testing the no-cost fallbacks.

## Judge experience and seed

- Preserve main's Kannada/Telugu owner and karigar UI and its enabled guided tour.
- Welcome links use `quick-{en,hi,kn,te}` and `full-{en,hi}` under
  `web/public/intro/`, with MP4, WebM, poster and VTT assets. Do not replace them
  with the separate 3D experiment without review.
- The Full story's “Try the demo below” remains accurate: the welcome provides a
  guided-tour button and Skip to app below the video. No audio re-render needed.
- Keep receipt `3DEF-33F7` stable while it appears in the Full stories. Check
  `/api/check/3DEF-33F7` on a fresh seed, and retain the relative-date seed tests
  for 13, 20 and 27 December. Do not overwrite main's newer seed features.
- A shared demo reset affects all judges. Explain this on the Demo screen; the
  deployment template offers a 03:00 local nightly reset. Never use real data.

## Checks before any deployment

1. Confirm the AWS account's actual credits, eligibility and expiry. No resource
   creation or spending is authorized by this plan.
2. Review the public-demo security limitations in `deploy/backend.env.template`:
   it currently uses `APP_ENV=dev` with secure cookies and explicit HTTPS origins.
   `APP_ENV=demo` is not implemented, and prod rejects demo mode. Do not represent
   this as a production-safe real-shop deployment.
3. Run backend, frontend unit and browser tests with external providers disabled.
   `cd web && npm run e2e` builds fresh for the isolated browser-test API first.
4. After separately authorized deployment, check HTTPS, login, all four welcome
   languages, video playback, the guided tour, browser PIN flow, receipt lookup,
   loss check and Verify. Confirm simulator/browser modes through health output.
5. Document recovery and shutdown/cleanup responsibilities before sharing a URL.

The [submission reconciliation](docs/team/SUBMISSION_RECONCILIATION.md) records
what was retained and the actual test results for this branch.
