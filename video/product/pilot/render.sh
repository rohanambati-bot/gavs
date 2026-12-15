#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ $# -ne 1 ]]; then
  printf '%s\n' 'Usage: pilot/render.sh PATH_TO_INDIC_TTS_ENGLISH_ONNX_DIRECTORY' >&2
  exit 2
fi

"${PILOT_PYTHON:-python}" pilot/audio.py "$1"
stage="$(mktemp out/pilot/.render-XXXXXX.mp4)"
clean="$(mktemp out/pilot/.review-XXXXXX.mp4)"
trap 'rm -f "$stage" "$clean"' EXIT
npx remotion render src/index.ts DisputePilot "$stage" \
  --props=out/pilot/props.json --browser-executable="${CHROMIUM_PATH:-/usr/bin/chromium}" \
  --concurrency=4 --codec=h264 --crf=17 --x264-preset=medium \
  --pixel-format=yuv420p --color-space=bt709 --muted --log=error

ffmpeg -nostdin -hide_banner -loglevel error -y \
  -i "$stage" -i public/audio/pilot/mix.wav -map 0:v:0 -map 1:a:0 \
  -c:v copy -c:a aac -b:a 192k -movflags +faststart "$clean"
mv "$clean" out/pilot/har-gram-hisab-pilot.mp4
