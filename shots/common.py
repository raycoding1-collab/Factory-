"""Shot framework: segments, sim-time mapping, motion-control cameras, scene context."""
import importlib
import math
import os
import sys

import bpy
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from anim.spec import S  # noqa: E402
from anim.takt import build_line  # noqa: E402
from build import lighting  # noqa: E402
from build.common import bake_keys, coll, empty, look_at_euler, plane, reset_scene  # noqa: E402
from build.materials import M  # noqa: E402
from render.settings import apply_profile  # noqa: E402


def shot_spec(shot_id):
    return next(s for s in S()["shots"] if s["id"] == int(shot_id))


def segments(shot_id):
    return shot_spec(shot_id)["segments"]


def seg_fps(seg, profile):
    """Render fps of a segment. review: wides 30 fps, medium/macro/slow-motion 60 fps."""
    p = S()["render"]["profiles"][profile]
    if "fps_macro" in p:
        wide = seg["lens"] <= p["wide_lens_mm"] and seg.get("slowmo", 1) == 1 and not seg.get("macro")
        return p["fps"] if wide else p["fps_macro"]
    return p["fps"]


def seg_frames(seg, profile):
    return int(round(seg["dur"] * seg_fps(seg, profile)))


def station_world(sid):
    st = build_line()[sid]
    W = np.eye(4)
    W[0, 3] = st.xc
    return W


def ease(u):
    """Quintic ease-in/out (C2): motion-control style starts and stops."""
    u = np.clip(u, 0, 1)
    return u ** 3 * (10 - 15 * u + 6 * u * u)


def camera_rig(seg, frames, c, W=None, parent=None):
    """Physically based camera (36 mm sensor) with eased keys sampled per frame."""
    lk = S()["look"]
    cd = bpy.data.cameras.new("CAM")
    cd.lens = seg["lens"]
    cd.sensor_width = lk["sensor_width_mm"]
    cd.sensor_fit = "HORIZONTAL"
    cd.clip_start = 0.003 if seg.get("macro") or seg["lens"] >= 85 else 0.02
    cd.clip_end = 600.0
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = seg["fstop"]
    cam = bpy.data.objects.new("CAM", cd)
    c.objects.link(cam)
    if parent is not None:
        cam.parent = parent
    keys = seg["cam"]
    W = np.eye(4) if W is None else W
    n = len(frames)
    u = (np.asarray(frames) - frames[0]) / max(1, frames[-1] - frames[0])
    ku = np.array([k[0] for k in keys])
    P = np.array([k[1] for k in keys], dtype=float)
    Tg = np.array([k[2] for k in keys], dtype=float)
    locs, rots, focus = [], [], []
    prev = None
    for ui in u:
        j = max(0, min(len(ku) - 2, int(np.searchsorted(ku, ui, side="right") - 1)))
        a, b = ku[j], ku[j + 1]
        s = float(ease((ui - a) / max(b - a, 1e-9)))
        p = P[j] + (P[j + 1] - P[j]) * s
        tg = Tg[j] + (Tg[j + 1] - Tg[j]) * s
        pw = (W @ np.r_[p, 1.0])[:3]
        tw = (W @ np.r_[tg, 1.0])[:3]
        e = look_at_euler(pw, tw)
        if prev is not None:
            e = e.to_matrix().to_euler("XYZ", prev)
        prev = e
        locs.append(pw)
        rots.append(tuple(e))
        focus.append(float(np.linalg.norm(tw - pw)))
    bake_keys(cam, "location", frames, np.array(locs))
    bake_keys(cam, "rotation_euler", frames, np.array(rots))
    cd.dof.focus_distance = focus[0]
    bake_keys(cd, "dof.focus_distance", frames, np.array(focus))
    bpy.context.scene.camera = cam
    dress_scene(frames, seg)
    return cam


def dress_scene(frames, seg):
    """Finishing pass for every shot: running HMI dashboards, dust specks near the work lights."""
    from build.screens import dashboard_material, key_pages
    sc = bpy.context.scene
    fps = sc.render.fps
    slowmo = seg.get("slowmo", 1)
    mat, pages = dashboard_material()
    for o in list(bpy.data.objects):
        if o.type == "MESH" and o.name.endswith("_screen") and o.users_collection and not o.users_collection[0].name.startswith("LIB"):
            if o.material_slots:
                o.material_slots[0].link = "OBJECT"
                o.material_slots[0].material = mat
                key_pages(o, frames, fps, slowmo, S()["film"]["screen_page_s"], pages)
    _dust(frames)


def _dust(frames):
    """Rare dust specks drifting slowly in the light beams (filtered, positive-pressure air)."""
    from build.common import rng, sphere
    lights = [o for o in bpy.data.objects if o.type == "LIGHT" and (o.name.startswith("work") or o.name.startswith("vis"))]
    if not lights:
        return
    c = coll("DUST")
    r = rng("dust")
    n = S()["film"]["dust_specks"]
    from build.materials import M
    for i in range(n):
        L = lights[i % len(lights)]
        p = np.array(L.matrix_world.translation) + np.array([r.uniform(-0.5, 0.5), r.uniform(-0.4, 0.4), -r.uniform(0.05, 0.7)])
        o = sphere(f"dust{i}", r.uniform(0.00002, 0.00006), tuple(p), c, M("chart_matte"), seg=6, ring=3)
        v = r.normal(0, 0.004, 3)
        t = (np.asarray(frames) - frames[0]) / bpy.context.scene.render.fps / max(1.0, 1.0)
        bake_keys(o, "location", frames, p[None, :] + t[:, None] * v[None, :])


