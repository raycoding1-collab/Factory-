"""Phone mainboard + sub-board: panel, ENIG pads, solder-paste bricks, chip passives,
ICs, shield cans and BTB receptacles. Thousands of parts are Geometry-Nodes instances
of unit meshes (scaled per instance) with per-instance placement jitter.
"""
import math

import bmesh
import bpy
import numpy as np

from build.common import (S, box, coll, empty, gn_points_instancer, library_collection, mesh_from, obj_from_mesh,
                          rng, set_mat)
from build.materials import M

# library child order (instance index)
LIB = ["pad", "paste", "chip_cap", "chip_res", "ic", "fillet", "ball"]


def _unit_chip(name, body_mat):
    """1 x 1 x 1 chip (x = length) with metallised end terminals (20 % each end)."""
    bm = bmesh.new()
    t = 0.2
    def blk(x0, x1, mi):
        r = bmesh.ops.create_cube(bm, size=1.0)
        vs = r["verts"]
        for v in vs:
            v.co.x = x0 + (v.co.x + 0.5) * (x1 - x0)
            v.co.z += 0.5
        for f in {f for v in vs for f in v.link_faces}:
            f.material_index = mi
    blk(-0.5, -0.5 + t, 1)
    blk(-0.5 + t, 0.5 - t, 0)
    blk(0.5 - t, 0.5, 1)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(body_mat)
    me.materials.append(M("chip_terminal"))
    o = bpy.data.objects.new(name, me)
    m = o.modifiers.new("Bevel", "BEVEL")
    m.width = 0.06
    m.segments = 2
    m.affect = "EDGES"
    return o


