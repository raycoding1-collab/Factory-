"""Shared Blender helpers: scene setup, primitives, instancing, deterministic RNG.

All geometry is built procedurally at real-world scale (metres).
"""
import hashlib
import math
import os
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from anim.spec import S, mm  # noqa: E402

FONT_PATHS = [
    "/usr/share/fonts/opentype/inter/Inter-Regular.otf",
    "/usr/share/fonts/truetype/inter/Inter-Regular.ttf",
    "/usr/share/fonts/opentype/inter/InterDisplay-Regular.otf",
]
FONT_BOLD_PATHS = [
    "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf",
    "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
    "/usr/share/fonts/truetype/inter/Inter-Bold.ttf",
]


# ----------------------------------------------------------------------------- scene
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    clear_cache()
    from build import materials as _m
    _m.clear_cache()
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0
    sc.unit_settings.length_unit = "METERS"
    sc.render.engine = "CYCLES"
    return sc


def coll(name, parent=None):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    return c


def link(obj, c=None):
    for uc in list(obj.users_collection):
        uc.objects.unlink(obj)
    (c or bpy.context.scene.collection).objects.link(obj)
    return obj


# ----------------------------------------------------------------------------- rng
def rng(*key):
    """Deterministic RNG for a key (e.g. rng('chip', 17)). Same seed -> same imperfections."""
    h = hashlib.sha1(("%d|" % S()["meta"]["seed"] + "|".join(map(str, key))).encode()).digest()
    return np.random.default_rng(int.from_bytes(h[:8], "little"))


# ----------------------------------------------------------------------------- meshes
_mesh_cache = {}


def cached_mesh(key, builder):
    """Shared mesh datablock (linked duplicates keep memory and sync time low)."""
    m = _mesh_cache.get(key)
    try:
        alive = m is not None and m.name in bpy.data.meshes
    except ReferenceError:
        alive = False
    if not alive:
        m = builder()
        m.name = "M_" + key
        _mesh_cache[key] = m
    return m


def clear_cache():
    _mesh_cache.clear()


def mesh_from(name, verts, faces, smooth=False, sharp_angle=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in verts], [], [tuple(map(int, f)) for f in faces])
    me.validate(clean_customdata=False)
    me.update()
    if smooth:
        me.shade_smooth()
        if sharp_angle is not None:
            me.set_sharp_from_angle(angle=sharp_angle)
    return me


def obj_from_mesh(name, me, c=None, mat=None, loc=(0, 0, 0), rot=(0, 0, 0), parent=None):
    o = bpy.data.objects.new(name, me)
    (c or bpy.context.scene.collection).objects.link(o)
    o.location = loc
    o.rotation_euler = rot
    if mat is not None:
        set_mat(o, mat)
    if parent is not None:
        o.parent = parent
    return o


def set_mat(o, mat, slot=0):
    """Object-linked material slot, so shared meshes can carry different materials."""
    me = o.data
    while len(me.materials) <= slot:
        me.materials.append(None)
    o.material_slots[slot].link = "OBJECT"
    o.material_slots[slot].material = mat
    return o


def box_mesh(sx, sy, sz, origin="center"):
    x, y, z = sx / 2, sy / 2, sz / 2
    oz = {"center": 0.0, "bottom": z, "top": -z}[origin]
    v = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    v = [(a, b, c + oz) for a, b, c in v]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return mesh_from("box", v, f)


def add_bevel(o, width, segments=2, limit="ANGLE", harden=True):
    if width <= 0:
        return o
    m = o.modifiers.new("Bevel", "BEVEL")
    m.width = width
    m.segments = segments
    m.limit_method = limit
    m.angle_limit = math.radians(40)
    m.harden_normals = harden
    m.use_clamp_overlap = True
    if harden:
        o.data.shade_smooth()
    return o


