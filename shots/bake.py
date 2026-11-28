"""Bake anim/ samples into Blender keys (dense per-frame keys at the render frame times)."""
import math

import bpy
import numpy as np
from mathutils import Matrix

from anim.spec import S
from build.common import bake_keys, find_fcurve, np_to_mat

TIMEBASE = {}


def frame_times(t0, n_frames, fps, slowmo=1.0):
    """Simulation time of each output frame (frame 1..n)."""
    f = np.arange(1, n_frames + 1)
    t = t0 + (f - 1) / fps / slowmo
    return f.astype(float), t


def _fill_nan(mats):
    mats = np.array(mats, dtype=float)
    valid = ~np.isnan(mats[:, 0, 0])
    if not valid.any():
        return mats, valid
    idx = np.where(valid)[0]
    for i in range(len(mats)):
        if not valid[i]:
            j = idx[np.argmin(np.abs(idx - i))]
            mats[i] = mats[j]
    return mats, valid


def key_visibility(o, frames, valid):
    """Constant keys on hide_render/hide_viewport at visibility transitions only."""
    prev = None
    for f, v in zip(frames, valid):
        if prev is None or v != prev:
            for attr in ("hide_render", "hide_viewport"):
                setattr(o, attr, not v)
                o.keyframe_insert(attr, frame=f)
            prev = v
    for attr in ('hide_render', 'hide_viewport'):
        fc = find_fcurve(o, attr)
        if fc:
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"


def bake_world(o, frames, mats, parent_world=None):
    """Bake (N,4,4) world (or parent-relative) matrices; NaN entries hide the object."""
    mats, valid = _fill_nan(mats)
    if not valid.any():
        o.hide_render = o.hide_viewport = True
        return
    if parent_world is not None:
        Pinv = np.linalg.inv(parent_world)
        mats = np.einsum("ij,njk->nik", Pinv, mats)
    locs = mats[:, :3, 3]
    eul = []
    prev = None
    for m in mats:
        M3 = Matrix([list(r) for r in m[:3, :3]])
        e = M3.to_euler("XYZ", prev) if prev is not None else M3.to_euler("XYZ")
        eul.append(tuple(e))
        prev = e
    o.rotation_mode = "XYZ"
    bake_keys(o, "location", frames, locs)
    bake_keys(o, "rotation_euler", frames, np.array(eul))
    if not valid.all():
        key_visibility(o, frames, valid)


def bake_scara(rb, frames, q):
    g = S()["build"]["scara_geom"]
    bake_keys(rb["j1"], "rotation_euler", frames, q[:, 0], index=2)
    bake_keys(rb["j2"], "rotation_euler", frames, q[:, 1], index=2)
    bake_keys(rb["j3"], "location", frames, -g["flange_below_arm2_m"] + q[:, 2], index=2)
    bake_keys(rb["j4"], "rotation_euler", frames, q[:, 3], index=2)


def bake_six(rb, frames, q):
    axes = [("l1", 2), ("l2", 1), ("l3", 1), ("l4", 0), ("l5", 1), ("l6", 0)]
    for i, (nm, ax) in enumerate(axes):
        bake_keys(rb[nm], "rotation_euler", frames, q[:, i], index=ax)


def strobe_levels(frames, t_frames, events, fps, slowmo, peak, base=0.0, duration=None):
    """Emission per frame for instantaneous strobes, integrated over the 180-degree shutter."""
    duration = duration or S()["machines"]["aoi"]["strobe_ms"] / 1000.0
    shutter = S()["look"]["shutter"] / fps / slowmo           # shutter-open time in sim seconds
    lv = np.full(len(frames), base, dtype=float)
    for e in events:
        ts = e["t"]
        for i, tf in enumerate(t_frames):
            a, b = tf - shutter / 2, tf + shutter / 2
            ov = max(0.0, min(b, ts + duration) - max(a, ts))
            if ov > 0:
                lv[i] += peak * ov / shutter
    return lv


def bake_emit(o, frames, levels):
    o["emit"] = float(levels[0])
    bake_keys(o, '["emit"]', frames, np.asarray(levels, dtype=float), interp="LINEAR")


def bake_scalar(o, path, index, frames, values):
    bake_keys(o, path, frames, np.asarray(values, dtype=float), index=index)
