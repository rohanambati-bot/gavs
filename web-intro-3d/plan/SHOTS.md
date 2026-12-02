# Quick intro 3D remake: shots (Phase 1)

Canvas 1080x1080 (square); Sub variant = 4 sub-frames per frame (motion blur). No words in the scene (only the subtitles carry words).
Cast (original): JEWELLER (maroon cap, round glasses, cream shirt), KARIGAR (white cap, apron, blue shirt). Sets: workshop room, bench, counter, keypad phone, owner's laptop, AI orb, brick chain.
Beats follow docs/INTRO_SCRIPT.md Quick v4. Each beat's length = the longest language's audio (others padded). Audio timeline LAST (waits for listening verdicts).

| # | Beat | Shot | Status |
|---|------|------|--------|
| 1 | Gold goes on trust, nothing written | A: karigar at bench, gold bars + necklace, jeweller hands over | still done |
| 2 | Keypad phone, no app | B: big keypad phone, keys press, app/www icons crossed out | still done (crossed icons TODO) |
| 3 | They call, AI answers in their language | B2: AI orb with sound arcs beside phone | orb in B |
| 4 | Live proof: new date appears | C: jeweller's laptop, date card + green live dot | still done |
| 5 | A record nobody can quietly change | D: brick chain, one brick swapped, lock | TODO |
| 6 | Works on any phone | E: end card, phone + both characters | TODO |

Framing checks: face >= 0.35 of frame height from edges, subject inside the central 80 %, push-in 7 %/s, roll <= 1 deg. tools/framing_check.ts still targets 1080x1920: to adapt for square before Phase 2.
Look-dev stills: out/stills/look5A_f020.jpg, look7B_f020.jpg, look5C_f020.jpg; side by side with the current Quick: out/compare/side_A.jpg, side_B3.jpg, side_C.jpg.
Deadline 4 Dec 2026 23:59; fallback = current Quick videos.
