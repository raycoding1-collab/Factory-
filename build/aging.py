"""Aging chamber: two rack walls of upright phones with lit displays facing the aisle
(2,520 slots, instanced), aisle loader gantry, chamber shell."""
import math

import bpy
import numpy as np

from anim.spec import S
from anim.stations.testers import aging_slots
from anim.takt import aging_geometry
from build.common import box, cyl, empty, gn_points_instancer, library_collection, plane, rng, rounded_box
from build.materials import M, emit
from build.screens import phone_screen_material


def phone_lite_library():
    """Cheap upright phone for racks: body + screen plane using the pattern atlas."""
    lib = bpy.data.collections.get("LIB_phone_lite")
    if lib:
        return lib
    lib = library_collection("LIB_phone_lite")
    L, W, T = [v / 1000 for v in S()["phone"]["body_mm"]]
    mat, pages = phone_screen_material()
    for p in range(pages):
        o = rounded_box(f"{p:02d}_lite_body", W, T, L, 0.0015, (0, 0, 0), lib, M("alu_frame_phone"), n_corner=3)
        scr = rounded_box(f"{p:02d}_lite_screen", W - 0.0012, 0.0002, L - 0.0012, 0.0005, (0, -T / 2 - 0.0001, 0.0006), lib, mat,
                          n_corner=2)
        scr.parent = o
        # per-variant page (atlas column) and brightness through object properties
        scr["page"] = float(p)
        scr["emit"] = 1.0
        # UVs: map the screen face (y-facing) to the atlas page
        me = scr.data
        if not me.uv_layers:
            me.uv_layers.new(name="UVMap")
        uv = me.uv_layers[0]
        for poly in me.polygons:
            for li in poly.loop_indices:
                v = me.vertices[me.loops[li].vertex_index].co
                uv.data[li].uv = ((v.x + W / 2) / W, (v.z + L / 2) / L)
    return lib


def build_aging(st, c, detail="medium"):
    sp = S()
    a = sp["layout"]["aging"]
    g = aging_geometry()
    root = empty(f"STN_{st.id}", (st.xc, 0, 0), c=c, size=0.1)
    Lc = g["length_m"]
    H = st.H
    # chamber shell: floor, walls behind racks, ceiling with dim lights, end portals
    for wall in (1, -1):
        y = wall * (a["aisle_m"] / 2 + a["rack_depth_m"] + 0.02)
        box(f"{st.id}_wall{wall}", (Lc + 0.8, 0.05, H), (0, y, 0), c, M("powder_dark"), origin="bottom", parent=root)
        # rack shelves (one per row) and uprights
        for row in range(a["rows"] + 1):
            z = a["first_row_z_m"] - a["slot_pitch_m"][1] / 2 + row * a["slot_pitch_m"][1] + 0.005
            box(f"{st.id}_shelf{wall}_{row}", (Lc, a["rack_depth_m"], 0.01),
                (0, wall * (a["aisle_m"] / 2 + a["rack_depth_m"] / 2), z), c, M("powder_grey"), origin="bottom", parent=root)
        for k in range(int(Lc / 0.9) + 1):
            box(f"{st.id}_up{wall}_{k}", (0.03, a["rack_depth_m"], H - 0.2), (-Lc / 2 + k * 0.9, wall * (a["aisle_m"] / 2 + a["rack_depth_m"] / 2),
                0.1), c, M("alu_extrusion"), origin="bottom", parent=root)
    box(f"{st.id}_ceil", (Lc + 0.8, a["aisle_m"] + 2 * a["rack_depth_m"] + 0.1, 0.05), (0, 0, H), c, M("powder_dark"), origin="bottom",
        parent=root)
    plane(f"{st.id}_floor", Lc + 0.8, a["aisle_m"] + 2 * a["rack_depth_m"], (0, 0, 0.002), c, M("esd_floor"), parent=root)
    # phones (instances): display faces the aisle
    lib = phone_lite_library()
    slots = aging_slots()
    r = rng("aging")
    pages = len(lib.objects) // 2
    P, ROT, IDX = [], [], []
    occupied = r.random(len(slots)) < (g["in_process"] / g["capacity"])
    for (wall, col, row, x, y, z), occ in zip(slots, occupied):
        if not occ:
            continue
        P.append((x, y, z))
        ROT.append((0, 0, 0 if wall > 0 else math.pi))
        IDX.append(int(r.integers(pages)) if r.random() < 0.25 else int(r.integers(6)))
    inst = gn_points_instancer(f"{st.id}_phones", np.array(P), _only_bodies(lib), c,
                               attrs={"rot": np.array(ROT), "idx": np.array(IDX)})
    inst.parent = root
    # aisle loader: vertical column on a floor rail with a fork carriage
    loader = empty(f"{st.id}_loader", (Lc / 2 - 0.3, 0, 0), c=c, parent=root, size=0.05)
    box(f"{st.id}_lcol", (0.10, 0.10, H - 0.15), (0, 0, 0.05), c, M("powder_white"), bevel=0.006, origin="bottom", parent=loader)
    lcar = empty(f"{st.id}_lcar", (0, 0, 1.2), c=c, parent=loader, size=0.03)
    box(f"{st.id}_lfork", (0.12, 0.5, 0.03), (0, 0, 0), c, M("alu_anodized"), bevel=0.003, parent=lcar)
    box(f"{st.id}_lrail", (Lc, 0.06, 0.05), (0, 0, 0), c, M("alu_extrusion"), origin="bottom", parent=root)
    return {"root": root, "loader": loader, "lcar": lcar, "count": len(P)}


def _only_bodies(lib):
    """Collection of the body objects (screens are their children) for the instancer."""
    sub = bpy.data.collections.get("LIB_phone_lite_bodies")
    if sub:
        return sub
    sub = library_collection("LIB_phone_lite_bodies")
    for o in sorted(lib.objects, key=lambda o: o.name):
        if o.name.endswith("_lite_body"):
            sub.objects.link(o)
            for ch in o.children:
                sub.objects.link(ch)
    return sub
