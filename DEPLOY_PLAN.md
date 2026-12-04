# DEPLOY_PLAN: a permanent public demo for judges

Plan only. Nothing is deployed, no account is changed, no money is spent by writing this. Written 2 Dec 2026.

## Goal
A stable public HTTPS link for the judges (prototype due 13 Dec, finale 27 Dec), at ₹0 out of pocket: AWS new-account credits for the backend, Vercel's free Hobby plan for the web app. Real phone calls stay off by default.

## What the app needs (from the code)
- Two processes: FastAPI backend (uvicorn) and the Next.js web app. The web app proxies `/api/*` to the backend using `API_URL`, **baked in at build time** (`web/next.config.ts`; the e2e script builds with `API_URL=http://127.0.0.1:8100`). A deploy must build with `API_URL=https://<backend host>`.
- **WebSocket**: Vobiz opens `wss://<PUBLIC_API_URL host>/api/telephony/vobiz/stream/<ref>` straight to the backend (URL built from `PUBLIC_API_URL`, `backend/app/telephony/vobiz.py`). It must therefore reach the backend host directly, not through Vercel.
- Webhooks: `POST /api/telephony/vobiz/answer?k=<VOBIZ_WEBHOOK_TOKEN>` and `/hangup?k=…` on the same host.
- Database: SQLite file (one writer) or Postgres via `DATABASE_URL`. SQLite is fine for one backend instance.
- `APP_ENV=prod` refuses `DEMO_MODE=true`, so a judge demo (seed, reset, tamper demo) cannot run as prod. Running it as plain `APP_ENV=dev` is risky: see the next section. Proposal: a fourth profile, `APP_ENV=demo`.

## Why not `APP_ENV=dev`, and the proposed `APP_ENV=demo` profile
Checked in the code (`backend/app/config.py`, `main.py`); `APP_ENV` is only read in these places:
| What | dev | prod | Risk on a public host |
|---|---|---|---|
| `/api/docs` (Swagger UI) | on (`main.py:64`) | off | Publishes every endpoint to anyone. `/api/openapi.json` stays on in prod too. |
| `SECRET_KEY` | optional: if unset, a key file is written under `backend/data/` | required, 32+ chars | A forgotten value silently falls back to a file key; the key signs parchi links. |
| `SESSION_COOKIE_SECURE` | not enforced | must be true | A missing setting would send the owner cookie over plain HTTP. |
| `DEMO_MODE` | allowed | refused | The one thing the demo needs. |
Not tied to `APP_ENV` (so dev does not loosen them): the Vobiz signature check (`VOBIZ_REQUIRE_SIGNATURE`, default true), CORS and the origin check (`CORS_ORIGINS`, `PUBLIC_WEB_URL`), debug output (no debug flag found), spend caps. Those are safe only if the env file sets them, so the profile should check them.

Proposed `APP_ENV=demo` (plan only, no code written): the `prod` validator, with `DEMO_MODE=true` allowed and one extra rule set, all failing at startup:
- `SECRET_KEY` 32+ chars, `SESSION_COOKIE_SECURE=true`, `PIN_PEPPER` set (all as prod).
- `/api/docs` off, as prod; `openapi.json` also off in demo.
- `VOBIZ_REQUIRE_SIGNATURE=true` and a 32+ char `VOBIZ_WEBHOOK_TOKEN` whenever `TELEPHONY_PROVIDER=vobiz`; `VOBIZ_DIAL_ALLOWLIST` non-empty then.
- `CORS_ORIGINS` and `PUBLIC_WEB_URL` must be `https://` and not localhost.
- Spend caps (Sarvam, Gemini, Lyzr, Vobiz) must be set, `SCHEDULER_ENABLED` explicit.
- The demo-only routes (`/api/demo/*`) stay on; the existing `app_env == "test"` branch in `main.py:120` stays test-only.
- Add one unit test per rule (a bad value must raise at startup). The literal in `config.py:20` and the `!= "prod"` docs check change to treat `demo` like prod.
Until that exists, run `APP_ENV=dev` only with the env file from the Secrets section and the checks below.

