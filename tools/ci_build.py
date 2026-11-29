"""CI: build every segment of the film (scene .blend + timing/events JSON) for one profile, 4 at a time.

python tools/ci_build.py --profile ci
"""
import argparse
import concurrent.futures as cf
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from anim.spec import S  # noqa: E402

BLENDER = os.path.join(ROOT, "tools", "blender", "blender")


def build(shot, seg, profile):
    cmd = [BLENDER, "-b", "-P", os.path.join(ROOT, "shots", "run_segment.py"), "--", "--shot", str(shot), "--seg", seg, "--profile", profile]
    p = subprocess.run(cmd, capture_output=True, text=True)
    return f"s{shot:02d}{seg}", p.returncode, (p.stdout + p.stderr)[-1500:]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="ci")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    a = ap.parse_args()
    todo = [(sh["id"], sg["name"]) for sh in S()["shots"] for sg in sh["segments"]]
    bad = []
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for tag, rc, log in ex.map(lambda t: build(t[0], t[1], a.profile), todo):
            print(tag, "ok" if rc == 0 else "FAILED", flush=True)
            if rc != 0:
                print(log)
                bad.append(tag)
    sys.exit(1 if bad else 0)
