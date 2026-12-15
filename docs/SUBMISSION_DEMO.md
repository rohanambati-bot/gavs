# Har Gram Hisab — five-minute submission demo

**Team Trident · Kalmadi Saisiddi and Rohan A · Problem 2.2**

**Before recording:** synthetic demo only; `TELEPHONY_PROVIDER=browser`,
`WHATSAPP_PROVIDER=simulator`, `SCHEDULER_ENABLED=false`, external keys blank.
Open owner and Ramesh browser-phone tabs. Sign in: `shop_sharma` / `2026`;
the synthetic workers' PIN is `2468#`. Reset once before starting; choose English
UI and Hindi call prompts. Preserve receipt `3DEF-33F7`. No installation, pairing,
real number, real transfer or provider activation is part of this demo.

| Time | Show | Say |
| --- | --- | --- |
| 0:00–0:30 | Ramesh's browser phone: WhatsApp simulator and keypad tabs. Keep simulation labels visible. | “A shared gold record should include the worker who cannot use a new app. We built a multilingual keypad workflow and a WhatsApp-style receipt flow. Today you are seeing browser calls and simulated messaging; physical-phone delivery still needs validation on the current integration.” |
| 0:30–1:10 | New job → **Or type it** → `Ramesh ko 62.4 gram 22 carat haar diya, 8% wastage, 5 tareekh tak` → **Fill the form**. Set labour ₹25,000; pause, review, then **Issue and send parchi**. | “Voice or typed instructions prepare a draft. Here I am using the typed fallback. Nothing is issued until I review and press Issue.” |
| 1:10–1:35 | Latest parchi in the simulator → **सही है**; owner changes to Confirmed. Open `/check?code=3DEF-33F7` briefly. | “The worker confirms or disputes his own receipt. The owner sees the confirmation. This fixed code verifies a seeded historical receipt; the new job has its own code.” |
| 1:35–2:15 | Calls tab → **Keypad helpline** → demo caller Ramesh → Dial. Hindi 2, identity 1, `2468#`; jobs 1, dues 2; hang up. If language is already saved, follow the saved-language prompt instead. | “The keypad path verifies identity before reading jobs and dues. A wrong PIN does not reveal job facts. The app stores a salted hash; three wrong attempts lock only the helpline for 15 minutes.” |
| 2:15–3:00 | Owner Demo → **Ring now** for the new job; Answer on Ramesh's browser phone and pass PIN. Select **दो दिन और लगेंगे**, then **हाँ सही है**. Owner job: show pending request and old date, then **Approve**. | “Reminder scheduling is built and tested, but the background scheduler is off. This is a manual browser rehearsal. The assistant proposes a date; the owner applies it. I could instead keep the old date.” |
| 3:00–4:00 | Owner logs return: piece **52.310 g**, scrap **2.940 g**, dust **0.538 g**, final return → **Check the loss**. Show **1.620 g / ₹19,947**. **Approve and send to karigar**; show Waiting. Worker parchi → **मंज़ूर है**; show Both sides approved. | “These are demo quantities, with a recorded example rate. The calculator finds excess loss; it never accuses or deducts automatically. Settlement needs both approvals on the same proposal. A worker dispute blocks that proposal until new terms are offered. This is not a rule that both must approve every kind of edit.” |
| 4:00–4:45 | Ledger → **Verify the log**, intact. Demo → **Try to edit from the app**, refused → **Insider edit**, explicitly demo-only → Ledger → Verify, identifies the break. | “Normal edits are refused. Corrections add history. This controlled corruption shows the hash check detecting an old entry being changed. We call it tamper-evident, not impossible to alter.” |
| 4:45–5:00 | Return to the worker record or show a final card with three phrases: Shared receipt · Human-approved settlement · Verifiable history. | “Har Gram Hisab: the worker has a record too. A checkable receipt, human approval of settlement, and a history that reveals changes. Try the guided tour to explore it yourself.” |

**Fallbacks:** if mic or browser speech is unavailable, use typed input/captions
and disclose it. A call-brain fallback is scripted, not a successful live model
test. If time is short, skip payment recording; never pretend money was sent.
Do not enable a carrier or real WhatsApp to rescue a recording. Do not lock
Ramesh out during this run; demonstrate lockout separately with a disposable worker.
Reset after the tamper beat so the next judge starts with an intact log.

Evidence, safe slide claims and the exact approval limits:
[SUBMISSION_FEATURES.md](SUBMISSION_FEATURES.md). Submission deadline must be
confirmed with the organisers; this guide intentionally makes no deadline claim.
