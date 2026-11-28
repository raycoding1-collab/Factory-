"""Unbranded flat 6.3-inch phone: 151.1 x 71.8 x 8.06 mm, built part by part.

Phone-local frame: origin at the centre of the display (front) face, x across the width,
y along the length (top = +y), z through the thickness toward the back (back glass at
z = 8.06 mm). On the line the phone lies display-down, so local z is world up.
"""
import math

import bmesh
import bpy
import numpy as np

from build.common import (S, box, coll, curve_tube, cyl, empty, library_collection, instance_of, mesh_from, mm,
                          obj_from_mesh, prism_mesh, rounded_box, rounded_rect_outline, rng, set_mat, text, torus)
from build.materials import M, emit, oled_material
from build import pcb as pcbmod


def P():
    return S()["phone"]


def dims():
    p = P()
    L, W, T = mm(p["body_mm"])
    return W, L, T          # x width, y length, z thickness


def ring_mesh(outer, inner, h, z0=0.0):
    bm = bmesh.new()
    ob = [bm.verts.new((x, y, z0)) for x, y in outer]
    ot = [bm.verts.new((x, y, z0 + h)) for x, y in outer]
    ib = [bm.verts.new((x, y, z0)) for x, y in inner]
    it = [bm.verts.new((x, y, z0 + h)) for x, y in inner]
    n = len(outer)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((ob[i], ob[j], ot[j], ot[i]))          # outer wall
        bm.faces.new((ib[j], ib[i], it[i], it[j]))          # inner wall
        bm.faces.new((ot[i], ot[j], it[j], it[i]))          # top
        bm.faces.new((ob[j], ob[i], ib[i], ib[j]))          # bottom
    me = bpy.data.meshes.new("ring")
    bm.to_mesh(me)
    bm.free()
    return me


def z_levels():
    p = P()
    W, L, T = dims()
    cg = p["cover_glass_mm"] / 1000
    dp = p["display_panel_mm"] / 1000
    mp = p["midplate_mm"] / 1000
    bg = p["back_glass_mm"] / 1000
    lay = p["internal_layout_mm"]
    z = {
        "glass0": 0.0, "glass1": cg, "panel1": cg + dp, "mid0": cg + dp, "mid1": cg + dp + mp,
        "ring1": T - bg, "back1": T,
    }
    z["board_bottom"] = z["mid1"] + lay["board_standoff"] / 1000
    z["board_top"] = z["board_bottom"] + S()["pcb"]["thickness_mm"] / 1000
    return z


def part_positions():
    """Centres (x, y) in metres of internal parts, from the stack-up in the spec."""
    p = P()
    W, L, T = dims()
    lay = p["internal_layout_mm"]
    wall = p["frame_wall_mm"] / 1000
    gap = lay["gap"] / 1000
    top_in = L / 2 - wall
    mb_l = lay["mainboard"][1] / 1000
    bat_l = lay["battery"][0] / 1000
    sb_l = lay["subboard"][1] / 1000
    y_mb = top_in - gap - mb_l / 2
    y_bat = y_mb - mb_l / 2 - gap - bat_l / 2
    y_sb = y_bat - bat_l / 2 - gap - sb_l / 2
    ci = p["camera_island"]
    iw, il = mm(ci["size_mm"])
    x_isl = -W / 2 + ci["offset_from_left_mm"] / 1000 + iw / 2
    y_isl = L / 2 - ci["offset_from_top_mm"] / 1000 - il / 2
    return {"mainboard": (0.0, y_mb), "battery": (0.0, y_bat), "subboard": (0.0, y_sb), "island": (x_isl, y_isl)}


