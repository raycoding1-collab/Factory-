"""Shot 10 -- packaging and exit: phone into its box; a box leaves every 6 s; pull back."""
import math

import numpy as np

from anim.flow import UnitFlow
from anim.spec import S
from anim.stations.testers import PhoneInBox
from anim.takt import build_line
from build import phone as phonemod
from build.common import coll
from build.conveyor import pallet, pallet_conveyor
from build.lighting import area_light
from build.packaging import build_packaging_cell, retail_box
from shots import bake as B
from shots.common import begin, camera_rig, frame_times, hall_context, servo_curve, station_world


def build(seg, profile, threads=None):
    sc, fps, n = begin(profile, seg, threads)
    sp = S()
    slowmo = seg.get("slowmo", 1)
    nref = sp["film"]["ref_serial"]
    zc = sp["line"]["conveyor_height_m"]
    L = build_line()
    c = coll("SHOT")
    detail = "hero" if profile != "draft" else "medium"
    events = []
    if seg["name"] == "a":
        an = PhoneInBox("phone_in_box")
        t0 = an.cycle_t0(nref) + seg["t_offset"]
        frames, times = frame_times(t0, n, fps, slowmo)
        h = build_packaging_cell(an.st, c, detail)
        W = station_world("phone_in_box")
        q = an.sample(times)
        B.bake_six(h["robot"], frames, q)
        tw = an.tool_world(q)
        flow = UnitFlow(["weigh", "box_erect", "phone_in_box", "accessories"])
        bxy = sp["packaging_detail"]["box_xy_m"]
        for k in (nref - 1, nref, nref + 1):
            p = an.program(k)
            t0k = an.cycle_t0(k)
            ta = t0k + next(e["t"] for e in p.events if e["type"] == "attach")
            td = t0k + next(e["t"] for e in p.events if e["type"] == "detach")
            ph = phonemod.build_phone(f"ph_{k}", c, upto="back_glass")
            xs = flow.x(k, times) - an.st.xc
            mats = np.full((len(times), 4, 4), np.nan)
            q_a = an.program(k).sample([ta - t0k])[0]
            Ta = an.tool_world([q_a])[0]
            rest = np.eye(4)
            rest[:3, :3] = [[0, -1, 0], [-1, 0, 0], [0, 0, -1]]      # display up, length along x
            rest[:3, 3] = (0, 0, zc + sp["packaging_detail"]["phone_pick_dz_m"])
            rel = np.linalg.inv(Ta) @ rest
            box_root = retail_box(f"box_{k}", c)
            bm = np.full((len(times), 4, 4), np.nan)
            for i, tt in enumerate(times):
                bx = np.eye(4)
                adv = sp["machines"]["pallet_conveyor"]["belt_speed_mps"] * max(0.0, tt - (t0k + an.T))
                bx[:3, 3] = (bxy[0] + adv, bxy[1], zc)
                bm[i] = W @ bx
                if tt < ta:
                    if not np.isnan(xs[i]):
                        r_ = rest.copy()
                        r_[0, 3] = xs[i]
                        mats[i] = W @ r_
                elif tt < td:
                    mats[i] = W @ (tw[i] @ rel)
                else:
                    Td = an.tool_world(an.program(k).sample([td - t0k]))[0] @ rel
                    Td[0, 3] += sp["machines"]["pallet_conveyor"]["belt_speed_mps"] * max(0.0, tt - (t0k + an.T))
                    mats[i] = W @ Td
            B.bake_world(ph["root"], frames, mats)
            B.bake_world(box_root, frames, bm)
            pr = pallet(f"pal_{k}", c)
            pm = np.full((len(times), 4, 4), np.nan)
            for i, x in enumerate(xs):
                if not np.isnan(x):
                    M_ = np.eye(4)
                    M_[:3, 3] = (an.st.xc + x, 0, zc)
                    pm[i] = M_
            B.bake_world(pr, frames, pm)
        st = an.st
        events = [dict(e, t=an.cycle_t0(nref) + e["t"]) for e in an.program(nref).events]
        lbl = f"7.{st.index:03d}  Phone into box"
    else:
        st = L["outfeed"]
        ex_n, ex_t = min(L.exits_between(L.flow_time + (nref - 1) * L.takt, L.flow_time + (nref + 2) * L.takt), key=lambda e: e[0] != nref)
        t0 = ex_t + seg["t_offset"]
        frames, times = frame_times(t0, n, fps, slowmo)
        W = station_world("outfeed")
        x_end = st.x1
        # outfeed + accumulation conveyor with sealed boxes, one leaving the line every takt
        ob = L["out_buffer"]
        conv = pallet_conveyor("outconv", ob.x0, st.x1, c)
        v = sp["machines"]["pallet_conveyor"]["belt_speed_mps"]
        for k in range(nref - 6, nref + 3):
            b = retail_box(f"obox_{k}", c, lid=True)
            te = L.exit_time(k)
            mats = np.full((len(times), 4, 4), np.nan)
            for i, tt in enumerate(times):
                x = x_end - v * (te - tt)
                if x < ob.x0 - 0.5:
                    continue
                if x > x_end + 1.5:
                    continue                 # collected by the take-away AGV, out of shot
                # beyond x_end the box rides the take-away belt at the same speed
                M_ = np.eye(4)
                M_[:3, 3] = (x, 0, sp["line"]["conveyor_height_m"])
                mats[i] = M_
            B.bake_world(b, frames, mats)
        v = sp["lighting"]["vision"]
        # continuous overhead strip light along the outfeed (boxes stay lit as they travel)
        area_light("outstrip", c, (st.x1 - 4.0, 0.0, 1.75), (0, 0, 0), 9.0, v["work_light_w"] * 5, color=tuple(v["color_rgb"]),
                   size_y=0.15, spread=math.radians(100))
        for nn, tt in L.exits_between(times[0], times[-1]):
            events.append({"t": tt, "type": "phone_exit", "station": "outfeed", "serial": nn})
        lbl = "7.105  Line exit: one phone every 6 s"
    hall_context(c, st.x0 - 25, st.x1 + 10, skip={st.id})
    v = sp["lighting"]["vision"]
    area_light("vis", c, (W[0, 3], 0.0, 1.75), (0, 0, 0), 0.8, v["work_light_w"], color=tuple(v["color_rgb"]), size_y=0.4)
    camera_rig(seg, frames, c, W)
    info = {"events": events, "t0": t0, "station": st.id, "label": lbl}
    if seg["name"] == "a":
        info["servo"] = servo_curve(q, times, an.model.vmax)
    return info
