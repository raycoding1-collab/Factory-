#!/usr/bin/env bash
# One bounded render window (foreground, < 10 min): run the resumable queue for N seconds, then stop it and its
# Blender workers cleanly and drop any frame that was cut off mid-write. Repeat until it prints QUEUE EMPTY.
#   tools/render_window.sh [seconds=570]
cd "$(dirname "$0")/.."
PY=tools/blender/venv/bin/python
timeout "${1:-570}" $PY tools/render_queue.py >> out/render_queue.log 2>&1
pkill -f render/render.py; while pgrep -f render/render.py > /dev/null; do pkill -9 -f render/render.py; done
$PY - <<'EOF'
import glob, os
from PIL import Image
for p in sorted(glob.glob("frames/review/*/*.png"), key=os.path.getmtime)[-12:]:
    try:
        Image.open(p).load()
    except Exception:
        os.remove(p); print("removed truncated", p)
EOF
grep -q "QUEUE EMPTY" <(tail -1 out/render_queue.log) && echo "QUEUE EMPTY"
n=0; for d in frames/review/*/; do n=$((n + $(ls "$d" | wc -l))); done
echo "$(date -u +%H:%M) frames=$n $(tail -1 out/render_progress.log | cut -c12-)"
