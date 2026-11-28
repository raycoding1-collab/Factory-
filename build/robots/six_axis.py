"""Generic compact 6-axis arm (580 / 475 mm class). Hierarchy mirrors SixAxisModel.frames():
root -> l1 Rz(q1) -> l2 (@d1) Ry(q2) -> l3 (@a2) Ry(q3) -> l4 (@x4,a3) Rx(q4) -> l5 (@d4-x4) Ry(q5)
     -> l6 Rx(q6) -> flange (@d6, tool +x)
"""
import math

from build.common import S, box, cyl, empty, sphere, rounded_box, curve_tube
from build.materials import M
from anim.ik_6axis import SixAxisModel


def build_six_axis(name, c, base_loc=(0, 0, 0), base_yaw=0.0, reach=None, tool=None):
    g = S()["build"]["six_geom"]
    m = SixAxisModel(reach=reach)
    r = g["link_r_m"]
    root = empty(name, base_loc, (0, 0, base_yaw), c=c, size=0.1)
    bh = g["base_h_m"]
    box(name + "_base", (0.16, 0.16, bh), (0, 0, 0), c, M("powder_white"), bevel=0.015, origin="bottom", parent=root)
    l1 = empty(name + "_l1", (0, 0, 0), c=c, parent=root, size=0.04)
    cyl(name + "_turret", r[0], m.d1 - bh - 0.02, (0, 0, bh), c, M("powder_white"), 48, parent=l1, bevel=0.01)
    cyl(name + "_shoulder", r[0] * 0.95, 0.16, (0, -0.08, m.d1), c, M("powder_white"), 48, rot=(-math.pi / 2, 0, 0), parent=l1,
        bevel=0.012)
    l2 = empty(name + "_l2", (0, 0, m.d1), c=c, parent=l1, size=0.04)
    box(name + "_upper", (0.085, 0.10, m.a2), (0, 0.0, 0), c, M("powder_white"), bevel=0.03, origin="bottom", parent=l2)
    l3 = empty(name + "_l3", (0, 0, m.a2), c=c, parent=l2, size=0.04)
    cyl(name + "_elbow", r[1], 0.14, (0, -0.07, 0), c, M("powder_white"), 48, rot=(-math.pi / 2, 0, 0), parent=l3, bevel=0.012)
    box(name + "_fore0", (m.x4 + 0.02, 0.09, 0.09), (m.x4 / 2, 0, m.a3), c, M("powder_white"), bevel=0.02, parent=l3)
    l4 = empty(name + "_l4", (m.x4, 0, m.a3), c=c, parent=l3, size=0.04)
    cyl(name + "_fore1", r[3], m.d4 - m.x4 - 0.04, (0, 0, 0), c, M("powder_white"), 40, rot=(0, math.pi / 2, 0), parent=l4, bevel=0.008)
    l5 = empty(name + "_l5", (m.d4 - m.x4, 0, 0), c=c, parent=l4, size=0.03)
    cyl(name + "_wrist", r[4], 0.09, (0, -0.045, 0), c, M("powder_white"), 40, rot=(-math.pi / 2, 0, 0), parent=l5, bevel=0.008)
    l6 = empty(name + "_l6", (0, 0, 0), c=c, parent=l5, size=0.03)
    cyl(name + "_l6body", r[5], m.d6 - 0.01, (0, 0, 0), c, M("powder_grey"), 40, rot=(0, math.pi / 2, 0), parent=l6, bevel=0.004)
    cyl(name + "_flange", 0.02, 0.01, (m.d6 - 0.01, 0, 0), c, M("alu_anodized"), 40, rot=(0, math.pi / 2, 0), parent=l6)
    tcp = empty(name + "_tcp", (m.d6, 0, 0), c=c, parent=l6, size=0.01)
    # dress pack: pneumatic hoses along the arm (follow the links they are clipped to)
    curve_tube(name + "_hose_a", [(-0.05, 0.06, 0.05), (-0.06, 0.06, m.a2 * 0.5), (-0.03, 0.06, m.a2 + 0.02)], 0.004, c, M("hose_blue"),
               parent=l2)
    curve_tube(name + "_hose_b", [(0.0, 0.055, 0.03), (m.d4 * 0.5, 0.05, 0.05), (m.d4 - m.x4 * 0.2, 0.04, 0.03)], 0.004, c,
               M("hose_blue"), parent=l3)
    joints = {"root": root, "l1": l1, "l2": l2, "l3": l3, "l4": l4, "l5": l5, "l6": l6, "tcp": tcp, "model": m}
    if tool is not None:
        tool(name + "_tool", c, tcp)
    return joints


def apply_q(joints, q):
    joints["l1"].rotation_euler = (0, 0, q[0])
    joints["l2"].rotation_euler = (0, q[1], 0)
    joints["l3"].rotation_euler = (0, q[2], 0)
    joints["l4"].rotation_euler = (q[3], 0, 0)
    joints["l5"].rotation_euler = (0, q[4], 0)
    joints["l6"].rotation_euler = (q[5], 0, 0)
