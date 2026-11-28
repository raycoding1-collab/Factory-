"""Shot 7 -- air-pressure leak test (lid closes, pressure decay), cosmetic dome inspection."""
import math

import numpy as np

from anim.spec import S
from anim.stations.testers import Dome, LeakTest
from build.common import coll
from build.lighting import area_light
from build.testers import dome_station, leak_fixtures
from build import phone as phonemod
from shots import bake as B
from shots.common import begin, camera_rig, frame_times, hall_context, station_world


def build(seg, profile, threads=None):
    sc, fps, n = begin(profile, seg, threads)
    sp = S()
    slowmo = seg.get("slowmo", 1)
    nref = sp["film"]["ref_serial"]
    c = coll("SHOT")
    detail = "hero" if profile != "draft" else "medium"
    if seg["name"] == "a":
        an = LeakTest("leak")
        k0 = an.slot_of(nref)
        t0 = an.cycle_t0(nref) + sp["leak_detail"]["load_s"] + seg["t_offset"]
        frames, times = frame_times(t0, n, fps, slowmo)
        h = leak_fixtures(an.st, c, detail)
        W = station_world("leak")
        for k, (lid, led) in enumerate(zip(h["lids"], h["leds"])):
            lz, pk, state = an.phase(k, times)
            B.bake_scalar(lid, "location", 2, frames, lz)
            B.bake_emit(led, frames, np.where(state == 5, 1.0, np.where(state > 0, 0.35, 0.0)))
            fx = lid.parent
            ph = phonemod.build_phone(f"ph_leak{k}", c, upto="back_glass", parent=fx)
            ph["root"].location = (0, 0, 0.072)
        xk = (k0 - (an.slots - 1) / 2) * sp["leak_detail"]["pitch_m"]
        events = an.events(times[0], times[-1])
        seg = dict(seg)
        seg["cam"] = [[u, [p[0] + xk, p[1], p[2]], [q[0] + xk, -0.30, q[2]]] for u, p, q in seg["cam"]]
        st = an.st
        lbl = f"5.{st.index:03d}  Air-pressure leak test  ({sp['machines']['leak_test']['test_pressure_kpa']} kPa)"
    else:
        an = Dome("cosmetic")
        t0 = an.cycle_t0(nref) + an.t_cap0 + seg["t_offset"]
        frames, times = frame_times(t0, n, fps, slowmo)
        h = dome_station(an.st, c, detail)
        W = station_world("cosmetic")
        B.bake_scalar(h["table"], "location", 2, frames, an.table_z(times))
        ph = phonemod.build_phone("ph_dome", c, upto="back_glass", parent=h["table"])
        ph["root"].location = (0, 0, sp["line"]["conveyor_height_m"] + 0.03)
        ph["root"].rotation_euler = (0, 0, math.pi / 2)
        ev = an.captures(times[0], times[-1])
        peak = sp["lighting"]["vision"]["strobe_strength"] / sp["emissive"]["vision_white"]["strength"]
        for r, o in enumerate(h["rings"]):
            sel = [e for e in ev if e["ring"] == r]
            B.bake_emit(o, frames, B.strobe_levels(frames, times, sel, fps, slowmo, peak * 0.6, base=0.0, duration=0.012))
        events = ev
        st = an.st
        lbl = f"5.{st.index:03d}  Cosmetic inspection  ({sp['machines']['cosmetic_dome']['captures']} captures)"
    hall_context(c, st.x0 - 10, st.x1 + 10, skip={st.id})
    v = sp["lighting"]["vision"]
    area_light("vis", c, (W[0, 3], 0, 1.75), (0, 0, 0), 0.8, v["work_light_w"], color=tuple(v["color_rgb"]), size_y=0.3)
    camera_rig(seg, frames, c, W)
    return {"events": events, "t0": t0, "station": st.id, "label": lbl}
