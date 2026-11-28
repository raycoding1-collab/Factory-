"""Stencil printer internals: board table, stencil (aperture mask), dual-blade squeegee head,
paste roll. Station frame (x downstream, y front, z up)."""
import math
import os

import bpy
import numpy as np

from anim.pcb_layout import _pads_for, generate
from anim.spec import S
from build import cell as cellmod
from build.common import ROOT, box, cyl, empty, plane
from build.conveyor import board_conveyor
from build.materials import M


def aperture_mask(path, px_per_mm=16):
    """Stencil aperture mask for the whole panel (white = opening), from the pad list."""
    from PIL import Image, ImageDraw
    pw, pl = S()["pcb"]["panel_mm"]
    W, H = int(pw * px_per_mm), int(pl * px_per_mm)
    img = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(img)
    lay = S()["pcb"]["panel_layout_mm"]
    shrink = S()["pcb"]["paste_shrink"]
    for which in ("main", "sub"):
        ox, oy = lay[which]
        for c in generate(which, "top"):
            for (x, y, a, b) in _pads_for(c):
                if c["kind"] == "ic" and c.get("name") != "soc":
                    continue
                cx = (x * 1000 + ox + pw / 2) * px_per_mm
                cy = (pl / 2 - (y * 1000 + oy)) * px_per_mm
                hw, hh = a * 1000 * shrink / 2 * px_per_mm, b * 1000 * shrink / 2 * px_per_mm
                d.rectangle([cx - hw, cy - hh, cx + hw, cy + hh], fill=255)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path)
    return path


def stencil_material(mask_path):
    m = M("steel_stainless").copy()
    m.name = "stencil_foil"
    nt = m.node_tree
    bs = [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"][0]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(mask_path, check_existing=True)
    tex.image.colorspace_settings.name = "Non-Color"
    tex.interpolation = "Closest"
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(tex.outputs["Color"], inv.inputs[1])
    nt.links.new(inv.outputs[0], bs.inputs["Alpha"])
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])
    return m


def build_printer(st, c, detail="medium"):
    sp = S()
    pd = sp["smt_detail"]["printer"]
    zc = sp["line"]["conveyor_height_m"]
    t_pcb = sp["pcb"]["thickness_mm"] / 1000
    pw, pl = [v / 1000 for v in sp["pcb"]["panel_mm"]]
    root = empty(f"STN_{st.id}", (st.xc, 0, 0), c=c, size=0.1)
    parts = cellmod.cell(f"{st.id}_cell", st.L, st.D, st.H, c, stage=1, detail=detail, label=f"1.{st.index:03d}  {st.name.upper()}")
    parts["root"].parent = root
    conv = board_conveyor(f"{st.id}_conv", -st.L / 2, st.L / 2, c)
    conv.parent = root
    conv.location = (0, 0, 0)
    h = {"root": root, "cell": parts}
    # board support table (rises with the board)
    table = empty(f"{st.id}_table", (0, 0, 0), c=c, parent=root, size=0.02)
    box(f"{st.id}_tooling", (pw * 0.9, pl * 0.8, 0.03), (0, 0, zc - 0.03), c, M("alu_anodized"), bevel=0.002, origin="bottom",
        parent=table)
    for i in range(6):
        cyl(f"{st.id}_pin{i}", 0.003, 0.012, (-0.03 + (i % 3) * 0.03, -0.03 + (i // 3) * 0.06, zc - 0.012), c, M("steel_stainless"), 12,
            parent=table)
    h["table"] = table
    # stencil: frame + foil with the aperture mask over the panel area
    z_foil = zc + t_pcb + pd["lift_m"]
    fw, fl = pd["stencil_frame_m"]
    for sx in (-1, 1):
        box(f"{st.id}_sframe_x{sx}", (0.03, fl, 0.03), (sx * (fw / 2 - 0.015), 0, z_foil), c, M("alu_brushed"), bevel=0.002,
            origin="bottom", parent=root)
        box(f"{st.id}_sframe_y{sx}", (fw, 0.03, 0.03), (0, sx * (fl / 2 - 0.015), z_foil), c, M("alu_brushed"), bevel=0.002,
            origin="bottom", parent=root)
    foil_t = sp["pcb"]["stencil_thickness_mm"] / 1000
    for (nm, sx, sy, cx, cy) in (("n", fw - 0.06, (fl - 0.06 - pl) / 2, 0, pl / 2 + (fl - 0.06 - pl) / 4),
                                 ("s", fw - 0.06, (fl - 0.06 - pl) / 2, 0, -pl / 2 - (fl - 0.06 - pl) / 4),
                                 ("e", (fw - 0.06 - pw) / 2, pl, pw / 2 + (fw - 0.06 - pw) / 4, 0),
                                 ("w", (fw - 0.06 - pw) / 2, pl, -pw / 2 - (fw - 0.06 - pw) / 4, 0)):
        box(f"{st.id}_foil_{nm}", (sx, sy, foil_t), (cx, cy, z_foil), c, M("steel_stainless"), origin="bottom", parent=root)
    mask = aperture_mask(os.path.join(ROOT, "cache", "stencil_mask.png"))
    fo = plane(f"{st.id}_foil_panel", pw, pl, (0, 0, z_foil + foil_t), c, stencil_material(mask), parent=root)
    fo.data.materials.clear()
    fo.data.materials.append(bpy.data.materials["stencil_foil"])
    h["z_foil"] = z_foil + foil_t
    # print head: carriage across x, travels in y; two blades (front / rear) at 60 degrees
    head = empty(f"{st.id}_head", (0, 0, 0), c=c, parent=root, size=0.03)
    hz = z_foil + 0.075
    box(f"{st.id}_beam", (pd["blade_len_m"] + 0.12, 0.05, 0.04), (0, 0, hz + 0.05), c, M("powder_white"), bevel=0.004, parent=head)
    blades = {}
    ang = math.radians(sp["machines"]["printer"]["squeegee_angle_deg"])
    for side, sgn in (("front", 1), ("rear", -1)):
        b = empty(f"{st.id}_blade_{side}", (0, sgn * 0.022, hz), c=c, parent=head, size=0.02)
        holder = box(f"{st.id}_holder_{side}", (pd["blade_len_m"], 0.012, 0.03), (0, 0, 0.02), c, M("alu_anodized"), bevel=0.002,
                     parent=b)
        # blade: 0.3 mm steel strip angled toward the travel direction
        bl = box(f"{st.id}_bladesteel_{side}", (pd["blade_len_m"], 0.0004, 0.072 / math.sin(ang)), (0, 0, 0.0), c,
                 M("steel_stainless"), origin="top", parent=b, rot=(sgn * (math.pi / 2 - ang), 0, 0))
        blades[side] = b
    h["head"], h["blades"] = head, blades
    # paste roll (rolling bead in front of the active blade)
    roll = cyl(f"{st.id}_pasteroll", 0.0055, pd["blade_len_m"] * 0.85, (0, 0, 0), c, M("solder_paste"), 24,
               origin="center", rot=(0, math.pi / 2, 0), parent=root)
    h["roll"] = roll
    h["hz"] = hz
    return h
