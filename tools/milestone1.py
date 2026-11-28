"""Milestone 1: graybox of the full 310 m line + scale-test frame.

Run:  tools/blender/blender -b -P tools/milestone1.py -- [--samples 16] [--out review/m1]
"""
import argparse
import math
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import bpy  # noqa: E402

from anim.spec import S  # noqa: E402
from build.common import coll, empty, look_at_euler, reset_scene, text, box  # noqa: E402
from build.materials import M, emit  # noqa: E402
from build import hall, line as linemod, lighting, cell as cellmod  # noqa: E402
from build.conveyor import pallet_conveyor, pallet  # noqa: E402
from build.robots.scara import build_scara, apply_q  # noqa: E402
from build.phone import build_phone, dims  # noqa: E402
from build.ruler import ruler  # noqa: E402
from render.settings import apply_profile  # noqa: E402


def camera(name, loc, target, lens, c, ortho=None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = S()["look"]["sensor_width_mm"]
    cd.clip_start = 0.01
    cd.clip_end = 2000
    if ortho:
        cd.type = "ORTHO"
        cd.ortho_scale = ortho
    o = bpy.data.objects.new(name, cd)
    c.objects.link(o)
    o.location = loc
    o.rotation_euler = look_at_euler(loc, target)
    return o


def render(sc, cam, path):
    sc.camera = cam
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("wrote", path)


def graybox(args):
    sc = reset_scene()
    apply_profile(sc, "review", overrides={"samples": args.samples, "motion_blur": False, "compositor": False,
                                           "resolution": [1600, 900]})
    lighting.set_world(sc, "lit")
    sc.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    bpy.context.scene.collection.objects.link(sun)
    sun.data.energy = 3.0
    sun.rotation_euler = (0.6, 0.2, 0.8)
    sc.view_settings.exposure = -0.5
    c = coll("HALL")
    # cutaway: overview cameras sit above the 6 m clean-room ceiling
    hall.build_hall(c, lit=True, ceiling=False, walls=False)
    lc = coll("LINE_HERO")
    root, L = linemod.build_full_line(lc, detail="graybox")
    # LOD lines: same graybox collection instanced in the other bays
    src = bpy.data.collections.new("LINE_LOD")
    for o in lc.objects:
        src.objects.link(o)
    cl = coll("NEIGHBOURS")
    linemod.neighbour_lines(src, cl)
    # stage markers along the hero line
    mk = coll("MARKERS")
    stages = {}
    for st in L.stations:
        stages.setdefault(st.stage, [st.x0, st.x1])
        stages[st.stage][1] = st.x1
    names = {1: "1 SMT", 2: "2 BOARD TEST", 3: "3 REINFORCE", 4: "4 ASSEMBLY", 5: "5 CHECKS", 6: "6 FINAL TEST", 7: "7 AGING + PACK"}
    for sid, (a, b) in stages.items():
        text(f"stg{sid}", f"{names[sid]}  {a:.0f}-{b:.0f} m", 1.4, ((a + b) / 2, -4.2, 0.02), (0, 0, 0), mk, M("stack_red"), bold=True)
        emit(bpy.data.objects[f"stg{sid}"], 0.0)
    for x in range(0, 311, 10):
        box(f"tick{x}", (0.12, 1.2 if x % 50 else 2.4, 0.01), (x, -2.6, 0), mk, M("powder_dark"), origin="bottom")
        if x % 50 == 0 or x == 310:
            text(f"tickt{x}", f"{x} m", 1.0, (x, -1.4 + 0.0, 0.02), c=mk, mat=M("powder_dark"), bold=True)
    text("tick310", "310 m", 1.0, (310, -1.4, 0.02), c=mk, mat=M("powder_dark"), bold=True)
    box("tickend", (0.12, 2.4, 0.01), (310, -2.6, 0), mk, M("powder_dark"), origin="bottom")
    cams = coll("CAMS")
    out = args.out
    os.makedirs(out, exist_ok=True)
    c1 = camera("aerial", (-18, -70, 55), (120, 10, 0), 24, cams)
    render(sc, c1, os.path.join(out, "m1_aerial.png"))
    c2 = camera("plan", (155, -2, 400), (155, -2, 0), 50, cams, ortho=330)
    sc.render.resolution_x, sc.render.resolution_y = 2400, 600
    render(sc, c2, os.path.join(out, "m1_plan_310m.png"))
    sc.render.resolution_x, sc.render.resolution_y = 1600, 900
    c3 = camera("eye", (-6, 4.6, 2.2), (60, 0, 1.0), 24, cams)
    render(sc, c3, os.path.join(out, "m1_down_the_line.png"))
    return L


def scale_frame(args):
    sc = reset_scene()
    apply_profile(sc, "review", overrides={"samples": args.samples, "motion_blur": False, "compositor": False,
                                           "resolution": [1280, 1080]})
    lighting.set_world(sc, "lit")
    sc.view_settings.exposure = -1.0
    sp = S()
    c = coll("SCALE")
    from build.common import plane
    plane("floor", 20, 20, (0, 0, 0), c, M("esd_floor"))
    L_, D_, H_ = sp["layout"]["cell_size_m"]
    parts = cellmod.cell("cell", L_, D_, H_, c, stage=4, detail="medium", label="4.033  MAINBOARD INTO FRAME", windows=False)
    zc = sp["line"]["conveyor_height_m"]
    pallet_conveyor("conv", -1.6, 1.6, c)
    pl = pallet("pal", c, (0.0, 0.0, zc))
    pz = zc + sp["machines"]["pallet_conveyor"]["pallet_m"][2] + 0.006
    ph = build_phone("phone", c, upto="back_glass", loc=(0, 0, pz), rot=(0, 0, math.pi / 2))
    rb = build_scara("scara", c, base_loc=(0.0, 0.42, sp["machines"]["cell_frame"]["base_height_m"] + 0.02), base_yaw=-math.pi / 2)
    apply_q(rb, [0.4, 0.9, -0.05, 0.0])
    # 1 m survey rod (10 cm bands) standing beside the cell + 1 m floor ruler
    for i in range(10):
        box(f"rod{i}", (0.04, 0.04, 0.1), (1.05, -0.95, i * 0.1), c, M("powder_dark" if i % 2 else "stack_red"), origin="bottom")
        emit(bpy.data.objects[f"rod{i}"], 0.0)
    text("rod_lbl", "1 m", 0.07, (1.05, -0.95, 1.07), (math.pi / 2, 0, 0), c, M("powder_dark"), bold=True)
    ruler("r1m", 1.0, c, loc=(-0.5, -1.0, 0.001), minor=0.01, major=0.1, width=0.06, label_every=0.1, unit="cm")
    text("r1m_lbl", "1 m", 0.06, (0, -1.1, 0.003), c=c, mat=M("powder_dark"), bold=True)
    # 151.1 mm and 71.8 mm rulers against the phone (read in orthographic views = true scale)
    W, Lp, T = dims()
    ruler("r151", Lp, c, loc=(-Lp / 2, -W / 2 - 0.0075, pz), minor=0.001, major=0.01, width=0.012, label_every=0.01, unit="mm",
          text_size=0.0035)
    text("r151_lbl", "151.1 mm", 0.005, (0, -W / 2 - 0.021, pz + 0.0003), c=c, mat=M("stack_red"), bold=True)
    emit(bpy.data.objects["r151_lbl"], 0.0)
    ruler("r72", W, c, loc=(Lp / 2 + 0.0075, -W / 2, pz), rot=(0, 0, math.pi / 2), minor=0.001, major=0.01, width=0.008,
          label_every=0.01, unit="mm", text_size=0.003)
    text("r72_lbl", "71.8 mm", 0.004, (Lp / 2 + 0.022, 0, pz + 0.0003), (0, 0, math.pi / 2), c, M("stack_red"), bold=True)
    emit(bpy.data.objects["r72_lbl"], 0.0)
    # thickness gauge: 10 mm vertical scale with 0.5 mm ticks at the phone's end
    ruler("rT", 0.010, c, loc=(-Lp / 2 - 0.0035, -W / 2 + 0.004, pz), rot=(math.pi / 2, -math.pi / 2, 0), minor=0.0005, major=0.001,
          width=0.003, label_every=0.002, unit="mm", text_size=0.0008)
    box("t806", (0.006, 0.0003, 0.00006), (-Lp / 2 - 0.006, -W / 2 + 0.0035, pz + T), c, M("stack_red"))
    emit(bpy.data.objects["t806"], 0.0)
    text("t806_lbl", "8.06 mm", 0.0012, (-Lp / 2 - 0.0125, -W / 2 + 0.0034, pz + T + 0.0012), (math.pi / 2, 0, 0), c,
         M("stack_red"), bold=True)
    emit(bpy.data.objects["t806_lbl"], 0.0)
    cams = coll("CAMS")
    out = args.out
    a = camera("wide", (2.1, -3.0, 1.6), (0.25, 0.0, 0.85), 28, cams)
    render(sc, a, os.path.join(out, "_scale_wide.png"))
    b = camera("top", (0.004, -0.004, pz + 0.4), (0.004, -0.004, pz), 50, cams, ortho=0.20)
    render(sc, b, os.path.join(out, "_scale_macro.png"))
    d = camera("side", (-Lp / 2 + 0.003, -0.6, pz + 0.006), (-Lp / 2 + 0.003, 0.0, pz + 0.006), 50, cams, ortho=0.026)
    d.data.clip_start = 0.6 - W / 2 - 0.012      # clip the conveyor guide rail in front of the phone
    render(sc, d, os.path.join(out, "_scale_side.png"))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(out, "_scale_wide.png"), "-i",
                    os.path.join(out, "_scale_macro.png"), "-i", os.path.join(out, "_scale_side.png"), "-filter_complex",
                    "hstack=inputs=3", os.path.join(out, "m1_scale_frame.png")], check=True)
    for f in ("_scale_side.png",):
        os.remove(os.path.join(out, f))
    for f in ("_scale_wide.png", "_scale_macro.png"):
        os.remove(os.path.join(out, f))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--out", default=os.path.join(ROOT, "review", "m1"))
    ap.add_argument("--only", default="")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if a.only in ("", "graybox"):
        graybox(a)
    if a.only in ("", "scale"):
        scale_frame(a)