def box(name, size, loc=(0, 0, 0), c=None, mat=None, bevel=0.0, seg=2, origin="center", rot=(0, 0, 0),
        parent=None, share=True):
    sx, sy, sz = size
    key = f"box_{sx:.5f}_{sy:.5f}_{sz:.5f}_{origin}_{bevel:.5f}"
    me = cached_mesh(key, lambda: box_mesh(sx, sy, sz, origin)) if share else box_mesh(sx, sy, sz, origin)
    o = obj_from_mesh(name, me, c, mat, loc, rot, parent)
    if bevel > 0:
        add_bevel(o, min(bevel, 0.45 * min(size)), seg)
    return o


def rounded_rect_outline(w, l, r, n_corner=8):
    """Plan-view outline (x across w, y along l), CCW, corner radius r."""
    r = min(r, w / 2 - 1e-6, l / 2 - 1e-6)
    pts = []
    cs = [(w / 2 - r, l / 2 - r, 0), (-w / 2 + r, l / 2 - r, 90), (-w / 2 + r, -l / 2 + r, 180), (w / 2 - r, -l / 2 + r, 270)]
    for cx, cy, a0 in cs:
        for i in range(n_corner + 1):
            a = math.radians(a0 + 90 * i / n_corner)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def prism_mesh(outline, h, z0=0.0, holes=None):
    """Extrude a closed 2D outline (list of (x,y)) between z0 and z0+h."""
    bm = bmesh.new()
    bot = [bm.verts.new((x, y, z0)) for x, y in outline]
    top = [bm.verts.new((x, y, z0 + h)) for x, y in outline]
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    n = len(outline)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    me = bpy.data.meshes.new("prism")
    bm.to_mesh(me)
    bm.free()
    return me


def rounded_box(name, w, l, h, r, loc=(0, 0, 0), c=None, mat=None, bevel=0.0, seg=3, n_corner=8, z0=0.0,
                parent=None, rot=(0, 0, 0)):
    key = f"rbox_{w:.5f}_{l:.5f}_{h:.5f}_{r:.5f}_{n_corner}_{z0:.5f}"
    me = cached_mesh(key, lambda: prism_mesh(rounded_rect_outline(w, l, r, n_corner), h, z0))
    o = obj_from_mesh(name, me, c, mat, loc, rot, parent)
    if bevel > 0:
        add_bevel(o, min(bevel, 0.45 * h), seg)
    else:
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(35))
    return o


def cyl_mesh(r, h, verts=32, origin="bottom", r_top=None):
    bm = bmesh.new()
    rt = r if r_top is None else r_top
    z0 = {"bottom": 0.0, "center": -h / 2, "top": -h}[origin]
    b = [bm.verts.new((r * math.cos(2 * math.pi * i / verts), r * math.sin(2 * math.pi * i / verts), z0)) for i in range(verts)]
    t = [bm.verts.new((rt * math.cos(2 * math.pi * i / verts), rt * math.sin(2 * math.pi * i / verts), z0 + h)) for i in range(verts)]
    bm.faces.new(list(reversed(b)))
    bm.faces.new(t)
    for i in range(verts):
        j = (i + 1) % verts
        bm.faces.new((b[i], b[j], t[j], t[i]))
    me = bpy.data.meshes.new("cyl")
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(40))
    return me


def cyl(name, r, h, loc=(0, 0, 0), c=None, mat=None, verts=32, origin="bottom", rot=(0, 0, 0), bevel=0.0,
        parent=None, r_top=None):
    key = f"cyl_{r:.5f}_{h:.5f}_{verts}_{origin}_{r_top}"
    me = cached_mesh(key, lambda: cyl_mesh(r, h, verts, origin, r_top))
    o = obj_from_mesh(name, me, c, mat, loc, rot, parent)
    if bevel > 0:
        add_bevel(o, min(bevel, 0.45 * min(r, h)), 2)
    return o


def torus_mesh(R, r, maj=48, mnr=12):
    v, f = [], []
    for i in range(maj):
        a = 2 * math.pi * i / maj
        for j in range(mnr):
            b = 2 * math.pi * j / mnr
            v.append(((R + r * math.cos(b)) * math.cos(a), (R + r * math.cos(b)) * math.sin(a), r * math.sin(b)))
    for i in range(maj):
        for j in range(mnr):
            a = i * mnr + j
            b = ((i + 1) % maj) * mnr + j
            c_ = ((i + 1) % maj) * mnr + (j + 1) % mnr
            d = i * mnr + (j + 1) % mnr
            f.append((a, b, c_, d))
    return mesh_from("torus", v, f, smooth=True)


