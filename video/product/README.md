# Har Gram Hisab documentary films

The English impact film runs 75 seconds. The walkthrough runs 300 seconds. Both use the selected Documentary B voice, original synthesized music and effects, and 30 fps Remotion compositions. The visible accounting scenario uses simulated data. The ledger, objection and approval screens are captures of the working application. Payment approval does not transfer money.

Both films show how rural artisans could use basic keypad phones (feature phones). The browser simulates the call. The access sequence starts at 00:18.4 in the impact film and 00:43.5 in the walkthrough. Both carry the same message, “A smartphone should never be a prerequisite for financial transparency.”

## Reproduce locally

1. Install the locked Node dependencies here and in `web` with `npm ci`. Install NumPy and ONNX Runtime in an isolated Python environment. FFmpeg, ffprobe and Chromium are required. See the [pilot notes](pilot/README.md) for the pinned model, attribution and license.
2. Set `INDIC_MODEL` to the downloaded model directory. Set `PILOT_PYTHON` to the Python interpreter and `CHROMIUM_PATH` to the Chromium executable if needed.
3. Run `bash render.sh`. It synthesizes the exact English scripts locally, records cue boundaries from model timing, mixes the score and renders both films sequentially. `out/doc/` contains the editable timelines, dialogue, music, Foley, mixes and review MP4s.
4. Inspect or edit the full timeline in Studio with `npx remotion studio src/index.ts --props=out/doc/impact-studio.json` and select **Documentary**. Substitute `walkthrough-studio.json` for the long film. The earlier Impact and Walkthrough compositions remain available for reference. For fast export, cut.py renders the moving portions at 30 fps and repeats the exact settled frame for each reading hold.
5. Run `python3 publish.py` after review. It validates the scripts against the recorded regression evidence, prepares posters, transcripts, captions and smaller 720p editions, checks Chromium playback and backs up prior assets before replacing the local web files. Rebuild the local web app to pick up new metadata. Nothing is uploaded.

## Capture sources

The source clips and stills are under `public/capture`. The numbered frames follow one synthetic necklace order. See `evidence.json` and `clips/manifest.json`. The chat shot uses `public/chat-safe.webp`, the redacted website capture. The new order form and dashboard views are matching practice illustrations captured via `node capture-details.mjs` on the local simulator at port 3000. They show an unissued draft and a demonstration dashboard. The older capture scripts are archival and unnecessary for rendering.

The narrated results are the 15 December 2026 acceptance run of 628 backend, 51 frontend and 53 browser tests. Communications are simulated. Browser phone calls use a scripted assistant in the offline environment. Automated transcription can misinterpret proper names, so the subtitle text preserves the approved spelling.