def screw_positions():
    """8 screw positions (phone coords, m) on the mainboard/sub-board brackets."""
    x0, y0 = part_positions()["mainboard"]
    xs, ys = part_positions()["subboard"]
    lay = P()["internal_layout_mm"]
    w, l = mm(lay["mainboard"])
    cw, cl = mm(lay["camera_cutout"])
    pts = [(w / 2 - 0.0025, l / 2 - 0.0025), (w / 2 - 0.0025, -l / 2 + 0.0025), (-w / 2 + 0.0025, -l / 2 + 0.0025),
           (-w / 2 + cw + 0.0025, l / 2 - 0.0025), (-w / 2 + 0.0025, l / 2 - cl - 0.0025), (0.004, -l / 2 + 0.003)]
    out = [(x0 + a, y0 + b) for a, b in pts]
    sw = mm(lay["subboard"][0])
    out += [(xs - sw / 2 + 0.003, ys), (xs + sw / 2 - 0.003, ys)]
    return out[: P()["screws"]["count"]]


def adhesive_path(n=240):
    """Closed bead path along the top face of the frame wall (phone coords)."""
    p = P()
    W, L, T = dims()
    wall = p["frame_wall_mm"] / 1000
    r = p["corner_radius_mm"] / 1000
    ins = wall * 0.5
    pts = rounded_rect_outline(W - 2 * ins, L - 2 * ins, r - ins, 12)
    pts = np.array(pts)
    # resample uniformly by arc length, start at the bottom-centre
    seg = np.linalg.norm(np.diff(np.vstack([pts, pts[:1]]), axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    closed = np.vstack([pts, pts[:1]])
    t = np.linspace(0, s[-1], n, endpoint=False)
    x = np.interp(t, s, closed[:, 0])
    y = np.interp(t, s, closed[:, 1])
    k = int(np.argmin(np.abs(x) + (y > 0) * 10))
    x, y = np.roll(x, -k), np.roll(y, -k)
    z = np.full(n, z_levels()["ring1"])
    return np.stack([x, y, z], axis=1), s[-1]


# ----------------------------------------------------------------------------- parts
def frame_part(name, c, parent):
    p = P()
    W, L, T = dims()
    z = z_levels()
    r = p["corner_radius_mm"] / 1000
    wall = p["frame_wall_mm"] / 1000
    nc = 14
    outer = rounded_rect_outline(W, L, r, nc)
    lip = 0.0005
    inner_front = rounded_rect_outline(W - 2 * lip, L - 2 * lip, r - lip, nc)
    inner = rounded_rect_outline(W - 2 * wall, L - 2 * wall, r - wall, nc)
    root = empty(name, (0, 0, 0), c=c, parent=parent, size=0.01)
    front = obj_from_mesh(name + "_front", ring_mesh(outer, inner_front, z["mid0"], 0.0), c, M("alu_frame_phone"), parent=root)
    main = obj_from_mesh(name + "_ring", ring_mesh(outer, inner, z["ring1"] - z["mid0"], z["mid0"]), c, M("alu_frame_phone"), parent=root)
    for o in (front, main):
        md = o.modifiers.new("Bevel", "BEVEL")
        md.width = p["edge_radius_mm"] / 1000 * 0.5
        md.segments = 3
        md.limit_method = "ANGLE"
        md.angle_limit = math.radians(50)
        md.harden_normals = True
        o.data.shade_smooth()
    mid = obj_from_mesh(name + "_midplate", prism_mesh(rounded_rect_outline(W - 2 * wall + 0.0002, L - 2 * wall + 0.0002, r - wall, nc),
                                                          z["mid1"] - z["mid0"], z["mid0"]), c, M("alu_anodized"), parent=root)
    # antenna split lines (polymer inserts across the band), buttons, port, speaker holes
    for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        box(f"{name}_ant{sx}{sy}", (0.0009, 0.0014, z["ring1"] - 0.0006), (sx * (W / 2 - 0.0006), sy * (L / 2 - 0.016), 0.0003), c,
            M("pom_black"), origin="bottom", parent=root)
    btn = [(0.034, 0.018), (0.052, 0.026)]       # (y centre, length): power, volume
    for i, (yc, bl) in enumerate(btn):
        rounded_box(f"{name}_btn{i}", 0.0007, bl, 0.0024, 0.00034, (W / 2 + 0.00025, yc, (z["ring1"] - 0.0024) / 2 + 0.0008), c,
                    M("alu_frame_phone"), parent=root)
    # recessed openings: dark inserts whose outer face sits 0.05 mm inside the band
    rounded_box(name + "_usbc", 0.0089, 0.0032, 0.0012, 0.0015, (0, -L / 2 + 0.00005, z["ring1"] / 2), c,
                M("ic_mold"), parent=root, rot=(-math.pi / 2, 0, 0))
    for i in range(6):
        cyl(f"{name}_spk{i}", 0.00055, 0.001, (0.011 + i * 0.0018, -L / 2 + 0.00005, z["ring1"] / 2), c, M("ic_mold"), 12,
            rot=(-math.pi / 2, 0, 0), parent=root)
    return root


def display_part(name, c, parent, lit=None):
    p = P()
    W, L, T = dims()
    z = z_levels()
    r = p["corner_radius_mm"] / 1000
    root = empty(name, (0, 0, 0), c=c, parent=parent, size=0.01)
    ins = 0.0005
    g = rounded_box(name + "_glass", W - 2 * ins, L - 2 * ins, z["glass1"], r - ins, (0, 0, 0), c, M("glass_cover"),
                    bevel=0.00025, seg=3, parent=root)
    bd = p["display_border_mm"] / 1000
    pan_mat = lit if lit is not None else M("oled_off")
    pan = rounded_box(name + "_panel", W - 2 * ins - 0.0002, L - 2 * ins - 0.0002, z["panel1"] - z["glass1"], r - ins,
                      (0, 0, z["glass1"]), c, pan_mat, parent=root)
    emit(pan, 1.0)
    # printed black border under the glass (frit)
    outer = rounded_rect_outline(W - 2 * ins - 0.0003, L - 2 * ins - 0.0003, r - ins, 14)
    inner = rounded_rect_outline(W - 2 * ins - 2 * bd, L - 2 * ins - 2 * bd, r - bd, 14)
    obj_from_mesh(name + "_border", ring_mesh(outer, inner, 0.00002, z["glass1"] - 0.00003), c, M("oled_off"), parent=root)
    # front camera punch-hole
    cyl(name + "_punch", 0.0016, 0.0003, (0, L / 2 - 0.0062, z["glass1"] - 0.0002), c, M("lens_glass"), 24, parent=root)
    return root, pan


def back_glass_part(name, c, parent):
    p = P()
    W, L, T = dims()
    z = z_levels()
    r = p["corner_radius_mm"] / 1000
    ci = p["camera_island"]
    root = empty(name, (0, 0, z["ring1"]), c=c, parent=parent, size=0.01)
    ins = 0.0004
    rounded_box(name + "_glass", W - 2 * ins, L - 2 * ins, z["back1"] - z["ring1"], r - ins, (0, 0, 0), c, M("glass_back"),
                bevel=0.00035, seg=3, parent=root)
    xi, yi = part_positions()["island"]
    iw, il = mm(ci["size_mm"])
    ir = ci["corner_radius_mm"] / 1000
    rh = ci["raise_mm"] / 1000
    t = z["back1"] - z["ring1"]
    isl = rounded_box(name + "_island", iw, il, rh, ir, (xi, yi, t), c, M("alu_frame_phone"), bevel=0.0006, seg=3, parent=root)
    lenses = ci["lenses_mm"]
    spots = [(0.0, il * 0.22, lenses[0]), (-iw * 0.24, -il * 0.24, lenses[1]), (iw * 0.24, -il * 0.24, lenses[2])]
    for i, (dx, dy, d) in enumerate(spots):
        R = d / 2000
        cyl(f"{name}_ring{i}", R, rh + 0.00025, (xi + dx, yi + dy, t), c, M("ceramic_lens_ring"), 48, parent=root, bevel=0.0002)
        cyl(f"{name}_lens{i}", R * 0.78, 0.0002, (xi + dx, yi + dy, t + rh + 0.0001), c, M("lens_glass"), 48, parent=root)
        torus(f"{name}_lensrim{i}", R * 0.86, 0.00025, (xi + dx, yi + dy, t + rh + 0.00027), c, M("steel_stainless"), parent=root,
              maj=48, mnr=8)
    fd = ci["flash_mm"] / 1000
    cyl(name + "_flash", fd / 2, 0.0002, (xi + iw / 2 + 0.005, yi + il / 2 - 0.004, t), c, M("pom_white"), 24, parent=root)
    cyl(name + "_mic", 0.0004, 0.0002, (xi + iw / 2 + 0.005, yi + il / 2 - 0.0105, t), c, M("ic_mold"), 12, parent=root)
    return root


def battery_part(name, c, parent):
    p = P()
    lay = p["internal_layout_mm"]
    bl, bw, bt = mm(lay["battery"])
    z = z_levels()
    x, y = part_positions()["battery"]
    root = empty(name, (x, y, z["mid1"]), c=c, parent=parent, size=0.01)
    rounded_box(name + "_cell", bw, bl, bt, 0.0015, (0, 0, 0), c, M("battery_wrap"), bevel=0.0006, seg=3, parent=root)
    box(name + "_label", (bw * 0.6, bl * 0.3, 0.00003), (0, -bl * 0.1, bt), c, M("label_white"), origin="bottom", parent=root)
    text(name + "_txt", f"Li-ion  3.89V  {p['internal_layout_mm']['battery_capacity_mah']}mAh", 0.0022, (0, -bl * 0.1, bt + 0.00004),
         c=c, mat=M("powder_dark"), parent=root)
    for sx in (-1, 1):
        box(f"{name}_tab{sx}", (0.007, 0.012, 0.00008), (sx * bw * 0.3, -bl / 2 - 0.004, 0.0), c, M("pull_tab"), origin="bottom",
            parent=root)
    # protection board + FPC tail toward the battery BTB on the mainboard
    box(name + "_pcm", (bw * 0.55, 0.004, 0.0012), (0, bl / 2 - 0.002, bt * 0.25), c, M("soldermask"), origin="bottom", parent=root)
    return root


def camera_modules_part(name, c, parent):
    z = z_levels()
    xi, yi = part_positions()["island"]
    ci = P()["camera_island"]
    iw, il = mm(ci["size_mm"])
    root = empty(name, (0, 0, 0), c=c, parent=parent, size=0.01)
    spots = [(0.0, il * 0.22, 0.0145, 0.0145), (-iw * 0.24, -il * 0.24, 0.0105, 0.0105), (iw * 0.24, -il * 0.24, 0.0105, 0.0105)]
    top = z["ring1"] - 0.0002
    for i, (dx, dy, a, b) in enumerate(spots):
        h = top - z["mid1"]
        box(f"{name}_mod{i}", (a, b, h), (xi + dx, yi + dy, z["mid1"]), c, M("black_anodized"), bevel=0.0004, origin="bottom",
            parent=root)
        cyl(f"{name}_barrel{i}", a * 0.32, 0.0006, (xi + dx, yi + dy, top), c, M("ic_mold"), 32, parent=root)
    return root


def fpc_ribbon(name, pts, c, parent, width=None):
    """Bendable FPC: a Bezier ribbon (width x thickness) whose points can be animated."""
    p = P()["fpc"]
    w = width or p["width_mm"] / 1000
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.extrude = w / 2
    cu.twist_mode = "Z_UP"
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)
    for bp, q in zip(sp.bezier_points, pts):
        bp.co = q
        bp.handle_left_type = bp.handle_right_type = "AUTO"
        bp.tilt = math.pi / 2          # lay the ribbon flat (width horizontal)
    cu.resolution_u = 16
    o = bpy.data.objects.new(name, cu)
    c.objects.link(o)
    cu.materials.append(M("fpc"))
    o.parent = parent
    so = o.modifiers.new("Solidify", "SOLIDIFY")
    so.thickness = p["thickness_mm"] / 1000
    return o


def btb_plug(name, c, parent, loc=(0, 0, 0), rot=0.0):
    b = P()["btb"]
    pl = mm(b["plug_mm"])
    o = box(name, (pl[0], pl[1], pl[2]), loc, c, M("connector_plastic"), bevel=0.00008, origin="top", rot=(0, 0, rot), parent=parent)
    box(name + "_stiff", (pl[0] * 1.25, pl[1] * 2.2, 0.0002), (0, 0, 0.0), c, M("steel_plate"), origin="bottom", parent=o)
    return o


def btb_targets():
    """World-in-phone positions of the three BTB receptacles (top of receptacle)."""
    xm, ym = part_positions()["mainboard"]
    z = z_levels()
    rec = mm(P()["btb"]["receptacle_mm"])
    out = {}
    for nm, x, y, rd in S()["pcb"]["btb_main_top"]:
        out[nm] = (xm + x / 1000, ym + y / 1000, z["board_top"] + rec[2] + 0.00002, math.radians(rd))
    return out


def fpc_parts(name, c, parent, buckled=None):
    """Display, battery and sub-board FPCs ending in BTB plugs.
    buckled: set of connector names already pressed home."""
    buckled = buckled or set()
    root = empty(name, (0, 0, 0), c=c, parent=parent, size=0.01)
    tg = btb_targets()
    z = z_levels()
    plugs, ribbons = {}, {}
    pl = mm(P()["btb"]["plug_mm"])
    lift = 0.0012
    starts = {
        "btb_display": (tg["btb_display"][0], tg["btb_display"][1] - 0.012, z["mid1"] + 0.0001),
        "btb_battery": (tg["btb_battery"][0], tg["btb_battery"][1] - 0.010, z["mid1"] + 0.0046),
        "btb_subflex": (tg["btb_subflex"][0] + 0.002, tg["btb_subflex"][1] - 0.03, z["board_top"] + 0.0002),
    }
    for nm, (x, y, zt, rot) in tg.items():
        seated = nm in buckled
        dz = 0.0 if seated else lift
        dxy = (0.0, 0.0) if seated else (0.0004, -0.0006)
        end = (x + dxy[0], y + dxy[1], zt + pl[2] + dz)
        sx, sy, sz = starts[nm]
        mid = ((sx + end[0]) / 2, (sy + end[1]) / 2, max(sz, end[2]) + 0.0015)
        rib = fpc_ribbon(f"{name}_{nm}_fpc", [(sx, sy, sz), mid, (end[0], end[1] - pl[1] * 0.2, end[2] + 0.0002)], c, root,
                         width=pl[1] * 1.6 if nm != "btb_display" else P()["fpc"]["width_mm"] / 1000 * 0.6)
        plug = btb_plug(f"{name}_{nm}_plug", c, root, (end[0], end[1], end[2]), rot)
        plugs[nm], ribbons[nm] = plug, rib
    return root, plugs, ribbons


def screws_part(name, c, parent, n=None):
    s = P()["screws"]
    z = z_levels()
    root = empty(name, (0, 0, 0), c=c, parent=parent, size=0.01)
    hd = s["head_d_mm"] / 1000
    out = []
    for i, (x, y) in enumerate(screw_positions()[: (s["count"] if n is None else n)]):
        o = cyl(f"{name}_{i}", hd / 2, 0.0005, (x, y, z["board_top"] + 0.0003), c, M("screw_steel"), 24, parent=root, bevel=0.0001)
        # cross recess
        box(f"{name}_{i}_x1", (hd * 0.55, hd * 0.12, 0.0002), (0, 0, 0.00035), c, M("ic_mold"), origin="bottom", parent=o)
        box(f"{name}_{i}_x2", (hd * 0.12, hd * 0.55, 0.0002), (0, 0, 0.00035), c, M("ic_mold"), origin="bottom", parent=o)
        out.append(o)
    # threaded bosses (brackets) they go into
    return root, out


def reinforcement_part(name, c, parent):
    """Steel plate over the AP shield can, foam pads, shock pads (stage 3)."""
    xm, ym = part_positions()["mainboard"]
    z = z_levels()
    pcb = S()["pcb"]
    hcan = pcb["shield_can_height_mm"] / 1000
    root = empty(name, (0, 0, 0), c=c, parent=parent, size=0.01)
    for nm, w, l, x, y in pcb["cans_main_top"]:
        box(f"{name}_{nm}_plate", ((w - 0.4) / 1000, (l - 0.4) / 1000, 0.00015), (xm + x / 1000, ym + y / 1000, z["board_top"] + hcan + 0.00002),
            c, M("steel_plate"), origin="bottom", parent=root)
        box(f"{name}_{nm}_foam", ((w - 4) / 1000, (l - 6) / 1000, 0.0008), (xm + x / 1000, ym + y / 1000, z["board_top"] + hcan + 0.00017),
            c, M("foam"), bevel=0.0001, origin="bottom", parent=root)
    for i, (dx, dy) in enumerate(((-0.02, -0.018), (0.024, 0.012))):
        box(f"{name}_pad{i}", (0.006, 0.006, 0.0006), (xm + dx, ym + dy, z["board_top"]), c, M("graphite_sheet"), origin="bottom",
            parent=root)
    return root


def boards_library():
    """Build the populated mainboard and sub-board once; phones use collection instances."""
    lib_m = bpy.data.collections.get("LIB_mainboard")
    if lib_m is None:
        lib_m = library_collection("LIB_mainboard")
        pcbmod.build_board("mainboard", "main", lib_m, state="reflowed")
        lib_s = library_collection("LIB_subboard")
        pcbmod.build_board("subboard", "sub", lib_s, state="reflowed", sides=("top",))
    return bpy.data.collections["LIB_mainboard"], bpy.data.collections["LIB_subboard"]


def mainboard_instance(name, c, parent, loc=None):
    lib_m, _ = boards_library()
    z = z_levels()
    x, y = part_positions()["mainboard"]
    loc = loc if loc is not None else (x, y, z["board_top"])
    return instance_of(name, lib_m, loc, c=c, parent=parent)


def subboard_instance(name, c, parent, loc=None):
    _, lib_s = boards_library()
    z = z_levels()
    x, y = part_positions()["subboard"]
    loc = loc if loc is not None else (x, y, z["board_top"])
    return instance_of(name, lib_s, loc, c=c, parent=parent)


STAGES = ["frame", "mainboard", "subboard", "camera", "battery", "btb", "screws", "speaker", "adhesive", "back_glass"]


def build_phone(name, c, upto="back_glass", loc=(0, 0, 0), rot=(0, 0, 0), parent=None, lit_display=None, include=None):
    """Assemble the phone up to (and including) a stage of the assembly sequence.
    include: optional explicit set of parts. Returns dict of part roots."""
    root = empty(name, loc, rot, c=c, parent=parent, size=0.02)
    k = STAGES.index(upto)
    have = set(STAGES[: k + 1]) if include is None else set(include)
    parts = {"root": root}
    parts["frame"] = frame_part(name + "_frame", c, root)
    parts["display"], parts["panel"] = display_part(name + "_disp", c, root, lit=lit_display)
    if "mainboard" in have:
        parts["mainboard"] = mainboard_instance(name + "_mb", c, root)
        parts["reinforce"] = reinforcement_part(name + "_reinf", c, root)
    if "subboard" in have:
        parts["subboard"] = subboard_instance(name + "_sb", c, root)
    if "camera" in have:
        parts["camera"] = camera_modules_part(name + "_cam", c, root)
    if "battery" in have:
        parts["battery"] = battery_part(name + "_bat", c, root)
    if "battery" in have:
        buckled = set(n for n, *_ in S()["pcb"]["btb_main_top"]) if "btb" in have else set()
        parts["fpc"], parts["plugs"], parts["ribbons"] = fpc_parts(name + "_fpc", c, root, buckled)
    if "screws" in have:
        parts["screws"] = screws_part(name + "_scr", c, root)[0]
    if "adhesive" in have:
        pts, _ = adhesive_path()
        bead = curve_tube(name + "_bead", [tuple(p_ + np.array([0, 0, 0.0002])) for p_ in pts[::6]] + [tuple(pts[0] + [0, 0, 0.0002])],
                          S()["motion"]["dispense"]["bead_d_m"] / 2, c, M("adhesive"), parent=root, bevel_res=3)
        parts["adhesive"] = bead
    if "back_glass" in have:
        parts["back_glass"] = back_glass_part(name + "_back", c, root)
    return parts
