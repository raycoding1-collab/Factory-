"""Generic 4-axis SCARA (350 mm class). Hierarchy mirrors anim/ik_scara.ScaraModel:
root(base) -> j1 (Rz q1 @ h1) -> j2 (Rz q2 @ a1, dz2) -> j3 (Tz q3 @ a2, flange) -> j4 (Rz q4) -> tool
"""
import math

from build.common import S, box, cyl, empty, rounded_box, curve_tube
from build.materials import M
from anim.ik_scara import ScaraModel


def link_bar(name, length, width, thick, c, mat, parent, z0=0.0):
    """Rounded link from x=0 to x=length (pill-shaped in plan)."""
    o = rounded_box(name, length + width, width, thick, width / 2 - 0.001, (length / 2, 0, 0), c, mat, bevel=0.004,
                    z0=z0, parent=parent, rot=(0, 0, math.pi / 2))
    o.rotation_euler = (0, 0, 0)
    return o


def build_scara(name, c, base_loc=(0, 0, 0), base_yaw=0.0, tool=None):
    sp = S()
    g = sp["build"]["scara_geom"]
    m = ScaraModel()
    bx, by, bh = m.base_size
    root = empty(name, base_loc, (0, 0, base_yaw), c=c, size=0.1)
    box(name + "_base", (by, bx, bh - 0.01), (-0.03, 0, 0), c, M("powder_white"), bevel=0.012, origin="bottom", parent=root)
    box(name + "_baseplate", (by + 0.03, bx + 0.03, 0.012), (-0.03, 0, 0), c, M("alu_anodized"), bevel=0.003, origin="bottom", parent=root)
    cyl(name + "_j1cap", 0.055, 0.02, (0, 0, bh - 0.012), c, M("powder_grey"), 40, parent=root)
    j1 = empty(name + "_j1", (0, 0, m.h1), c=c, parent=root, size=0.04)
    w1, w2 = g["arm_w_m"]
    t = g["arm_t_m"]
    a1 = rounded_box(name + "_arm1", m.a1 + w1, w1, t, w1 / 2 - 0.001, (m.a1 / 2, 0, 0), c, M("powder_white"), bevel=0.01, parent=j1)
    a1.rotation_euler = (0, 0, 0)
    j2 = empty(name + "_j2", (m.a1, 0, g["dz2_m"]), c=c, parent=j1, size=0.04)
    rounded_box(name + "_arm2", m.a2 + w2, w2, t, w2 / 2 - 0.001, (m.a2 / 2, 0, t * 0.1), c, M("powder_white"), bevel=0.01, parent=j2)
    # quill housing at arm2 end (motors for J3/J4) + cable duct
    box(name + "_quillhouse", (0.08, 0.07, 0.11), (m.a2 + 0.01, 0, t), c, M("powder_white"), bevel=0.012, origin="bottom", parent=j2)
    curve_tube(name + "_duct", [(-0.03, 0, 0.16), (m.a1 * 0.5, 0.02, 0.22), (m.a1 + m.a2 * 0.6, 0.0, 0.2)], 0.012, c, M("cable_grey"),
               parent=j1)
    # J3: prismatic quill, origin = flange
    j3 = empty(name + "_j3", (m.a2, 0, -g["flange_below_arm2_m"]), c=c, parent=j2, size=0.03)
    shaft_len = g["flange_below_arm2_m"] + t + 0.11 + sp["robots"]["scara"]["z_stroke_m"]
    cyl(name + "_shaft", g["shaft_r_m"], shaft_len, (0, 0, 0.0), c, M("steel_stainless"), 24, parent=j3)
    cyl(name + "_shaftstop", g["shaft_r_m"] * 1.6, 0.012, (0, 0, shaft_len - 0.012), c, M("black_anodized"), 24, parent=j3)
    j4 = empty(name + "_j4", (0, 0, 0), c=c, parent=j3, size=0.03)
    cyl(name + "_flange", 0.02, 0.008, (0, 0, -0.008), c, M("alu_anodized"), 32, parent=j4)
    tcp = empty(name + "_tcp", (0, 0, -0.008), c=c, parent=j4, size=0.01)
    joints = {"root": root, "j1": j1, "j2": j2, "j3": j3, "j4": j4, "tcp": tcp, "model": m}
    if tool is not None:
        tool(name + "_tool", c, tcp)
    return joints


def apply_q(joints, q):
    joints["j1"].rotation_euler = (0, 0, q[0])
    joints["j2"].rotation_euler = (0, 0, q[1])
    j3 = joints["j3"]
    j3.location = (j3.location[0], j3.location[1], -S()["build"]["scara_geom"]["flange_below_arm2_m"] + q[2])
    joints["j4"].rotation_euler = (0, 0, q[3])
