"""PBR material library built from spec['materials'] / spec['emissive'].

Procedural imperfection layers keep 'identical' parts slightly different
(Object Info > Random drives a few-percent colour/roughness variation per instance).
"""
import math

import bpy

from build.common import S

_cache = {}
NO_SAMPLE = {"stack_green", "stack_amber", "stack_red", "stack_blue", "led_green", "led_amber", "agv_strip", "exit_sign", "screen"}


def M(name):
    """Get (or build) a material by spec name."""
    m = _cache.get(name)
    try:
        if m is not None and m.name in bpy.data.materials:
            return m
    except ReferenceError:
        pass
    sp = S()
    if name in sp["materials"]:
        m = _principled(name, sp["materials"][name])
    elif name in sp["emissive"]:
        m = _emissive(name, sp["emissive"][name])
    else:
        raise KeyError(f"unknown material {name}")
    if name in NO_SAMPLE:
        no_light_sampling(m)
    _cache[name] = m
    return m


def no_light_sampling(m):
    """Emissive surface that is visible but not sampled as a light (saves light-tree work)."""
    try:
        m.cycles.emission_sampling = "NONE"
    except Exception:
        pass
    return m


def clear_cache():
    _cache.clear()


def _new(name):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    return m, nt


def _set(node, key, val):
    if key in node.inputs:
        node.inputs[key].default_value = val


def _rgba(c):
    return (c[0], c[1], c[2], 1.0)


