"""CI: render one job's frame ranges (tools/ci_plan.py) with all of the runner's cores.

python tools/ci_render.py --profile ci --jobs 60 --job 7
"""
import argparse
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tools.ci_plan import plan  # noqa: E402

BLENDER = os.path.join(ROOT, "tools", "blender", "blender")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="ci")
    ap.add_argument("--jobs", type=int, required=True)
    ap.add_argument("--job", type=int, required=True)
    a = ap.parse_args()
    ranges = plan(a.profile, a.jobs)[0][a.job]
    print("job", a.job, "ranges", ranges, flush=True)
    threads = os.cpu_count() or 4
    timing = []
    for tag, s, e in ranges:
        t = time.time()
        blend = os.path.join(ROOT, "cache", "blend", f"{tag}_{a.profile}.blend")
        out = os.path.join(ROOT, "frames", a.profile, tag)
        cmd = [BLENDER, "-b", blend, "-P", os.path.join(ROOT, "render", "render.py"), "--", "--start", str(s), "--end", str(e),
               "--out", out, "--threads", str(threads), "--profile", a.profile]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
        n = e - s + 1
        dt = time.time() - t
        print(f"{tag} {s}-{e}: {n} frames in {dt:.0f} s ({dt / n:.1f} s/frame)", flush=True)
        timing.append({"tag": tag, "first": s, "last": e, "seconds": round(dt, 1)})
    # per-range timings travel with the frames (frames/<profile>/_timing_<job>.json) to re-balance later runs
    os.makedirs(os.path.join(ROOT, "frames", a.profile), exist_ok=True)
    with open(os.path.join(ROOT, "frames", a.profile, f"_timing_{a.job:03d}.json"), "w") as f:
        json.dump(timing, f)
