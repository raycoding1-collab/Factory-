"""Shot 4 -- reflow: board enters the tunnel; 4x slow-motion macro of solder wetting (paste
collapses into fillets, chips settle and self-align); AOI strobes."""
import math

import bpy
import numpy as np

from anim.pcb_layout import _pads_for, generate
from anim.spec import S
from anim.stations.smt import AoiAnim, ReflowAnim
from build.aoi import build_inspection
from build.common import box, coll, empty, rng
from build.lighting import area_light
from build.materials import M
from build.reflow import build_reflow, paste_to_solder_material
from build import pcb as pcbmod
from shots import bake as B
from shots.common import begin, camera_rig, frame_times, hall_context, station_world
from shots.smt_common import panel


def _hero_chips(name, c, parent, centre, half, frames, times, ra, n):
    """Explicit chip + paste + fillet objects near the camera; returns the set of comps handled."""
    sp = S()
    lay = sp["pcb"]["panel_layout_mm"]
    ox, oy = lay["main"]
    r = rng("wet", name)
    handled = set()
    tol = sp["pcb"]["placement_tolerance_mm"] / 1000
    st_h = sp["pcb"]["stencil_thickness_mm"] / 1000
    mat = paste_to_solder_material()
    for idx, cp in enumerate(generate("main", "top")):
        if cp["kind"] not in ("chip_cap", "chip_res"):
            continue
        X, Y = cp["pos"][0] + ox / 1000, cp["pos"][1] + oy / 1000
        if abs(X - centre[0]) > half[0] or abs(Y - centre[1]) > half[1]:
            continue
        handled.add(idx)
        L_, W_, H_ = cp["size"]
        rot = cp["rot"]
        dx, dy = r.normal(0, tol / 2, 2)
        drz = r.normal(0, math.radians(sp["pcb"]["rotation_jitter_deg"]) / 2)
        delay = r.uniform(0, 0.04)
        wet = ra.wetting(n, times, delay)
        chip = box(f"{name}_chip{idx}", (L_, W_, H_), (0, 0, 0), c, M(cp["kind"]), bevel=W_ * 0.08, origin="bottom", parent=parent)
        # chip: on top of the paste (z = 0.55 * stencil) -> sinks onto the molten solder, self-aligns
        z = 0.000018 + st_h * (0.55 - 0.42 * wet)
        locs = np.stack([X + dx * (1 - wet), Y + dy * (1 - wet), z], axis=1)
        B.bake_keys(chip, "location", frames, locs)
        B.bake_keys(chip, "rotation_euler", frames, np.stack([np.zeros_like(wet), np.zeros_like(wet), rot + drz * (1 - wet)], axis=1))
        for (px, py, a, b) in _pads_for(cp):
            PX, PY = px + ox / 1000, py + oy / 1000
            br = box(f"{name}_paste{idx}_{px:.5f}", (a * 0.9, b * 0.9, st_h), (PX, PY, 0.000018), c, mat, bevel=min(a, b) * 0.15,
                     origin="bottom", parent=parent)
            # paste brick collapses to a thin wetted layer, then the fillet grows against the terminal
            br["wet"] = 0.0
            B.bake_keys(br, '["wet"]', frames, wet)
            B.bake_keys(br, "scale", frames, np.stack([1 + 0.08 * wet, 1 + 0.08 * wet, 1 - 0.8 * wet], axis=1))
            side = 1 if (PX - X) * math.cos(rot) + (PY - Y) * math.sin(rot) > 0 else -1
            fl = bpy.data.objects.new(f"{name}_fillet{idx}_{side}", pcbmod.library().objects[pcbmod.LIB.index("fillet")].data)
            c.objects.link(fl)
            fl.parent = parent
            fl.location = (X + side * L_ * 0.62 * math.cos(rot), Y + side * L_ * 0.62 * math.sin(rot), 0.000018)
            fl.rotation_euler = (0, 0, rot + (0 if side > 0 else math.pi))
            B.bake_keys(fl, "scale", frames, np.stack([L_ * 0.28 * wet + 1e-7, W_ * 1.05 * np.ones_like(wet), H_ * 0.7 * wet + 1e-7], axis=1))
    return handled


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
        ra = ReflowAnim("reflow_t")
        st = ra.st
        if seg["name"] == "a":
            t0 = ra.t_in(nref) + seg["t_offset"]
        else:
            t0 = ra.liquidus_time(nref) + seg["t_offset"]
        frames, times = frame_times(t0, n, fps, slowmo)
        h = build_reflow(st, c, "hero" if profile != "draft" else "medium")
        W = station_world("reflow_t")
        boards = range(nref - 12, nref + 4) if seg["name"] == "a" else [nref - 1, nref, nref + 1]
        cam_parent = None
        for k in boards:
            xs = ra.board_xs(k, times)
            if np.all(np.isnan(xs)):
                continue
            hero = (seg["name"] == "b" and k == nref)
            centre = (0.004, 0.017)
            half = (0.0075, 0.0055)
            if hero:
                holder = empty(f"pnl_{k}", c=c, size=0.01)
                lay = sp["pcb"]["panel_layout_mm"]
                handled = _hero_chips(f"hero{k}", c, holder, centre, half, frames, times, ra, k)
                def filt(which, cp, handled=handled):
                    if which != "main":
                        return True
                    i = next(j for j, d in enumerate(generate("main", "top")) if d["pos"] == cp["pos"] and d["kind"] == cp["kind"])
                    return i not in handled
                pr, _ = panel(f"pnlb_{k}", c, state="reflowed", comp_filter=filt, parent=holder)
                pr2, _ = panel(f"pnlp_{k}", c, state="placed", comp_filter=filt, parent=holder)
                wet = ra.wetting(k, times)
                B.key_visibility(pr, frames, wet >= 0.5)
                B.key_visibility(pr2, frames, wet < 0.5)
                root = holder
                cam_parent = holder
            else:
                ent = (times - ra.t_in(k)) > 212
                root, _ = panel(f"pnl_{k}", c, state="placed")
            mats = np.full((len(times), 4, 4), np.nan)
            for i, x in enumerate(xs):
                if not np.isnan(x):
                    M_ = np.eye(4)
                    M_[:3, 3] = (st.xc + x, 0, zc + t_pcb)
                    mats[i] = M_
            B.bake_world(root, frames, mats)
        events = [{"t": ra.t_in(nref), "type": "board_enter", "station": "reflow_t", "serial": nref},
                  {"t": ra.liquidus_time(nref), "type": "liquidus", "station": "reflow_t", "serial": nref}]
        lbl = f"1.{st.index:03d}  Reflow  (peak {sp['machines']['reflow']['peak_c']} C)"
        hall_context(c, st.x0 - 8, st.x1 + 8, skip={"reflow_t"})
        if seg["name"] == "b":
            sc2 = dict(seg)
            sc2["cam"] = [[u, [p[0] + centre[0], p[1] + centre[1], p[2] - zc - t_pcb], [q[0] + centre[0], q[1] + centre[1], q[2] - zc - t_pcb]]
                          for u, p, q in seg["cam"]]
            camera_rig(sc2, frames, c, np.eye(4), parent=cam_parent)
            # convection plate glow right above the board in the macro
            area_light("tunnel_glow", c, (0, 0, 0.065), (0, 0, 0), 0.08, 0.05, color=tuple(sp["emissive"]["reflow_glow"]["color"]),
                       parent=cam_parent)
        else:
            camera_rig(seg, frames, c, W)
    else:
        aa = AoiAnim("aoi_t", ["reflow_t", "aoi_t", "xray"]) if False else AoiAnim("aoi_t")
        st = aa.st
        t0 = aa.cycle_t0(nref) + aa.t_start + seg["t_offset"]
        frames, times = frame_times(t0, n, fps, slowmo)
        h = build_inspection(st, c, "hero" if profile != "draft" else "medium", kind="aoi")
        W = station_world("aoi_t")
        hxy = aa.head_xy(times)
        B.bake_scalar(h["gx"], "location", 0, frames, hxy[:, 0])
        B.bake_scalar(h["head"], "location", 1, frames, hxy[:, 1])
        ev = aa.strobes(times[0], times[-1])
        peak = sp["lighting"]["vision"]["strobe_strength"] / sp["emissive"]["vision_white"]["strength"]
        for col, o in h["rings"].items():
            sel = [e for e in ev if (e["light"] == "rgb") == (col != "vision_white")]
            B.bake_emit(o, frames, B.strobe_levels(frames, times, sel, fps, slowmo, peak, base=0.02))
        B.bake_emit(h["coax"], frames, B.strobe_levels(frames, times, [e for e in ev if e["light"] == "white"], fps, slowmo, peak, 0.02))
        root, _ = panel(f"pnl_{nref}", c, state="reflowed")
        root.location = (st.xc, 0, zc + t_pcb)
        events = ev
        lbl = f"1.{st.index:03d}  Automated optical inspection"
        hall_context(c, st.x0 - 8, st.x1 + 8, skip={"aoi_t"})
        camera_rig(seg, frames, c, W)
    return {"events": events, "t0": t0, "station": st.id, "label": lbl}
