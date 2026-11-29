"""Overnight render queue: renders the segments listed in tools/render_queue.txt ("tag w|m" per line,
w = wide samples, m = macro samples from the spec profile), in order, re-reading the file after each
segment so fixed cuts can be appended while it runs. Resumable (parallel.py skips finished frames).

python tools/render_queue.py [--profile review]
"""
import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from anim.spec import S  # noqa: E402

Q = os.path.join(ROOT, "tools", "render_queue.txt")


def done(tag, profile):
    meta = json.load(open(os.path.join(ROOT, "out", "segments", f"{tag}_{profile}.json")))
    n = meta["info"]["frames"]
    d = os.path.join(ROOT, "frames", profile, tag)
    have = len([f for f in os.listdir(d) if os.path.getsize(os.path.join(d, f)) > 0]) if os.path.isdir(d) else 0
    return have >= n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="review")
    a = ap.parse_args()
    p = S()["render"]["profiles"][a.profile]
    spp = {"w": p["samples"], "m": p.get("samples_macro", p["samples"])}
    while True:
        todo = []
        for ln in open(Q):
            ln = ln.split("#")[0].split()
            if len(ln) >= 2 and not done(ln[0], a.profile):
                todo.append(ln)
        if not todo:
            print("QUEUE EMPTY", flush=True)
            return
        tag, g = todo[0][:2]
        subprocess.run([sys.executable, os.path.join(ROOT, "render", "parallel.py"), "--profile", a.profile,
                        "--segments", tag, "--samples", str(spp[g])], check=False)
        if not done(tag, a.profile):
            print("INCOMPLETE", tag, flush=True)
            return


if __name__ == "__main__":
    main()
