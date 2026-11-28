"""Shot 1 -- establishing: lights-out hall, 11 lines receding, AGVs gliding, stack lights
blinking; slow crane up."""
import math

import bpy
import numpy as np

from anim.spec import S
from anim.stations.testers import AgvPath
from anim.takt import build_line
from build import hall, line as linemod
from build.agv import build_agv
from build.common import coll, library_collection, rng
from build.materials import emit
from shots import bake as B
from shots.common import begin, camera_rig, frame_times


def build(seg, profile, threads=None):
    sc, fps, n = begin(profile, seg, threads)
    sp = S()
    slowmo = seg.get("slowmo", 1)
    L = build_line()
    t0 = sp["film"]["ref_serial"] * L.takt + seg["t_offset"]
    frames, times = frame_times(t0, n, fps, slowmo)
    c = coll("SHOT")
    hall.build_hall(c, lit=False, n_side=5)
    lod = library_collection("LIB_line_far")
    for st in L.stations:
        if st.kind in ("buffer",):
            continue
        linemod.build_station_generic(st, lod, "far", label=False)
    linemod.neighbour_lines(lod, c, n_side=5, skip_index=99)
    # distant machine windows read a little brighter in the establishing wide (depth cue)
    for o in lod.objects:
        if "_glow" in o.name:
            emit(o, S()["build"]["cell"]["far_window_glow"] * 5)
    # stack lights: the hero line's amber lights blink on a few stations (material call / changeover)
    r = rng("stack")
    for o in lod.objects:
        if o.name.endswith("_stack_amber") and r.random() < 0.12:
            per = r.uniform(0.8, 1.4)
            ph = r.uniform(0, per)
            lv = ((times + ph) % per < per / 2).astype(float)
            B.bake_emit(o, frames, lv)
    # AGVs on the lanes of the lines in view
    pitch = sp["line"]["line_pitch_m"]
    lane = sp["line"]["agv_lane_offset_m"]
    k = 0
    for li in range(-5, 6):
        for j in range(sp["logistics"]["agv"]["count_per_line"]):
            rr = rng("agv", li, j)
            x0 = float(rr.uniform(60, 160))
            path = AgvPath(k, x0, x0 + float(rr.uniform(15, 40)), li * pitch + lane, phase=float(rr.uniform(0, 60)))
            ag = build_agv(f"agv_{li}_{j}", c)
            x, y, yaw = path.pose(times)
            B.bake_scalar(ag, "location", 0, frames, x)
            B.bake_scalar(ag, "location", 1, frames, y)
            k += 1
    camera_rig(seg, frames, c, None)
    ev = [{"t": float(t), "type": "agv_pass", "station": "hall"} for t in times[:: max(1, len(times) // 3)]]
    return {"events": ev, "t0": t0, "station": "hall", "label": "11 lines  /  lights out"}
