# Hosted jury demo

- [Welcome and films](https://har-gram-hisab.vercel.app/welcome)
- [Why we're different and guided experience](https://har-gram-hisab.vercel.app/why)
- [FastAPI readiness](https://har-gram-hisab-api.onrender.com/api/ready)

The educational demo is deployed on Vercel Hobby and Render Free, with a dedicated Supabase Free project in Mumbai. The free Render instance is in Singapore. No shop data or real messages migrated. The guided entry creates a distinct synthetic shop on each run and restart. The session cookie is secure over HTTPS. A fresh practice can take longer when Render wakes after inactivity. The welcome page, films and transcripts are served independently.

## Configuration and release

1. Follow [the database runbook](POSTGRES.md) to migrate with the schema owner and grant the separate runtime role. The hosted service uses the TLS-verified IPv4 session pooler. Set the restricted `DATABASE_URL` and the public CA, `SECRET_KEY`, `PIN_PEPPER` and `PUBLIC_WEB_URL` on Render as service settings. Keep secrets in the provider dashboard or private operator files. Use `WHATSAPP_PROVIDER=simulator` and `TELEPHONY_PROVIDER=browser`. The public jury profile disables external providers and background dialling.
2. Use GitHub `main` as the Render source and `backend/` as its root directory. Install the pinned bootstrap with `python -m pip install --quiet uv==0.9.30`, then run `python -m uv sync --frozen --no-dev`. Supply the same public database CA as a Render file named `ca.crt` in the service root so the existing relative `sslrootcert` setting keeps working. Use `bash scripts/start_render.sh` and set the health-check path to `/api/ready`. The script binds to Render’s `PORT`.
3. Use GitHub `main` and the `web/` project root on Vercel. Set the production `API_URL` and `NEXT_PUBLIC_API_ORIGIN` to the Render HTTPS origin. Deploy the existing Next.js production build. API requests and SSE use the same-origin rewrite. Browser phone WebSockets connect directly to Render.
4. Trigger the reviewed Git commit on Render. Automatic deploys require a connected Git provider. The earlier review deployment used a private signed archive and remains useful as a rollback image. The Git build takes its source directly from the repository. Keep the same Supabase project, schema, application login and session keys.
5. Verify `/api/ready`, then open the welcome page in a fresh browser. Play the two films, start a guided practice, challenge a settlement, test the payment block, approve revised terms and verify the resulting receipt. Use **Restart guide** to create a fresh practice without changing the previous shop.

[Render Free limits](https://render.com/docs/free) · [Vercel Hobby eligibility](https://vercel.com/docs/plans/hobby) · [Supabase connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres)

## Observed deployment behavior

| Check | Observation on 15 December 2026 |
| --- | --- |
| Warm HTTP probes | Welcome 200 in 0.18 s, proxied health 200 in 0.27 s, Render readiness 200 in 0.53 s. These are point measurements from the provisioning machine. |
| Render first launch | 4.8 s from Uvicorn's startup wait to startup complete. Render marked the service live 41.9 s after the deploy phase began. An idle wake is a separate measurement. |
| Two concurrent public jury entries | Both returned 201. Each could retrieve its own authenticated shop, and the shop IDs differed. Time to entry and session confirmation was about 5.2 s each. |
| Render memory | 225 MiB peak sampled usage against a 512 MiB limit, across 11 one-minute samples. [Render metrics API](https://api-docs.render.com/reference/get-memory) |
| PostgreSQL recovery | 56 targeted tests passed on local PostgreSQL. The backup restored 54 ledger events and preserved the saved owner session, PIN, parchi link and scale-photo digest. This checks recovery of synthetic data. |
| Hosted PostgreSQL | The restricted login completed a rolled-back issue and receipt check. A fresh hosted demo entry exercised write and read through the service. |
| Blind mobile review | A fresh iPhone 13 browser emulation completed the chat and Telugu recall stages. It observed the repeated PIN gate. The guide gave little feedback while waiting for the reopen action to enable. |
| Paid services | ₹0 incurred. The clips use the approved Documentary B edit and local rendering. |

## Communication boundaries

The published WhatsApp and feature-phone interactions run through simulators. For separately approved Meta Cloud API testing, provision the authorized account and recipient, `META_WA_TOKEN`, `META_WA_PHONE_NUMBER_ID`, `META_WA_APP_SECRET` and `META_WA_VERIFY_TOKEN`. Configure `META_WA_TEMPLATE_NAME` if using reminder templates. The carrier path needs `PLIVO_AUTH_ID`, `PLIVO_AUTH_TOKEN` and `PLIVO_NUMBER` with a confirmed eligible test allowance. Status and configuration are recorded in [provider integrations](INTEGRATIONS.md). Recorded payment acknowledges a business event. Bank transfers take place outside the demo.

## Defensive regression checks

- Gold accounting rejects a fine-gold assay above the gross dust weight, excludes stones from the gold total and rejects inconsistent settlement amounts. Numeric inputs retain integer milligrams and paise.
- A stale or missing proposal revision cannot authorize replacement terms after a dispute. A repeat approval of the same accepted revision leaves the ledger unchanged.
- The agent rejects malformed tool arguments and unsafe numeric grounding. The public jury service uses the scripted call policy and local drafting fallback.
- Signed Meta webhook replay and recovery tests use synthetic messages. PostgreSQL constraints and transaction tests protect workspace references and ledger sequence under concurrent writes.
- The draft stage now checks for an issued job ID before fetching the job. The form at `/jobs/new` stays usable while the jeweller edits the draft.

## Release audit

Rollback references `sai/pre-main-merge-739fb5f` and `sai/pre-main-merge-8fd10e9` preserve the pre-merge main and verified submission tips. The prior Render and Vercel production deployments remain available for rollback. Gitleaks scans the candidate tree and repository history. Reviewed matches were test fixture strings or empty configuration examples. The largest current asset is the 23.2 MB 1080p walkthrough. Provider credentials and database backups are held outside the repository.

## Test evidence

The backend suite passed 674 SQLite-backed tests and skipped three PostgreSQL-only cases. The PostgreSQL drill passed those three plus 53 overlapping regression checks. The frontend unit suite passed 54. The browser suite executed all 53 cases. In the first complete run, 52 passed and the wide guided journey failed when the objection sheet's Send control was clipped by the frame. The complete browser rerun passed 53 of 53 after the frame and focus fixes. The five targeted checks repeated after the final saved-language change also passed. The evidence total counts 784 distinct passing cases across these runs and excludes checks repeated in PostgreSQL.

The first hosted browser run passed four of five checks, including the full desktop story and independent exploration. The phone-width story stalled while waiting on an agent reply. Host latency varied across runs. After the guided fixes, the full public 375 px tour passed in about 1.9 minutes, including a restart and its separate shop. Both films played with their captions available. The guided fixes remove the repeated draft lookup and keep the objection sheet in view. The prerecorded walkthrough retains its 732-test baseline for factual consistency with its narration.

Both films use Documentary Voice B and introduce the basic keypad phone. The delivered English impact film runs 75 seconds and the English walkthrough 300 seconds. Each has a 1080p MP4, a smaller 720p MP4, captions and a transcript. The README combines captures of the public application with synthetic transaction captures from the same local implementation.

The first public mobile retry revealed a separate stall before redial. The guide's Reopen control depended on a polled copy of the WhatsApp thread after the keypad had already read the worker's authenticated job. The guide now takes that successful job read as its cue to reopen. It records successful recall only when the new call returns the Telugu saved-language prompt and reaches the PIN-protected menu.
