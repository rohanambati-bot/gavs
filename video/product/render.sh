#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python build-timeline.py
python soundtrack.py
mkdir -p ../../web/public/jury-media
for film in Impact Walkthrough; do
  slug=$(printf '%s' "$film" | tr '[:upper:]' '[:lower:]')
  npx remotion render src/index.ts "$film" "../../web/public/jury-media/$slug-en.mp4" \
    --browser-executable="${CHROMIUM_PATH:-/usr/bin/chromium}" --concurrency=4 \
    --codec=h264 --audio-codec=aac --audio-bitrate=192k --crf=20 --x264-preset=veryfast
 done
python publish.py
