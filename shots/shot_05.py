"""Shot 5 -- board test: 6-axis swaps boards in the 40-slot drawer tester, drawers slide shut,
test LEDs cascade."""
import math

import numpy as np

from anim.spec import S
from anim.stations.testers import BoardTester
from build.common import coll, empty
from build.lighting import area_light
from build.testers import board_tester
from build import phone as phonemod
from build.materials import emit
from shots import bake as B
from shots.common import begin, camera_rig, frame_times, hall_context, servo_curve, station_world


def build(seg, profile, threads=None):
    sc, fps, n = begin(profile, seg, threads)
    sp = S()
    slowmo = seg.get("slowmo", 1)
    nref = sp["film"]["ref_serial"]
    bt = BoardTester("board_cal")
    t0 = bt.cycle_t0(nref) + seg["t_offset"]
    frames, times = frame_times(t0, n, fps, slowmo)
    c = coll("SHOT")
    h = board_tester(bt.st, c, "hero" if profile != "draft" else "medium")
    W = station_world("board_cal")
    q = bt.sample(times)
    B.bake_six(h["robot"], frames, q)
    cap = sp["machines"]["board_tester"]["capacity"]
    lc = sp["board_tester_detail"]["led_count"]
    for k, d in h["drawers"].items():
        cab = 1 if k < cap // 2 else -1
        op = bt.drawer_pos(k, times)
        if np.any(op > 0):
            B.bake_scalar(d, "location", 1, frames, d.location[1] - cab * op)
        prog = bt.test_progress(k, times)
        for s_, led in enumerate(h["leds"][k]):
            lit = (prog * lc > s_).astype(float)
            # cascade right after the drawer closes (progress just started): sweep the bar once
            age = prog * sp["machines"]["board_tester"]["test_s"]
            sweep = ((age > 0) & (age < 0.5) & (age * lc / 0.5 >= s_)).astype(float)
            B.bake_emit(led, frames, np.clip(lit * 0.6 + sweep, 0, 1))
    # boards: new board (serial n) from input -> drawer, tested board (n-40) drawer -> output
    tool_w = bt.tool_world(q)
    for m in (nref, nref + 1):
        p = bt.program(m)
        tc0 = bt.cycle_t0(m)
        for part, ser in (("old", m - cap), ("new", m)):
            ta = tc0 + next(e["t"] for e in p.events if e["type"] == "attach" and e["part"] == part)
            td = tc0 + next(e["t"] for e in p.events if e["type"] == "detach" and e["part"] == part)
            o = phonemod.mainboard_instance(f"brd_{part}_{m}", c, None, loc=(0, 0, 0))
            k = m % cap
            cab, col, row, x, yc, yo, z = bt.slot_geometry(k)
            mats = np.full((len(times), 4, 4), np.nan)
            q_a = bt.program(m).sample([ta - tc0])[0]
            T_a = bt.tool_world([q_a])[0]
            if part == "new":
                rest = np.eye(4)
                rest[:3, 3] = (*sp["board_tester_detail"]["input_xy_m"], sp["board_tester_detail"]["conveyor_board_z_m"])
            else:
                rest = np.eye(4)
                rest[:3, 3] = (x, yo, z + sp["board_tester_detail"]["board_rest_m"])
            rel = np.linalg.inv(T_a) @ rest
            for i, tt in enumerate(times):
                if tt < ta:
                    if part == "old":
                        r = rest.copy()
                        r[1, 3] = yc - (yc - yo) * bt.drawer_pos(k, [tt])[0] / sp["machines"]["board_tester"]["drawer_stroke_m"]
                        mats[i] = W @ r
                    else:
                        mats[i] = W @ rest
                elif tt < td:
                    mats[i] = W @ (tool_w[i] @ rel)
                else:
                    T_d = bt.tool_world(bt.program(m).sample([td - tc0]))[0] @ rel
                    if part == "new":
                        r = T_d.copy()
                        r[1, 3] = yc - (yc - yo) * bt.drawer_pos(k, [tt])[0] / sp["machines"]["board_tester"]["drawer_stroke_m"]
                        mats[i] = W @ r
                    else:
                        r = T_d.copy()
                        r[0, 3] += sp["machines"]["board_conveyor"]["speed_mps"] * max(0.0, tt - td - 0.3)
                        mats[i] = W @ r
            B.bake_world(o, frames, mats)
    events = bt.events(times[0], times[-1])
    hall_context(c, bt.st.x0 - 10, bt.st.x1 + 10, skip={"board_cal"})
    v = sp["lighting"]["vision"]
    area_light("vis", c, (W[0, 3], 0, 1.75), (0, 0, 0), 0.8, v["work_light_w"] * 1.5, color=tuple(v["color_rgb"]), size_y=0.5)
    camera_rig(seg, frames, c, W)
    return {"events": events, "t0": t0, "station": "board_cal", "label": f"2.{bt.st.index:03d}  Board test  (40 slots)",
            "servo": servo_curve(q, times, bt.model.vmax)}
