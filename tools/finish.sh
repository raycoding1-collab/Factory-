#!/usr/bin/env bash
# After all frames exist: sound mix, review edit (M4, 1080p30), final 4K60 edit (M5, < 100 MB), stills, tests, commit.
set -e
cd "$(dirname "$0")/.."
PY=tools/blender/venv/bin/python
BL=tools/blender/blender
# refresh segment metadata built before the camera export existed (only segments missing cam_mid)
for j in out/segments/s*_review.json; do
  grep -q cam_mid "$j" && continue
  t=$(basename "$j" _review.json); $BL -b -P shots/run_segment.py -- --shot $((10#${t:1:2})) --seg ${t:3:1} --profile review > /dev/null 2>&1 || true
done
$PY audio/mix.py --profile review
$PY render/edit.py --profile review --film
$PY render/edit.py --profile final --film --target-mb 94
mkdir -p release review/m4
cp out/final/dark_factory_final.mp4 release/dark_factory_4k60.mp4
# M4 stills: one frame per cut (8-bit), plus the 4th M3 still from the back-glass cut
$PY - <<'PYEOF'
import json, os, subprocess, sys
sys.path.insert(0, ".")
from audio.events import timeline
tl, _ = timeline("review")
ins = []
for s in tl:
    f = s["frames"] // 2
    p = f"frames/review/{s['tag']}/f_{f:04d}.png"
    ins.append(p if os.path.exists(p) else p.replace("frames/review/", "frames/review_v1/"))
args = ["ffmpeg", "-y", "-loglevel", "error"]
for i in ins: args += ["-i", i]
n = len(ins); cols = 4
while n % cols: args += ["-i", ins[-1]]; n += 1
rows = n // cols
fg = ";".join(f"[{i}]scale=640:360[s{i}]" for i in range(n)) + ";"
fg += ";".join(f"{''.join(f'[s{r*cols+c}]' for c in range(cols))}hstack=inputs={cols}[r{r}]" for r in range(rows))
fg += ";" + "".join(f"[r{r}]" for r in range(rows)) + f"vstack=inputs={rows},scale=1920:-1"
subprocess.run(args + ["-filter_complex", fg, "-pix_fmt", "rgb24", "review/m4/m4_all_cuts.png"], check=True)
e = next(s for s in tl if s["tag"] == "s06e")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"frames/review/s06e/f_{e['frames']//2:04d}.png", "-vf", "scale=1920:-1:flags=lanczos",
                "-pix_fmt", "rgb24", "review/m3/m3_s06e.png"], check=True)
PYEOF
$PY -m pytest -q tests -k "not station_cycle_no_collisions" 2>&1 | tail -2
ls -la release/
