"""Shot 3 -- placement: gantry-rigged macro on the revolver head at real speed, then an 8x
slow-motion macro of 0201 placements on the board."""
import math

import bpy
import numpy as np

from anim.spec import S
from anim.stations.smt import PlacementPlan
from build.common import coll, empty
from build.lighting import area_light
from build.placement import build_placement
from shots import bake as B
from shots.common import begin, camera_rig, frame_times, hall_context, station_world
from shots.smt_common import panel


SID = "place_t03"


def build(seg, profile, threads=None):
    sc, fps, n = begin(profile, seg, threads)
    sp = S()
    pm = sp["machines"]["placement"]
    slowmo = seg.get("slowmo", 1)
    nref = sp["film"]["ref_serial"]
    zc = sp["line"]["conveyor_height_m"]
    t_pcb = sp["pcb"]["thickness_mm"] / 1000
    plan = PlacementPlan(SID, ["place_t02", SID, "place_t04"])
    first_place = min(t for h, k, t, ci, nz in plan.ops if k == "place" and h == 0)
    t0 = plan.cycle_t0(nref) + first_place + seg["t_offset"]
    frames, times = frame_times(t0, n, fps, slowmo)
    c = coll("SHOT")
    h = build_placement(plan.st, c, "hero" if profile != "draft" else "medium")
    W = station_world(SID)
    # heads
    z_board = zc + t_pcb
    for g, hd in enumerate(h["heads"]):
        xy, ang, z = plan.head_state(g, times)
        B.bake_scalar(hd["beam"], "location", 1, frames, xy[:, 1])
        B.bake_scalar(hd["car"], "location", 0, frames, xy[:, 0])
        B.bake_scalar(hd["turret"], "rotation_euler", 1, frames, -ang)
        step = 2 * math.pi / pm["nozzles_per_head"]
        active = np.mod(np.round(ang / step), pm["nozzles_per_head"]).astype(int)
        R = sp["smt_detail"]["placement"]["head_tip_r_m"]
        loaded = plan.loaded(g, times)
        for k, (ext, comp) in enumerate(zip(hd["nozzles"], hd["comps"])):
            stroke = np.where(active == k, z, 0.0)
            B.bake_scalar(ext, "location", 2, frames, -R + stroke)
            vis = loaded[:, k]
            B.key_visibility(comp, frames, vis)
    servo_xy = xy if True else None
    # feeder tape advance: each pick indexes that feeder by one tape pitch (2 mm)
    # boards: n on the module (components of earlier modules present, this module appears as placed)
    for k in (nref - 1, nref, nref + 1):
        xs = plan.board_xs(k, times)
        mod = plan.module
        if k == nref:
            def filt(which, cp):
                return cp["module"] <= mod
            def appear(which, cp):
                if cp["module"] < mod:
                    return -1e9
                ci = next(i for i, d in enumerate(plan.comps) if d["board"] == which and d["pos"] == cp["pos"])
                tp = plan.cycle_t0(k) + plan.place_time(ci) + plan.dt / 2 * 0.7
                return float(np.interp(tp, times, frames, left=-1e9, right=1e9))
            pr, _ = panel(f"pnl_{k}", c, state="placed", comp_filter=filt, appear_comp=appear)
        else:
            lim = mod if k > nref else mod + 1
            pr, _ = panel(f"pnl_{k}", c, state="placed", comp_filter=lambda w, cp, lim=lim: cp["module"] < lim)
        mats = np.full((len(times), 4, 4), np.nan)
        for i, x in enumerate(xs):
            if not np.isnan(x):
                M_ = np.eye(4)
                M_[:3, 3] = (plan.st.xc + x, 0, z_board)
                mats[i] = M_
        B.bake_world(pr, frames, mats)
    events = plan.events(times[0], times[-1])
    hall_context(c, plan.st.x0 - 10, plan.st.x1 + 10, skip={SID})
    v = sp["lighting"]["vision"]
    area_light("vis_bar", c, (W[0, 3], 0.0, 1.32), (0, 0, 0), 0.6, v["work_light_w"], color=tuple(v["color_rgb"]), size_y=0.12)
    if seg.get("rig"):
        # camera rides on gantry 0's head carriage (motion-control rig on the gantry)
        car = h["heads"][0]["car"]
        hz = h["heads"][0]["head"].location[2]
        seg = dict(seg)
        seg["cam"] = [[u, [p[0], p[1], hz + p[2]], [q[0], q[1], hz + q[2]]] for u, p, q in seg["cam"]]
        camera_rig(seg, frames, c, np.eye(4), parent=car)
    else:
        # aim at the cluster this head places during the window
        ops = [(t, ci) for hh, kk, t, ci, nz in plan.ops if kk == "place" and hh == 0]
        tmid = (t0 + 0.5 * (times[-1] - times[0])) - plan.cycle_t0(nref)
        ci = min(ops, key=lambda o: abs(o[0] - tmid))[1]
        cx, cy = plan.comps[ci]["panel_xy"]
        seg = dict(seg)
        seg["cam"] = [[u, [p[0] + cx, p[1] + cy, p[2]], [q[0] + cx, q[1] + cy, q[2]]] for u, p, q in seg["cam"]]
        camera_rig(seg, frames, c, W)
    from shots.common import servo_curve
    sv = servo_curve(servo_xy, times, [pm["gantry_vmax"], pm["gantry_vmax"]])
    return {"events": events, "t0": t0, "station": SID, "label": f"1.{plan.st.index:03d}  High-speed placement", "servo": sv}
