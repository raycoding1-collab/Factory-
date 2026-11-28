"""Generated screen content (no logos): HMI dashboard atlas, phone test patterns, AF chart.
Images go to cache/ (rebuilt on demand); materials select an atlas page via the object
property 'page' so screens can be keyed to update like running dashboards."""
import math
import os

import bpy
import numpy as np

from anim.spec import S
from build.common import ROOT, rng

CACHE = os.path.join(ROOT, "cache", "screens")


def _font(size, bold=False):
    from PIL import ImageFont
    for p in (["/usr/share/fonts/opentype/inter/Inter-SemiBold.otf"] if bold else []) + [
            "/usr/share/fonts/opentype/inter/Inter-Regular.otf", "/usr/share/fonts/truetype/inter/Inter-Regular.ttf"]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def dashboard_atlas(pages=8, w=960, h=600):
    path = os.path.join(CACHE, f"dashboard_{pages}.png")
    if os.path.exists(path):
        return path, pages
    from PIL import Image, ImageDraw
    os.makedirs(CACHE, exist_ok=True)
    img = Image.new("RGB", (w, h * pages), (8, 12, 18))
    d = ImageDraw.Draw(img)
    r = rng("dash")
    f_big, f_mid, f_small = _font(54, True), _font(26, True), _font(18)
    cyan, green, amber, grey = (90, 210, 235), (90, 220, 120), (240, 170, 50), (120, 135, 150)
    hist = list(r.normal(6.0, 0.02, 60))
    for p in range(pages):
        y0 = p * h
        d.rectangle([0, y0, w, y0 + 52], fill=(14, 22, 32))
        d.text((24, y0 + 12), "LINE 06  /  STATION", font=f_mid, fill=grey)
        d.text((w - 260, y0 + 12), f"RUN  {12 + p:02d}:{(17 * p) % 60:02d}:{(41 * p) % 60:02d}", font=f_mid, fill=green)
        # KPI tiles
        kpis = [("TAKT", f"{6.0 + r.normal(0, 0.01):.2f} s", cyan), ("UPH", f"{600 + int(r.normal(0, 2))}", cyan),
                ("YIELD", f"{99.0 + r.uniform(0, 0.6):.1f} %", green), ("OEE", f"{88 + r.uniform(0, 4):.1f} %", green)]
        for k, (lab, val, col) in enumerate(kpis):
            x = 24 + k * 232
            d.rectangle([x, y0 + 72, x + 214, y0 + 190], outline=(30, 44, 60), width=2)
            d.text((x + 14, y0 + 82), lab, font=f_small, fill=grey)
            d.text((x + 14, y0 + 112), val, font=f_big, fill=col)
        # cycle-time trend
        hist = hist[1:] + [float(r.normal(6.0, 0.02))]
        gx0, gy0, gw, gh = 24, y0 + 214, 560, 250
        d.rectangle([gx0, gy0, gx0 + gw, gy0 + gh], outline=(30, 44, 60), width=2)
        d.text((gx0 + 12, gy0 + 8), "CYCLE TIME (s)", font=f_small, fill=grey)
        pts = [(gx0 + 10 + i * (gw - 20) / 59, gy0 + gh / 2 - (v - 6.0) * 2500) for i, v in enumerate(hist)]
        d.line([(gx0, gy0 + gh / 2), (gx0 + gw, gy0 + gh / 2)], fill=(40, 60, 80), width=1)
        d.line(pts, fill=cyan, width=3)
        # sensors list
        sx = 610
        d.rectangle([sx, gy0, w - 24, gy0 + gh], outline=(30, 44, 60), width=2)
        sens = [("VACUUM", f"-{72 + r.uniform(0, 3):.1f} kPa"), ("FORCE", f"{7.8 + r.uniform(0, 0.4):.2f} N"),
                ("VISION", f"{r.uniform(3, 9):.1f} um"), ("VIBRATION", f"{r.uniform(0.2, 0.6):.2f} mm/s"),
                ("TEMP", f"{23.0 + r.uniform(0, 0.5):.1f} C"), ("AGV", "DOCKED" if p % 3 else "EN ROUTE")]
        for k, (a, b) in enumerate(sens):
            d.text((sx + 14, gy0 + 14 + k * 38), a, font=f_small, fill=grey)
            d.text((sx + 170, gy0 + 10 + k * 38), b, font=f_mid, fill=green if k != 5 or p % 3 else amber)
        # status bar
        d.rectangle([24, y0 + 486, w - 24, y0 + 570], fill=(12, 30, 20))
        d.text((44, y0 + 508), "AUTO  |  NO ALARMS  |  PARAMETERS SYNCED", font=f_mid, fill=green)
    img.save(path)
    return path, pages


