<p align="center"><img src="web/public/icon.svg" width="64" alt="Gold balance scales"></p>
<h1 align="center">Har Gram Hisab</h1>
<p align="center"><strong>Digitizing Gold, Preserving Trust</strong><br>
Tech4Bharat 2026 · Agentic AI · Problem 2.2 · Team Trident</p>

A jeweller gives gold to a **karigar** (artisan) to make a necklace. When the piece comes back light, who decides what happens to the artisan’s pay? Har Gram Hisab gives both people a copy of the job terms, a way to question a deduction and a receipt they can check independently.

<p align="center">
  <a href="https://har-gram-hisab.vercel.app/welcome">Open the public demo</a> ·
  <a href="https://har-gram-hisab.vercel.app/why">Explore the guided experience</a> ·
  <a href="https://har-gram-hisab.vercel.app/jury-media/impact-en-720p.mp4">75-second introduction</a> ·
  <a href="https://har-gram-hisab.vercel.app/jury-media/walkthrough-en-720p.mp4">5-minute walkthrough</a> ·
  <a href="docs/JURY_RUN.md">Jury guide</a> ·
  <a href="#architecture">Architecture</a>
</p>

![Welcome screen with language selection, guided practice and captioned videos](docs/assets/welcome.webp)

## Try both sides of one job

Choose **Start guided experience** to open a fresh practice shop with synthetic records. If the backend is waking up, the welcome page retries automatically while the films remain available. No login or provider keys are required.

1. **Open the gold book** on the dashboard.
2. **Issue a practice parchi** after reviewing the prefilled terms.
3. **Confirm the latest parchi as Ramesh** in the WhatsApp browser simulation.
4. **Try the keypad phone browser simulation.** Select Telugu and enter the practice PIN `2468#`. Redial to hear Telugu, then verify the PIN again.
5. **Record the return and challenge a deduction.** Propose it as the jeweller, reject it as Ramesh and see the blocked settlement.
6. **Verify the objection receipt** and review the steps you completed.

For a read-only tour, open **Why we're different** at `/why`. The [intro transcript](web/public/jury-media/impact-en.txt) and [walkthrough transcript](web/public/jury-media/walkthrough-en.txt) are available without video.

## Access in rural workshops

> A smartphone should never be a prerequisite for financial transparency.

The helpline is designed for **basic keypad phones (feature phones)**. A karigar can hear open jobs and dues, review proposed changes and respond with number keys. A saved language makes the next call easier, while a fresh PIN check protects job details. The handset is a browser simulation. The hosted assistant follows a scripted, testable dialogue when external AI and speech credentials are disabled. Physical phone validation remains open.

<p align="center">
  <img src="docs/assets/whatsapp.webp" width="38%" alt="WhatsApp browser simulation parchi with confirmation and objection buttons">
  <img src="docs/assets/keypad.webp" width="22%" alt="Four-language keypad phone browser simulation">
  <img src="docs/assets/telugu.webp" width="22%" alt="Returning call in Telugu in the browser simulation">
</p>
<p align="center"><em>English · हिन्दी · ಕನ್ನಡ · తెలుగు</em></p>

## Eight innovations

| What changes | How it works |
| --- | --- |
| 1. A copy for the worker | A versioned parchi shows weight, purity, labour and deadline. The karigar can confirm or flag an error. |
| 2. Keypad access | Spoken menus let a worker check jobs and dues without installing an app. |
| 3. Language recall | The helpline remembers a verified caller’s choice. Press 9 to change it. |
| 4. Voice-assisted job entry | The jeweller reviews extracted terms before issuing a job. |
| 5. AI deadline negotiation | The assistant reads back a requested date. Only the owner can approve the request. |
| 6. Gold reconciliation | The loss engine accounts for pieces, scrap, recovered dust and purity using integer milligrams and paise. |
| 7. Two-sided settlement | An objection blocks that proposal. A revision needs fresh agreement, and the original objection remains visible. |
| 8. Verifiable receipts | Each event links to the previous event’s hash. Either party can check a receipt code against the ledger. |

## What 1.620 g means for Ramesh

The shop issues **62.400 g of 22K gold** with an agreed wastage allowance of 8%. Ramesh returns a 52.310 g necklace, 2.940 g of scrap and 0.538 g of dust, totalling **55.788 g**.

![Loss check comparing issued gold, returned gold, actual loss and agreed wastage](web/public/evidence/story/gold.webp)

The loss is 6.612 g. Subtracting the 4.992 g allowance leaves **1.620 g**. At the example rate of ₹12,313/g, that comes to **₹19,947.06**. The [calculation test](backend/tests/unit/test_loss.py) checks the exact amount and the rounded display.

Ramesh asks the shop to check the dust recovery before reducing his pay. The shop revises its offer to absorb the difference, preserving his **₹25,000** labour payment. He can now review the new offer.

| Objection recorded | Revised offer | Receipt after approval |
| --- | --- | --- |
| ![The disputed proposal is blocked](web/public/evidence/story/blocked.webp) | ![The shop absorbs the difference and offers ₹25,000](web/public/evidence/story/revised.webp) | ![The receipt checker finds the intact settlement approval](web/public/evidence/story/receipt.webp) |

## Architecture