def _principled(name, p):
    m, nt = _new(name)
    N, L = nt.nodes, nt.links
    out = N.new("ShaderNodeOutputMaterial")
    bs = N.new("ShaderNodeBsdfPrincipled")
    L.new(bs.outputs[0], out.inputs["Surface"])
    _set(bs, "Base Color", _rgba(p["base"]))
    _set(bs, "Metallic", p.get("metallic", 0.0))
    _set(bs, "Roughness", p.get("roughness", 0.5))
    _set(bs, "IOR", p.get("ior", 1.5))
    if p.get("transmission"):
        _set(bs, "Transmission Weight", p["transmission"])
    if p.get("coat"):
        _set(bs, "Coat Weight", p["coat"])
        _set(bs, "Coat Roughness", p.get("coat_roughness", 0.03))
    if p.get("aniso"):
        _set(bs, "Anisotropic", p["aniso"])
    if p.get("subsurface"):
        _set(bs, "Subsurface Weight", p["subsurface"])
        _set(bs, "Subsurface Scale", 0.002)
    if p.get("dispersion"):
        _set(bs, "Dispersion", p["dispersion"])
    if p.get("thin_film"):
        _set(bs, "Thin Film Thickness", p["thin_film"])
        _set(bs, "Thin Film IOR", 1.38)
    if p.get("alpha") is not None:
        _set(bs, "Alpha", p["alpha"])
    layers = p.get("layers", [])
    var = p.get("var", 0.0)

    coord = N.new("ShaderNodeTexCoord")
    col_socket = None   # current base color socket
    rough_socket = None
    bump_height = None

    # ---- per-instance variation (imperfection pass) -----------------------
    if var > 0:
        oi = N.new("ShaderNodeObjectInfo")
        hsv = N.new("ShaderNodeHueSaturation")
        hsv.inputs["Color"].default_value = _rgba(p["base"])
        mv = N.new("ShaderNodeMapRange")
        mv.inputs["To Min"].default_value = 1.0 - var
        mv.inputs["To Max"].default_value = 1.0 + var
        L.new(oi.outputs["Random"], mv.inputs["Value"])
        L.new(mv.outputs[0], hsv.inputs["Value"])
        col_socket = hsv.outputs[0]
        # decorrelated random for roughness
        mul = N.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = 7.31
        L.new(oi.outputs["Random"], mul.inputs[0])
        fr = N.new("ShaderNodeMath")
        fr.operation = "FRACT"
        L.new(mul.outputs[0], fr.inputs[0])
        mr = N.new("ShaderNodeMapRange")
        r0 = p.get("roughness", 0.5)
        mr.inputs["To Min"].default_value = r0 * (1 - var * 1.5)
        mr.inputs["To Max"].default_value = r0 * (1 + var * 1.5)
        L.new(fr.outputs[0], mr.inputs["Value"])
        rough_socket = mr.outputs[0]

    def rough_add(socket, amount):
        nonlocal rough_socket
        add = N.new("ShaderNodeMath")
        add.operation = "MULTIPLY_ADD"
        L.new(socket, add.inputs[0])
        add.inputs[1].default_value = amount
        if rough_socket is not None:
            L.new(rough_socket, add.inputs[2])
        else:
            add.inputs[2].default_value = p.get("roughness", 0.5)
        cl = N.new("ShaderNodeClamp")
        L.new(add.outputs[0], cl.inputs[0])
        rough_socket = cl.outputs[0]

    def noise(scale_vec, detail=2.0, coord_out="Object"):
        mp = N.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = scale_vec
        L.new(coord.outputs[coord_out], mp.inputs["Vector"])
        nz = N.new("ShaderNodeTexNoise")
        nz.inputs["Detail"].default_value = detail
        nz.inputs["Scale"].default_value = 1.0
        L.new(mp.outputs[0], nz.inputs["Vector"])
        return nz

    def centred(socket, gain):
        sub = N.new("ShaderNodeMath")
        sub.operation = "SUBTRACT"
        L.new(socket, sub.inputs[0])
        sub.inputs[1].default_value = 0.5
        g = N.new("ShaderNodeMath")
        g.operation = "MULTIPLY"
        L.new(sub.outputs[0], g.inputs[0])
        g.inputs[1].default_value = gain
        return g.outputs[0]

    def add_bump(socket, gain):
        nonlocal bump_height
        s = centred(socket, gain)
        if bump_height is None:
            bump_height = s
        else:
            a = N.new("ShaderNodeMath")
            a.operation = "ADD"
            L.new(bump_height, a.inputs[0])
            L.new(s, a.inputs[1])
            bump_height = a.outputs[0]

    if "brushed" in layers:
        # anisotropic tangent along object X, roughness streaks across it
        vt = N.new("ShaderNodeVectorTransform")
        vt.vector_type = "VECTOR"
        vt.convert_from = "OBJECT"
        vt.convert_to = "WORLD"
        vt.inputs[0].default_value = (1.0, 0.0, 0.0)
        L.new(vt.outputs[0], bs.inputs["Tangent"])
        nz = noise((4.0, 2500.0, 2500.0), 1.0)
        rough_add(centred(nz.outputs["Fac"], 1.0), 0.10)
    if "scratches" in layers:
        k = p.get("scratch_scale", 1.0)
        for ang, sc in ((0.6, 900.0 * k), (2.1, 1300.0 * k)):
            mp = N.new("ShaderNodeMapping")
            mp.inputs["Rotation"].default_value = (0.3, 0.2, ang)
            mp.inputs["Scale"].default_value = (sc, sc * 0.02, sc)
            L.new(coord.outputs["Object"], mp.inputs["Vector"])
            wv = N.new("ShaderNodeTexWave")
            wv.inputs["Scale"].default_value = 1.0
            wv.inputs["Distortion"].default_value = 6.0
            wv.inputs["Detail"].default_value = 3.0
            L.new(mp.outputs[0], wv.inputs["Vector"])
            ramp = N.new("ShaderNodeMapRange")
            ramp.inputs["From Min"].default_value = 0.96
            ramp.inputs["From Max"].default_value = 1.0
            L.new(wv.outputs["Fac"], ramp.inputs["Value"])
            mask = noise((40.0, 40.0, 40.0), 1.0)
            mm_ = N.new("ShaderNodeMath")
            mm_.operation = "MULTIPLY"
            L.new(ramp.outputs[0], mm_.inputs[0])
            L.new(mask.outputs["Fac"], mm_.inputs[1])
            rough_add(mm_.outputs[0], 0.12)
    if "wear" in layers:
        geo = N.new("ShaderNodeNewGeometry")
        mr = N.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value = 0.52
        mr.inputs["From Max"].default_value = 0.62
        L.new(geo.outputs["Pointiness"], mr.inputs["Value"])
        rough_add(mr.outputs[0], -0.12)
        if col_socket is not None:
            mx = N.new("ShaderNodeMix")
            mx.data_type = "RGBA"
            mx.blend_type = "SCREEN"
            L.new(mr.outputs[0], mx.inputs["Factor"])
            mx.inputs["Factor"].default_value = 0.0
            L.new(col_socket, mx.inputs["A"])
            mx.inputs["B"].default_value = (0.08, 0.08, 0.08, 1)
            col_socket = mx.outputs["Result"]
    if "orange_peel" in layers:
        nz = noise((600.0, 600.0, 600.0), 2.0)
        add_bump(nz.outputs["Fac"], 1.0)
    if "smudge" in layers:
        nz = noise((5.0, 5.0, 5.0), 4.0)
        mr = N.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value = 0.55
        mr.inputs["From Max"].default_value = 0.8
        L.new(nz.outputs["Fac"], mr.inputs["Value"])
        rough_add(mr.outputs[0], 0.06)
    if "speckle" in layers:
        vor = N.new("ShaderNodeTexVoronoi")
        vor.inputs["Scale"].default_value = 260.0
        L.new(coord.outputs["Object"], vor.inputs["Vector"])
        hsv2 = N.new("ShaderNodeHueSaturation")
        base_col = col_socket
        if base_col is None:
            hsv2.inputs["Color"].default_value = _rgba(p["base"])
        else:
            L.new(base_col, hsv2.inputs["Color"])
        mr = N.new("ShaderNodeMapRange")
        mr.inputs["To Min"].default_value = 0.93
        mr.inputs["To Max"].default_value = 1.07
        L.new(vor.outputs["Distance"], mr.inputs["Value"])
        L.new(mr.outputs[0], hsv2.inputs["Value"])
        col_socket = hsv2.outputs[0]
    if "floor_wear" in layers:
        nz = noise((0.35, 0.35, 0.35), 5.0)
        mr = N.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value = 0.45
        mr.inputs["From Max"].default_value = 0.75
        L.new(nz.outputs["Fac"], mr.inputs["Value"])
        rough_add(mr.outputs[0], 0.10)
        nz2 = noise((3.0, 3.0, 3.0), 6.0)
        rough_add(centred(nz2.outputs["Fac"], 1.0), 0.05)
    if "lumpy" in layers:
        nz = noise((3500.0, 3500.0, 3500.0), 2.0)
        add_bump(nz.outputs["Fac"], 1.0)
    if "grainy" in layers:
        vor = N.new("ShaderNodeTexVoronoi")
        vor.inputs["Scale"].default_value = 28000.0
        L.new(coord.outputs["Object"], vor.inputs["Vector"])
        add_bump(vor.outputs["Distance"], 1.0)
        rough_add(centred(vor.outputs["Distance"], 1.0), 0.1)

    if col_socket is not None:
        L.new(col_socket, bs.inputs["Base Color"])
    if rough_socket is not None:
        L.new(rough_socket, bs.inputs["Roughness"])
    if bump_height is not None:
        bump = N.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.25
        bump.inputs["Distance"].default_value = 0.00002
        L.new(bump_height, bump.inputs["Height"])
        L.new(bump.outputs[0], bs.inputs["Normal"])
    if p.get("alpha") is not None and p["alpha"] < 1.0:
        try:
            m.surface_render_method = "BLENDED"
        except Exception:
            pass
    return m