## Backend options checked against the AWS docs (2 Dec 2026)
| Option | WebSocket | Cost against credits | Verdict |
|---|---|---|---|
| **One EC2 instance** (`t4g.small`, Ubuntu, Caddy for HTTPS, uvicorn under systemd) | Yes: it is a plain VM, nothing in between | `t4g.small` is listed as Free Tier eligible; AWS says all customers can run `t4g.small` free up to 750 h/month until 31 Dec 2026. Public IPv4 is $0.005/h (about $3.7/month), covered by the credits. Small gp3 disk: a few dollars at most (price not looked up). | **Recommended.** |
| ECS Fargate behind an Application Load Balancer | Yes: the ALB docs list WebSocket support; idle timeout default 60 s, up to 4000 s | The ALB and Fargate run all day and eat the credits faster (prices not looked up) | Works, but more moving parts and more spend than a demo needs. |
| App Runner | **Not documented as supported.** The docs describe HTTP 1.0/1.1 requests, a 120 s request timeout, and ephemeral, stateless instances | n/a | **Do not use** (the call stream and the database both need what it does not offer). |
| API Gateway / Lambda | Different WebSocket model, not checked | n/a | Not considered. |

Credits (from the AWS pages): new accounts get up to $200 (a $100 sign-up credit plus up to $100 more for trying EC2, RDS, Lambda, Bedrock, Budgets). The free plan lasts 6 months or until the credits run out. On the free plan some services are blocked and nothing is charged. Unused credits stay usable for 12 months after sign-up if you upgrade to a paid plan. **I do not know which kind of AWS account you have.** An older account may be on the previous 12-month free tier instead. Check Billing, then Free Tier, before step 1 (hand step H1).

