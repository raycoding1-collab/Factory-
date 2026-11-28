"""Packaging: retail box (unbranded white box with tray insert), box conveyor, 6-axis cell."""
import math

from anim.spec import S
from build import cell as cellmod
from build.common import box, empty
from build.conveyor import pallet_conveyor
from build.materials import M
from build.robots.six_axis import build_six_axis
from build.grippers import glass_vacuum


def retail_box(name, c, parent=None, lid=False):
    bx, by, bz = S()["packaging_detail"]["box_m"]
    root = empty(name, c=c, parent=parent, size=0.02)
    t = 0.0015
    box(name + "_bottom", (bx, by, t), (0, 0, 0), c, M("box_white"), origin="bottom", parent=root)
    for sx in (-1, 1):
        box(f"{name}_wx{sx}", (t, by, bz * 0.6), (sx * (bx / 2 - t / 2), 0, 0), c, M("box_white"), origin="bottom", parent=root)
    for sy in (-1, 1):
        box(f"{name}_wy{sy}", (bx, t, bz * 0.6), (0, sy * (by / 2 - t / 2), 0), c, M("box_white"), origin="bottom", parent=root)
    box(name + "_tray", (bx - 0.006, by - 0.006, 0.012), (0, 0, t), c, M("pom_white"), origin="bottom", parent=root)
    if lid:
        box(name + "_lid", (bx + 0.003, by + 0.003, bz * 0.45), (0, 0, bz * 0.6), c, M("box_white"), bevel=0.001, origin="bottom", parent=root)
    return root


def build_packaging_cell(st, c, detail="medium"):
    sp = S()
    root = empty(f"STN_{st.id}", (st.xc, 0, 0), c=c, size=0.1)
    parts = cellmod.cell(f"{st.id}_cell", st.L, st.D, st.H, c, stage=7, detail=detail, label=f"7.{st.index:03d}  {st.name.upper()}")
    parts["root"].parent = root
    conv = pallet_conveyor(f"{st.id}_conv", -st.L / 2, st.L / 2, c)
    conv.parent = root
    conv.location = (0, 0, 0)
    bxy = sp["packaging_detail"]["box_xy_m"]
    bconv = pallet_conveyor(f"{st.id}_boxconv", -0.15, st.L / 2, c)
    bconv.parent = root
    bconv.location = ((-0.15 + st.L / 2) / 2, bxy[1], 0)
    h = {"root": root, "cell": parts}
    if st.id == "phone_in_box":
        B = sp["cells"]["six_mount"]["phone_in_box"]
        rb = build_six_axis(f"{st.id}_robot", c, base_loc=(B[0], B[1], B[2]), base_yaw=math.radians(B[3]),
                            reach=sp["robots"]["six_axis"]["reach_variants_m"][1])
        rb["root"].parent = root
        # SCARA-style tool (tip along -z) on a 6-axis flange (tool axis +x): adapter rotation
        adapter = empty(f"{st.id}_adapter", (0, 0, 0), (0, -math.pi / 2, 0), c=c, parent=rb["tcp"], size=0.01)
        tool, cups = glass_vacuum(f"{st.id}_tool", c, adapter)
        h.update(robot=rb, tool=tool, cups=cups)
    return h
