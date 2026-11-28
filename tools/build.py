"""One command to rebuild and render from nothing.

  python tools/build.py --profile review --shot 6            # build + render all segments of shot 6
  python tools/build.py --profile review --all               # every shot
  python tools/build.py --profile draft --shot 3 --seg b --build-only
  python tools/build.py --profile final --all --edit         # render, then audio + edit + encode

Blender is driven headless via tools/blender/blender (installed by tools/install_blender.sh).
"""
import argparse
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
BLENDER = os.path.join(ROOT, "tools", "blender", "blender")
PY = os.path.join(ROOT, "tools", "blender", "venv", "bin", "python")


def ensure_blender():
    if not os.path.exists(BLENDER):
        subprocess.run(["bash", os.path.join(ROOT, "tools", "install_blender.sh")], check=True)


def segs_for(shot):
    from shots.common import segments
    return [s["name"] for s in segments(shot)]


def build_segment(shot, seg, profile):
    t = time.time()
    p = subprocess.run([BLENDER, "-b", "-P", os.path.join(ROOT, "shots", "run_segment.py"), "--", "--shot", str(shot), "--seg", seg,
                        "--profile", profile], capture_output=True, text=True)
    ok = p.returncode == 0 and "SAVED" in p.stdout
    print(f"build s{shot:02d}{seg} [{profile}] {'OK' if ok else 'FAILED'} in {time.time() - t:.0f}s", flush=True)
    if not ok:
        print(p.stdout[-3000:], p.stderr[-3000:])
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="review", choices=["draft", "review", "final"])
    ap.add_argument("--shot", type=int, action="append")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--seg", default="")
    ap.add_argument("--build-only", action="store_true")
    ap.add_argument("--render-only", action="store_true")
    ap.add_argument("--edit", action="store_true")
    ap.add_argument("--chunks", type=int, default=20)
    ap.add_argument("--jobs", type=int, default=0)
    ap.add_argument("--samples", type=int, default=0)
    a = ap.parse_args()
    ensure_blender()
    from anim.spec import S
    shots = [s["id"] for s in S()["shots"]] if a.all else (a.shot or [])
    tags = []
    for sh in shots:
        for sg in segs_for(sh):
            if a.seg and sg not in a.seg.split(","):
                continue
            tag = f"s{sh:02d}{sg}"
            if not a.render_only:
                if not build_segment(sh, sg, a.profile):
                    sys.exit(1)
            tags.append(tag)
    if not a.build_only and tags:
        cmd = [PY, os.path.join(ROOT, "render", "parallel.py"), "--profile", a.profile, "--segments", ",".join(tags),
               "--chunks", str(a.chunks)]
        if a.jobs:
            cmd += ["--jobs", str(a.jobs)]
        if a.samples:
            cmd += ["--samples", str(a.samples)]
        subprocess.run(cmd, check=True)
        subprocess.run([PY, os.path.join(ROOT, "render", "edit.py"), "--profile", a.profile, "--segments", ",".join(tags),
                        "--preview"], check=True)
    if a.edit:
        subprocess.run([PY, os.path.join(ROOT, "audio", "mix.py"), "--profile", a.profile], check=True)
        subprocess.run([PY, os.path.join(ROOT, "render", "edit.py"), "--profile", a.profile, "--film"], check=True)


if __name__ == "__main__":
    main()