## Target layout
```
judge browser ──https──▶ Vercel (Next.js, free Hobby)  ──/api/* rewrite──▶ https://<name>.duckdns.org  (Caddy → uvicorn :8000, EC2)
Vobiz ───────────wss/https (answer, hangup, stream)───────────────────────▶ the same backend host
```
- The backend host name must be stable and have a real HTTPS certificate. Without owning a domain: a free DuckDNS name (stable, Caddy gets a Let's Encrypt certificate for it). If you own a domain on Cloudflare: a named Cloudflare Tunnel is an alternative (use the `cf` CLI). The `trycloudflare` quick tunnel is **not** used: its URL changes on every start.
- Vercel Hobby is for non-commercial use, which fits a hackathon demo. Note it before the pilot.

## Persistent database
SQLite file `/var/lib/hgh/hgh.db` on the instance's EBS volume (`DATABASE_URL=sqlite:////var/lib/hgh/hgh.db`), `BACKUP_DIR=/var/lib/hgh/backups`, `STORAGE_DIR=/var/lib/hgh/uploads`. One instance only (SQLite allows one writer). Daily EBS snapshot (Data Lifecycle Manager) as a safety net; snapshot cost is small but not looked up. If you ever need two instances, move to Postgres (`DATABASE_URL` and `DATABASE_ADMIN_URL`; the code supports it).

## Secrets
Never in the repo. On the instance: `/etc/hgh/backend.env`, owner root, mode 600, read by the systemd unit (`EnvironmentFile=`). Values you generate yourself with `openssl rand -hex 32`: `SECRET_KEY`, `PIN_PEPPER` (the keypad helpline refuses to start without it), `VOBIZ_WEBHOOK_TOKEN` (32+ chars). API keys (Sarvam, Gemini, Lyzr, Vobiz) are pasted by hand into that file; they never pass through this chat, git, or Vercel (the web app needs none of them). Vercel needs only `API_URL` (not a secret).

## Spend caps (keep all of them on)
`SARVAM_DAILY_CHAR_CAP` (20,000) and `SARVAM_TOTAL_CHAR_CAP` (25,000, about 16,350 already used by the intro videos, so the hosted demo has ~8,600 characters of voice left), `GEMINI_DAILY_CAP` (500), `LYZR_DAILY_RUN_CAP` (400), `VOBIZ_CALL_CAP`, `CALL_MAX_SECONDS`, `CALL_MAX_ATTEMPTS_PER_DAY`, `SCHEDULER_ENABLED=false`. Also set an AWS Budget alert at $5 and $20 (hand step H6). Gemini/Lyzr keys are free-tier keys: confirm in their consoles that no billing is attached.

## How judges try calls without draining Vobiz
- Default `TELEPHONY_PROVIDER=browser`: every call (agent call and keypad helpline) runs in the browser on the `/phone/<token>` page, so no real call is placed and no Vobiz minute is used.
- Real calls only for you: `TELEPHONY_PROVIDER=vobiz` is switched on by hand for a live demo slot, with `VOBIZ_DIAL_ALLOWLIST` holding only your own numbers and `VOBIZ_REQUIRE_SIGNATURE=true`. The seed numbers are non-dialable (+999…).
- The Vobiz inbound number: attach the Answer URL only during a live slot, or judges who dial it may use Vobiz minutes. Inbound pricing is **not verified**; check it in the Vobiz console (hand step H8).

## "Reset demo"
`POST /api/demo/reset` (owner login, also the Demo screen button) wipes and re-seeds, including the clock offset. On a shared public demo one judge's reset changes what the others see, and there is no per-judge isolation. Mitigation: a nightly `systemd` timer calls reset, and the Demo screen says so. The seed is frozen for the videos: do not change the first jobs or the karigar list (receipt 3DEF-33F7).

## Steps, in order
Done by the agent once you say go (no money involved): add `deploy/` with the Caddyfile, the systemd unit, a one-page `setup.sh` and the env template (names only, no values); run the full test suite against the production-style config; `next build` with `API_URL` set.

Done by you by hand:
- **H1** Open the AWS console, Billing, Free Tier: note the plan type, credit balance, and expiry. Stop if it is a paid plan with no credits.
- **H2** Create a DuckDNS account and a name (or tell me which domain you own).
- **H3** Launch an Ubuntu `t4g.small` in Mumbai (`ap-south-1`) with a 20 GB gp3 disk, an Elastic IP, and a security group that opens 22 (your IP only), 80 and 443. Point the DuckDNS name at the IP.
- **H4** Log in over SSH, run `setup.sh`, then create `/etc/hgh/backend.env` and paste the secrets (the file is mode 600).
- **H5** In Vercel: import the repo from the branch you choose, set the `API_URL` environment variable, deploy a **Preview** first. Production deploys only when you say so.
- **H6** In AWS Budgets create a $5 and a $20 alert to your email.
- **H7** In the Vobiz console set Answer and Hangup URLs to `https://<name>.duckdns.org/api/telephony/vobiz/answer?k=<token>` and `…/hangup?k=<token>` (the token is the same `VOBIZ_WEBHOOK_TOKEN`).
- **H8** Check Vobiz inbound pricing and whether you need the number attached at all for judging.
- **H9** After 27 Dec: stop the instance, release the Elastic IP, delete the snapshot, so nothing keeps billing.

## Checks before sharing the link
`/api/health` returns ok over HTTPS; login works on a phone over mobile data; the welcome video plays; `/check` finds receipt 3DEF-33F7; the browser phone completes one call; a wrong passcode is refused; response headers include HSTS. Then freeze: no deploys on 26–27 Dec.

## Risks
- The AWS account type is unknown (H1), so the "₹0" claim is **not confirmed** until then.
- Single instance, no failover: if it dies the demo is down until you restart it. A snapshot restore takes minutes, not seconds.
- Vercel Hobby limits and the 6-month free-plan window are quoted from AWS and Vercel pages as of today; recheck before relying on them.
