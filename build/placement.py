"""Placement module: two gantries (beam along x, moving in y), each with a 20-nozzle revolver
head; 2 x 40 tape feeders with reels; board conveyor through the centre."""
import math

import bpy
import numpy as np

from anim.spec import S
from build import cell as cellmod
from build.common import box, cyl, empty, torus
from build.conveyor import board_conveyor
from build.materials import M, emit


def build_head(name, c, parent):
    """Revolver head. Origin = active nozzle tip (retracted). Turret rotates about y."""
    pm = S()["machines"]["placement"]
    pd = S()["smt_detail"]["placement"]
    R = pd["head_tip_r_m"]
    nz = pm["nozzles_per_head"]
    head = empty(name, (0, 0, 0), c=c, parent=parent, size=0.01)
    box(name + "_body", (0.09, 0.07, 0.16), (0, 0, R + 0.03), c, M("powder_white"), bevel=0.006, origin="bottom", parent=head)
    box(name + "_motor", (0.06, 0.05, 0.06), (0.0, 0.055, R + 0.07), c, M("black_anodized"), bevel=0.004, origin="bottom", parent=head)
    cam = box(name + "_cam", (0.03, 0.03, 0.05), (0.06, 0.0, R + 0.02), c, M("powder_dark"), bevel=0.003, origin="bottom", parent=head)
    ring = torus(name + "_camring", 0.012, 0.002, (0.06, 0.0, R + 0.018), c, M("vision_white"), parent=head, maj=24, mnr=6)
    emit(ring, 0.15)
    turret = empty(name + "_turret", (0, 0, R), c=c, parent=head, size=0.01)
    cyl(name + "_hub", R - 0.022, 0.028, (0, -0.014, 0), c, M("alu_anodized"), 48, rot=(-math.pi / 2, 0, 0), parent=turret, bevel=0.002)
    nozzles, comps = [], []
    for k in range(nz):
        a = 2 * math.pi * k / nz
        # nozzle k points radially; at turret angle 0 nozzle 0 points straight down (-z)
        holder = empty(f"{name}_nz{k}", (0, 0, 0), (0, a, 0), c=c, parent=turret, size=0.003)
        spindle = cyl(f"{name}_sp{k}", 0.0022, R - 0.026 - pd["nozzle_len_m"], (0, 0, -(R - pd["nozzle_len_m"])), c,
                      M("steel_stainless"), 12, parent=holder)
        spindle.rotation_euler = (0, 0, 0)
        ext = empty(f"{name}_ext{k}", (0, 0, -R), c=c, parent=holder, size=0.002)
        cyl(f"{name}_tipbody{k}", 0.0011, pd["nozzle_len_m"], (0, 0, 0.0), c, M("black_anodized"), 12, parent=ext, origin="bottom")
        cyl(f"{name}_tip{k}", 0.0004, 0.002, (0, 0, 0.0), c, M("steel_stainless"), 12, parent=ext, origin="bottom")
        comp = box(f"{name}_comp{k}", (0.00025, 0.000125, 0.000125), (0, 0, -0.0000625), c, M("chip_cap"), parent=ext)
        nozzles.append(ext)
        comps.append(comp)
    return {"head": head, "turret": turret, "nozzles": nozzles, "comps": comps, "ring": ring}


def build_feeders(name, c, parent, y_sign, n):
    pm = S()["machines"]["placement"]
    pd = S()["smt_detail"]["placement"]
    zc = S()["line"]["conveyor_height_m"]
    pitch = pm["feeder_pitch_mm"] / 1000
    root = empty(name, (0, 0, 0), c=c, parent=parent, size=0.02)
    tapes = []
    for k in range(n):
        x = (k - (n - 1) / 2) * pitch
        y0 = y_sign * pd["feeder_y_m"]
        L = 0.46
        # feeder pick plane = board plane (tape surface level with the board top)
        box(f"{name}_f{k}", (pitch * 0.92, L, 0.09), (x, y0 + y_sign * L / 2 - y_sign * 0.01, zc - 0.0894), c, M("powder_grey"),
            bevel=0.0015, origin="bottom", parent=root)
        tape = box(f"{name}_tape{k}", (0.008, L * 0.6, 0.0006), (x, y0 + y_sign * L * 0.3, zc + 0.0002), c, M("cardboard"),
                   origin="bottom", parent=root)
        tapes.append(tape)
        cyl(f"{name}_reel{k}", pm["reel_d_m"] / 2, 0.012, (x - 0.006, y0 + y_sign * (L + 0.06), zc - 0.08), c,
            M("polycarbonate") if k % 3 else M("pom_black"), 40, rot=(0, math.pi / 2, 0), parent=root)
    box(f"{name}_bank", (n * pitch + 0.04, 0.5, 0.05), (0, y_sign * (pd["feeder_y_m"] + 0.23), zc - 0.12), c, M("powder_white"),
        bevel=0.003, parent=root)
    return root, tapes


def build_placement(st, c, detail="medium"):
    sp = S()
    pm = sp["machines"]["placement"]
    pd = sp["smt_detail"]["placement"]
    root = empty(f"STN_{st.id}", (st.xc, 0, 0), c=c, size=0.1)
    parts = cellmod.cell(f"{st.id}_cell", st.L, st.D, st.H, c, stage=1, detail=detail, label=f"1.{st.index:03d}  PLACEMENT")
    parts["root"].parent = root
    conv = board_conveyor(f"{st.id}_conv", -st.L / 2, st.L / 2, c)
    conv.parent = root
    conv.location = (0, 0, 0)
    bh = pd["beam_h_m"]
    for sx in (-1, 1):
        box(f"{st.id}_yrail{sx}", (0.05, st.D * 0.75, 0.05), (sx * 0.44, 0, bh + 0.02), c, M("alu_extrusion"), bevel=0.003, parent=root)
    heads = []
    for g in range(pm["gantries"]):
        beam = empty(f"{st.id}_gantry{g}", (0, 0, 0), c=c, parent=root, size=0.02)
        box(f"{st.id}_beam{g}", (0.92, 0.06, 0.08), (0, 0, bh), c, M("powder_white"), bevel=0.006, parent=beam)
        box(f"{st.id}_chain{g}", (0.6, 0.035, 0.03), (0.15, 0.0, bh + 0.06), c, M("drag_chain"), bevel=0.002, parent=beam)
        car = empty(f"{st.id}_car{g}", (0, 0, 0), c=c, parent=beam, size=0.02)
        box(f"{st.id}_carriage{g}", (0.10, 0.10, 0.10), (0, 0, bh - 0.09), c, M("powder_white"), bevel=0.006, parent=car)
        hd = build_head(f"{st.id}_h{g}", c, car)
        hd["head"].location = (0, 0, sp["line"]["conveyor_height_m"] + sp["pcb"]["thickness_mm"] / 1000 + 0.0005 + 0.0015)
        hd["beam"] = beam
        hd["car"] = car
        heads.append(hd)
    f0, t0 = build_feeders(f"{st.id}_fd0", c, root, 1, pm["feeders"] // 2)
    f1, t1 = build_feeders(f"{st.id}_fd1", c, root, -1, pm["feeders"] // 2)
    return {"root": root, "cell": parts, "heads": heads, "tapes": (t0, t1)}