def torus(name, R, r, loc=(0, 0, 0), c=None, mat=None, rot=(0, 0, 0), parent=None, maj=48, mnr=12):
    me = cached_mesh(f"torus_{R:.5f}_{r:.5f}_{maj}_{mnr}", lambda: torus_mesh(R, r, maj, mnr))
    return obj_from_mesh(name, me, c, mat, loc, rot, parent)


def sphere(name, r, loc=(0, 0, 0), c=None, mat=None, seg=24, ring=12, parent=None):
    def build():
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=ring, radius=r)
        me = bpy.data.meshes.new("sphere")
        bm.to_mesh(me)
        bm.free()
        me.shade_smooth()
        return me
    me = cached_mesh(f"sph_{r:.5f}_{seg}_{ring}", build)
    return obj_from_mesh(name, me, c, mat, loc, (0, 0, 0), parent)


def plane(name, sx, sy, loc=(0, 0, 0), c=None, mat=None, rot=(0, 0, 0), parent=None):
    me = cached_mesh(f"plane_{sx:.5f}_{sy:.5f}", lambda: mesh_from(
        "plane", [(-sx / 2, -sy / 2, 0), (sx / 2, -sy / 2, 0), (sx / 2, sy / 2, 0), (-sx / 2, sy / 2, 0)], [(0, 1, 2, 3)]))
    if not me.uv_layers:
        uv = me.uv_layers.new(name="UVMap")
        for i, xy in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
            uv.data[i].uv = xy
    return obj_from_mesh(name, me, c, mat, loc, rot, parent)


def curve_tube(name, pts, radius, c=None, mat=None, resolution=6, parent=None, bevel_res=4):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = bevel_res
    cu.use_fill_caps = True
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)
    for bp, p in zip(sp.bezier_points, pts):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    cu.resolution_u = resolution
    o = bpy.data.objects.new(name, cu)
    (c or bpy.context.scene.collection).objects.link(o)
    if mat is not None:
        cu.materials.append(mat)
    if parent is not None:
        o.parent = parent
    return o


def font(bold=False):
    paths = FONT_BOLD_PATHS if bold else FONT_PATHS
    for p in paths:
        if os.path.exists(p):
            name = os.path.basename(p)
            f = bpy.data.fonts.get(name)
            return f or bpy.data.fonts.load(p)
    return None


def text(name, body, size, loc=(0, 0, 0), rot=(0, 0, 0), c=None, mat=None, align="CENTER", bold=False,
         extrude=0.0, parent=None):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body
    cu.size = size
    cu.align_x = align
    cu.align_y = "CENTER"
    cu.extrude = extrude
    f = font(bold)
    if f:
        cu.font = f
    o = bpy.data.objects.new(name, cu)
    (c or bpy.context.scene.collection).objects.link(o)
    o.location = loc
    o.rotation_euler = rot
    if mat is not None:
        cu.materials.append(mat)
    if parent is not None:
        o.parent = parent
    return o


def empty(name, loc=(0, 0, 0), rot=(0, 0, 0), c=None, parent=None, size=0.05):
    o = bpy.data.objects.new(name, None)
    o.empty_display_size = size
    (c or bpy.context.scene.collection).objects.link(o)
    o.location = loc
    o.rotation_euler = rot
    if parent is not None:
        o.parent = parent
    return o


def look_at_euler(eye, target, roll=0.0):
    d = Vector(target) - Vector(eye)
    q = d.to_track_quat("-Z", "Y")
    e = q.to_euler()
    if roll:
        e.rotate_axis("Z", roll)
    return e


