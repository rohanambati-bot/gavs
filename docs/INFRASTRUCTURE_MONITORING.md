# Infrastructure monitoring

The public demo runs on [Vercel](https://har-gram-hisab.vercel.app/welcome), [Render](https://har-gram-hisab-api.onrender.com/api/ready) and Supabase PostgreSQL. The [Infrastructure health workflow](https://github.com/rohanambati-bot/gavs/actions/workflows/infrastructure-health.yml) runs from GitHub and needs no laptop, database secrets or extra hosting.

## What the monitor checks

| Endpoint | Check |
| --- | --- |
| Render `/api/ready` | HTTP 200, JSON content type, bounded body and boolean `ok: true`. The application executes a read-only query against the `shops` table. A failed database query returns HTTP 503 with `ok: false`. |
| Vercel `/welcome` | HTTP 200, HTML content type, bounded body and the real welcome heading. Vercel can pass while Render or Supabase is unavailable. The workflow fails if either check fails. |
| `/api/health` and `/health` | Application liveness and provider modes. Use these to differentiate a running process from database readiness. |

The existing SQLAlchemy pool checks connections before borrowing them. It has five pooled connections, five overflow slots and SQLAlchemy's bounded default pool checkout wait. Render's server-side readiness probe is set to `/api/ready`. The monitor performs read-only GET requests. It creates no practice shop and invokes no message, call, AI or payment path.

## Schedule and results

Runs hourly at **minute 17 UTC**, with manual dispatch on `main`. A five-minute schedule would send traffic sooner than Render Free's 15-minute idle window. The hourly cadence allows normal sleep, then tests whether a visitor can reach the site and wake the backend. Pull requests run mocked tests only.

The production checks run in parallel with a single workflow concurrency group. Each probe has at most three attempts, a connection timeout of up to 10 seconds, an overall deadline and bounded response size. The backend gets up to 70 seconds per attempt within a 175-second budget. The frontend gets up to 15 seconds per attempt within 55 seconds. Temporary HTTP, DNS, transport and TLS-handshake problems get 5- and 10-second exponential delays with up to two seconds of jitter. Rate limits honor a numeric or HTTP-date `Retry-After`. If that delay exceeds the probe deadline, the job fails without retrying early. Redirects and invalid certificates fail outright. A startup HTML page cannot count as ready, even with HTTP 200.

The Actions summary gives separate statuses, measured last-attempt latency, total time and retry counts. Successful retries are labelled **Recovered on retry**. A passing production run after a failed production run records recovery. Consecutive failures and unavailable run history are disclosed. GitHub scheduled jobs can start late or be dropped when busy. Public repositories can have schedules disabled after 60 days without repository activity. If the last run is older than twice the expected interval, check the workflow state and run it manually. [GitHub scheduling and limits](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

**Review on 28 February 2027.** The date calls for a maintenance review. It does not silently switch off checks during a postponed finale.

## Notifications and operator actions

GitHub marks a production failure as a failed run with an error annotation. Native Actions notifications follow the scheduled workflow actor's preferences. GitHub may send the updates to the account that last edited the cron or re-enabled the schedule. In **GitHub → Settings → Notifications → System → Actions**, the responsible maintainer should select **On GitHub** or **Email** and optionally **Only notify for failed workflows**. The repository's failed run and recovery summaries are available even when personal notifications are off. No separate notification integration is configured. [GitHub Actions notifications](https://docs.github.com/en/actions/concepts/workflows-and-actions/notifications-for-workflow-runs)

| Finding | Recovery |
| --- | --- |
| Render waking or restarting | Allow the bounded retry to finish. If the next run still fails, inspect the live deployment and logs, then check workspace quotas before any deployment. |
| Liveness works and readiness returns 503 with false JSON | Check Supabase project state, connection limits, pooler TLS and the `shops` migration with an authorized operator. The monitor cannot distinguish a paused project from a connection, credential or schema issue on its own. |
| Supabase paused | Project owner restores it from **Supabase → project dashboard → Restore project**, then verifies readiness. Projects paused beyond the dashboard restore window require the provider's backup-and-restore procedure. Confirm the original project and keys before changing configuration. [Supabase restore instructions](https://supabase.com/docs/guides/platform/free-project-pausing) |
| Quota or billing issue | Review **Render → Workspace Billing → Monthly Included Usage** and the Supabase project usage dashboard. Do not increase spend or reset data to recover. |
| Vercel passes and Render fails | The introduction and films remain separately hosted. Guided entry waits for the backend and reports a failure if it cannot connect. |
| Expired AI or messaging credentials | The jury service disables external AI, carrier calls and live WhatsApp. Readiness checks PostgreSQL access only. Provider credentials and usage quotas require separate authorized staging verification. |

To run the production check once from an authorized GitHub account:

```bash
gh workflow run infrastructure-health.yml --repo rohanambati-bot/gavs --ref main
gh run list --repo rohanambati-bot/gavs --workflow infrastructure-health.yml --limit 5
```

For a local check without GitHub credentials, run `python3 scripts/infra_health.py` once. Run the mocked tests with `python3 -m unittest discover -s tests -p test_infra_health.py`. Avoid a manual loop against production.

## Free-tier sustainability

- Render Free sleeps after 15 idle minutes. Its workspace allowance is 750 instance-hours per calendar month. The workspace service inventory showed **one** free service. With no other traffic, hourly checks can wake the service briefly and leave idle time between runs. Actual included-hour consumption comes from the billing dashboard. It was unavailable to the connected tools during this review. The schedule does not guarantee uninterrupted availability or remaining quota. [Render Free limits](https://render.com/docs/free)
- Supabase Free lists 500 MB database storage, 1 GB file storage, shared CPU with 500 MB RAM, and a 5 GB egress allowance. Low activity over seven days can trigger pausing. The monitor checks availability and does not try to override that policy. [Supabase plan limits](https://supabase.com/pricing)
- GitHub standard hosted runners are free for public repositories. This repository is public. The workflow uses a standard Ubuntu runner and no paid integrations. [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
- The Render service is already built from GitHub `main` at commit `110e768`, with `backend` as its root. The build command uses the checked-in lockfile and does not download the old signed release archive. A future operator can trigger a rebuild from GitHub after that archive expires. Automatic deployment remains off. Vercel also serves the GitHub `main` release. This monitoring change does not redeploy either service.

## Validation

The production smoke on 15 December 2026 passed first attempt for Vercel (0.49 s) and Render with Supabase (0.52 s). Supabase reported the project active and healthy. These are warm observations from the provisioning machine. No production pause, restart or forced cold start was performed. The 20 monitor tests, 21 targeted backend tests and workflow lint passed. Use the [workflow run history](https://github.com/rohanambati-bot/gavs/actions/workflows/infrastructure-health.yml) for dispatched and scheduled results.
