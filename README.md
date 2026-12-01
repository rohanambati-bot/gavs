# Har Gram Hisab

One shared, confirmed record of every gram of gold that moves between a jeweller and a karigar,
plus an AI agent that chases deadlines and dues. The karigar gets his own copy, both sides
confirm, and he can use it by voice in his language. *Every gram accounted for. Every agreement
remembered.*

All demo names, weights and money are **simulated** and labelled so on every screen.

## What is in the box

| | |
| --- | --- |
| **Jeweller app** (Next.js 16) | Today, New job by voice, Job detail with the digital parchi and QR, Return & loss check, two-sided settlement, payments, Karigars, Tamper-evident ledger with Verify, Settings, Demo controls. Hindi / English, phone-first. |
| **Karigar side** (no app, no login) | Digital parchi link (Confirm / Something's wrong, settlement, payments), his own page (jobs, dues, work record sharing, the phone line), a shareable work record, a public receipt-code checker. |
| **Backend** (FastAPI) | Append-only, hash-chained event log; loss engine in milligrams and paise; job state machine; WhatsApp (Cloud API or simulator); the call agent (Lyzr, Gemini or scripted, with tools and guardrails); WhatsApp answers to free-text questions; scheduler; live updates over SSE. |
| **Demo phone** | Ramesh's phone in a browser tab: simulated WhatsApp with working buttons, and incoming agent calls you can answer and talk to. |

Every feature is explained one by one, with how it works inside, in [docs/FEATURES.md](docs/FEATURES.md).

## Quick start (about two minutes)

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/) and Node 20+.

```bash
cd backend && uv sync && uv run uvicorn app.main:create_app --factory --port 8000 --reload --reload-dir app --timeout-graceful-shutdown 2
```

```bash
cd web && npm install && npm run dev
```

Open <http://localhost:3000> and log in with shop **`shop_sharma`**, passcode **`2026`**.
The first start seeds the simulated shop (three karigars, four months of Ramesh's history, the
17 Nov 2026 IBJA rate). The AI runs on **Lyzr Agent Studio** when `LYZR_API_KEY` is set (one-time
`uv run python -m app.cli lyzr-setup`). Everything works with **no API keys**: speech falls back to the browser's
own Hindi voice and recognition, extraction to a rule-based Hinglish parser, the call agent to a
fixed script, and WhatsApp to the simulator. Add keys in `backend/.env` to switch each one on
(see [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md)).

Run the 3-minute story from **Demo** in the sidebar; the full runbook is in [docs/DEMO.md](docs/DEMO.md).

## The numbers (slide 6, checked in code)

Issued 62.400 g of 22K at 8% wastage. Back: piece 52.310 g + scrap 2.940 g + dust 0.538 g =
55.788 g. Actual loss 6.612 g, agreed 4.992 g, **excess 1.620 g = ₹19,947** at ₹12,313/g
(IBJA, 17 Nov 2026). Weights are integer milligrams and money integer paise end to end; no
float ever reaches the record. See `backend/tests/unit/test_loss.py`.

## Tests

| Suite | Command | What it covers |
| --- | --- | --- |
| Backend, 218 tests | `cd backend && uv run pytest` | Units and rounding; loss engine and the 7 weight rules; hash chain (edit, delete, reorder, full rewrite vs receipt codes); job state machine and who-may-do-what; Hinglish parser; call agent script, LLM grounding rule and fallback; audio codec; full lifecycle on a real database; scheduler guardrails; HTTP API; security (auth, origin checks, link scoping, webhook signatures, rate limits, PII never in events, erasure keeps the chain valid, uploads, demo routes off in prod); Lyzr client, fallbacks and the AI checks (invented numbers dropped, voice conflicts left blank, dates saved only after read-back). |
| Frontend unit, 17 tests | `cd web && npm test` | Formatting parity with the backend, translation completeness (every key in Hindi, placeholders match), parchi slip, loss card, weight input. |
| End to end, 12 tests | `cd web && npm run test:e2e` | Production build + fresh backend: the whole demo story with two browsers (owner and a judge on a phone), live updates, the agent call, loss, two approvals, payment, tamper caught; every owner screen at phone, tablet and laptop width with no horizontal scroll and every control named; karigar pages; security headers; login redirects. Uses your installed Chrome. |

Also: `npm run lint`, `npm run typecheck`, `uv run ruff check app tests`.

## Layout

```
backend/   FastAPI app: app/domain (pure rules), app/services, app/agent, app/integrations, app/api; tests/
web/       Next.js app: app/(owner) jeweller screens, app/p|k|r|phone|check karigar & public pages; components/; lib/; tests/
docs/      ARCHITECTURE.md · DEMO.md · INTEGRATIONS.md
```

## Status, honestly

- **Verified end to end:** everything above, with the simulator WhatsApp and the browser phone,
  with no API keys.
- **Lyzr:** written to Lyzr's documented chat and agent APIs and tested with a fake server; run
  `lyzr-setup`, `lyzr-check` and `lyzr-eval` with a real key before the demo (see INTEGRATIONS.md).
- **Written to documented APIs but not yet run against live accounts:** Sarvam speech, Gemini,
  WhatsApp Cloud API, and the Plivo phone bridge (`backend/app/agent/plivo.py`). Each has a
  tested fallback, and turning one on is a `.env` change. Try each with real keys before the demo.
- **Post-hackathon (not built):** offline mode, one karigar record across several jewellers,
  staff logins with permissions.
- Check every Hindi line with a native speaker before a pilot.