def _emissive(name, p):
    """Lens-like emitter: tinted dielectric body + emission scaled by object['emit']."""
    m, nt = _new(name)
    N, L = nt.nodes, nt.links
    out = N.new("ShaderNodeOutputMaterial")
    bs = N.new("ShaderNodeBsdfPrincipled")
    L.new(bs.outputs[0], out.inputs["Surface"])
    c = p["color"]
    _set(bs, "Base Color", (c[0] * 0.25, c[1] * 0.25, c[2] * 0.25, 1))
    _set(bs, "Roughness", 0.25)
    _set(bs, "Coat Weight", 0.5)
    _set(bs, "Emission Color", _rgba(c))
    at = N.new("ShaderNodeAttribute")
    at.attribute_type = "OBJECT"
    at.attribute_name = "emit"
    mul = N.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = p["strength"]
    L.new(at.outputs["Fac"], mul.inputs[0])
    L.new(mul.outputs[0], bs.inputs["Emission Strength"])
    return m


def emit(o, level=1.0):
    """Mark an object's emission level (driven by the 'emit' object property)."""
    o["emit"] = float(level)
    return o


def image_emitter(name, image_path, strength, glass=True, sequence_frames=None):
    """Screen: image texture as emission under a glossy glass coat."""
    m, nt = _new(name)
    N, L = nt.nodes, nt.links
    out = N.new("ShaderNodeOutputMaterial")
    bs = N.new("ShaderNodeBsdfPrincipled")
    L.new(bs.outputs[0], out.inputs["Surface"])
    tex = N.new("ShaderNodeTexImage")
    img = bpy.data.images.load(image_path, check_existing=True)
    if sequence_frames:
        img.source = "SEQUENCE"
        tex.image_user.frame_duration = sequence_frames
        tex.image_user.use_cyclic = True
        tex.image_user.use_auto_refresh = True
    tex.image = img
    tc = N.new("ShaderNodeTexCoord")
    L.new(tc.outputs["UV"], tex.inputs["Vector"])
    _set(bs, "Base Color", (0.004, 0.004, 0.005, 1))
    _set(bs, "Roughness", 0.08 if glass else 0.4)
    if glass:
        _set(bs, "Coat Weight", 1.0)
        _set(bs, "Coat Roughness", 0.02)
    L.new(tex.outputs["Color"], bs.inputs["Emission Color"])
    at = N.new("ShaderNodeAttribute")
    at.attribute_type = "OBJECT"
    at.attribute_name = "emit"
    mul = N.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = strength
    L.new(at.outputs["Fac"], mul.inputs[0])
    L.new(mul.outputs[0], bs.inputs["Emission Strength"])
    return m


