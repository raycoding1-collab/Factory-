"""Shot 9 -- aging chamber: dolly along racks of thousands of glowing phones."""
import math

import numpy as np

from anim.profiles import SCurve
from anim.spec import S
from anim.takt import build_line
from build.aging import build_aging
from build.common import coll, rng
from build.screens import key_pages
from shots import bake as B
from shots.common import begin, camera_rig, frame_times, hall_context, station_world


def build(seg, profile, threads=None):
    sc, fps, n = begin(profile, seg, threads)
    sp = S()
    slowmo = seg.get("slowmo", 1)
    L = build_line()
    st = L["aging"]
    t0 = st.offset_s + sp["film"]["ref_serial"] * L.takt + seg["t_offset"]
    frames, times = frame_times(t0, n, fps, slowmo)
    c = coll("SHOT")
    h = build_aging(st, c, "hero" if profile != "draft" else "medium")
    W = station_world("aging")
    # loader gantry: moves between columns once per takt (loads one phone, unloads one)
    a = sp["layout"]["aging"]
    r = rng("loader")
    xs, zs = [], []
    prof = SCurve(1.2, 1.0, 1.5, 15.0)
    for tt in times:
        k = math.floor((tt - st.offset_s) / L.takt)
        u = ((tt - st.offset_s) % L.takt)
        xa = float(rng("ld", k).uniform(-2, 2))
        xb = float(rng("ld", k + 1).uniform(-2, 2))
        s = prof.pos(min(u, prof.T)) / 1.2
        xs.append(h["loader"].location[0] + xa + (xb - xa) * s)
        zs.append(0.4 + 1.5 * (0.5 + 0.5 * math.sin(k)))
    B.bake_scalar(h["loader"], "location", 0, frames, np.array(xs))
    hall_context(c, st.x0 - 12, st.x1 + 12, skip={"aging"})
    camera_rig(seg, frames, c, W)
    events = [{"t": st.offset_s + k * L.takt, "type": "agv_hum", "station": "aging"} for k in
              range(math.ceil((t0 - st.offset_s) / L.takt), math.ceil((times[-1] - st.offset_s) / L.takt))]
    return {"events": events, "t0": t0, "station": "aging", "label": f"7.{st.index:03d}  Aging chamber  ({h['count']} phones)"}