The public demo runs on Vercel Hobby. Render Free serves the FastAPI backend, and Supabase hosts the dedicated PostgreSQL database in Mumbai. The Next.js proxy handles API requests and server-sent events. The browser keypad uses a direct WebSocket to Render. Both communication channels are browser simulations with synthetic records. The local launcher runs both services on loopback with SQLite. [Backend readiness](https://har-gram-hisab-api.onrender.com/api/ready) · [Deployment and validation](docs/HOSTED_JURY.md) · [WhatsApp integration handoff](docs/WHATSAPP_HANDOFF.md) · [Local launcher](scripts/run_local_demo.sh)

```mermaid
flowchart TD
  J[Jeweller dashboard] --> W["Vercel · Next.js 16"]
  K[Karigar portal and browser phone] --> W
  K -->|Keypad phone browser simulation over WSS| A
  K --> S[WhatsApp browser simulation]
  S --> W
  W -->|/api requests| A["Render · FastAPI"]
  A -->|Server-sent events| W
  A --> C[Call assistant and keypad helpline]
  A --> H[Sessions and role verification]
  H --> R
  C -->|Permitted actions| R[Job rules and loss calculation]
  A --> R
  R --> L[Hash-chained event ledger]
  L -->|Restricted runtime role over TLS| P["Supabase · PostgreSQL · private hgh schema"]
```

[Backend rules](backend/app/domain/) · [Call agent](backend/app/agent/) · [Helpline](backend/app/helpline/) · [Database permissions](docs/POSTGRES.md) · [Architecture notes](docs/ARCHITECTURE.md)

### AI deadline request

```mermaid
sequenceDiagram
    participant K as Ramesh
    participant A as Call assistant
    participant B as FastAPI
    participant J as Jeweller
    K->>A: I need two more days
    A->>K: Is 20 December correct?
    K->>A: Yes
    A->>B: Propose 20 December
    B->>J: Request pending, current date 18 December
    alt Owner approves
        J->>B: Approve
        B->>B: Record 20 December
    else Owner declines
        J->>B: Keep old date
        B->>B: Retain 18 December
    end
```

### Disputed settlement

```mermaid
sequenceDiagram
    participant J as Jeweller
    participant B as FastAPI
    participant K as Ramesh
    J->>B: Propose a labour deduction
    B->>K: Show proposed terms
    K->>B: Disagree and record a reason
    J->>B: Try to record payment
    B-->>J: Block payment on disputed terms
    J->>B: Offer full labour payment
    B->>K: Show the new proposal
    K->>B: Approve the new terms
    B->>B: Record agreement and retain objection
```

### Returning caller

```mermaid
sequenceDiagram
    participant K as Ramesh
    participant H as Keypad helpline
    participant B as Backend
    K->>H: Choose Telugu and verify identity and PIN
    H->>B: Save Telugu after verification
    Note over K,B: Next call
    K->>H: Dial again
    H->>B: Look up saved language
    H->>K: Greet in Telugu and request verification
    K->>H: Confirm identity and enter PIN
    alt Valid PIN
        H->>K: Offer jobs and dues in Telugu
    else Invalid PIN
        H-->>K: Withhold job details
    end
```

## Run locally

Use Python 3.12+, uv, Node.js 24 and npm. From the repository root, run

```bash
(cd backend && uv sync --frozen)
(cd web && npm ci)
./scripts/run_local_demo.sh
```

Open <http://localhost:3000/welcome> when ready. The launcher checks the API on port 8000, stores practice data under `backend/data/local-demo/` and disables external providers. Press Ctrl+C to stop both services. For occupied ports, try `./scripts/run_local_demo.sh 3200 8200` and open <http://localhost:3200/welcome>.

## Verification

Verified locally on 15 December 2026. **674 backend tests passed on SQLite**. A separate **56-test PostgreSQL run** passed, including the three tests skipped on SQLite. **57 frontend unit tests** and **59 browser tests** passed.

[Hosted validation details](docs/HOSTED_JURY.md)

Protected Vercel previews that use the hosted demo backend set `HGH_PREVIEW_BACKEND_WEB_ORIGIN` to the backend’s trusted production web origin. The preview checks its own Vercel host before forwarding writes. This setting is scoped to Preview.

Run each command from the repository root. The browser suite needs Google Chrome and free ports 3100 and 8100.

| Check | Command |
| --- | --- |
| Backend rules and API | `(cd backend && uv run python -m pytest)` |
| Frontend unit tests | `(cd web && npm test)` |
| Browser journeys | `(cd web && npm run test:e2e)` |
| Static checks | `(cd backend && uv run ruff check app tests)` and `(cd web && npm run lint && npm run typecheck)` |

[Feature evidence](docs/SUBMISSION_FEATURES.md) · [Release audit](docs/RELEASE_AUDIT.md) · [Test metadata](web/public/evidence/submission.json)

## Infrastructure health

[![Infrastructure health](https://github.com/rohanambati-bot/gavs/actions/workflows/infrastructure-health.yml/badge.svg?branch=main)](https://github.com/rohanambati-bot/gavs/actions/workflows/infrastructure-health.yml)

The hourly workflow checks Vercel and Render independently. Render readiness includes a PostgreSQL query. [Monitoring and recovery runbook](docs/INFRASTRUCTURE_MONITORING.md)

## Demo boundaries

- The keypad phone and WhatsApp channels are browser simulations. Live carrier calls and live WhatsApp are not yet connected. [Provider integrations](docs/INTEGRATIONS.md) require separate validation.
- Private worker and record links grant access to anyone who holds them. Keep them private. Hash checks can reveal edits but cannot verify the physical weight on a scale.
- UPI links open a payment app. Har Gram Hisab records payments and never transfers funds. GST documents are drafts for professional review.
- Regional translations still need [native-speaker review](docs/team/REVIEW_TRANSLATIONS.md). See the [production checklist](docs/PRODUCTION_REVIEW.md) before using real shop data.

![The jeweller and Ramesh see the same simulated necklace job from their own perspectives](docs/assets/why.webp)

<p align="center"><strong>Team Trident</strong><br>Kalmadi Saisiddi · Rohan A.</p>