def oled_material(name, image_path=None, color=(1, 1, 1), strength=2.4, subpixel_pitch=None, sequence_frames=None):
    """Lit OLED: emission = content x RGB sub-pixel mask (visible at macro distances)."""
    m, nt = _new(name)
    N, L = nt.nodes, nt.links
    out = N.new("ShaderNodeOutputMaterial")
    bs = N.new("ShaderNodeBsdfPrincipled")
    L.new(bs.outputs[0], out.inputs["Surface"])
    _set(bs, "Base Color", (0.003, 0.003, 0.004, 1))
    _set(bs, "Roughness", 0.05)
    _set(bs, "Coat Weight", 1.0)
    _set(bs, "Coat Roughness", 0.01)
    tc = N.new("ShaderNodeTexCoord")
    if image_path:
        tex = N.new("ShaderNodeTexImage")
        img = bpy.data.images.load(image_path, check_existing=True)
        if sequence_frames:
            img.source = "SEQUENCE"
            tex.image_user.frame_duration = sequence_frames
            tex.image_user.use_cyclic = True
            tex.image_user.use_auto_refresh = True
        tex.image = img
        L.new(tc.outputs["UV"], tex.inputs["Vector"])
        content = tex.outputs["Color"]
    else:
        rgb = N.new("ShaderNodeRGB")
        rgb.outputs[0].default_value = (*color, 1)
        content = rgb.outputs[0]
    final = content
    if subpixel_pitch:
        # object-space x in metres -> sub-pixel stripes R|G|B per pixel pitch
        sep = N.new("ShaderNodeSeparateXYZ")
        L.new(tc.outputs["Object"], sep.inputs[0])
        div = N.new("ShaderNodeMath")
        div.operation = "DIVIDE"
        div.inputs[1].default_value = subpixel_pitch
        L.new(sep.outputs["X"], div.inputs[0])
        fr = N.new("ShaderNodeMath")
        fr.operation = "FRACT"
        L.new(div.outputs[0], fr.inputs[0])
        ramp = N.new("ShaderNodeValToRGB")
        cr = ramp.color_ramp
        cr.interpolation = "CONSTANT"
        cr.elements[0].position = 0.0
        cr.elements[0].color = (3.0, 0.0, 0.0, 1)
        cr.elements[1].position = 0.333
        cr.elements[1].color = (0.0, 3.0, 0.0, 1)
        e = cr.elements.new(0.666)
        e.color = (0.0, 0.0, 3.0, 1)
        L.new(fr.outputs[0], ramp.inputs[0])
        mix = N.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        L.new(content, mix.inputs["A"])
        L.new(ramp.outputs[0], mix.inputs["B"])
        final = mix.outputs["Result"]
    L.new(final, bs.inputs["Emission Color"])
    at = N.new("ShaderNodeAttribute")
    at.attribute_type = "OBJECT"
    at.attribute_name = "emit"
    mul = N.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = strength
    L.new(at.outputs["Fac"], mul.inputs[0])
    L.new(mul.outputs[0], bs.inputs["Emission Strength"])
    return m
