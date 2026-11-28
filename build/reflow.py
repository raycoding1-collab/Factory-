"""Reflow oven: hood, tunnel with nozzle plates, edge-chain conveyor, warm glow inside,
and the paste-to-solder material for the wetting macro."""
import math

import bpy

from anim.spec import S
from build.common import box, cyl, empty, plane
from build.lighting import area_light
from build.materials import M, emit


def paste_to_solder_material():
    m = bpy.data.materials.get("paste_to_solder")
    if m:
        return m
    a = M("solder_paste")
    b = M("solder")
    m = bpy.data.materials.new("paste_to_solder")
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    g1 = nt.nodes.new("ShaderNodeGroup")
    # copy the two node trees as groups: simplest is to rebuild both BSDFs here
    pa = S()["materials"]["solder_paste"]
    so = S()["materials"]["solder"]
    p1 = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p1.inputs["Base Color"].default_value = (*pa["base"], 1)
    p1.inputs["Metallic"].default_value = pa["metallic"]
    p1.inputs["Roughness"].default_value = pa["roughness"]
    p2 = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p2.inputs["Base Color"].default_value = (*so["base"], 1)
    p2.inputs["Metallic"].default_value = so["metallic"]
    p2.inputs["Roughness"].default_value = so["roughness"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 28000.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_type = "OBJECT"
    at.attribute_name = "wet"
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.00002
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(at.outputs["Fac"], inv.inputs[1])
    nt.links.new(inv.outputs[0], bump.inputs["Strength"])
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs[0], p1.inputs["Normal"])
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(at.outputs["Fac"], mix.inputs[0])
    nt.links.new(p1.outputs[0], mix.inputs[1])
    nt.links.new(p2.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    nt.nodes.remove(g1)
    return m


def build_reflow(st, c, detail="medium"):
    sp = S()
    r = sp["machines"]["reflow"]
    zc = sp["line"]["conveyor_height_m"]
    th = sp["smt_detail"]["reflow"]["tunnel_h_m"]
    root = empty(f"STN_{st.id}", (st.xc, 0, 0), c=c, size=0.1)
    L, W, H = st.L, st.D, st.H
    # lower body + hood (hood split along the tunnel; inside surfaces dark steel)
    # lower body stops below the bottom nozzle plates (zc - 0.05): the board runs above it
    box(f"{st.id}_lower", (L, W, zc - 0.05 - 0.06), (0, 0, 0.06), c, M("powder_white"), bevel=0.01, origin="bottom", parent=root)
    hood = box(f"{st.id}_hood", (L, W, H - zc - th - 0.02), (0, 0, zc + th + 0.02), c, M("powder_white"), bevel=0.01, origin="bottom",
               parent=root)
    # tunnel walls (so the inside is enclosed) and nozzle plates top/bottom with warm glow
    tw = 0.55
    for sy in (-1, 1):
        box(f"{st.id}_wall{sy}", (L, (W - tw) / 2, th + 0.07), (0, sy * (tw / 2 + (W - tw) / 4), zc - 0.05), c, M("powder_white"),
            origin="bottom", parent=root)
    nz = r["heating_zones"]
    zl = r["zone_length_m"]
    x0 = -L / 2 + r["entry_length_m"]
    prof = r["profile"]
    peak = r["peak_c"]
    for k in range(nz + r["cooling_zones"]):
        x = x0 + (k + 0.5) * zl
        heat = k < nz
        # zone glow strength follows the zone set temperature (warmer zones glow slightly more)
        frac = (k + 1) / nz if heat else 0.0
        for zz, nm in ((zc + th + 0.0, "top"), (zc - 0.05, "bot")):
            pl = box(f"{st.id}_z{k}_{nm}", (zl - 0.01, tw - 0.02, 0.01), (x, 0, zz), c, M("steel_stainless"), origin="bottom", parent=root)
            if heat:
                g = box(f"{st.id}_z{k}_{nm}_glow", (zl - 0.03, tw - 0.06, 0.002), (x, 0, zz + (-0.001 if nm == "top" else 0.011)), c,
                        M("reflow_glow"), origin="bottom", parent=root)
                emit(g, 0.15 + 0.85 * frac ** 2)
        if heat:
            area_light(f"{st.id}_z{k}_light", c, (st.xc + x, 0, zc + th - 0.005), (0, 0, 0), zl * 0.8, 0.25 * (0.2 + frac ** 2),
                       color=sp["emissive"]["reflow_glow"]["color"], size_y=tw * 0.8, parent=None)
        # zone dividers (thin) and labels on the hood
        box(f"{st.id}_div{k}", (0.004, W, H - zc - th), (x - zl / 2, 0, zc + th + 0.02), c, M("powder_grey"), origin="bottom", parent=root)
    # edge chain conveyor rails through the tunnel and beyond
    pw = sp["pcb"]["panel_mm"][1] / 1000
    for sy in (-1, 1):
        box(f"{st.id}_chainrail{sy}", (L + 0.4, 0.012, 0.02), (0, sy * (pw / 2 + 0.006), zc - 0.02), c, M("steel_stainless"), origin="bottom",
            parent=root)
    # entrance / exit flaps and a dark interior back plane
    for sx in (-1, 1):
        box(f"{st.id}_mouth{sx}", (0.02, tw + 0.1, 0.03), (sx * L / 2, 0, zc + th + 0.005), c, M("powder_dark"), origin="bottom", parent=root)
    return {"root": root}
