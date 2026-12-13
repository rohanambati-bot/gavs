# Architecture

One database is the single source of truth. The app, WhatsApp and phone calls all read from it
and write **events** into it. The karigar never needs an app.

```mermaid
flowchart LR
  subgraph People
    O[Jeweller<br/>web app]
    K[Karigar<br/>WhatsApp · link · phone]
    J[Judge / lender<br/>QR · record link]
  end
  subgraph Web["Next.js (web/)"]
    UI[Owner screens<br/>Parchi, portal, phone pages]
    RW[/api/* proxy/]
  end
  subgraph API["FastAPI (backend/)"]
    R[Routes + auth<br/>rate limits]
    S[Services<br/>jobs · notify · ledger]
    D[Domain rules<br/>loss · chain · state machine]
    A[Call agent<br/>tools · script · Lyzr / Gemini]
    SC[Scheduler]
    H[SSE hub]
  end
  DB[(Postgres / SQLite<br/>append-only events)]
  WA[OpenWA / Meta / simulator]
  PH[Plivo<br/>or browser phone]
  SV[Sarvam STT/TTS]
  LZ[Lyzr Agent Studio]
  GM[Gemini<br/>backup · photos]
  O --> UI --> RW --> R
  K --> UI
  J --> UI
  R --> S --> D
  S --> DB
  A --> S
  SC --> A
  S --> WA
  WA -->|webhook| R
  PH <-->|media stream| A
  A --> SV
  A --> LZ
  A --> GM
  S --> LZ
  S --> H -->|live updates| UI
```

## Layers (backend)

| Layer | Folder | Rule |
| --- | --- | --- |
| Domain | `app/domain/` | Pure functions, no I/O: units, loss engine, hash chain, job state machine, Hinglish parser. Covered by focused unit suites. |
| Services | `app/services/` | Use cases. Each command is one transaction: validate → append event(s) → queue WhatsApp → publish after commit. |
| Agent | `app/agent/` | Call brain (tools, scripted and LLM policies), call lifecycle, audio codec, Plivo bridge. Transport-agnostic. |
| Integrations | `app/integrations/` | Thin adapters: WhatsApp (OpenWA / Meta / simulator), Sarvam, Lyzr, Gemini, storage, and `ai.py` (Lyzr → Gemini fallback). Every one optional. |
| API | `app/api/` | HTTP only: request models, auth, rate limits, error shapes. No business rules. |

## The record

`events` is append-only: `(shop_id, seq)` primary key, `prev_hash`, `hash = SHA-256(prev_hash +
canonical JSON)`. Canonical JSON is sorted, whitespace-free UTF-8 and refuses floats.

- **Every change is an event.** `jobs` is a summary rebuilt from events by one reducer
  (`domain/job.py: apply_event`). The same function validates a new event and replays history,
  so the summary can always be re-derived (`python -m app.cli rebuild <shop>`).
- **Database lock.** Triggers refuse `UPDATE`, `DELETE` and (on Postgres) `TRUNCATE`. Revoke
  those rights from the app role too (`python -m app.cli print-sql`).
- **Outside witness.** Each WhatsApp message that answers a karigar's action ends with the first
  8 hex characters of that event's hash (e.g. `7F3A-91C2`). A nightly fingerprint goes to both
  sides. Verify checks the chain against both, so even a full rewrite is caught.
- **Backup and open check.** Nightly JSONL export to separate storage; `/check` lets anyone test
  a receipt code.
- **Worker identity.** Structured entries use worker IDs. Staff names and user-supplied notes can identify people. Directory erasure preserves the chain and disables worker links.
- **Concurrency.** Appends take a per-shop lock (`pg_advisory_xact_lock` / SQLite `BEGIN
  IMMEDIATE`) and `UNIQUE(shop_id, prev_hash)` forbids forks.

## Who may do what

Enforced in the reducer (`ALLOWED_ACTORS`), not only in routes:

| Actor | Can write |
| --- | --- |
| Owner | issue, top-up, correction, return, close, settlement proposal + own approval, payment, date decisions |
| Karigar | confirm, dispute, own settlement approval or dispute, payment dispute, notes |
| Agent | notes, date **proposals**, problems, callback requests, call results — never weights or money |
| System | loss check |

Settlement needs both approvals; payments only after settlement; pay deductions are capped at
the labour charge and can only reduce pay.

## Security model

- Owner: scrypt-hashed passcode → HMAC-signed, httpOnly, SameSite=Lax session cookie; writes
  with a foreign `Origin` are refused. Login and public endpoints are rate-limited.
- Karigar links (parchi, portal, call) are 192-bit HMAC-derived tokens; only their SHA-256 is
  stored. Work-record links are random, expire in 7 days and can be revoked.
- WhatsApp webhooks need a valid `X-Hub-Signature-256`; a button only acts on a job that belongs
  to the sending number. Plivo callbacks carry an HMAC signature.
- Uploads: type allowlist + magic-byte check + size limit; served with `nosniff`.
- Headers: `Referrer-Policy: no-referrer` (tokens never leak), `X-Frame-Options: DENY`,
  `nosniff`. Prod settings refuse demo mode, a weak secret, or insecure cookies.

## Live updates

`/api/stream*` are Server-Sent Events through the Next.js proxy (same origin, the cookie just
works). The hub is in-process; with several backend instances, swap it for Postgres
`LISTEN/NOTIFY` behind the same `publish/subscribe` interface.

## Calls

`agent/calls.py` keeps each call's dialogue state in `calls.state`, so turns can arrive from the
browser phone (HTTP) or the Plivo media stream. On the browser phone a call starts on a WebSocket
(`/api/telephony/browser/call/{id}`) that runs the keypad part through the same `Bridge` and helpline state
machine as a phone line: language menu, "am I speaking with", then the karigar's PIN. Only after the right PIN
does the server send an `ai` frame, and the call continues on the call screen over HTTP with Lyzr as the brain
(`CALL_BRAIN=lyzr`; Gemini and the script take turns it cannot). The scripted policy is deterministic and tested;
the Lyzr and Gemini policies use the same tools (Lyzr asks for a tool in JSON and our code runs it), and any reply with a number that did not come from the job
facts or a tool result drops the call to the script mid-call. Guardrails: consent with a
timestamp, call hours, two attempts a day then WhatsApp, automated-assistant disclosure in the
first sentence, transcripts kept for both sides.
