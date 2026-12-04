# PLAN: Vobiz telephony + keypad helpline

> **Note, 4 Dec 2026:** Vobiz has since been removed; calls run on the browser demo phone with Lyzr as the agent. See [HANDOFF.md](HANDOFF.md) and [deploy/README.md](../../deploy/README.md).

Branch `sai/vobiz-helpline`, based on `main` at `39308c0`. Phase 0 output: no code written yet.
Date of plan: 2026-12-02. Deadline: 13 Dec (11 days).

## APPROVED DECISIONS (2026-12-02, supersede anything below that disagrees)

1. **Webhook token:** own env var `VOBIZ_WEBHOOK_TOKEN` (32+ random chars, NOT derived from `SECRET_KEY`), passed as `?k=` on the Application's answer/hangup URLs. Constant-time compare (`hmac.compare_digest`); missing or wrong → 403; never logged (no token, no full URL with query). Empty in `.env.example`. Config validator: required (len ≥ 32) when `TELEPHONY_PROVIDER=vobiz`.
2. **PIN pepper:** own env var `PIN_PEPPER`. Hash = `scrypt(HMAC-SHA256(pepper, pin), salt=per-karigar 16-byte salt, n=2**14, r=8, p=1, dklen=32)`. If `PIN_PEPPER` is unset the helpline **refuses to start** (inbound answer returns a polite hang-up XML, the session factory raises `HelplineDisabled`, one clear error log without any secret). Document in HANDOFF.md: losing `PIN_PEPPER` means every karigar must be reset via the owner flow. Empty in `.env.example`.
3. **Six allowed event types** (the four above plus two): `helpline_pin_set` (karigar finished setup; actor `karigar`) and `helpline_pin_reset` (owner reset; actor `owner`). Karigar-level (job_id NULL), same branch as signin/lockout: in the hash chain and Verify, not on job timelines. No PIN, salt, hash or setup code in any payload. Test: an owner reset is visible in the chain. Issuing a setup code alone writes no event (it changes nothing about the PIN); `reset` and the karigar's `set` do.
4. **Additive, idempotent column step in `init_db`**, tested on a fresh DB and on a DB built from `main@39308c0` (old `karigars` table, rows kept).
5. **Defaults kept:** 24 h setup-code expiry, one shared 3-try counter, prompt audio cached. **No prompt audio is generated before Phase 3 approval**: tests use text placeholders and the fake/fallback path; the `helpline-prompts` CLI command is written but not run.
6. **Lockout blocks only the helpline.** It never touches WhatsApp or the web parchi/portal (only `helpline` code reads `locked_until`; a test proves a locked karigar can still confirm via WhatsApp/web). The lockout writes `helpline_lockout`, and `pin_locked` shows in the karigar summary so the owner sees it.
7. Phase 3 includes a test on a real keypad feature phone for the in-band DTMF risk.

## 0. What the research found (and what changes the design)

### 0.1 Vobiz facts, with the doc page for each call