def join(objs, name):
    """Join mesh objects (applies modifiers' base meshes only)."""
    ctx = bpy.context
    with ctx.temp_override(active_object=objs[0], selected_editable_objects=objs, selected_objects=objs):
        bpy.ops.object.join()
    objs[0].name = name
    return objs[0]


def set_prop(o, key, value):
    o[key] = value
    return o


def key_prop(o, key, frame, value, interp="CONSTANT"):
    o[key] = value
    o.keyframe_insert(data_path=f'["{key}"]', frame=frame)
    fc = find_fcurve(o, f'["{key}"]')
    if fc is not None:
        for kp in fc.keyframe_points:
            kp.interpolation = interp


def iter_fcurves(id_data):
    """All F-curves of an ID's action (Blender 4.4+ layered actions and legacy)."""
    ad = id_data.animation_data
    if ad is None or ad.action is None:
        return []
    act = ad.action
    if hasattr(act, "fcurves") and act.fcurves is not None:
        try:
            return list(act.fcurves)
        except Exception:
            pass
    out = []
    for layer in getattr(act, "layers", []):
        for strip in layer.strips:
            for cb in strip.channelbags:
                out.extend(cb.fcurves)
    return out


def find_fcurve(id_data, path, index=0):
    for fc in iter_fcurves(id_data):
        if fc.data_path == path and fc.array_index == index:
            return fc
    return None


def bake_keys(o, path, frames, values, index=None, interp="LINEAR"):
    """Write dense per-frame keys fast (values sampled at every render frame)."""
    values = np.asarray(values, dtype=float)
    if values.ndim == 1:
        values = values[:, None]
    idxs = range(values.shape[1]) if index is None else [index]
    if o.animation_data is None:
        o.animation_data_create()
    # create the fcurves via one keyframe_insert, then fill in bulk
    for k, ai in enumerate(idxs):
        try:
            o.keyframe_insert(data_path=path, index=ai, frame=float(frames[0]))
        except TypeError:          # scalar (non-array) property
            o.keyframe_insert(data_path=path, index=-1, frame=float(frames[0]))
        fc = find_fcurve(o, path, ai)
        fc.keyframe_points.clear()
        n = len(frames)
        fc.keyframe_points.add(n)
        co = np.empty(2 * n)
        co[0::2] = frames
        co[1::2] = values[:, k]
        fc.keyframe_points.foreach_set("co", co)
        ip = {"LINEAR": 1, "CONSTANT": 0, "BEZIER": 2}[interp]
        fc.keyframe_points.foreach_set("interpolation", [ip] * n)
        fc.update()


def bake_matrix(o, frames, mats):
    """Bake world matrices (unparented object) as dense loc/rot keys."""
    locs = np.array([m[:3, 3] for m in mats])
    rots = []
    prev = None
    for m in mats:
        e = Matrix([list(r) for r in m[:3, :3]]).to_euler("XYZ", prev) if prev is not None else \
            Matrix([list(r) for r in m[:3, :3]]).to_euler("XYZ")
        rots.append(tuple(e))
        prev = e
    o.rotation_mode = "XYZ"
    bake_keys(o, "location", frames, locs)
    bake_keys(o, "rotation_euler", frames, np.array(rots))


# ----------------------------------------------------------------------------- instancing
def gn_points_instancer(name, points, inst_collection, c=None, attrs=None, appear_frame=None):
    """Point cloud -> instances via Geometry Nodes.

    points: (N,3); attrs: dict name -> (N,) or (N,3) arrays. Reserved attrs:
      'rot' (N,3 euler), 'scl' (N,3), 'idx' (N, int: child index in collection).
    appear_frame: (N,) frame at which each instance appears (placement animation).
    """
    n = len(points)
    me = bpy.data.meshes.new(name + "_pts")
    me.vertices.add(n)
    me.vertices.foreach_set("co", np.asarray(points, dtype=np.float32).ravel())
    attrs = dict(attrs or {})
    if appear_frame is not None:
        attrs["appear"] = np.asarray(appear_frame, dtype=float)
    for k, v in attrs.items():
        v = np.asarray(v)
        if k == "idx":
            a = me.attributes.new(k, "INT", "POINT")
            a.data.foreach_set("value", v.astype(np.int32).ravel())
        elif v.ndim == 2:
            a = me.attributes.new(k, "FLOAT_VECTOR", "POINT")
            a.data.foreach_set("vector", v.astype(np.float32).ravel())
        else:
            a = me.attributes.new(k, "FLOAT", "POINT")
            a.data.foreach_set("value", v.astype(np.float32).ravel())
    me.update()
    o = bpy.data.objects.new(name, me)
    (c or bpy.context.scene.collection).objects.link(o)
    ng = _instancer_tree(inst_collection, appear_frame is not None, "idx" in attrs, "rot" in attrs, "scl" in attrs)
    mod = o.modifiers.new("Instancer", "NODES")
    mod.node_group = ng
    return o


