"""Lighting modes: lights_out (dark hall; light comes from the machines) and lit
(bright white clean room). Also the near-invisible air volume and dust specks."""
import math

import bpy

from build.common import S, coll, empty
from build.materials import M


def mode():
    return S()["lighting"]["mode"]


def set_world(sc, lighting_mode=None):
    lm = lighting_mode or mode()
    sp = S()["lighting"]
    w = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    sc.world = w
    try:
        w.use_nodes = True
    except Exception:
        pass
    nt = w.node_tree
    bg = [n for n in nt.nodes if n.type == "BACKGROUND"]
    if not bg:
        for n in list(nt.nodes):
            nt.nodes.remove(n)
        bgn = nt.nodes.new("ShaderNodeBackground")
        out = nt.nodes.new("ShaderNodeOutputWorld")
        nt.links.new(bgn.outputs[0], out.inputs[0])
    else:
        bgn = bg[0]
    if lm == "lights_out":
        bgn.inputs["Color"].default_value = (0.6, 0.7, 0.8, 1)
        bgn.inputs["Strength"].default_value = sp["lights_out"]["world_strength"]
    else:
        bgn.inputs["Color"].default_value = (0.95, 0.96, 0.98, 1)
        bgn.inputs["Strength"].default_value = 0.4
    sc["lighting_mode"] = lm
    sc.view_settings.exposure = sp["exposure_ev"][lm]
    return w


def area_light(name, c, loc, rot, size, power, color=(1, 1, 1), shape="RECTANGLE", size_y=None, parent=None, spread=None):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = power
    ld.color = color
    ld.shape = shape
    ld.size = size
    if size_y is not None:
        ld.size_y = size_y
    if spread is not None:
        ld.spread = spread
    try:
        ld.cycles.cast_shadow = True
    except Exception:
        pass
    o = bpy.data.objects.new(name, ld)
    c.objects.link(o)
    o.location = loc
    o.rotation_euler = rot
    if parent is not None:
        o.parent = parent
    return o


def point_light(name, c, loc, power, radius=0.01, color=(1, 1, 1), parent=None):
    ld = bpy.data.lights.new(name, "POINT")
    ld.energy = power
    ld.shadow_soft_size = radius
    ld.color = color
    o = bpy.data.objects.new(name, ld)
    c.objects.link(o)
    o.location = loc
    if parent is not None:
        o.parent = parent
    return o


def spot_light(name, c, loc, rot, power, angle, blend=0.3, radius=0.02, color=(1, 1, 1), parent=None):
    ld = bpy.data.lights.new(name, "SPOT")
    ld.energy = power
    ld.spot_size = angle
    ld.spot_blend = blend
    ld.shadow_soft_size = radius
    ld.color = color
    o = bpy.data.objects.new(name, ld)
    c.objects.link(o)
    o.location = loc
    o.rotation_euler = rot
    if parent is not None:
        o.parent = parent
    return o
