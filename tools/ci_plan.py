"""CI render plan: split the film's frames into N contiguous, cost-balanced work ranges.

Each render job gets a few [tag, first, last] ranges (so it loads at most 2-3 segment scenes). Costs per
frame come from tools/ci_cost.json (median measured s/frame per segment of the v2 render).

python tools/ci_plan.py --profile ci --jobs 60            # summary of the split
python tools/ci_plan.py --profile ci --jobs 60 --job 7    # JSON ranges of job 7
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from audio.events import timeline  # noqa: E402


def plan(profile, jobs):
    tl, _ = timeline(profile)
    cost = json.load(open(os.path.join(ROOT, "tools", "ci_cost.json")))
    default = sum(cost.values()) / len(cost)
    items = [(s["tag"], f, cost.get(s["tag"], default)) for s in tl for f in range(1, s["frames"] + 1)]
    target = sum(c for _, _, c in items) / jobs
    groups = [[] for _ in range(jobs)]
    acc = 0.0
    for tag, f, c in items:
        groups[min(jobs - 1, int((acc + c / 2) / target))].append((tag, f))
        acc += c
    out = []
    for g in groups:
        rng = []
        for tag, f in g:
            if rng and rng[-1][0] == tag and rng[-1][2] == f - 1:
                rng[-1][2] = f
            else:
                rng.append([tag, f, f])
        out.append(rng)
    return out, items


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="ci")
    ap.add_argument("--jobs", type=int, default=20)
    ap.add_argument("--job", type=int, default=-1)
    a = ap.parse_args()
    groups, items = plan(a.profile, a.jobs)
    if a.job >= 0:
        print(json.dumps(groups[a.job]))
    else:
        cost = json.load(open(os.path.join(ROOT, "tools", "ci_cost.json")))
        for k, g in enumerate(groups):
            n = sum(e - s + 1 for _, s, e in g)
            est = sum((e - s + 1) * cost.get(t, 80.0) for t, s, e in g)
            print(f"job {k:3d}: {n:3d} frames, est {est:6.0f} cost-s  {g}")
        print(f"{len(items)} frames in {a.jobs} jobs")
