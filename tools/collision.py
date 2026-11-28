"""Per-frame BVH overlap check between robot links, held parts, machine guards and products.

Groups (built by shots/hero_scene.py): ROBOT, STATIC, PHONE_<n>, PART_<n>[_x]. Moving
mechanism objects (press head, dispenser, tray carriage) are split out of STATIC into MECH.
Allowed contacts (time windows from the station events):
  * ROBOT tool  <-> PART while the part is held (attach - 0.25 s .. detach + 0.25 s)
  * PART_<n>    <-> PHONE_<n> always (parts are assembled into their own phone)
  * PART        <-> STATIC / MECH before it is picked (lying in its tray on the shuttle)
  * MECH press  <-> PHONE during the press hold
Everything else must never overlap.
"""
import numpy as np
import bpy
from mathutils.bvhtree import BVHTree


def _local_geom(o, dg):
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    v = np.array([tuple(x.co) for x in me.vertices], dtype=float)
    polys = [tuple(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    return v, polys


def _tree(v, polys, M):
    w = (M[:3, :3] @ v.T).T + M[:3, 3]
    return BVHTree.FromPolygons([tuple(x) for x in w], polys, all_triangles=False, epsilon=0.0)


def _moving(o, frames, scn):
    mats = []
    for f in (frames[0], frames[len(frames) // 2], frames[-1]):
        scn.frame_set(int(f))
        mats.append(np.array(o.matrix_world))
    return max(np.abs(m - mats[0]).max() for m in mats) > 1e-7


def check(out, step=1, log=None):
    scn = bpy.context.scene
    frames = out["frames"][::step]
    times = out["times"][::step]
    groups = {k: list(v) for k, v in out["groups"].items()}
    # split moving machine parts out of STATIC
    stat = groups.get("STATIC", [])
    mech = [o for o in stat if _moving(o, out["frames"], scn)]
    groups["STATIC"] = [o for o in stat if o not in mech]
    groups["MECH"] = mech
    rob = groups.get("ROBOT", [])
    groups["ROBOT"] = [o for o in rob if _moving(o, out["frames"], scn)]
    dg = bpy.context.evaluated_depsgraph_get()
    geo = {}
    for g, objs in groups.items():
        for o in objs:
            if o.type == "MESH" and o.name not in geo:
                v, p = _local_geom(o, dg)
                if len(p):
                    geo[o.name] = (v, p)
    ev = out["events"]
    holds = []
    for e in ev:
        if e["type"] == "attach":
            d = next((x for x in ev if x["type"] == "detach" and x.get("part") == e.get("part")
                      and x.get("serial") == e.get("serial") and x["t"] >= e["t"]), None)
            holds.append((e.get("serial"), str(e.get("part")), e["t"] - 0.25, (d["t"] if d else e["t"]) + 0.25, e["t"]))
    press = [(e["t"] - 0.15, x["t"] + 0.15) for e in ev if e["type"] == "press_hold"
             for x in ev if x["type"] == "press_release" and x["serial"] == e["serial"]]

    def allowed(ga, gb, t):
        a, b = sorted([ga, gb])
        if a.startswith("PART") and b.startswith("PHONE"):
            return a.split("_")[1] == b.split("_")[1]
        if a == "PART" or a.startswith("PART"):
            if b == "ROBOT" or (b.startswith("ROBOT")):
                ser = a.split("_")[1]
                return any(str(s) == ser and t0 <= t <= t1 for s, _p, t0, t1, _ta in holds)
            if b in ("STATIC", "MECH"):
                ser = a.split("_")[1]
                return any(str(s) == ser and t <= ta + 0.05 for s, _p, _t0, _t1, ta in holds) or not any(str(s) == ser for s, *_ in holds)
        if a == "MECH" and b.startswith("PHONE"):
            return any(t0 <= t <= t1 for t0, t1 in press)
        return False

    pairs = []
    names = list(groups)
    for i, ga in enumerate(names):
        for gb in names[i + 1:]:
            if ga == gb:
                continue
            if {ga, gb} <= {"STATIC", "MECH"}:
                continue
            if ga.startswith("PHONE") and gb.startswith("PHONE"):
                continue
            if (ga.startswith("PHONE") and gb == "STATIC") or (gb.startswith("PHONE") and ga == "STATIC"):
                continue        # pallets ride on the conveyor belts by design
            pairs.append((ga, gb))
    report = {"frames": len(frames), "checked_pairs": len(pairs), "violations": [], "allowed_contacts": 0}
    static_trees = None
    for f, t in zip(frames, times):
        scn.frame_set(int(f))
        trees = {}
        for g, objs in groups.items():
            if g == "STATIC" and static_trees is not None:
                continue
            tl = []
            for o in objs:
                if o.name in geo and not o.hide_render:
                    v, p = geo[o.name]
                    tl.append((o.name, _tree(v, p, np.array(o.matrix_world))))
            trees[g] = tl
        if static_trees is None:
            static_trees = trees.get("STATIC", [])
        trees["STATIC"] = static_trees
        for ga, gb in pairs:
            for na, ta in trees.get(ga, []):
                for nb, tb in trees.get(gb, []):
                    if ta.overlap(tb):
                        if allowed(ga, gb, t):
                            report["allowed_contacts"] += 1
                        else:
                            report["violations"].append((int(f), round(float(t), 4), na, nb))
    return report
