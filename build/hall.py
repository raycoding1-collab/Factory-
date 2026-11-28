"""Factory hall: ESD epoxy floor with lane/safety markings, column grid, clean-room ceiling
with HEPA fan-filter units, cable trays and ducting. Repeated elements are instanced."""
import math

import bpy

from build.common import S, box, coll, cyl, empty, instance_of, library_collection, plane
from build.materials import M, emit


def hall_extent(n_side=5):
    sp = S()
    h = sp["hall"]
    ln = sp["line"]
    x0 = -h["margin_ends_m"]
    x1 = ln["length_m"] + h["margin_ends_m"]
    y0 = -n_side * ln["line_pitch_m"] - ln["bay_width_m"] / 2 - h["margin_sides_m"]
    y1 = n_side * ln["line_pitch_m"] + ln["bay_width_m"] / 2 + h["margin_sides_m"]
    return x0, x1, y0, y1


def ceiling_tile(lit):
    """One 12 x 12 m ceiling bay: grid bars + FFUs (emissive in lit mode)."""
    name = f"LIB_ceiling_{'lit' if lit else 'dark'}"
    lib = bpy.data.collections.get(name)
    if lib:
        return lib
    lib = library_collection(name)
    sp = S()
    h = sp["hall"]
    gx, gy = h["column_grid_x_m"], h["column_grid_y_m"]
    H = h["ceiling_height_m"]
    pw, pl = h["hepa_panel_m"]
    bar = h["ceiling_grid_bar_m"]
    plane("ceil", gx, gy, (0, 0, H + 0.01), lib, M("ceiling_white"), rot=(math.pi, 0, 0))
    nx, ny = int(gx / pw), int(gy / pl)
    k = 0
    every = round(1 / h["hepa_fraction"])
    for i in range(nx):
        for j in range(ny):
            x = -gx / 2 + (i + 0.5) * pw
            y = -gy / 2 + (j + 0.5) * pl
            if (i + 2 * j) % every == 0:
                o = box(f"ffu{k}", (pw - 0.06, pl - 0.06, 0.02), (x, y, H - 0.005), lib, M("ffu_panel") if lit else M("hepa_grille"))
                if lit:
                    emit(o, sp["lighting"]["lit"]["panel_strength"] / sp["emissive"]["ffu_panel"]["strength"])
                k += 1
    for i in range(nx + 1):
        box(f"gbx{i}", (bar, gy, 0.03), (-gx / 2 + i * pw, 0, H - 0.015), lib, M("hepa_grille"))
    for j in range(ny + 1):
        box(f"gby{j}", (gx, bar, 0.03), (0, -gy / 2 + j * pl, H - 0.015), lib, M("hepa_grille"))
    return lib


def build_hall(c, lit=False, n_side=5, detail="medium", ceiling=True, walls=True):
    sp = S()
    h = sp["hall"]
    ln = sp["line"]
    x0, x1, y0, y1 = hall_extent(n_side)
    root = empty("hall", c=c)
    L, W = x1 - x0, y1 - y0
    fl = plane("floor", L, W, ((x0 + x1) / 2, (y0 + y1) / 2, 0), c, M("esd_floor"), parent=root)
    H = h["ceiling_height_m"]
    # walls (dark, far away)
    for y in ((y0, y1) if walls else ()):
        box(f"wall_y{y:.0f}", (L, 0.3, H), ((x0 + x1) / 2, y, 0), c, M("powder_grey"), origin="bottom", parent=root)
    for x in ((x0, x1) if walls else ()):
        box(f"wall_x{x:.0f}", (0.3, W, H), (x, (y0 + y1) / 2, 0), c, M("powder_grey"), origin="bottom", parent=root)
    # ceiling tiles (instanced)
    gx, gy = h["column_grid_x_m"], h["column_grid_y_m"]
    tile = ceiling_tile(lit)
    nx = int(math.ceil(L / gx))
    ny = int(math.ceil(W / gy))
    for i in range(nx if ceiling else 0):
        for j in range(ny):
            instance_of(f"ceil_{i}_{j}", tile, (x0 + (i + 0.5) * gx, y0 + (j + 0.5) * gy, 0), c=c, parent=root)
    # columns between lines (on the bay boundaries)
    cs = h["column_size_m"]
    col_lib = library_collection("LIB_column")
    if not col_lib.objects:
        box("column", (cs, cs, H), (0, 0, 0), col_lib, M("powder_white"), origin="bottom", bevel=0.01)
        box("column_guard", (cs + 0.1, cs + 0.1, 0.9), (0, 0, 0), col_lib, M("powder_safety"), origin="bottom", bevel=0.01)
    xs = [x0 + gx * (i + 1) for i in range(nx - 1)]
    for k in range(-n_side, n_side + 1):
        yb = (k + 0.5) * ln["line_pitch_m"]
        for i, x in enumerate(xs[::2]):
            instance_of(f"col_{k}_{i}", col_lib, (x, yb, 0), c=c, parent=root)
    # per-line overhead cable trays + ducts + floor markings
    tray_lib = library_collection("LIB_tray")
    if not tray_lib.objects:
        tw = h["cable_tray_width_m"]
        seg = 12.0
        box("tray_bottom", (seg, tw, 0.005), (0, 0, 0), tray_lib, M("steel_stainless"))
        for s_ in (-1, 1):
            box(f"tray_side{s_}", (seg, 0.005, 0.08), (0, s_ * tw / 2, 0), tray_lib, M("steel_stainless"), origin="bottom")
        for k_ in range(4):
            box(f"cable{k_}", (seg, 0.025, 0.025), (0, -tw / 2 + 0.05 + k_ * 0.07, 0.015), tray_lib, M("cable_grey"))
        cyl("duct", h["duct_diameter_m"] / 2, seg, (-seg / 2, 0, h["duct_height_m"] - h["cable_tray_height_m"]), tray_lib,
            M("steel_stainless"), 24, rot=(0, math.pi / 2, 0))
        box("hanger", (0.03, tw + 0.1, 0.03), (0, 0, 0.6), tray_lib, M("steel_stainless"))
        box("rod", (0.012, 0.012, H - h["cable_tray_height_m"]), (0, -tw / 2 - 0.04, 0), tray_lib, M("steel_stainless"), origin="bottom")
    n_seg = int(math.ceil(ln["length_m"] / 12.0))
    for k in range(-n_side, n_side + 1):
        y = k * ln["line_pitch_m"]
        for i in range(n_seg):
            instance_of(f"tray_{k}_{i}", tray_lib, (6.0 + i * 12.0, y - 0.9, h["cable_tray_height_m"]), c=c, parent=root)
        lw = h["markings"]["line_width_m"]
        for off in (ln["agv_lane_offset_m"] - ln["agv_lane_width_m"] / 2, ln["agv_lane_offset_m"] + ln["agv_lane_width_m"] / 2):
            plane(f"lane_{k}_{off:.1f}", ln["length_m"] + 6, lw, (ln["length_m"] / 2, y + off, 0.0008), c, M("paint_lane"), parent=root)
        for off in (-1.35, 1.35):
            plane(f"safety_{k}_{off:.1f}", ln["length_m"], lw * 1.6, (ln["length_m"] / 2, y + off, 0.0008), c, M("paint_safety"),
                  parent=root)
    return root
