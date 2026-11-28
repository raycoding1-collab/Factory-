"""Conveyors: SMT edge-belt board conveyor, twin-belt pallet conveyor, pallets/jigs."""
import math

import bpy

from build.common import S, box, cyl, empty, coll
from build.materials import M


def belt_material(speed):
    """Belt texture that travels at the belt speed (driver on frame, no Python needed)."""
    name = f"belt_moving_{speed:.3f}"
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = M("belt_black").copy()
    m.name = name
    nt = m.node_tree
    for n in nt.nodes:
        if n.type == "MAPPING":
            fc = n.inputs["Location"].driver_add("default_value", 0)
            fps = bpy.context.scene.render.fps / bpy.context.scene.render.fps_base
            fc.driver.expression = f"-frame*{speed}/{fps}*sim_rate"
            v = fc.driver.variables.new()
            v.name = "sim_rate"
            v.targets[0].id_type = "SCENE"
            v.targets[0].id = bpy.context.scene
            v.targets[0].data_path = '["sim_rate"]'
    return m


def pallet_conveyor(name, x0, x1, c, y=0.0, detail="medium", legs=True):
    sp = S()
    pc = sp["machines"]["pallet_conveyor"]
    zc = sp["line"]["conveyor_height_m"]
    L = x1 - x0
    xm = 0.5 * (x0 + x1)
    root = empty(name, (xm, y, 0), c=c, size=0.05)
    gap = pc["rail_gap_m"]
    bw = pc["belt_width_m"]
    if detail == "graybox":
        box(name + "_gb", (L, gap + 0.08, 0.06), (0, 0, zc - 0.06), c, M("alu_extrusion"), origin="bottom", parent=root)
        return root
    for sy in (-1, 1):
        yy = sy * (gap / 2 + 0.02)
        box(f"{name}_rail{sy}", (L, 0.04, 0.08), (0, yy, zc - 0.085), c, M("alu_extrusion"), bevel=0.002, origin="bottom", parent=root)
        box(f"{name}_belt{sy}", (L, bw, 0.004), (0, sy * (gap / 2 - bw / 2), zc - 0.004), c, belt_material(pc["belt_speed_mps"]),
            origin="bottom", parent=root)
        box(f"{name}_guide{sy}", (L, 0.006, 0.03), (0, sy * (gap / 2 + 0.045), zc + 0.002), c, M("pom_white"), bevel=0.001,
            origin="bottom", parent=root)
    if legs:
        n = max(2, int(L / 1.0) + 1)
        for i in range(n):
            x = -L / 2 + 0.05 + i * (L - 0.1) / (n - 1)
            for sy in (-1, 1):
                box(f"{name}_leg{i}{sy}", (0.04, 0.04, zc - 0.085), (x, sy * (gap / 2 + 0.02), 0), c, M("alu_extrusion"),
                    bevel=0.002, origin="bottom", parent=root)
            box(f"{name}_cross{i}", (0.04, gap + 0.08, 0.04), (x, 0, 0.25), c, M("alu_extrusion"), bevel=0.002, parent=root)
    return root


def board_conveyor(name, x0, x1, c, y=0.0, detail="medium", width=None):
    sp = S()
    zc = sp["line"]["conveyor_height_m"]
    w = width or sp["pcb"]["panel_mm"][1] / 1000.0
    L = x1 - x0
    root = empty(name, (0.5 * (x0 + x1), y, 0), c=c, size=0.05)
    if detail == "graybox":
        box(name + "_gb", (L, w + 0.04, 0.04), (0, 0, zc - 0.04), c, M("alu_extrusion"), origin="bottom", parent=root)
        return root
    for sy in (-1, 1):
        yy = sy * (w / 2 + 0.008)
        box(f"{name}_rail{sy}", (L, 0.016, 0.05), (0, yy, zc - 0.035), c, M("alu_anodized"), bevel=0.0015, origin="bottom", parent=root)
        box(f"{name}_belt{sy}", (L, 0.006, 0.003), (0, sy * (w / 2 - 0.002), zc - 0.003), c,
            belt_material(sp["machines"]["board_conveyor"]["speed_mps"]), origin="bottom", parent=root)
    return root


def pallet(name, c, loc=(0, 0, 0), parent=None):
    sp = S()
    pl = sp["machines"]["pallet_conveyor"]["pallet_m"]
    ph = sp["phone"]["body_mm"]
    root = empty(name, loc, c=c, size=0.03, parent=parent)
    box(name + "_plate", tuple(pl), (0, 0, 0), c, M("alu_anodized"), bevel=0.002, origin="bottom", parent=root)
    # black POM nest that holds the phone frame face-down
    nest = (ph[0] / 1000 + 0.012, ph[1] / 1000 + 0.012, 0.006)
    box(name + "_nest", nest, (0, 0, pl[2]), c, M("pom_black"), bevel=0.0015, origin="bottom", parent=root)
    for sx in (-1, 1):
        for sy in (-1, 1):
            cyl(f"{name}_pin{sx}{sy}", 0.003, 0.008, (sx * (nest[0] / 2 + 0.008), sy * (nest[1] / 2 - 0.01), pl[2]), c,
                M("steel_stainless"), 12, parent=root)
    cyl(name + "_rfid", 0.008, 0.002, (pl[0] / 2 - 0.02, pl[1] / 2 - 0.02, pl[2]), c, M("powder_dark"), 16, parent=root)
    return root
