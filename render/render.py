"""Render a frame range of a saved segment .blend (skips frames that already exist).

tools/blender/blender -b cache/blend/s06a_review.blend -P render/render.py -- --start 1 --end 30 \
    --out frames/review/s06a --threads 4 [--samples N] [--profile final]
"""
import argparse
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import bpy  # noqa: E402


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, required=True)
    ap.add_argument("--end", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--samples", type=int, default=0)
    ap.add_argument("--step", type=int, default=1)
    ap.add_argument("--res", default="")
    ap.add_argument("--profile", default="", help="re-apply this spec profile's resolution + tuning")
    ap.add_argument("--exec", default="", help="python run with `sc` bound (look-dev experiments)")
    a = ap.parse_args(argv)
    sc = bpy.context.scene
    try:
        sc.render.compositor_device = "CPU"
    except Exception:
        pass
    if a.threads:
        sc.render.threads_mode = "FIXED"
        sc.render.threads = a.threads
    if a.profile:
        from anim.spec import S
        from render.settings import apply_tuning
        pr = S()["render"]["profiles"][a.profile]
        apply_tuning(sc, pr)
        sc.render.resolution_x, sc.render.resolution_y = pr["resolution"]
        if "REFLECT" not in bpy.data.collections:
            from shots.common import reflection_cards
            reflection_cards(sc)
    if a.samples:
        sc.cycles.samples = a.samples
    if a.res:
        w, h = map(int, a.res.split("x"))
        sc.render.resolution_x, sc.render.resolution_y = w, h
    if a.exec:
        exec(a.exec, {"sc": sc, "bpy": bpy})
    os.makedirs(a.out, exist_ok=True)
    sc.render.use_persistent_data = True
    for f in range(a.start, a.end + 1, a.step):
        path = os.path.join(a.out, f"f_{f:04d}.png")
        if os.path.exists(path) and os.path.getsize(path) > 0:
            continue
        t = time.time()
        sc.frame_set(f)
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        print(f"FRAME {f} {time.time() - t:.2f}s", flush=True)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
