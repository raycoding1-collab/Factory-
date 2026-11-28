"""Render budget: time 3 representative frames, project wall-clock + disk for the full render.

python tools/budget.py [--segs s01a,s03b,s06a] [--jobs 4]
Writes out/budget.json and prints the projection (used for the PROGRESS.md decision).
"""
import argparse
import glob
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
BL = os.path.join(ROOT, "tools", "blender", "blender")

from anim.spec import S  # noqa: E402
from shots.common import seg_fps, seg_frames  # noqa: E402


def all_segments(profile):
    out = []
    for sh in S()["shots"]:
        for sg in sh["segments"]:
            out.append((f"s{sh['id']:02d}{sg['name']}", sg, seg_frames(sg, profile), seg_fps(sg, profile)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="review")
    ap.add_argument("--segs", default="s01a,s03b,s06a")
    ap.add_argument("--threads", type=int, default=0)
    a = ap.parse_args()
    times = {}
    sizes = []
    for tag in a.segs.split(","):
        shot, seg = int(tag[1:3]), tag[3:]
        blend = os.path.join(ROOT, "cache", "blend", f"{tag}_{a.profile}.blend")
        if not os.path.exists(blend):
            subprocess.run([BL, "-b", "-P", os.path.join(ROOT, "shots", "run_segment.py"), "--", "--shot", str(shot), "--seg", seg,
                            "--profile", a.profile], check=True, capture_output=True)
        meta = json.load(open(os.path.join(ROOT, "out", "segments", f"{tag}_{a.profile}.json")))["info"]
        f = meta["frames"] // 2
        out = os.path.join(ROOT, "cache", "budget", tag)
        for x in glob.glob(os.path.join(out, "*.png")):
            os.remove(x)
        t = time.time()
        p = subprocess.run([BL, "-b", blend, "-P", os.path.join(ROOT, "render", "render.py"), "--", "--start", str(f), "--end", str(f),
                            "--out", out, "--threads", str(a.threads or os.cpu_count())], capture_output=True, text=True)
        wall = time.time() - t
        fr = [l for l in p.stdout.splitlines() if l.startswith("FRAME")]
        times[tag] = {"render_s": float(fr[-1].split()[2][:-1]) if fr else None, "wall_s": wall}
        for x in glob.glob(os.path.join(out, "*.png")):
            sizes.append(os.path.getsize(x))
        print(tag, times[tag], flush=True)
    per = sum(v["wall_s"] for v in times.values()) / len(times)
    segs = all_segments(a.profile)
    n = sum(s[2] for s in segs)
    hours = n * per / 3600.0
    png = (sum(sizes) / len(sizes)) if sizes else 0
    rep = {"per_frame_s_single_process_all_cores": per, "frames": n, "projected_hours": hours,
           "png_mb_per_frame": png / 1e6, "disk_gb_frames": n * png / 1e9, "samples": times,
           "segments": [(t, f, fps) for t, _, f, fps in segs]}
    os.makedirs(os.path.join(ROOT, "out"), exist_ok=True)
    json.dump(rep, open(os.path.join(ROOT, "out", "budget.json"), "w"), indent=1)
    print(f"frames {n}  per-frame {per:.1f} s  projected {hours:.1f} h  disk {rep['disk_gb_frames']:.1f} GB")


if __name__ == "__main__":
    main()
