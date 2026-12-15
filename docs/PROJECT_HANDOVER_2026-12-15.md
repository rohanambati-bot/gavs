# Har Gram Hisab project handover

15 December 2026, India Standard Time. This handover was reconstructed from the approved tour release and its validation. The original standalone handover file was unavailable.

## Production release

- [Public welcome page](https://har-gram-hisab.vercel.app/welcome)
- [Product walkthrough and evidence](https://har-gram-hisab.vercel.app/why)
- [Render database readiness](https://har-gram-hisab-api.onrender.com/api/ready)
- [Tour merge](https://github.com/rohanambati-bot/gavs/pull/6) at `8e551c7`. Vercel and Render build this release from GitHub `main`.
- [Pre-tour rollback tag](https://github.com/rohanambati-bot/gavs/tree/pre-tour-2026-12-15) at `7985900`, the first parent of the tour merge.

## What a reviewer sees

From **Start guided experience**, the welcome page opens a fresh synthetic workspace directly in the dashboard. The six steps cover the gold book, a practice job, WhatsApp browser simulation, keypad-phone browser simulation with Telugu recall and a fresh PIN, a rejected settlement, and verification of the objection receipt. The backend refuses payment while the settlement is disputed. The guide offers Skip, Exit and Restart, with full and partial completion shown separately.

The welcome page and the start of the guide show a waking message and indeterminate progress after three seconds without readiness. The page retries automatically. The films are available during startup. The guide is available in English, Hindi, Kannada and Telugu. [Native-speaker review](team/REVIEW_TRANSLATIONS.md) is still open.

## Operating boundaries

The public demo uses isolated synthetic workspaces. Live carrier calls and live WhatsApp are unconnected. External AI and speech providers are off for this release, so the demo uses its scripted call flow. [WhatsApp integration handoff](WHATSAPP_HANDOFF.md)

Production uses the existing Vercel, Render and Supabase services. Deploys are triggered against an explicit commit on `main`. The [hourly readiness workflow](https://github.com/rohanambati-bot/gavs/actions/workflows/infrastructure-health.yml) remains the read-only production monitor. [Monitoring and recovery procedures](INFRASTRUCTURE_MONITORING.md)

## Release verification

Before the merge, runs on 15 December recorded 674 SQLite passes, 56 PostgreSQL passes (including the three tests skipped on SQLite), 57 frontend unit passes and 59 browser passes. The branch preview also passed the complete mobile tour. Gitleaks found no secrets in the scanned commit range.

- Vercel deployment `dpl_6VeGfn4KLGVhX42GKYyNxGYJhN2K` and Render deployment `dep-dcgfm20473hc73a5rapg` both reported the merge commit `8e551c7` live. The public Vercel domain was assigned to that deployment.
- The public `/welcome` and `/api/ready` returned HTTP 200. Direct Render readiness returned HTTP 200 with `ok: true`. Both video URLs served byte ranges from production.
- The complete hosted mobile tour passed at 390 px. It verified the saved Telugu preference, the blocked settlement and refused payment, the receipt, completion, and restart into a separate workspace. The first browser attempt stalled on the page-load event. The passing run waited for the DOM and the real readiness response, then ran the same tour assertions.
- The README’s public application and film links point to the production domain. Its readiness link points to production Render. The checked links contain no `utm_source` parameters.
- The production verification used browser simulations and incurred ₹0 additional expenditure.
