# Submission package (P0-6)

Prototype due 13 Dec (team notes; the site still says "to be announced", so confirm on HackCulture). Finale 27 Dec,
Bangalore Palace. Owners: Rohan (README, deck), Saisiddi (call recording, deploy).

## Product video, 2 to 3 minutes (record on the deployed demo)
Record the real flow, not the intro animation. Screen-record the owner's laptop and film the phone in hand.

| Time | Shot | What must be visible |
|---|---|---|
| 0:00 | Owner at the counter speaks the job ("Ramesh ko 62.4 gram 22 carat haar diya, 8% wastage, 5 tareekh tak") | The form fills; the read-back plays; Issue |
| 0:25 | The karigar's phone gets the parchi on WhatsApp and taps Confirm | The owner's screen turns green without a refresh |
| 0:45 | Demo clock jumps to the day before; the phone rings | Language menu, "1" for yes, PIN `2468#`, then the agent speaks |
| 1:05 | Karigar: "do din aur lagenge" | The date request appears on the owner's screen during the call; the owner approves |
| 1:30 | The return: piece 52.310, scrap 2.940, dust 0.538 | Loss 1.620 g over the agreed wastage, ₹19,947, the rate and its source |
| 1:50 | Both approve the settlement; the owner pays by UPI | The UPI app opens with the amount; "I paid by UPI: record it"; the receipt code reaches the karigar |
| 2:10 | Agent desk on Today | Plan, Done, Needs you, Recovered |
| 2:25 | Insider edits one weight; Verify | The break, against the receipt code on the karigar's phone |
| 2:40 | Ramesh's own page | Both jewellers, his dues, and the work record a lender can check |

Keep the Sarvam voice off for the take if characters are short; the browser's own voice works.

## Deck order
1. What we heard in the field (quotes, the median numbers). See [FIELD_RESEARCH_KIT.md](FIELD_RESEARCH_KIT.md).
2. Brief 2.2 in one line, and who lives with it (jeweller, karigar, customer with a date, refiner).
3. The demo (or the video, if the stage network is bad).
4. Safety: "the AI prepares, people approve"; the numbers it speaks must come from the record; the record is
   tamper-evident and the karigar holds receipt codes.
5. Business model: free for karigars; a monthly fee per jeweller (price from the field, not a guess); later, with
   the karigar's consent, a fee from lenders who use verified records; assisted sign-up as paid work for JanAI Café
   operators.
6. Scale: other trades that work on issued material (tailoring, embroidery, bangle work), other states' languages.

## README for judges
Done on this branch: current test counts, the browser phone and keypad PIN, four languages, the demo logins, what
is live-tested and what is not. Add the public link and two screenshots once the deploy is up.

## Before you submit
- [ ] Public link works on a phone over mobile data (see `deploy/README.md`, step 7).
- [ ] Native check done for Kannada at least (`REVIEW_TRANSLATIONS.md`).
- [ ] Field slide has real quotes with permission.
- [ ] Video uploaded and linked from the README.
- [ ] Every API key is only in `/etc/hgh/backend.env` on the server and `backend/.env` on one laptop.
