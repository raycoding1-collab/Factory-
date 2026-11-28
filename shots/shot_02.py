"""Shot 2 -- paste printing: squeegee stroke + separation (printer), SPI scan line."""
import math

import bpy
import numpy as np

from anim.spec import S
from anim.stations.smt import PrinterAnim, SpiAnim
from build.aoi import build_inspection
from build.common import coll
from build.lighting import area_light
from build.materials import emit
from build.smt_printer import build_printer
from shots import bake as B
from shots.common import begin, camera_rig, frame_times, hall_context, station_world
from shots.smt_common import paste_bricks, panel


def build(seg, profile, threads=None):
    sc, fps, n = begin(profile, seg, threads)
    sp = S()
    slowmo = seg.get("slowmo", 1)
    nref = sp["film"]["ref_serial"]
    zc = sp["line"]["conveyor_height_m"]
    t_pcb = sp["pcb"]["thickness_mm"] / 1000
    c = coll("SHOT")
    events = []
    if seg["name"] in ("a", "b"):
        an = PrinterAnim("print_t", ["spi_b", "print_t", "spi_t"])
        t_ev = an.t_stroke if seg["name"] == "a" else an.t_sep
        t0 = an.cycle_t0(nref) + t_ev + seg["t_offset"]
        frames, times = frame_times(t0, n, fps, slowmo)
        h = build_printer(an.st, c, "hero" if profile != "draft" else "medium")
        W = station_world("print_t")
        # table, print head, blades, paste roll
        tz = an.table_z(times)
        B.bake_scalar(h["table"], "location", 2, frames, tz)
        y, df, dr = an.squeegee(times)
        B.bake_scalar(h["head"], "location", 1, frames, y)
        B.bake_scalar(h["blades"]["front"], "location", 2, frames, h["hz"] + df)
        B.bake_scalar(h["blades"]["rear"], "location", 2, frames, h["hz"] + dr)
        ns = np.floor((times - an.o) / an.T).astype(int)
        roll_y = y + np.where(ns % 2 == 0, -1, 1) * 0.009   # bead rolls ahead of the blade
        roll = h["roll"]
        B.bake_scalar(roll, "location", 1, frames, roll_y)
        roll.location = (0, roll_y[0], h["z_foil"] + 0.0055)
        B.bake_scalar(roll, "location", 2, frames, np.full(len(frames), h["z_foil"] + 0.0055))
        B.bake_scalar(roll, "rotation_euler", 0, frames, -(roll_y - roll_y[0]) / 0.0055)
        # boards: serial nref printed during the window; paste appears as the blade passes
        yhead = dict(zip(times, y))
        for k in (nref - 1, nref, nref + 1):
            xs = an.board_xs(k, times)
            state = "pasted" if k < nref else "bare"
            pr, _ = panel(f"pnl_{k}", c, state="bare")
            mats = np.full((len(times), 4, 4), np.nan)
            for i, x in enumerate(xs):
                if not np.isnan(x):
                    M_ = np.eye(4)
                    M_[:3, 3] = (an.st.xc + x, 0, zc + t_pcb + (tz[i] if abs(x) < 1e-6 else 0.0))
                    mats[i] = M_
            B.bake_world(pr, frames, mats)
            if k < nref:
                paste_bricks(f"paste_{k}", c, pr, lambda X, Y: -1e9)
            elif k == nref:
                # brick (x,y) is filled when the blade edge passes y during this stroke
                fwd = (k % 2 == 0)
                def appear(X, Y, fwd=fwd):
                    for f, tt, yy in zip(frames, times, y):
                        if tt >= an.cycle_t0(k) + an.t_stroke and ((yy <= Y) if fwd else (yy >= Y)):
                            return f
                    return 1e9
                paste_bricks(f"paste_{k}", c, pr, appear)
        events = an.events(times[0], times[-1])
        lbl = f"1.{an.st.index:03d}  Paste printer"
        if seg["name"] == "b":
            # under-stencil inspection light (low, at board level) lights the separation gap
            v = sp["lighting"]["vision"]
            area_light("under_stencil", c, (an.st.xc - 0.05, -0.09, zc + 0.004), (math.pi / 2 - 0.05, 0, -0.4), 0.05,
                       v["work_light_w"] * 0.05, color=tuple(v["color_rgb"]), size_y=0.006)
        x0, x1 = an.st.x0, an.st.x1
    else:
        an = SpiAnim("spi_t", ["print_t", "spi_t", "place_t01"])
        t0 = an.cycle_t0(nref) + an.t_scan + seg["t_offset"]
        frames, times = frame_times(t0, n, fps, slowmo)
        h = build_inspection(an.st, c, "hero" if profile != "draft" else "medium", kind="spi")
        W = station_world("spi_t")
        hy = an.head_y(times)
        B.bake_scalar(h["gx"], "location", 1, frames, hy)
        line = h["line"]
        line.location = (an.st.xc, hy[0], line.location[2])
        B.bake_scalar(line, "location", 1, frames, hy)
        B.bake_scalar(line, "location", 0, frames, np.full(len(frames), an.st.xc))
        B.bake_emit(line, frames, an.scanning(times))
        for k in (nref - 1, nref, nref + 1):
            xs = an.board_xs(k, times)
            pr, _ = panel(f"pnl_{k}", c, state="bare")
            mats = np.full((len(times), 4, 4), np.nan)
            for i, x in enumerate(xs):
                if not np.isnan(x):
                    M_ = np.eye(4)
                    M_[:3, 3] = (an.st.xc + x, 0, zc + t_pcb)
                    mats[i] = M_
            B.bake_world(pr, frames, mats)
            paste_bricks(f"paste_{k}", c, pr, lambda X, Y: -1e9)
        events = [{"t": an.cycle_t0(nref) + an.t_scan, "type": "spi_scan", "station": "spi_t", "serial": nref}]
        lbl = f"1.{an.st.index:03d}  Solder paste inspection"
        x0, x1 = an.st.x0, an.st.x1
    hall_context(c, x0 - 10, x1 + 10, skip={an.sid})
    v = sp["lighting"]["vision"]
    area_light("vis_bar", c, (W[0, 3], 0.0, 1.30), (0, 0, 0), 0.5, v["work_light_w"] * 0.8, color=tuple(v["color_rgb"]), size_y=0.08)
    camera_rig(seg, frames, c, W)
    return {"events": events, "t0": t0, "station": an.sid, "label": lbl}
