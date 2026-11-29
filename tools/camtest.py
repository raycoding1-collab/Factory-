"""Try alternative static cameras on a built segment .blend (look-dev / framing tool).

tools/blender/blender -b cache/blend/s02a_review.blend -P tools/camtest.py -- --frame 36 --res 640x360 --samples 4 \
    --out /tmp/x --cams '[[lens, fstop, [x,y,z], [tx,ty,tz]], ...]'
Coordinates are in the frame of the segment's own camera keys: the station frame, or the camera's rig parent.
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import bpy  # noqa: E402
import numpy as np  # noqa: E402

from build.common import look_at_euler  # noqa: E402
from shots.common import station_world  # noqa: E402


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--frame", type=int, required=True)
    ap.add_argument("--res", default="640x360")
    ap.add_argument("--samples", type=int, default=4)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--cams", required=True)
    ap.add_argument("--station", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    sc = bpy.context.scene
    sc.render.compositor_device = "CPU"
    sc.render.threads_mode = "FIXED"
    sc.render.threads = a.threads
    sc.cycles.samples = a.samples
    w, h = map(int, a.res.split("x"))
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.frame_set(a.frame)
    old = sc.camera
    par = old.parent
    W = np.eye(4) if (par is not None or not a.station) else station_world(a.station)
    os.makedirs(a.out, exist_ok=True)
    for i, cand in enumerate(json.loads(a.cams)):
        if cand[0] == "rel":
            # ["rel", k, fstop, lens]: pull the segment's own camera back along its view axis by k
            _, k, fstop, lens = cand
            Mw = old.matrix_world
            F = old.data.dof.focus_distance
            loc = np.array(Mw.translation)
            fwd = -np.array(Mw.to_3x3().col[2])
            tgt = loc + fwd * F
            cd = old.data.copy()
            cd.animation_data_clear()
            cd.lens, cd.dof.aperture_fstop = lens or old.data.lens, fstop
            cam = bpy.data.objects.new(f"TEST{i}", cd)
            sc.collection.objects.link(cam)
            cam.matrix_world = Mw.copy()
            cam.location = tgt - fwd * F * k
            cd.dof.focus_distance = F * k
            sc.camera = cam
            sc.render.filepath = os.path.join(a.out, f"c{i}.png")
            bpy.ops.render.render(write_still=True)
            print("CAM", i, sc.render.filepath, flush=True)
            continue
        lens, fstop, p, t = cand
        cd = old.data.copy()
        cd.animation_data_clear()
        cd.lens, cd.dof.aperture_fstop = lens, fstop
        cam = bpy.data.objects.new(f"TEST{i}", cd)
        sc.collection.objects.link(cam)
        cam.parent = par
        pw = (W @ np.r_[p, 1.0])[:3]
        tw = (W @ np.r_[t, 1.0])[:3]
        cam.location = pw
        cam.rotation_euler = look_at_euler(pw, tw)
        cd.dof.focus_distance = float(np.linalg.norm(tw - pw))
        sc.camera = cam
        sc.render.filepath = os.path.join(a.out, f"c{i}.png")
        bpy.ops.render.render(write_still=True)
        print("CAM", i, sc.render.filepath, flush=True)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
