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
    p = S()["render"]["profiles"][profile]
    if profile == "final" and seg.get("wide"):
        return p.get("fps_wide", p["fps"])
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
    return cam


def begin(profile, seg, threads=None):
    """Fresh scene with render settings for one segment."""
    sc = reset_scene()
    fps = seg_fps(seg, profile)
    apply_profile(sc, profile, threads=threads, fps=fps)
    n = seg_frames(seg, profile)
    sc.frame_start, sc.frame_end = 1, n
    sc["sim_rate"] = 1.0 / seg.get("slowmo", 1)
    lighting.set_world(sc)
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
    tile = ceiling_tile(lit)
    gx = sp["hall"]["column_grid_x_m"]
    for i in range(int((x1 - x0) / gx) + 4):
        for j in range(-n_side - 1, n_side + 2):
            instance_of(f"ctx_ceil_{i}_{j}", tile, (x0 - 2 * gx + (i + 0.5) * gx, j * sp["line"]["line_pitch_m"], 0), c=c)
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