def _unit_paste(name):
    """Stencil-printed brick: slightly domed, bevelled top (unit size, base at z=0)."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.z += 0.5
        if v.co.z > 0.9:
            v.co.x *= 0.92
            v.co.y *= 0.92
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    md = o.modifiers.new("Bevel", "BEVEL")
    md.width = 0.18
    md.segments = 3
    me.shade_smooth()
    me.materials.append(M("solder_paste"))
    return o


def _unit_fillet(name):
    """Reflowed solder fillet against a chip terminal (concave meniscus), unit box."""
    n = 10
    verts, faces = [], []
    prof = []
    for i in range(n + 1):
        u = i / n
        # meniscus: height falls from 1 at the terminal (x=0) to 0.05 at the pad end (x=1)
        prof.append((u, 0.05 + 0.95 * (1 - u) ** 2))
    for y in (-0.5, 0.5):
        for x, z in prof:
            verts.append((x - 0.5, y, z))
        for x, z in prof:
            verts.append((x - 0.5, y, 0.0))
    m = n + 1
    # side faces
    for side in (0, 1):
        off = side * 2 * m
        for i in range(n):
            a, b = off + i, off + i + 1
            c_, d = off + m + i + 1, off + m + i
            faces.append((a, b, c_, d) if side else (d, c_, b, a))
    # top surface strips
    for i in range(n):
        faces.append((i, 2 * m + i, 2 * m + i + 1, i + 1))
    me = mesh_from(name, verts, faces, smooth=True)
    me.materials.append(M("solder"))
    return bpy.data.objects.new(name, me)


def library():
    lib = library_collection("LIB_pcb")
    if len(lib.objects):
        return lib
    objs = []
    for nm in LIB:
        if nm == "pad":
            me = bpy.data.meshes.new("u_pad")
            bm = bmesh.new()
            bmesh.ops.create_cube(bm, size=1.0)
            for v in bm.verts:
                v.co.z += 0.5
            bm.to_mesh(me)
            bm.free()
            me.materials.append(M("enig"))
            o = bpy.data.objects.new("u_pad", me)
        elif nm == "paste":
            o = _unit_paste("u_paste")
        elif nm == "chip_cap":
            o = _unit_chip("u_chip_cap", M("chip_cap"))
        elif nm == "chip_res":
            o = _unit_chip("u_chip_res", M("chip_res"))
        elif nm == "ic":
            me = bpy.data.meshes.new("u_ic")
            bm = bmesh.new()
            bmesh.ops.create_cube(bm, size=1.0)
            for v in bm.verts:
                v.co.z += 0.5
            bm.to_mesh(me)
            bm.free()
            me.materials.append(M("ic_mold"))
            o = bpy.data.objects.new("u_ic", me)
            md = o.modifiers.new("Bevel", "BEVEL")
            md.width = 0.02
            md.segments = 2
        elif nm == "fillet":
            o = _unit_fillet("u_fillet")
        elif nm == "ball":
            me = bpy.data.meshes.new("u_ball")
            bm = bmesh.new()
            bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=6, radius=0.5)
            for v in bm.verts:
                v.co.z = max(v.co.z, 0.0) + 0.0
            bm.to_mesh(me)
            bm.free()
            me.shade_smooth()
            me.materials.append(M("solder"))
            o = bpy.data.objects.new("u_ball", me)
        # children order must follow LIB: name them sortably
        o.name = f"{LIB.index(nm):02d}_{nm}"
        lib.objects.link(o)
        objs.append(o)
    return lib


from anim.pcb_layout import board_outline, generate, _pads_for, _inside  # noqa: E402


def board_substrate(name, which, c, parent=None):
    """Board outline as a mesh (rectangle minus camera cutout) with soldermask material."""
    w, l, cut = board_outline(which)
    t = S()["pcb"]["thickness_mm"] / 1000
    w, l = w / 1000, l / 1000
    if cut:
        cx0, cy0, cx1, cy1 = [v / 1000 for v in cut]
        outline = [(-w / 2, -l / 2), (w / 2, -l / 2), (w / 2, l / 2), (cx1, l / 2), (cx1, cy0), (-w / 2, cy0)]
    else:
        outline = [(-w / 2, -l / 2), (w / 2, -l / 2), (w / 2, l / 2), (-w / 2, l / 2)]
    from build.common import prism_mesh
    me = prism_mesh(outline, t, -t)
    o = obj_from_mesh(name, me, c, M("soldermask"), parent=parent)
    md = o.modifiers.new("Bevel", "BEVEL")
    md.width = 0.00008
    md.segments = 1
    return o


def populate(name, comps, c, parent=None, state="placed", side="top", appear=None, z_flip=False,
             include_pads=True):
    """Instance pads / paste / components / fillets for a component list.

    state: 'bare' (pads only) | 'pasted' | 'placed' (paste + parts) | 'reflowed' (fillets + parts)
    appear: optional dict comp_index -> frame (components hidden before that frame).
    Returns the instancer objects.
    """
    pcb = S()["pcb"]
    lib = library()
    idx_of = {nm: i for i, nm in enumerate(LIB)}
    r = rng("pop", name)
    tol = pcb["placement_tolerance_mm"] / 1000 / 3.0      # 25 um is 3 sigma
    rj = math.radians(pcb["rotation_jitter_deg"]) / 3.0
    st_h = pcb["stencil_thickness_mm"] / 1000
    sgn = -1.0 if z_flip else 1.0
    P, ROT, SCL, IDX, APP = [], [], [], [], []

    def add(kind, x, y, z, rz, sx, sy, sz, ap=None, rx=0.0):
        P.append((x, y, sgn * z))
        ROT.append((math.pi if z_flip else rx, 0.0, rz))
        SCL.append((sx, sy, sz))
        IDX.append(idx_of[kind])
        APP.append(-1e9 if ap is None else ap)

    cu = 0.000018
    for ci, comp in enumerate(comps):
        pads = _pads_for(comp)
        if include_pads:
            for (x, y, a, b) in pads:
                add("pad", x, y, 0.0, 0.0, a, b, cu)
        if state in ("pasted", "placed") and comp["kind"] != "ic" or (state in ("pasted",) and comp.get("name") == "soc"):
            for (x, y, a, b) in pads:
                hj = 1.0 + r.uniform(-1, 1) * pcb["paste_height_jitter"]
                ox, oy = r.normal(0, 0.000006, 2)
                add("paste", x + ox, y + oy, cu, r.normal(0, 0.01), a * pcb["paste_shrink"], b * pcb["paste_shrink"], st_h * hj)
        ap = None if appear is None else appear.get(ci)
        if state in ("placed", "reflowed"):
            L_, W_, H_ = comp["size"]
            x, y = comp["pos"]
            dx, dy = r.normal(0, tol, 2)
            drz = r.normal(0, rj)
            base = cu + (st_h * 0.55 if state == "placed" else 0.00004)
            if comp["kind"] in ("chip_cap", "chip_res"):
                add(comp["kind"], x + dx, y + dy, base, comp["rot"] + drz, L_, W_, H_, ap)
                if state == "reflowed":
                    for s in (-1, 1):
                        fx = x + s * L_ * 0.5 * math.cos(comp["rot"]) + s * L_ * 0.12 * math.cos(comp["rot"])
                        fy = y + s * L_ * 0.5 * math.sin(comp["rot"]) + s * L_ * 0.12 * math.sin(comp["rot"])
                        add("fillet", fx, fy, cu, comp["rot"] + (0 if s > 0 else math.pi), L_ * 0.28, W_ * 1.05, H_ * 0.7, ap)
            elif comp["kind"] == "ic":
                add("ic", x + dx, y + dy, base + (0.00025 if comp.get("name") == "soc" else 0.0), comp["rot"] + drz, L_, W_, H_, ap)
    objs = []
    if P:
        o = gn_points_instancer(name, np.array(P), lib, c, attrs={"rot": np.array(ROT), "scl": np.array(SCL),
                                                               "idx": np.array(IDX)},
                                appear_frame=np.array(APP) if appear is not None else None)
        if parent is not None:
            o.parent = parent
        objs.append(o)
    return objs


def shield_cans(name, which, side, c, parent=None):
    pcb = S()["pcb"]
    if not (which == "main" and side == "top"):
        return []
    h = pcb["shield_can_height_mm"] / 1000
    out = []
    for nm, w, l, x, y in pcb["cans_main_top"]:
        o = box(f"{name}_{nm}", (w / 1000, l / 1000, h), (x / 1000, y / 1000, 0.00002), c, M("shield_can"), bevel=0.0002,
                origin="bottom", parent=parent)
        out.append(o)
    return out


def btb_receptacles(name, comps, c, parent=None):
    out = []
    for comp in comps:
        if comp["kind"] != "btb":
            continue
        L_, W_, H_ = comp["size"]
        x, y = comp["pos"]
        o = box(f"{name}_{comp['name']}", (L_, W_, H_), (x, y, 0.00002), c, M("connector_plastic"), bevel=0.00008,
                origin="bottom", rot=(0, 0, comp["rot"]), parent=parent)
        # contact rows (metal) on top
        box(f"{name}_{comp['name']}_pins", (L_ * 0.9, W_ * 0.35, 0.00005), (0, 0, H_), c, M("enig"), origin="bottom", parent=o)
        out.append(o)
    return out


def build_board(name, which, c, parent=None, state="reflowed", sides=("top", "bottom"), appear=None):
    """Full board: substrate + both sides populated. Origin: top copper surface centre."""
    root = empty(name, (0, 0, 0), c=c, parent=parent, size=0.01)
    board_substrate(name + "_sub", which, c, parent=root)
    t = S()["pcb"]["thickness_mm"] / 1000
    comps = {}
    for side in sides:
        if which == "sub" and side == "bottom":
            continue
        cl = generate(which, side)
        comps[side] = cl
        if side == "top":
            populate(name + "_top", cl, c, parent=root, state=state, appear=appear)
            shield_cans(name + "_can", which, side, c, parent=root)
            btb_receptacles(name + "_btb", cl, c, parent=root)
        else:
            holder = empty(name + "_bot", (0, 0, -t), c=c, parent=root, size=0.005)
            populate(name + "_bottom", cl, c, parent=holder, state=state, z_flip=True)
    return root, comps
