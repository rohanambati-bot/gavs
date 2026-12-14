# Har Gram Hisab product films

Editable Remotion 4 compositions: `Impact` (70 seconds) and `Walkthrough` (300 seconds), both 1920×1080 at 30 fps, H.264/AAC, standard BT.709 `yuv420p`, with MP4 faststart. The walkthrough includes the requested personalization section. `scripts.json` is the supplied English narration, including the previously verified 704-test baseline. The page identifies that count as historical evidence.

## Reproduce

1. `npm ci` inside this directory. Dependencies are project-local and version locked.
2. Start a separate provider-free frontend/backend at 3100/8100, using the repository's browser-test configuration. The original 3000/8000 services must remain untouched.
3. From the repository root: `node video/product/capture.mjs`. It signs into the demo, creates a new isolated jury shop and records real browser actions. It never resets a shop. Use only the synthetic practice tenant and browser/simulator providers.
4. `python prepare-clips.py` extracts actual recorded actions. `public/capture/evidence.json` documents each captured state with bearer links redacted. Raw recordings and the private session JSON remain local, ignored intermediates; derived action clips are retained for editing.
5. If replacing narration: install `piper-tts` in an isolated Python environment, supply the licensed model path to `narrate.py`, then run `python build-timeline.py`.
6. `./render.sh` renders both H.264/AAC films through Remotion and publishes validated assets and metadata. Set `CHROMIUM_PATH` if Chromium lives elsewhere. `npm run dev -- --no-open --port=3200` opens the editable studio without affecting app ports.

## Editorial and evidence notes

The product footage shows real states from one disposable synthetic tenant: Telugu first selection; a later call that retains Telugu and requires the existing PIN; changing language; receipt confirmation; a requested deadline change that waits for owner approval before the final return; the 62.400 g issue/52.310 g piece/2.940 g scrap/0.538 g dust example; a rejected labour adjustment; a new shop-absorbs proposal approved by the worker; successful ledger and receipt verification.

Short actual recordings introduce the captured states, which are then held for legibility. Titles and subtitles sit outside the product frame. No product state or success message is fabricated. The assistant is the offline scripted fallback, and messages/calls are browser simulations. This does not establish that a live telephone carrier, WhatsApp provider or paid AI voice service was exercised.

Narration uses the local Piper en_US/mike/medium synthetic voice, an honest offline fallback with a US accent. It does not claim a professional Indian narrator. No Sarvam, ElevenLabs or other paid TTS call was made. The voice model's [model card](https://huggingface.co/rhasspy/piper-voices/blob/main/en/en_US/mike/medium/MODEL_CARD) identifies a CC0 training dataset; Piper software uses its own open-source license. Fonts are existing Fraunces/Hanken Grotesk application assets (SIL OFL).

Captions preserve the exact display script. Phrase timings are estimated within each synthesized paragraph rather than forced-aligned word timestamps. Captions are burned into both exports; VTT, SRT and text transcripts are also published. `public/*.json` stores the editable scene and caption timing data.

`soundtrack.py` adds original synthesized tones at low volume, reduces the
music during the objection, and marks the blocked state with a short cue.
The narration WAV and mixed track are both available for editing.

After publishing, run `node video/product/validate-media.mjs` from the repository root. It serves only these two files on a temporary local port, checks actual native Chromium playback, seeks into the dispute sequence, and saves playback evidence and frames.

The full 1080p walkthrough is accompanied by an optional 1280×720 H.264/AAC download (700 kbps video target, 96 kbps audio) when the primary exceeds 35 MB. It is never selected automatically. Final native Chromium playback evidence covers both primary films and this smaller export.
