# Har Gram Hisab

New operators can start with the [beginner runbook](docs/RUN_LOCALLY.md) and review the [production release gates](docs/PRODUCTION_REVIEW.md) before using real shop data.

One shared, confirmed record of every gram of gold that moves between a jeweller and a karigar,
plus an AI agent that chases deadlines and dues. The karigar gets his own copy, both sides
confirm, and he can use it by voice or keypad in his language. *Every gram accounted for. Every
agreement remembered.*

For the jury experience, open **`/welcome`** and choose **Start guided experience**.
The introduction and technical evidence at **`/why`** are public. Starting the guide
creates an isolated practice shop without requiring a login. It guides deadline negotiation before
return, then demonstrates a disputed deduction, revised agreement and receipt checks.
See the [jury run instructions and integration blockers](docs/JURY_RUN.md).

For historical submission review: the [five-minute demo script](docs/SUBMISSION_DEMO.md) and
[feature evidence](docs/SUBMISSION_FEATURES.md) distinguish browser/simulator
behaviour, settlement approvals and the remaining physical-phone checks.

Built for Tech4Bharat 2026, brief **2.2: "Gold given to karigars for job-work is tracked on trust,
and disputes follow"** (Agentic AI). All demo names, weights and money are **simulated** and
labelled so on every screen.

## Try it

| | |
| --- | --- |
| Owner login | shop **`shop_sharma`**, passcode **`2026`** (a second jeweller: `shop_rao`, `2026`) |
| Demo karigars' phone PIN | **`2468`** (Ramesh, Salim, Bapi, Dilip) |
| Jury walkthrough | **Try jury demo** → **Start a fresh demonstration**; separate synthetic records, no global reset |
| The 3-minute story | **Demo** in the sidebar, or [docs/DEMO.md](docs/DEMO.md) |
| Public link | see [deploy/README.md](deploy/README.md); it resets every night at 3 am |

## What is in the box

| | |
| --- | --- |
| **Jeweller app** (Next.js 16) | Today with the **agent desk** and **Ask your book**, New job by voice, the job page (digital parchi and QR, the next step first, UPI pay, the refiner's report, a GST job-work challan when printed), Return and loss check (with hallmark HUID), two-sided settlement, payments, Karigars (UPI ID, JanAI Café assisted sign-up), the tamper-evident ledger with Verify, Settings (rates, GSTIN, ITC-04 draft), Demo controls. English, हिन्दी, ಕನ್ನಡ, తెలుగు. Installable. Demo shops can queue issues and returns offline. Real-shop entries require a connection. |
| **Karigar side** (no app, no login) | WhatsApp parchi with Confirm / Something's wrong, his own page with his work at the jewellers whose private portal links he adds, a work record with a **lender's view**, the receipt-code checker, and a phone line: keypad PIN, then the agent. |
| **Refiner** | A no-login link to report the fine gold recovered from dust, with the assay slip; a correction to agreed returns waits for the karigar's approval before the loss check changes. |
| **Backend** (FastAPI) | Append-only, hash-chained event log; loss engine in milligrams and paise; job state machine; the call agent (**Lyzr first**, then Gemini, then a fixed script, with tools and code-enforced guardrails); the keypad helpline state machine; scheduler; live updates over SSE; idempotent writes for offline queues. |
| **Demo phone** | Ramesh's phone in a browser tab: simulated WhatsApp with working buttons, and calls you answer on a keypad (language, "is it you", PIN) before the agent speaks. |

For each feature, see the [feature manual](docs/FEATURES.md) and the [release audit and test matrix](docs/RELEASE_AUDIT.md).

## Quick start (about two minutes)

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/) and Node 20+.

```bash
cd backend
uv sync
./scripts/run_jury_preview.sh
```

```bash
cd web && npm install && npm run dev
```

