"""Generic enclosed machine cell: aluminium-extrusion frame, base cabinet, polycarbonate
windows, stack light, HMI touchscreen with dashboard, e-stop, cable glands, generic labels,
internal LED lighting. Detail levels: graybox | far | medium | hero.
"""
import math

import bpy

from build.common import S, box, coll, cyl, text, empty, plane, set_mat
from build.materials import M, emit


def stage_mat(stage):
    name = f"graybox_stage{stage}"
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = M("graybox").copy()
    m.name = name
    bs = [n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"][0]
    c = S()["build"]["stage_colors"][stage]
    bs.inputs["Base Color"].default_value = (*c, 1)
    return m


def stack_light(name, loc, c, parent=None, states=("green",), active="green"):
    seg_d, seg_h = S()["build"]["cell"]["stack_seg_m"]
    root = empty(name, loc, c=c, parent=parent, size=0.02)
    cyl(name + "_pole", 0.012, 0.12, (0, 0, 0), c, M("alu_anodized"), 16, parent=root)
    z = 0.12
    segs = {}
    for col in ("green", "amber", "red"):
        o = cyl(f"{name}_{col}", seg_d / 2, seg_h, (0, 0, z), c, M(f"stack_{col}"), 24, parent=root)
        emit(o, 1.0 if col == active else 0.0)
        segs[col] = o
        z += seg_h + 0.003
    cyl(name + "_cap", seg_d / 2, 0.012, (0, 0, z), c, M("powder_dark"), 24, parent=root)
    return root, segs


def cell(name, L, D, H, c, stage=1, detail="medium", label=None, front=1.0, base_h=None, opening=True,
         windows=True, screen_mat=None, interior_light=True):
    """Cell centred on its local origin (x along line, y depth, z up, floor at z=0).
    front: +1 if the operator side faces +y."""
    sp = S()
    cf = sp["machines"]["cell_frame"]
    bc = sp["build"]["cell"]
    base_h = cf["base_height_m"] if base_h is None else base_h
    root = empty(name, (0, 0, 0), c=c, size=0.1)
    parts = {"root": root}
    if detail == "graybox":
        b = box(name + "_gb", (L, D, H), (0, 0, 0), c, stage_mat(stage), origin="bottom", parent=root)
        if label:
            text(name + "_lbl", label, 0.09, (0, front * (D / 2 + 0.002), H * 0.75), (math.pi / 2, 0, 0 if front > 0 else math.pi),
                 c, M("label_white"), parent=root)
        parts["body"] = b
        return parts
    e = cf["extrusion_mm"] / 1000.0
    # base cabinet + feet
    fh = bc["foot_h_m"]
    box(name + "_base", (L, D, base_h - fh), (0, 0, fh), c, M("powder_white"), bevel=0.004, origin="bottom", parent=root)
    if detail == "far":
        # LOD for the dark hall: opaque body, a faint lit window strip on the operator side
        # (machine interiors seen from far away), and the stack light. No transparency (cheap).
        box(name + "_top", (L, D, H - base_h), (0, 0, base_h), c, M("powder_grey"), origin="bottom", parent=root)
        if interior_light:
            wz = base_h + (H - base_h) * 0.45
            for sy in (-1, 1):
                o = box(f"{name}_glow{sy}", (L * 0.86, 0.004, (H - base_h) * 0.5), (0, sy * (D / 2 + 0.002), wz), c, M("led_white"),
                        parent=root)
                emit(o, S()["build"]["cell"]["far_window_glow"])
        stack_light(name + "_stack", (L / 2 - 0.08, -front * (D / 2 - 0.08), H), c, parent=root)
        return parts
    for sx in (-1, 1):
        for sy in (-1, 1):
            cyl(f"{name}_foot{sx}{sy}", 0.03, fh, (sx * (L / 2 - 0.06), sy * (D / 2 - 0.06), 0), c, M("steel_stainless"), 16, parent=root)
    # cabinet door seams + handles on the front
    nd = max(1, round(L / 0.6))
    for i in range(nd):
        x = -L / 2 + (i + 0.5) * L / nd
        box(f"{name}_door{i}", (L / nd - 0.008, 0.004, base_h - fh - 0.03), (x, front * (D / 2 + 0.002), fh + 0.015), c,
            M("powder_white"), bevel=0.002, origin="bottom", parent=root)
        box(f"{name}_handle{i}", (0.012, 0.02, 0.12), (x + L / nd * 0.35, front * (D / 2 + 0.012), base_h * 0.6), c,
            M("alu_anodized"), bevel=0.003, parent=root)
    # table plate
    box(name + "_table", (L, D, 0.02), (0, 0, base_h), c, M("alu_brushed"), bevel=0.002, origin="bottom", parent=root)
    z0 = base_h + 0.02
    hz = H - z0
    # extrusion frame: posts
    npx = max(1, round(L / bc["post_pitch_m"]))
    xs = [-L / 2 + e / 2 + i * (L - e) / npx for i in range(npx + 1)]
    for x in xs:
        for sy in (-1, 1):
            box(f"{name}_post{x:.2f}{sy}", (e, e, hz), (x, sy * (D / 2 - e / 2), z0), c, M("alu_extrusion"), bevel=0.002, origin="bottom", parent=root)
    for z in (z0 + e / 2, H - e / 2):
        for sy in (-1, 1):
            box(f"{name}_rail{z:.2f}{sy}", (L, e, e), (0, sy * (D / 2 - e / 2), z), c, M("alu_extrusion"), bevel=0.002, parent=root)
        for sx in (-1, 1):
            box(f"{name}_crail{z:.2f}{sx}", (e, D, e), (sx * (L / 2 - e / 2), 0, z), c, M("alu_extrusion"), bevel=0.002, parent=root)
    # roof
    box(name + "_roof", (L, D, 0.012), (0, 0, H), c, M("powder_white"), bevel=0.002, origin="bottom", parent=root)
    # windows (front/back long sides, ends)
    pt = cf["panel_mm"] / 1000.0
    if windows:
        for sy in (-1, 1):
            for i in range(npx):
                x = 0.5 * (xs[i] + xs[i + 1])
                w = xs[i + 1] - xs[i] - e
                box(f"{name}_win{i}{sy}", (w, pt, hz - 2 * e), (x, sy * (D / 2 - e / 2), z0 + e), c, M("polycarbonate"),
                    origin="bottom", parent=root)
        ow, oh = bc["tunnel_opening_m"]
        for sx in (-1, 1):
            # end panels with a conveyor pass-through opening
            zc = sp["line"]["conveyor_height_m"]
            top_z = zc + oh / 2
            box(f"{name}_endtop{sx}", (pt, D - 2 * e, H - e - top_z), (sx * (L / 2 - e / 2), 0, top_z), c, M("polycarbonate"),
                origin="bottom", parent=root)
            side_w = (D - 2 * e - ow) / 2
            for sy in (-1, 1):
                box(f"{name}_endside{sx}{sy}", (pt, side_w, top_z - z0 - e), (sx * (L / 2 - e / 2), sy * (ow / 2 + side_w / 2), z0 + e),
                    c, M("polycarbonate"), origin="bottom", parent=root)
    # stack light, HMI, e-stop, label, cable glands
    stack, segs = stack_light(name + "_stack", (L / 2 - 0.1, -front * (D / 2 - 0.1), H + 0.012), c, parent=root)
    parts["stack"] = segs
    hw, hh = bc["hmi_size_m"]
    arm = box(name + "_hmiarm", (0.04, 0.12, 0.04), (-L / 2 + 0.3, front * (D / 2 + 0.06), bc["hmi_height_m"] - 0.18), c,
              M("alu_anodized"), bevel=0.004, parent=root)
    hmi = box(name + "_hmi", (hw + 0.02, 0.03, hh + 0.02), (-L / 2 + 0.3, front * (D / 2 + 0.13), bc["hmi_height_m"]), c,
              M("powder_dark"), bevel=0.006, rot=(math.radians(-12) * front, 0, 0), parent=root)
    scr = plane(name + "_screen", hw, hh, (0, front * 0.0155, 0), c, screen_mat or M("screen"),
                rot=(front * math.pi / 2, 0, 0 if front > 0 else math.pi), parent=hmi)
    emit(scr, 1.0)
    parts["screen"] = scr
    es = cyl(name + "_estop", bc["estop_d_m"] / 2, 0.025, (-L / 2 + 0.62, front * (D / 2 + 0.01), base_h - 0.08), c,
             M("stack_red"), 24, rot=(-front * math.pi / 2, 0, 0), parent=root)
    emit(es, 0.0)
    box(name + "_estopbox", (0.07, 0.03, 0.07), (-L / 2 + 0.62, front * (D / 2 - 0.0), base_h - 0.08), c, M("powder_safety"),
        bevel=0.004, parent=root)
    if label:
        box(name + "_plate", (0.32, 0.004, 0.06), (0, front * (D / 2 + 0.003), base_h - 0.12), c, M("label_white"), parent=root)
        text(name + "_lbl", label, 0.022, (0, front * (D / 2 + 0.006), base_h - 0.12),
             (math.pi / 2, 0, 0 if front > 0 else math.pi), c, M("powder_dark"), parent=root)
    for i in range(3):
        cyl(f"{name}_gland{i}", 0.012, 0.025, (-L / 4 + i * 0.07, -front * (D / 2 + 0.0), base_h - 0.25), c, M("rubber_black"), 16,
            rot=(front * math.pi / 2, 0, 0), parent=root)
    if interior_light:
        for sy in (-1, 1):
            o = box(f"{name}_ledbar{sy}", (L - 0.12, 0.02, 0.012), (0, sy * (D / 2 - 0.06), H - 0.05), c, M("led_white"), parent=root)
            emit(o, S()["build"]["cell"]["led_strip_strength"] / S()["emissive"]["led_white"]["strength"])
        if S()["lighting"]["mode"] == "lit":
            # lit clean room: the machine's own white LED ceiling panel under the roof, pointing down
            from build.lighting import area_light
            pw = S()["build"]["cell"]["lit_panel_w_per_m2"] * (L - 0.1) * (D - 0.1)
            area_light(f"{name}_ceilpanel", c, (0, 0, H - 0.03), (0, 0, 0), L - 0.1, pw, color=(0.97, 0.98, 1.0), size_y=D - 0.1,
                       parent=root)
    return parts
