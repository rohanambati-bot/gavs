# Demo runbook (3 minutes)

For the current five-minute submission, use [SUBMISSION_DEMO.md](SUBMISSION_DEMO.md)
and the [feature evidence](SUBMISSION_FEATURES.md). This older stage runbook uses
**browser calls and a WhatsApp simulator**, not handset delivery. Keep external
providers and the background scheduler off; do not execute carrier setup for it.

Same numbers everywhere: Ramesh, haar, 62.400 g, 22K, 8% wastage, due "5 tareekh", wedding two
days later. All data is simulated and labelled.

## Setup on stage

| Screen | What |
| --- | --- |
| Projector | Jeweller app (laptop), logged in as `shop_sharma` / `2026` |
| Team phone, on speaker | Ramesh's phone page: **Demo → Ramesh's phone** QR |
| Judge's phone | Scans the parchi QR on the job page |

Phones must reach the laptop. Either:

1. **Same Wi-Fi:** find the laptop's IP (e.g. `192.168.1.20`), then start the backend with
   `PUBLIC_WEB_URL=http://192.168.1.20:3000` so QR codes and WhatsApp links point there. The web
   dev server already listens on all interfaces.
2. **Tunnel (works on venue Wi-Fi that isolates clients):** `cloudflared tunnel --url
   http://localhost:3000`, then set `PUBLIC_WEB_URL` to the tunnel URL and restart the backend.

The judge never needs an app, WhatsApp or a login.

## The run

| Time | Do | Say |
| --- | --- | --- |
| 0:00 | Slide 1 | ₹61 lakh of gold a month on a paper slip; a 1% gap is ₹61,565 (5 g × ₹12,313). |
| 0:20 | **New job** → mic → "Ramesh ko 62.4 gram 22 carat haar diya, 8% wastage, 5 tareekh tak". Form fills; tap **Read it back**; add labour ₹25,000, tick the wedding; **Issue and send parchi**. | "He speaks the way he already talks at the counter." |
| 0:45 | Job page: QR on screen. Judge scans, taps **सही है**. The owner's seal row turns green live. Team phone shows the parchi on WhatsApp with its receipt code. | "You are Ramesh now. Two copies, and both sides agreed." |
| 1:10 | **Demo → Jump to 1 day before due**. Team phone rings → **Answer** → keypad: **2** (Hindi), **1** (it is him), PIN **2468#**. Ramesh: "हाँ जी" → "दो दिन और लगेंगे" → "हाँ सही है". Owner's Today shows the date change with the wedding-risk flag → **Approve**. | "The agent does the chasing; the owner only approves." |
| 1:55 | **Log return**: piece 52.310 (scale photo if Gemini is on), scrap 2.940, dust 0.538 → **Check the loss**: 1.620 g, ₹19,947, a polite question. **Approve and send**; judge taps **मंज़ूर है** on the parchi; **Record payment**. | "Found the same day, not at month-end. A question, not an accusation." |
| 2:25 | **Demo → Try to edit from the app** (refused) → **Insider edit** → **Ledger → Verify**: "Entry N (return_logged…) was changed… the karigar's receipt code was XXXX-XXXX." | "Nobody can quietly rewrite the record, not even us." |
| 2:45 | Closing slide; Ramesh's page → **Create a record link** QR | "Every gram accounted for. Every agreement remembered." |

If the mic fails, type the sentence (or **Demo → Create the slide 6 job**). If the call does not
ring, **Demo → Ring now**. Several judges can scan: the first confirm wins, the rest see "already
confirmed". **Demo → Reset demo data** between runs (clock returns to real time).

## Checklist (last two hours)

- [ ] Reset demo data; Verify passes on clean data
- [ ] `PUBLIC_WEB_URL` points at the address phones can reach; QR tested from a phone **not** on your Wi-Fi
- [ ] Team phone charged, page open, tapped once (browsers only play the ring after a tap)
- [ ] One full browser-only rehearsal; server awake (no carrier call)
- [ ] Today's gold rate entered with its source (Settings), or keep the 17 Nov IBJA label on slides
- [ ] Hotspot on; second laptop logged in; backup video on laptop and phone
- [ ] Who speaks, who drives
