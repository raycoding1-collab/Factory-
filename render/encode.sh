#!/usr/bin/env bash
# Encode the film: sound mix, then edit (all segments + HUD + end card) into one H.264 MP4.
# Usage: render/encode.sh [profile]   (default: final)
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
PROFILE="${1:-final}"
PY="$HERE/tools/blender/venv/bin/python"
"$PY" "$HERE/audio/mix.py" --profile "$PROFILE"
"$PY" "$HERE/render/edit.py" --profile "$PROFILE" --film
ls -la "$HERE/out/$PROFILE/dark_factory_$PROFILE.mp4"