Open <http://localhost:3000>. The first start seeds the simulated shops. The AI runs on **Lyzr Agent Studio** when
`LYZR_API_KEY` is set (one-time `uv run python -m app.cli lyzr-setup`). Everything works with **no API keys**:
speech falls back to the browser's own voice, extraction to a rule-based Hinglish parser, the call agent to a fixed
script, and WhatsApp to the simulator. Keys go in `backend/.env` only (see [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md)).

The safe preview helper above intentionally uses its own database and keys, disables
external providers, and never edits `.env` or stops a running server. Configure a
separate integration environment before testing provider-backed speech or messages.
New owner requests to replace agreed weights, wastage, labour, top-ups, returns or
deadlines remain pending until the karigar accepts; either party can reject the
proposal. Already settled/paid accounting terms cannot be rewritten.

## The numbers (slide 6, checked in code)

Issued 62.400 g of 22K at 8% wastage. Back: piece 52.310 g + scrap 2.940 g + dust 0.538 g =
55.788 g. Actual loss 6.612 g, agreed 4.992 g, **excess 1.620 g = ₹19,947** at ₹12,313/g
(IBJA, 17 Nov 2026). Weights are integer milligrams and money integer paise end to end; no
float ever reaches the record. See `backend/tests/unit/test_loss.py`.

## Tests

| Suite | Command | What it covers |
| --- | --- | --- |
| Backend | `cd backend && uv run pytest` | Units and rounding; loss engine and the weight rules; hash chain (edit, delete, reorder, rewrite vs receipt codes); job state machine; Hinglish parser; call agent, grounding rule and fallbacks; keypad helpline, PINs and the browser call hand-over; several jewellers per karigar; agent desk; UPI; refiner; idempotent offline writes; owner questions; GST challan and ITC-04 draft; HUID; nightly reset; HTTP API; security. |
| Frontend unit | `cd web && npm test` | Formatting parity with the backend, translations (every key in four languages, placeholders, scripts, glossary), parchi slip, loss card, language switcher, UPI link, offline outbox. |
| End to end | `cd web && npm run test:e2e` | Production build + fresh backend: the whole demo story with two browsers and the keypad call, the helpline, the agent desk, UPI pay, the refiner's link, a karigar across two jewellers, the lender's view, the café slip, an issue made offline and sent once, every owner screen at phone, tablet and laptop width in four languages, security headers, the welcome tour and intro videos on phones. Uses your installed Chrome. |

Also: `npm run lint`, `npm run typecheck`, `uv run ruff check app tests`.

## Layout

```
backend/   FastAPI app: app/domain (pure rules), app/services, app/agent, app/helpline, app/telephony, app/api; tests/
web/       Next.js app: app/(owner) jeweller screens; app/p|k|r|f|phone|check karigar, refiner and public pages; components/; lib/; tests/
deploy/    One-server deploy: setup.sh, Caddyfile, systemd units, env template (names only)
docs/      FEATURES · ARCHITECTURE · INTEGRATIONS · DEMO · EVALS; team/ holds the team's plans, hand-offs and checklists
```

## Status, honestly

- **Verified end to end:** everything above, with the simulator WhatsApp and the browser phone, with no API keys.
- **Lyzr:** live-tested with a real key (`lyzr-check`, `lyzr-eval`, the browser walkthrough, `brain-eval` in
  Kannada; see [docs/EVALS_LYZR_KN.md](docs/EVALS_LYZR_KN.md)).
- **Written to documented APIs but not run live here:** Sarvam speech, Gemini, WhatsApp Cloud API, Plivo. Each has a
  tested fallback, and turning one on is a `.env` change. Calls run on the browser
  phone.
- **Machine translations:** Hindi, Kannada and Telugu were written by Claude and must be checked by a native speaker
  before any real karigar sees them ([docs/team/REVIEW_TRANSLATIONS.md](docs/team/REVIEW_TRANSLATIONS.md)).
- **GST papers are drafts** for the shop's CA; the app files nothing. **UPI** opens the owner's own UPI app; the
  app never moves money.
- **Staff accounts:** named logins, owner-only administrative actions, event attribution and staff revocation. Ordinary staff share one operational role.
