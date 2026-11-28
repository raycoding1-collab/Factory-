"""Milestone 2: one 6 s cycle per hero station -> draft video, contact sheet, collision report.

Run: tools/blender/blender -b -P tools/milestone2.py -- [--stations mainboard,btb] [--frames 180] [--render]
"""
import argparse
import json
import math
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import bpy  # noqa: E402

from anim.spec import S  # noqa: E402
from anim.stations import assembly as A  # noqa: E402
from build import lighting  # noqa: E402
from build.common import coll, look_at_euler, plane, reset_scene  # noqa: E402
from build.materials import M  # noqa: E402
from render.settings import apply_profile  # noqa: E402
from shots.hero_scene import build_station_scene  # noqa: E402
from tools.collision import check  # noqa: E402

CAM = {  # [dx, dy, z, look_dz, lens] relative to the station centre
    "mainboard": [0.75, 0.95, 1.45, 0.95, 35],
    "btb": [0.80, 0.95, 1.50, 0.95, 35],
    "screws_1": [0.75, 0.90, 1.45, 0.97, 35],
    "adhesive": [0.75, 0.95, 1.50, 0.95, 35],
    "back_glass": [0.75, 0.95, 1.45, 0.95, 35],
    "press": [0.75, 0.95, 1.45, 1.0, 35],
}


def draft_lights(c, x):
    lighting.set_world(bpy.context.scene, "lit")
    lighting.area_light("key", c, (x + 1.0, 1.2, 2.6), look_at_euler((x + 1.0, 1.2, 2.6), (x, 0, 0.9)), 1.5, 900)
    lighting.area_light("fill", c, (x - 1.5, -1.0, 2.4), look_at_euler((x - 1.5, -1.0, 2.4), (x, 0, 0.9)), 2.0, 400)


def run(sid, args):
    sc = reset_scene()
    fps = 30
    apply_profile(sc, "draft", fps=fps, overrides={"resolution": [int(v) for v in args.res.split("x")]})
    L = A.build_line()
    st = L[sid]
    H = A.hero_stations()
    n = 1000
    t0 = H[sid].cycle_t0(n)
    nf = args.frames
    sc.frame_start, sc.frame_end = 1, nf
    t_build = time.time()
    out = build_station_scene(sid, t0, nf, fps, 1.0, detail="medium", stations=H)
    c = coll("ENV")
    plane("floor", 12, 8, (st.xc, 0, 0), c, M("esd_floor"))
    draft_lights(c, st.xc)
    dx, dy, z, lz, lens = CAM[sid]
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    c.objects.link(cam)
    cam.data.lens = lens
    cam.location = (st.xc + dx, dy, z)
    cam.rotation_euler = look_at_euler(cam.location, (st.xc, 0.0, lz))
    sc.camera = cam
    # hide the front window panels so the draft camera sees in
    for o in out["collection"].objects:
        if "_win" in o.name and o.location.y > 0 or "_endtop" in o.name or "_endside" in o.name:
            o.hide_render = True
    build_s = time.time() - t_build
    rep = check(out, step=args.col_step)
    rep["station"] = sid
    rep["build_s"] = round(build_s, 1)
    rep["serials"] = out["serials"]
    print(sid, "collisions:", len(rep["violations"]), "allowed contacts:", rep["allowed_contacts"])
    ev = [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in e.items()} for e in out["events"]]
    os.makedirs(os.path.join(ROOT, "out", "m2"), exist_ok=True)
    with open(os.path.join(ROOT, "out", "m2", f"{sid}_events.json"), "w") as f:
        json.dump(ev, f, indent=0)
    if args.render:
        fdir = os.path.join(ROOT, "frames", "m2", sid)
        os.makedirs(fdir, exist_ok=True)
        sc.render.filepath = os.path.join(fdir, "f_")
        t = time.time()
        bpy.ops.render.render(animation=True)
        rep["render_s_per_frame"] = round((time.time() - t) / nf, 2)
        mp4 = os.path.join(ROOT, "out", "m2", f"{sid}_cycle.mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", os.path.join(fdir, "f_%04d.png"),
                        "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", mp4], check=True)
        sheet = os.path.join(ROOT, "review", "m2", f"{sid}_cycle_sheet.png")
        sel = "+".join(f"eq(n\\,{k})" for k in range(0, nf, max(1, nf // 6))[:6])
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp4, "-vf",
                        f"select='{sel}',scale=640:-1,tile=3x2", "-frames:v", "1", "-update", "1", sheet], check=True)
    return rep


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stations", default="mainboard,btb,screws_1,adhesive,back_glass,press")
    ap.add_argument("--frames", type=int, default=180)
    ap.add_argument("--col-step", type=int, default=1)
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--res", default="1280x720")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    reps = []
    for sid in a.stations.split(","):
        reps.append(run(sid, a))
    os.makedirs(os.path.join(ROOT, "review", "m2"), exist_ok=True)
    path = os.path.join(ROOT, "review", "m2", "collision_report.json")
    old = []
    if os.path.exists(path):
        old = [r for r in json.load(open(path)) if r["station"] not in {r["station"] for r in reps}]
    json.dump(old + reps, open(path, "w"), indent=1)
