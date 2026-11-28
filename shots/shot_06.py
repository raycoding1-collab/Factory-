"""Shot 6 -- hero assembly: mainboard drop (wide), BTB buckle (4x macro), screwdriving,
adhesive bead (4x macro), back glass placement, press."""
import math

import bpy
import numpy as np

from anim.spec import S
from anim.stations import assembly as A
from build.common import coll, look_at_euler
from build.lighting import area_light
from shots.common import begin, camera_rig, frame_times, hall_context, seg_frames, servo_curve, station_world
from shots.hero_scene import build_station_scene

SEG_STATION = {"a": "mainboard", "b": "btb", "c": "screws_1", "d": "adhesive", "e": "back_glass", "f": "press"}


def event_time(anim, n, kind):
    if kind == "cycle":
        return anim.cycle_t0(n)
    if hasattr(anim, "program"):
        p = anim.program(n)
        return anim.cycle_t0(n) + next(e["t"] for e in p.events if e["type"] == kind)
    for e in anim.events(anim.cycle_t0(n), anim.cycle_t0(n) + anim.T):
        if e["type"] == kind:
            return e["t"]
    raise KeyError(kind)


def work_light(c, st, W):
    v = S()["lighting"]["vision"]
    w, h = v["work_light_size_m"]
    x = W[0, 3]
    area_light(f"work_{st}", c, (x, 0.0, 1.62), (0, 0, 0), w, v["work_light_w"], color=tuple(v["color_rgb"]), size_y=h,
               spread=math.radians(v["work_light_spread_deg"]))
    area_light(f"work2_{st}", c, (x, -0.35, 1.45), look_at_euler((x, -0.35, 1.45), (x, 0, 0.92)), 0.25, v["work_light_w"] * 0.4,
               color=tuple(v["color_rgb"]), size_y=0.06)


def build(seg, profile, threads=None):
    sc, fps, n = begin(profile, seg, threads)
    sid = SEG_STATION[seg["name"]]
    H = A.hero_stations()
    anim = H[sid]
    nref = S()["film"]["ref_serial"]
    t_ev = event_time(anim, nref, seg["event"])
    t0 = t_ev + seg.get("t_offset", 0.0)
    slowmo = seg.get("slowmo", 1)
    out = build_station_scene(sid, t0, n, fps, slowmo, detail="hero" if profile != "draft" else "medium", stations=H)
    W = station_world(sid)
    c = coll("SHOT")
    st = anim.st
    hall_context(c, st.x0 - 14, st.x1 + 14, skip={sid})
    work_light(c, sid, W)
    frames, _ = frame_times(t0, n, fps, slowmo)
    v = S()["lighting"]["vision"]
    if "tool_ring" in out["handles"]:
        from build.materials import emit
        emit(out["handles"]["tool_ring"], v["tool_ring_emit"])
    if seg.get("macro"):
        # the station's small LED spot on the work point (as fitted for vision in macro work)
        tg = np.array(seg["cam"][0][2], dtype=float)
        pw = (W @ np.r_[tg, 1.0])[:3]
        from build.lighting import spot_light
        eye = pw + np.array([-0.06, 0.05, 0.12])
        spot_light("macro_fill", c, tuple(eye), look_at_euler(eye, pw), v["macro_fill_w"], math.radians(35), 0.4, 0.004,
                   color=tuple(v["color_rgb"]))
    if seg.get("rig") == "needle":
        # motion-control rig on the dispenser's Z carriage: the camera rides with the needle
        camera_rig(seg, frames, c, np.eye(4), parent=out["handles"]["zcar"])
    else:
        camera_rig(seg, frames, c, W)
    lbl = f"{st.stage}.{st.index:03d}  {st.name}"
    info = {"events": out["events"], "t0": t0, "station": sid, "label": lbl}
    if "q" in out:
        info["servo"] = servo_curve(out["q"], out["times"], anim.model.vmax)
    return info
