# Deploying the public demo

The submission uses browser calls and a WhatsApp simulator. A separately
authorized physical-phone/messaging trial would use the
[pilot guide](../docs/LIVE_PHONE_PILOT.md) on a dedicated staging host; its
instructions are not evidence of completed handset validation on this revision.

One small Ubuntu server runs everything behind Caddy: the FastAPI backend on `127.0.0.1:8000`, the Next.js web
app on `127.0.0.1:3000`, and Caddy on 443 with an automatic Let's Encrypt certificate. This replaces the
Vercel + EC2 split in [docs/team/DEPLOY_PLAN.md](../docs/team/DEPLOY_PLAN.md): the browser phone opens a
WebSocket on the page's own host (`/api/telephony/browser/call/...`), and Vercel rewrites do not carry
WebSockets, so the web app and the API must share a host.

| File | What it is |
| --- | --- |
| `setup.sh` | Installs Caddy, Node 22 and uv; creates the `hgh` user and `/var/lib/hgh`; clones the repo; builds the web app with `API_URL=http://127.0.0.1:8000`; installs and starts both services. Re-run it to update. |
| `Caddyfile` | `/api/*` to the backend (SSE flushed at once), everything else to the web app, HSTS on. |
| `hgh-backend.service`, `hgh-web.service` | systemd units; restart on failure. |
| `backend.env.template` | Names only. `setup.sh` copies it to `/etc/hgh/backend.env` (mode 600); you paste the values by hand. |

## Steps (yours, by hand)

1. **AWS account**: Billing, then Free Tier: note the plan, credits and expiry. Stop if it is a paid plan with no credits.
2. **A name**: a free DuckDNS name (for example `hgh-demo.duckdns.org`).
3. **Server**: Ubuntu 24.04 `t4g.small` in Mumbai (`ap-south-1`), 20 GB gp3, an Elastic IP, a security group with
   22 (your IP only), 80 and 443. Point the DuckDNS name at the Elastic IP.
4. **Setup**: copy `setup.sh` to the server and run `sudo bash setup.sh <your name>.duckdns.org <branch>`.
   If the repository is private, add a read-only deploy key first, or set `HGH_REPO` to an SSH URL.
5. **Secrets**: `sudo nano /etc/hgh/backend.env`. Fill `SECRET_KEY` and `PIN_PEPPER` (`openssl rand -hex 32`
   each), `LYZR_API_KEY`, and the four `LYZR_AGENT_*` lines (on your laptop: `uv run python -m app.cli lyzr-ids`).
   Do not run `lyzr-setup` on the server; it would create duplicate agents. Then `sudo systemctl restart hgh-backend`.
6. **Budget alerts**: AWS Budgets, alerts at $5 and $20.
7. **Check before sharing**: `https://<name>/api/health` is ok; log in on a phone over mobile data; the welcome video
   plays; `/check` finds receipt `3DEF-33F7`; the demo phone completes one call (keypad: language, 1, PIN `2468#`);
   a wrong passcode is refused; the response has an HSTS header.
8. **After 27 Dec**: stop the instance, release the Elastic IP and delete any snapshot.

## What judges see

- Shop `shop_sharma` (second shop `shop_rao`), passcode `2026`. Every demo karigar's helpline PIN is `2468`.
- The data resets every night at 03:00 IST (`DEMO_NIGHTLY_RESET=true`), and the Demo screen says so. One judge's
  reset still changes what the others see until then; there is no per-judge copy.
- Calls run in the browser (`TELEPHONY_PROVIDER=browser`), so nothing is dialled and no phone minutes are used.
- The scheduler stays off (`SCHEDULER_ENABLED=false`): the agent places calls only when someone presses a button.

## Updating

`sudo bash setup.sh <name> <branch>` pulls, rebuilds and restarts. Freeze on 26 and 27 Dec: no deploys.