def _instancer_tree(inst_coll, use_appear, use_idx, use_rot, use_scl):
    key = f"GN_inst_{inst_coll.name}_{int(use_appear)}{int(use_idx)}{int(use_rot)}{int(use_scl)}"
    ng = bpy.data.node_groups.get(key)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(key, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes
    L = ng.links
    gi = N.new("NodeGroupInput")
    go = N.new("NodeGroupOutput")
    ci = N.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = inst_coll
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    ci.transform_space = "ORIGINAL"
    iop = N.new("GeometryNodeInstanceOnPoints")
    L.new(gi.outputs[0], iop.inputs["Points"])
    L.new(ci.outputs[0], iop.inputs["Instance"])
    if use_idx:
        iop.inputs["Pick Instance"].default_value = True
        na = N.new("GeometryNodeInputNamedAttribute")
        na.data_type = "INT"
        na.inputs["Name"].default_value = "idx"
        L.new(na.outputs["Attribute"], iop.inputs["Instance Index"])
    if use_rot:
        na = N.new("GeometryNodeInputNamedAttribute")
        na.data_type = "FLOAT_VECTOR"
        na.inputs["Name"].default_value = "rot"
        er = N.new("FunctionNodeEulerToRotation")
        L.new(na.outputs["Attribute"], er.inputs[0])
        L.new(er.outputs[0], iop.inputs["Rotation"])
    if use_scl:
        na = N.new("GeometryNodeInputNamedAttribute")
        na.data_type = "FLOAT_VECTOR"
        na.inputs["Name"].default_value = "scl"
        L.new(na.outputs["Attribute"], iop.inputs["Scale"])
    if use_appear:
        na = N.new("GeometryNodeInputNamedAttribute")
        na.data_type = "FLOAT"
        na.inputs["Name"].default_value = "appear"
        st = N.new("GeometryNodeInputSceneTime")
        cmp = N.new("FunctionNodeCompare")
        cmp.data_type = "FLOAT"
        cmp.operation = "LESS_EQUAL"
        L.new(na.outputs["Attribute"], cmp.inputs[0])
        L.new(st.outputs["Frame"], cmp.inputs[1])
        L.new(cmp.outputs[0], iop.inputs["Selection"])
    L.new(iop.outputs[0], go.inputs[0])
    return ng


def hide_collection_render(c, hide=True):
    c.hide_render = hide
    c.hide_viewport = hide


def instance_of(name, coll_src, loc=(0, 0, 0), rot=(0, 0, 0), c=None, scale=None, parent=None):
    o = bpy.data.objects.new(name, None)
    o.instance_type = "COLLECTION"
    o.instance_collection = coll_src
    (c or bpy.context.scene.collection).objects.link(o)
    o.location = loc
    o.rotation_euler = rot
    if scale is not None:
        o.scale = scale
    if parent is not None:
        o.parent = parent
    return o


def library_collection(name):
    """Collection excluded from the view layer: holds instance sources."""
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
        lc = bpy.context.view_layer.layer_collection.children[name]
        lc.exclude = True
    return c


def np_mat(o):
    return np.array(o.matrix_world)


def mat_to_np(M):
    return np.array([list(r) for r in M])


def np_to_mat(a):
    return Matrix([list(map(float, r)) for r in a])