def phone_pattern_atlas():
    """Phone display test content: 8 pages (portrait 540 x 1200 each, stacked horizontally)."""
    path = os.path.join(CACHE, "phone_patterns.png")
    if os.path.exists(path):
        return path, 8
    from PIL import Image, ImageDraw
    os.makedirs(CACHE, exist_ok=True)
    w, h, n = 540, 1200, 8
    img = Image.new("RGB", (w * n, h), (0, 0, 0))
    d = ImageDraw.Draw(img)
    # 0 colour bars, 1 grey ramp, 2 white, 3 checker, 4 RGB stripes, 5 gradient, 6 burn-in grid, 7 dark grey
    cols = [(255, 255, 255), (255, 255, 0), (0, 255, 255), (0, 255, 0), (255, 0, 255), (255, 0, 0), (0, 0, 255)]
    for i, c in enumerate(cols):
        d.rectangle([i * w / 7, 0, (i + 1) * w / 7, h], fill=c)
    for y in range(h):
        g = int(255 * y / h)
        d.line([(w, y), (2 * w, y)], fill=(g, g, g))
    d.rectangle([2 * w, 0, 3 * w, h], fill=(235, 235, 235))
    for i in range(0, w, 60):
        for j in range(0, h, 60):
            if (i // 60 + j // 60) % 2 == 0:
                d.rectangle([3 * w + i, j, 3 * w + i + 60, j + 60], fill=(230, 230, 230))
    for i, c in enumerate([(255, 30, 30), (30, 255, 30), (30, 30, 255)]):
        d.rectangle([4 * w, i * h / 3, 5 * w, (i + 1) * h / 3], fill=c)
    for x in range(w):
        d.line([(5 * w + x, 0), (5 * w + x, h)], fill=(int(255 * x / w), 80, 255 - int(255 * x / w)))
    d.rectangle([6 * w, 0, 7 * w, h], fill=(20, 20, 20))
    for i in range(0, w, 45):
        d.line([(6 * w + i, 0), (6 * w + i, h)], fill=(200, 200, 200), width=3)
    for j in range(0, h, 45):
        d.line([(6 * w, j), (7 * w, j)], fill=(200, 200, 200), width=3)
    d.rectangle([7 * w, 0, 8 * w, h], fill=(60, 60, 60))
    img.save(path)
    return path, n


def af_chart():
    path = os.path.join(CACHE, "af_chart.png")
    if os.path.exists(path):
        return path
    from PIL import Image, ImageDraw
    os.makedirs(CACHE, exist_ok=True)
    W, H = 1600, 1200
    img = Image.new("RGB", (W, H), (200, 200, 200))
    d = ImageDraw.Draw(img)
    # slanted-edge squares (SFR) on a grid + colour patches
    for i in range(5):
        for j in range(4):
            cx, cy = 180 + i * 310, 160 + j * 290
            sq = [(-70, -70), (70, -70), (70, 70), (-70, 70)]
            a = math.radians(5)
            pts = [(cx + x * math.cos(a) - y * math.sin(a), cy + x * math.sin(a) + y * math.cos(a)) for x, y in sq]
            d.polygon(pts, fill=(20, 20, 20))
    pal = [(115, 82, 68), (194, 150, 130), (98, 122, 157), (87, 108, 67), (133, 128, 177), (103, 189, 170),
           (214, 126, 44), (80, 91, 166), (193, 90, 99), (94, 60, 108), (157, 188, 64), (224, 163, 46)]
    for k, c in enumerate(pal):
        x = 330 + (k % 6) * 160
        y = 1020 + (k // 6) * 80
        d.rectangle([x, y - 60, x + 140, y + 10], fill=c)
    d.ellipse([W / 2 - 18, H / 2 - 18, W / 2 + 18, H / 2 + 18], outline=(20, 20, 20), width=6)
    img.save(path)
    return path


def atlas_material(name, path, pages, strength, axis="y", glass=True, emissive=True):
    """Emissive screen whose atlas page is chosen by object['page'] (0..pages-1)."""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    N, L = nt.nodes, nt.links
    out = N.new("ShaderNodeOutputMaterial")
    bs = N.new("ShaderNodeBsdfPrincipled")
    L.new(bs.outputs[0], out.inputs["Surface"])
    bs.inputs["Base Color"].default_value = (0.004, 0.004, 0.005, 1)
    bs.inputs["Roughness"].default_value = 0.06
    if glass:
        bs.inputs["Coat Weight"].default_value = 1.0
        bs.inputs["Coat Roughness"].default_value = 0.02
    tc = N.new("ShaderNodeTexCoord")
    at = N.new("ShaderNodeAttribute")
    at.attribute_type = "OBJECT"
    at.attribute_name = "page"
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["UV"], sep.inputs[0])
    # UV -> atlas: v' = (v + (pages-1-page)) / pages  (vertical) or u' = (u + page) / pages
    add = N.new("ShaderNodeMath")
    add.operation = "ADD"
    div = N.new("ShaderNodeMath")
    div.operation = "DIVIDE"
    div.inputs[1].default_value = pages
    cmb = N.new("ShaderNodeCombineXYZ")
    if axis == "y":
        inv = N.new("ShaderNodeMath")
        inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = pages - 1
        L.new(at.outputs["Fac"], inv.inputs[1])
        L.new(sep.outputs["Y"], add.inputs[0])
        L.new(inv.outputs[0], add.inputs[1])
        L.new(add.outputs[0], div.inputs[0])
        L.new(sep.outputs["X"], cmb.inputs["X"])
        L.new(div.outputs[0], cmb.inputs["Y"])
    else:
        L.new(sep.outputs["X"], add.inputs[0])
        L.new(at.outputs["Fac"], add.inputs[1])
        L.new(add.outputs[0], div.inputs[0])
        L.new(div.outputs[0], cmb.inputs["X"])
        L.new(sep.outputs["Y"], cmb.inputs["Y"])
    tex = N.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(path, check_existing=True)
    tex.extension = "CLIP"
    L.new(cmb.outputs[0], tex.inputs["Vector"])
    if emissive:
        L.new(tex.outputs["Color"], bs.inputs["Emission Color"])
        em = N.new("ShaderNodeAttribute")
        em.attribute_type = "OBJECT"
        em.attribute_name = "emit"
        mul = N.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = strength
        L.new(em.outputs["Fac"], mul.inputs[0])
        L.new(mul.outputs[0], bs.inputs["Emission Strength"])
    else:
        L.new(tex.outputs["Color"], bs.inputs["Base Color"])
    from build.materials import no_light_sampling
    no_light_sampling(m)
    return m


def dashboard_material():
    path, pages = dashboard_atlas()
    m = atlas_material("hmi_dashboard", path, pages, S()["lighting"]["screen_strength"], axis="y")
    return m, pages


def phone_screen_material(strength=None):
    path, pages = phone_pattern_atlas()
    st = strength if strength is not None else S()["lighting"]["aging_display_strength"]
    return atlas_material("phone_patterns", path, pages, st, axis="x", glass=True), pages


def chart_material():
    m = bpy.data.materials.get("af_chart")
    if m:
        return m
    path = af_chart()
    m = bpy.data.materials.new("af_chart")
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree
    bs = [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"][0]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(path, check_existing=True)
    nt.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
    # backlit chart (lightbox): emission = chart transmission
    nt.links.new(tex.outputs["Color"], bs.inputs["Emission Color"])
    bs.inputs["Emission Strength"].default_value = 2.0
    bs.inputs["Roughness"].default_value = 0.8
    return m


def key_pages(o, frames, fps, slowmo, period_s, pages, seed=0):
    """Step an atlas screen to a new page every `period_s` (sim seconds)."""
    r = rng("page", o.name, seed)
    start = int(r.integers(pages))
    t = (np.asarray(frames) - frames[0]) / fps / slowmo
    vals = (start + np.floor(t / period_s)).astype(int) % pages
    from build.common import bake_keys
    o["page"] = float(vals[0])
    bake_keys(o, '["page"]', frames, vals.astype(float), interp="CONSTANT")