| Need | What Vobiz does | Doc page |
|---|---|---|
| Inbound answer | Number → **Application**; the Answer URL and Hangup URL live on the Application, not on the call. Vobiz POSTs `CallUUID, From, To, Direction, CallStatus…` and runs the XML we return (100 KB limit). `From` on an inbound call is the caller ID. | Sarvam guide `docs.sarvam.ai/api/integration/build-voice-agent-with-vobiz` (step 7); `vobiz.ai/docs/xml/request` |
| Stream XML | `<Response><Stream bidirectional="true" keepCallAlive="true" contentType="audio/x-mulaw;rate=8000">wss://…</Stream></Response>`. The WS URL is the element's **text**. Without `keepCallAlive` the call hangs up when the XML ends. | `vobiz.ai/docs/xml/stream/initiate` |
| Stream events in | `start` (`start.callId` = CallUUID, `start.streamId`, `start.mediaFormat`), `media` (20 ms frames, base64), `dtmf`, `playedStream`, `clearedAudio`. **No inbound `stop`: the WebSocket closing is the end-of-call signal.** | `vobiz.ai/docs/xml/stream/stream-events` |
| **DTMF** | One `dtmf` event per key: `{"event":"dtmf","dtmf":{"digit":"5","timestamp":"…"}}`, digits `0-9 * # A-D`. Needs no config. Only out-of-band tones (RFC 2833 / SIP INFO); in-band tones arrive as audio and are **not** reported. Keys pressed before the socket connects are lost. | `vobiz.ai/docs/xml/stream/dtmf` |
| Audio out | `{"event":"playAudio","streamId":…,"media":{"contentType":"audio/x-mulaw","sampleRate":8000,"payload":b64}}`. `streamId` is **required** (Plivo's path omits it). Raw audio, no WAV header. 20-60 ms chunks recommended. | `vobiz.ai/docs/xml/stream/play-audio` |
| Flush / stop | `{"event":"clearAudio","streamId":…}`; `stop` exists as an outbound command only. | `…/stream/clear-audio`, `…/stream/stream-events` |
| Outbound | `POST https://api.vobiz.ai/api/v1/Account/{auth_id}/Call/`, headers `X-Auth-ID`, `X-Auth-Token`, JSON `from, to, answer_url, answer_method, hangup_url, hangup_method, ring_timeout`. Response `{"api_id","message":"Call fired","request_uuid"}`. Plivo uses HTTP basic auth and a different host. | `vobiz.ai/docs/call/make-call` |
| Hang up by API | `DELETE https://api.vobiz.ai/api/v1/Account/{auth_id}/Call/{call_uuid}/` → 204. | `vobiz.ai/docs/call/hangup-call` |
| Text fallback | `POST …/Call/{call_uuid}/Speak/` with `text`, `language` (`hi-IN`, `en-IN` supported), `voice`. | `vobiz.ai/docs/call/speak-text/speak-text` |

**Decision: run the helpline over the Stream WebSocket**, not `<Gather>`. The same socket already carries our audio, receives `dtmf` events, and hands over to the AI on key 9 with no call transfer. No STT is attached before sign-in, so no spoken or typed secret ever reaches Sarvam or Lyzr.

### 0.2 Things the Vobiz docs do NOT cover (reported, not guessed)

1. **Webhook authenticity.** I found no signature header or signing scheme for answer/hangup webhooks. Plan: a secret token in the URL query (`?k=<HMAC>`), derived from `SECRET_KEY`, pasted into the Vobiz Application's Answer/Hangup URL by a CLI helper. The stream URL for each call also carries a per-call HMAC (same as Plivo today). **Unverified against Vobiz; needs your OK or a Vobiz support answer.**
2. **Whether `Speak` (REST TTS) can be played while a Stream is open**, and whether it interleaves cleanly with `playAudio`. Used only as the fallback when Sarvam TTS is down.
3. **Feature-phone DTMF**: out-of-band only. If a phone/carrier sends in-band tones the digits never arrive. Cannot be tested without a real keypad phone (Phase 3).
4. Inbound `Application` creation details (it is a console/API step; I plan a README line, not code).

### 0.3 Facts about our code that shape the plan

- **Plivo today = outbound only.** There is no inbound route at all, and `start_inbound` is called only by the browser demo (`api/public.py:158`). So "Vobiz parity with Plivo" = outbound call + audio stream; **inbound is new on Vobiz**. Plivo gets no helpline (its stream DTMF is undocumented here; not asked).
- **No existing test touches Plivo.** The refactor needs characterization tests written first, so "no behaviour change" is checkable.
- **Reducer is per-job.** `apply_event` fails with `not_issued` for any event without a started job (`domain/job.py:~205`). `helpline_signin` and `helpline_lockout` belong to a karigar, not a job, so they need a small karigar-level branch in the reducer and a `record_karigar_event` helper that still goes through `append_event` (the one ledger path). `rebuild_job_state` only reads `job_id`-scoped events, so rebuilds are unaffected; the hash chain is generic.
- **Reuse:** `karigar_confirmed` already exists (`karigar_confirm`, `services/jobs.py:178`) and already sends the WhatsApp acknowledgement with the receipt code. `ToolBox.list_open_jobs / get_dues` and `spoken_weight / spoken_rupees` give the read-outs.
- **No migrations framework**: `init_db` is `metadata.create_all` plus triggers (`db.py:270`), which creates missing tables but does **not** add columns to an existing `karigars` table. See §3.3.
- Tests run on SQLite via `make_settings(tmp_path)` (`tests/conftest.py`); I follow that.

## 1. TelephonyProvider interface

New package `backend/app/telephony/`. Stubs (signatures only) are committed by the lead before the worktrees fork, so Track B never reads Track A's internals.

```python
# app/telephony/base.py
from dataclasses import dataclass
from typing import Literal, Protocol

@dataclass(frozen=True)
class StreamEvent:                      # one normalised frame from the provider's WebSocket
    kind: Literal["start", "media", "dtmf", "closed"]
    call_ref: str | None = None         # provider's call id (Vobiz CallUUID / Plivo call uuid)
    stream_id: str | None = None        # Vobiz needs it on every command; Plivo: None
    audio_b64: str | None = None        # media only
    sample_rate: int | None = None      # start only: inbound audio rate
    digit: str | None = None            # dtmf only: one of 0-9 * # A-D

class TelephonyProvider(Protocol):
    name: str                                           # "plivo" | "vobiz"

    # --- REST side
    def place_call(self, ctx, *, call_id: str, to_phone: str) -> str | None: ...   # returns provider call id
    def hangup(self, ctx, provider_call_id: str) -> None: ...
    def speak_text(self, ctx, provider_call_id: str, text: str, lang: str) -> None: ...  # fallback TTS (Vobiz only; Plivo raises NotSupported)

    # --- webhook side (return XML for the provider's answer step)
    def answer_xml(self, ctx, *, call_id: str | None, inbound: bool) -> str: ...
    def webhook_ok(self, ctx, *, call_id: str | None, token: str | None) -> bool: ...  # sig/query-token check

    # --- WebSocket side
    def parse_frame(self, raw: str) -> StreamEvent | None: ...          # None = ignore (e.g. playedStream)
    def play_frame(self, ulaw: bytes, *, stream_id: str | None) -> str: ...        # JSON text to send
    def clear_frame(self, *, stream_id: str | None) -> str | None: ...
```

- `ctx.telephony` is built in `context.py` from `TELEPHONY_PROVIDER` (`browser` → `None`).
- `calls.place_call` replaces the hard-coded `if transport == "plivo"` with `ctx.telephony.place_call(...)`; the `calls.transport` column already holds any string (`"vobiz"` fits).
- **Plivo adapter**: the existing code moved verbatim (same URLs, basic auth, `stream_sig`, XML, `playAudio` without `streamId`). `app/agent/plivo.py` stays as a thin re-export so existing imports keep working. Routes under `/api/telephony/plivo/*` unchanged.
- **Vobiz adapter**: endpoints above; routes `POST /api/telephony/vobiz/answer`, `POST /api/telephony/vobiz/hangup`, `WS /api/telephony/vobiz/stream/{ref}`.
  - `answer`: `Direction=outbound` → `call_id` from the query → AI-call XML (same flow as Plivo). `Direction=inbound` → helpline XML; the stream URL carries a per-call HMAC over `CallUUID`.
  - `hangup`: ends the `calls` row if one exists.
- **Generic bridge** `app/telephony/bridge.py` (Track A): the current `PlivoBridge` loop (VAD → Sarvam STT → `agent_calls.say` → TTS) generalised to use `provider.parse_frame / play_frame`, plus a "keypad" mode that feeds `dtmf` events to a `HelplineSession` and **drops every `media` frame** until hand-off (so nothing is decoded, buffered or sent to STT before key 9).
- `config.py` (Track A): `telephony_provider: Literal["browser","plivo","vobiz"]`; `vobiz_auth_id`, `vobiz_auth_token`, `vobiz_number`; prod/validator requires all three when `vobiz`. `.env.example` gets `VOBIZ_AUTH_ID=`, `VOBIZ_AUTH_TOKEN=`, `VOBIZ_NUMBER=` (empty) and the `TELEPHONY_PROVIDER=browser | plivo | vobiz` comment.

## 2. Helpline

### 2.1 Interface Track B codes against (stubs; `app/helpline/ports.py`)

```python
@dataclass(frozen=True)
class Say:    key: str; vars: dict    # prompt key + values; text rendered per language
@dataclass(frozen=True)
class Hangup: reason: str
@dataclass(frozen=True)
class HandOff: call_id: str           # key 9: bridge switches to the STT/Lyzr loop on this call row

Out = Say | Hangup | HandOff

class HelplineSession:
    mode: Literal["keypad", "ai"]
    def __init__(self, ctx, *, from_phone: str, call_ref: str, now: Callable[[], datetime]): ...
    def on_start(self) -> list[Out]: ...
    def on_digit(self, digit: str) -> list[Out]: ...
    def on_idle(self) -> list[Out]:      ...    # called by the bridge once per second; the machine decides if a timeout passed
    def on_hangup(self) -> None: ...
```

Track B calls Track C only through these (stubs also committed in Phase 1 step 0):

```python
# app/services/pin.py  (Track C)
def pin_state(ctx, karigar_id) -> Literal["unset", "set", "locked"]: ...
def locked_until(ctx, karigar_id) -> datetime | None: ...
def redeem_setup_code(ctx, karigar_id, code: str, *, call_id: str) -> bool: ...   # counts a wrong try
def set_pin(ctx, karigar_id, pin: str) -> None: ...
def check_pin(ctx, karigar_id, pin: str, *, call_id: str) -> Literal["ok", "wrong", "locked"]: ...
    # on the 3rd wrong try: sets locked_until = now+15 min and writes helpline_lockout
def record_signin(ctx, karigar_id, *, call_id: str, first_time: bool) -> None: ...  # event, channel="keypad"

# app/services/jobs.py  (Track C adds one command; reuses karigar_confirm)
def karigar_mark_ready(ctx, *, job_id, karigar_id, channel="keypad") -> Outcome: ...
```

### 2.2 State machine

Digits are collected per state: fixed length auto-submits (PIN 4, setup code 6); job number needs `#` (max 4 digits). `*` clears the current entry. Timer: 10 s without a key → re-prompt; 2 re-prompts then goodbye + hang up.

```
START ──caller ID unknown/erased──────────────▶ UNKNOWN: say unknown_caller → HANGUP
START ──locked_until > now────────────────────▶ LOCKED:  say locked → HANGUP
START ──known, pin unset──────────────────────▶ SETUP_CODE (6 digits)
START ──known, pin set────────────────────────▶ ENTER_PIN  (4 digits)

SETUP_CODE ──valid code──▶ NEW_PIN (4) ──▶ REPEAT_PIN (4) ──match──▶ set_pin, signin(first_time) ──▶ MENU
SETUP_CODE ──wrong/expired code──▶ counts toward the same 3-try lockout (3rd → LOCKED + lockout event)
REPEAT_PIN ──mismatch──▶ NEW_PIN (max 3 loops, then HANGUP)

ENTER_PIN ──ok──▶ signin ──▶ MENU
ENTER_PIN ──wrong (1st/2nd)──▶ say wrong_pin(n left) → ENTER_PIN
ENTER_PIN ──wrong (3rd)──▶ lockout event (15 min) → say locked → HANGUP

MENU (say menu)
  1 ──▶ READ_JOBS  : say each open job (item, weight, due date) → MENU
  2 ──▶ READ_DUES  : say total owed (+ per job) → MENU
  3 ──▶ PICK_JOB(ready) ─job_no #─▶ READBACK(ready) ─1─▶ karigar_marked_ready event ─▶ say done → MENU
                                                      └2─▶ say cancelled → MENU
  4 ──▶ PICK_JOB(parchi) ─job_no #─▶ READBACK(parchi) ─1─▶ karigar_confirmed (channel="keypad") ─▶ say done → MENU
                                                       └2─▶ say cancelled → MENU
  9 ──▶ HANDOFF: create the call row (start_inbound, already authenticated) → HandOff(call_id); mode="ai"
  0 ──▶ repeat MENU
  other key / bad job number ──▶ say invalid → MENU (3 invalid in a row → HANGUP)
Any state: hang-up ──▶ on_hangup(): nothing is written for a half-finished action.
```

- **Job pick rules.** Ready: job open, status `confirmed`, not already marked since the last issue. Parchi: `awaiting_confirmation` (status `issued`). No eligible job → say so → MENU.
- **Confirm is bound to the version read out.** READBACK stores `version_seq`; a top-up or correction between read-back and "1" gives `stale_version`, so we say "the parchi changed, please hear it again" instead of confirming something he did not hear.
- **Languages:** `karigar.language` (`hi`, `en`; any other value falls back to `hi`, as `_facts` does).
- **Prompts** (`app/helpline/prompts.py`): one catalogue `{lang: {key: template}}`. Audio is 8 kHz µ-law cached on disk by `sha256(lang|text)` in `backend/data/prompts/`. Static prompts are pre-generated by `python -m app.cli helpline-prompts` (calls Sarvam; **run only with your approval**); dynamic ones (job lines, amounts) are generated on first use and cached. If Sarvam fails, the bridge uses `provider.speak_text` (Vobiz REST Speak); if that is unavailable too, it logs and hangs up politely.
- **Writes:** every action goes through `append_event` with `channel="keypad"` and `actor` per §4. Reads write nothing (menu browsing is not ledgered; only sign-in, lockout and the two job actions are).
- **Hand-off (key 9):** `agent_calls.start_inbound(ctx, from_phone=…, transport="vobiz")` creates the call row and runs the existing opening line. From then the bridge runs the STT → `LyzrPolicy` → TTS loop on that row. The caller was authenticated by PIN; digits are ignored after hand-off. Nothing from the keypad phase (digits) is in the row's transcript or state.

## 3. PIN lifecycle and schema (Track C)

### 3.1 PIN and setup codes

- PIN: 4 digits. `hashlib.scrypt(pin.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)` with a per-karigar `secrets.token_bytes(16)` salt (same parameters as `core/security.py:34`). Compared with `hmac.compare_digest`.
- Setup code: 6 digits from `secrets.randbelow(10**6)`, zero-padded. Stored as `HMAC-SHA256(SECRET_KEY, karigar_id + ":" + code)` so a leaked table is not a 10^6 lookup. One live code per karigar (issuing a new one voids older unused codes). Expires after **24 h** (my call). Single use (`used_at`).
- Lockout: `failed_pin_attempts` counts wrong PINs and wrong setup codes together. The third wrong try sets `locked_until = now + 15 min`, writes `helpline_lockout`, and resets the counter. A right PIN resets it. During a lock, the call says "try again later" and hangs up before asking for anything.
- **Never** logged, evented, transcribed, sent to Lyzr/STT or returned by any endpoint (the setup code is returned **once**, to the owner, at issue time).

### 3.2 Schema (allowed list only)

```
karigars:  + pin_hash            String(64)   NULL
           + pin_salt            String(32)   NULL     (hex)
           + pin_set_at          String(32)   NULL
           + failed_pin_attempts Integer      NOT NULL DEFAULT 0
           + locked_until        String(32)   NULL
pin_setup_codes:  code_hash String(64) PRIMARY KEY, karigar_id String(40) FK karigars.id NOT NULL,
                  expires_at String(32) NOT NULL, used_at String(32) NULL
```

### 3.3 Existing databases (needs your "go")
`create_all` does not add columns to an existing `karigars` table, so a dev DB made before this branch would fail. Plan: an idempotent additive step in `init_db`: inspect `karigars`, `ALTER TABLE ADD COLUMN` for any of the five that is missing (SQLite and Postgres), nothing else. `print-sql` (Supabase) picks the new columns up from the metadata. This is the "expand" half of expand/contract; no destructive change.

### 3.4 Owner endpoints (backend only; Rohan builds the screen). All behind `owner_shop`, scoped to the shop's own karigar.

| Endpoint | Does |
|---|---|
| `POST /api/karigars/{id}/pin-setup-code` | Issue a one-time 6-digit code. Returns `{"code":"123456","expires_at":"…"}` **once**. A karigar who already has a PIN keeps it until the code is redeemed. |
| `POST /api/karigars/{id}/pin-reset` | Clear the PIN and lock, void old codes, issue a fresh code. Returns the same shape. |
| `GET /api/karigars/{id}` (existing summary) | Adds `pin_set: bool` and `pin_locked: bool` (never the hash). |

## 4. Events (the only four allowed)

| Type | Scope | Actor | Payload (no PIN, code, name or number) | Reducer effect |
|---|---|---|---|---|
| `helpline_signin` | karigar (job_id NULL) | karigar | `{"call_id", "first_time": bool}` | none |
| `helpline_lockout` | karigar (job_id NULL) | system | `{"call_id", "until": iso}` | none |
| `karigar_marked_ready` | job | karigar | `{"call_id", "version_seq"}` | appends `{seq, at, channel}` to `ready_marks` (new key via `setdefault`, so old rows still load). Status, weights and money untouched. |
| `karigar_confirmed` | job (existing) | karigar | existing (`version_seq`) | existing; channel is `"keypad"` |

- Added to `EventType` and `ALLOWED_ACTORS` (`domain/job.py:61`). Karigar-level events are handled by a new early branch in `apply_event` (`job_id` must be `None`; payload keys are checked against a fixed allow-list; state returns unchanged).
- Karigar-level events live in the hash chain and show on the ledger/verify; **they do not appear on a job timeline** because they belong to no job. Job-level actions (`karigar_marked_ready`, `karigar_confirmed`) do. (This corrects the "every action appears on the job timeline" wording for sign-in and lockout; tell me if you want them on a timeline anyway.)
- `karigar_mark_ready` also queues one WhatsApp line to the owner (new i18n key `ready`, hi/en, in the style of `callback`). In tests the WhatsApp provider is the simulator.
- PIN setup/reset by the owner is a DB change only, **not** an event (no allowed type fits; see question 3).

## 5. File ownership

| Track | Owns (may create/edit) | Must not touch |
|---|---|---|
| **A: telephony** | `app/telephony/{__init__,base,plivo,vobiz,bridge}.py`; `app/agent/plivo.py` (shim); `app/api/channels.py` (Plivo section + new Vobiz routes); `app/config.py`; `app/context.py`; `app/agent/calls.py` (`place_call` seam only); `backend/.env.example`; `tests/telephony/*`; fixtures `tests/fixtures/vobiz/*.json` | helpline, pin, db, reducer |
| **B: helpline** | `app/helpline/{__init__,ports,machine,prompts,service}.py`; the new `helpline_prompts` command in `app/cli.py`; `tests/helpline/*` | telephony, db, reducer, jobs |
| **C: auth and data** | `app/db.py` (columns, table, additive init step); `app/services/pin.py`; `app/domain/job.py` (events, allow-list, karigar-level branch, `ready_marks`); `app/services/store.py` (`record_karigar_event`); `app/services/jobs.py` (`karigar_mark_ready`); `app/services/views.py` (`pin_set`, `pin_locked`); `app/api/owner.py` (2 endpoints); `app/i18n.py` (`ready`); `app/services/directory.py` (erasure also clears PIN fields); `tests/auth/*` | telephony, helpline |

**Phase 1 step 0 (lead, before the worktrees fork):** commit `PLAN.md`, `app/telephony/base.py` and `app/helpline/ports.py` (signatures raising `NotImplementedError`) plus the `app/services/pin.py` stub, so each track can import them.
**Merge points (lead, Phase 2):** `app/agent/calls.py` (A's seam + B's `start_inbound` use), `app/api/channels.py` (A routes call B's `HelplineSession`), `app/cli.py` (B only).

## 6. Test list

**Track A (telephony)**, fixtures under `tests/fixtures/vobiz/` (recorded-shape payloads built from the doc examples):
1. Plivo characterization: `answer_xml`, `start_outbound` request shape (URL, basic auth, JSON body) and `PlivoBridge` frames are identical before/after the refactor (written first, against the old code).
2. Vobiz `place_call`: URL, `X-Auth-ID/Token` headers, body; maps `request_uuid`; 4xx/402/429 → `CallRefused("provider_failed")`; no secret in the exception text.
3. Vobiz `answer_xml`: outbound vs inbound XML; `keepCallAlive`; WS URL escaped; per-call HMAC present.
4. `webhook_ok`: wrong/missing `k` token rejected; correct accepted.
5. `parse_frame`: `start` (callId, streamId, mediaFormat), `media`, `dtmf` (0-9,*,#), `playedStream` ignored, malformed JSON ignored; WS close → `closed`.
6. `play_frame` includes `streamId` and raw µ-law; `clear_frame`.
7. Provider selection by env var; `vobiz` without credentials fails settings validation; `plivo` unchanged.
8. Bridge, AI mode: audio → STT → say → TTS using a fake provider and the fake Sarvam client; bridge in keypad mode never calls STT and never decodes `media`.

**Track B (helpline)**, driven by a fake clock and fake backend:
9. Unknown caller → `unknown_caller` → hangup; erased karigar same.
10. Locked karigar → `locked` → hangup, no PIN prompt.
11. Wrong PIN ×3 → lockout out-action; right PIN resets; wrong ×2 then right → menu.
12. Setup: code → new PIN → repeat (mismatch loops, max 3) → signin(first_time) → menu; bad code counts toward lockout.
13. Menu keys 1, 2, 0, invalid key, 3 invalid → hangup.
14. Key 3 and 4: job pick with `#`, not found, not eligible, read-back, `1` confirms, `2` cancels, `*` clears; stale version → "changed, hear again".
15. Key 9 → `HandOff`, mode `ai`; digits ignored afterwards.
16. Timeouts: no input → re-prompt ×2 → hangup; timer resets after each key.
17. Hang-up at every state writes nothing for a half-done action.
18. Hindi and English prompts exist for every key (completeness test, like the web i18n test); numbers read with `spoken_weight/spoken_rupees`; unknown language falls back to Hindi.
19. Prompt cache: second request for a line does not call TTS; TTS failure → text fallback path called; both failing → polite hangup.

**Track C (auth and data)**:
20. scrypt hash verifies; different salt per karigar; wrong PIN rejected; constant-time compare used.
21. Setup code: single use, expires, new code voids the old, stored hashed (raw code not in DB).
22. Lockout: 3rd wrong sets `locked_until` and writes exactly one `helpline_lockout`; locked check; unlocks after 15 min on the fake clock; counter reset on success.
23. Owner endpoints: need login; other shop's karigar → 404; code returned once; reset clears PIN and lock; erasure clears PIN fields.
24. Reducer: new types in `ALLOWED_ACTORS` with exactly the actors in §4; `agent`/`owner` cannot write them; `karigar_marked_ready` leaves `issues`, `returns`, `loss`, `settlement`, `payments`, `status` byte-identical (deep compare); payload with a stray key rejected; karigar-level event with a `job_id` rejected.
25. Additive schema step: idempotent; works on a DB created by `39308c0` (create old table, run `init_db`, columns appear, rows kept).

**Integration (lead, Phase 2)** with fixtures, no network:
26. Full simulated call: unknown number → hang-up; known number: wrong ×3 → lockout; correct PIN → 1, 2, 3 + confirm, 4 + confirm, 9 hand-off; each makes the right events; `ledger.verify(ctx, shop)["ok"]` is true; events carry `channel="keypad"`; `rebuild_job_state` matches the stored job row.
27. **Secrets grep test**: run test 26 at DEBUG with `caplog` and a capturing `httpx` mock transport; assert neither the PIN nor the setup code string appears in log records, any `events.payload`, `calls.transcript/state/outcome`, `messages.body`, or any outbound request body (Sarvam, Lyzr, Vobiz). Plus a source check that no `log.*` line in `app/helpline`, `app/services/pin.py` or the bridge formats a digit or a PIN.
28. Existing suites: 220 backend, 17 web unit, 12 e2e still pass; `ruff` and `eslint` clean.

## 7. Done-when checklist (from your brief) and how it is proven

| Requirement | Proof |
|---|---|
| Existing 220/17/12 + new tests pass; ruff, eslint clean | test 28 |
| `plivo` behaves as before; `vobiz` routes the same flows | tests 1, 7, 8 |
| Simulated call walk + Verify passes | test 26 |
| PIN and setup code never in logs, events, transcripts, outbound requests | test 27 |

## 8. Risks and decisions I need from you

**Decisions (my default in bold):**
1. **Webhook auth:** URL query token derived from `SECRET_KEY` (Vobiz docs show no signature). OK, or do you have a Vobiz doc/contact on signing?
2. **Pepper:** the PIN has only 10,000 values, so an offline brute-force of a leaked table takes seconds even with scrypt. **Mix `SECRET_KEY` into the hash (a server-side pepper)**; downside: rotating `SECRET_KEY` invalidates every PIN. Or, as you wrote it, scrypt + per-karigar salt only.
3. **Owner PIN setup/reset is not ledgered** (no allowed event type). OK, or approve a fifth type (`pin_reset`)?
4. **Additive column step in `init_db`** (§3.3): OK to include?
5. Setup code lifetime **24 h**; lockout counter shared between PIN and setup-code tries; prompts regenerated on demand and cached.

**Known risks (not fixable in this scope):**
- Anyone who spoofs a karigar's caller ID can lock them out for 15 minutes by guessing wrong 3 times (caller ID is the only identifier; the spec has no second factor before the PIN).
- In-band DTMF phones will not work (§0.2 item 3).
- Vobiz's Plivo-style parity for `Speak` while streaming is untested (§0.2 item 2).
- Lyzr/Sarvam/Vobiz have never been exercised live in this repo; Phase 3 is where that shows.
- Phone-call latency: the AI mode (key 9) adds STT + Lyzr + TTS per turn; the keypad path adds none.

## 9. Phase gates

- **Phase 0 (now):** this file, committed on the branch. **STOP: waiting for your "go" and answers to §8.**
- **Phase 1:** lead commits the stubs; three worktrees (A, B, C) in parallel, TDD (test first, then code), each commits locally on its own branch.
- **Phase 2:** merge A + B + C into `sai/vobiz-helpline`, run every suite, `/ponytail-review` on the full diff, fix, write `HANDOFF.md`.
- **Phase 3:** **STOP.** Ask before any live call; with approval, one outbound + one inbound to the number you give, credentials from env vars only.
