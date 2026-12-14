#!/usr/bin/env bash
# Render only to ignored local files. Publishing requires a separate validation pass.
set -euo pipefail
cd "$(dirname "$0")"
: "${INDIC_MODEL:?Set INDIC_MODEL to the local Indic Tiny TTS Indian English directory}"
python_bin="${PILOT_PYTHON:-python3}"
"$python_bin" documentary.py "$INDIC_MODEL"
"$python_bin" doc-score.py
for film in impact walkthrough; do
  "$python_bin" cut.py "$film"
done
echo 'Review out/doc/*.mp4 before running python3 publish.py'