def begin(profile, seg, threads=None):
    """Fresh scene with render settings for one segment."""
    sc = reset_scene()
    fps = seg_fps(seg, profile)
    p = S()["render"]["profiles"][profile]
    wide = seg["lens"] <= p.get("wide_lens_mm", 0) and seg.get("slowmo", 1) == 1 and not seg.get("macro") and seg["lens"] < 50
    ov = {"samples": p["samples_macro"]} if ("samples_macro" in p and not wide) else None
    apply_profile(sc, profile, threads=threads, fps=fps, overrides=ov)
    n = seg_frames(seg, profile)
    sc.frame_start, sc.frame_end = 1, n
    sc["sim_rate"] = 1.0 / seg.get("slowmo", 1)
    lighting.set_world(sc)
    sc.view_settings.exposure += seg.get("ev", 0.0)        # per-cut camera exposure (aperture/ISO)
    # slow-motion shots are rendered at a higher effective frame rate: the 180-degree
    # shutter applies to the slowed time base (sim shutter = 0.5 / (fps * slowmo))
    return sc, fps, n


def frame_times(t0, n, fps, slowmo):
    f = np.arange(1, n + 1, dtype=float)
    return f, t0 + (f - 1) / fps / slowmo


def hall_context(c, x0, x1, lit=False, n_side=1, lines=True, detail="far", skip=None):
    """Dark hall around the action: floor, ceiling grid, nearby LOD machines on this line and
    the neighbouring lines (stack lights + interior glows give the lights-out depth)."""
    from build.hall import ceiling_tile
    from build import line as linemod
    from build.common import instance_of, library_collection
    sp = S()
    L = build_line()
    cx = 0.5 * (x0 + x1)
    W = 2 * (n_side + 0.5) * sp["line"]["line_pitch_m"]
    plane("ctx_floor", (x1 - x0) + 40, W + 20, (cx, 0, 0), c, M("esd_floor"))
    # lights out: the clean-room ceiling is a dark plane at this distance (grid only in shot 1)
    plane("ctx_ceiling", (x1 - x0) + 40, W + 20, (cx, 0, sp["hall"]["ceiling_height_m"]), c, M("powder_dark"), rot=(math.pi, 0, 0))
    if not lines:
        return
    skip = set(skip or [])
    lod = library_collection("LIB_ctx_line")
    for st in L.stations:
        if st.x1 < x0 - 5 or st.x0 > x1 + 5:
            continue
        if st.kind in ("buffer", "outfeed") or st.id in skip:
            continue
        o = linemod.build_station_generic(st, lod, "far", label=False)
    for k in range(-n_side, n_side + 1):
        inst = instance_of(f"ctx_line_{k}", lod, (0, k * sp["line"]["line_pitch_m"], 0), c=c)
    # the hero line copy must not duplicate the skipped (detailed) stations
    return lod


def anchor_time(seg, ev_time):
    return ev_time + seg.get("t_offset", 0.0)


def run_shot_module(shot_id):
    return importlib.import_module(f"shots.shot_{int(shot_id):02d}")


def servo_curve(q, times, vmax):
    """Per-frame normalised joint speed (max over joints of |dq/dt| / vmax) for the servo whine."""
    q = np.asarray(q, dtype=float)
    if len(q) < 2:
        return [0.0] * len(q)
    dt = np.gradient(np.asarray(times, dtype=float))
    v = np.abs(np.gradient(q, axis=0)) / dt[:, None]
    return [float(x) for x in np.max(v / np.asarray(vmax)[None, :], axis=1)]


def reflection_cards(sc):
    """Product-film reflection strips: rectangular area lights placed around the camera's focus point,
    visible ONLY to glossy rays (no diffuse light, not seen by camera), so metal / glass edges get crisp
    highlight lines while the lights-out exposure of the scene is unchanged. Sized and placed in units of
    the focus distance; radiance from the spec so highlights read the same at macro and wide scale."""
    import bpy
    cfg = S()["lighting"].get("reflection_cards")
    if not cfg or sc.camera is None:
        return
    f0 = sc.frame_current
    sc.frame_set((sc.frame_start + sc.frame_end) // 2)
    cam = sc.camera
    Mw = cam.matrix_world
    R3 = Mw.to_3x3()
    right, up, back = (np.array(R3.col[i]) for i in range(3))
    loc = np.array(Mw.translation)
    F = max(cam.data.dof.focus_distance, cfg["min_focus_m"])
    tgt = loc - back * F
    c = coll("REFLECT")
    for i, k in enumerate(cfg["cards"]):
        o = np.asarray(k["offset"], dtype=float) * F
        p = tgt + right * o[0] + up * o[1] + back * o[2]
        w, h = k["size"][0] * F, k["size"][1] * F
        ld = bpy.data.lights.new(f"refcard{i}", "AREA")
        ld.shape = "RECTANGLE"
        ld.size, ld.size_y = w, h
        ld.energy = cfg["radiance"] * math.pi * w * h
        ld.color = tuple(cfg.get("color", (1, 1, 1)))
        ob = bpy.data.objects.new(f"refcard{i}", ld)
        c.objects.link(ob)
        ob.location = p
        ob.rotation_euler = look_at_euler(p, tgt, roll=k.get("roll", 0.0))
        ob.visible_camera = False
        ob.visible_diffuse = False
        ob.visible_transmission = False
        ob.visible_volume_scatter = False
        ob.visible_glossy = True
    sc.frame_set(f0)
