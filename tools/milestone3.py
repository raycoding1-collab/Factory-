"""Milestone 3 lookdev: hero assembly cell stills at review quality + per-frame timings.

python tools/milestone3.py [--segs a,b,d,e] [--frac 0.5,0.5,0.5,0.45] [--samples N]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
BL = os.path.join(ROOT, "tools", "blender", "blender")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shot", type=int, default=6)
    ap.add_argument("--segs", default="a,b,d,e")
    ap.add_argument("--frac", default="0.55,0.5,0.5,0.45")
    ap.add_argument("--samples", type=int, default=0)
    ap.add_argument("--out", default=os.path.join(ROOT, "review", "m3"))
    ap.add_argument("--no-build", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    timings = {}
    for sg, fr in zip(a.segs.split(","), map(float, a.frac.split(","))):
        tag = f"s{a.shot:02d}{sg}"
        if not a.no_build:
            p = subprocess.run([BL, "-b", "-P", os.path.join(ROOT, "shots", "run_segment.py"), "--", "--shot", str(a.shot), "--seg", sg,
                                "--profile", "review"], capture_output=True, text=True)
            if "SAVED" not in p.stdout:
                print(p.stdout[-2000:], p.stderr[-2000:])
                sys.exit(1)
        meta = json.load(open(os.path.join(ROOT, "out", "segments", f"{tag}_review.json")))["info"]
        f = max(1, int(meta["frames"] * fr))
        tmp = os.path.join(ROOT, "cache", "m3", tag)
        if os.path.exists(tmp):
            shutil.rmtree(tmp)
        cmd = [BL, "-b", os.path.join(ROOT, "cache", "blend", f"{tag}_review.blend"), "-P", os.path.join(ROOT, "render", "render.py"),
               "--", "--start", str(f), "--end", str(f), "--out", tmp, "--threads", str(os.cpu_count())]
        if a.samples:
            cmd += ["--samples", str(a.samples)]
        t = time.time()
        p = subprocess.run(cmd, capture_output=True, text=True)
        dt = time.time() - t
        line = [l for l in p.stdout.splitlines() if l.startswith("FRAME")]
        timings[tag] = {"frame": f, "wall_s": round(dt, 1), "render_s": float(line[-1].split()[2][:-1]) if line else None}
        # committed review stills are 8-bit copies of the 16-bit render
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(tmp, f"f_{f:04d}.png"), "-pix_fmt", "rgb24",
                        os.path.join(a.out, f"m3_{tag}.png")], check=True)
        print(tag, timings[tag], flush=True)
    json.dump(timings, open(os.path.join(a.out, "timings.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
