"""Shot 8 -- final test: camera AF chart, display colour patterns, RF shield-box door."""
import math

import bpy
import numpy as np

from anim.spec import S
from anim.stations.testers import ChartTest, DisplayTest, ShieldBox
from build.common import coll, empty, look_at_euler, plane
from build.lighting import area_light
from build.materials import M, emit, oled_material
from build.screens import chart_material
from build.testers import chart_station, display_station, shield_rack
from build import phone as phonemod
from shots import bake as B
from shots.common import begin, camera_rig, frame_times, hall_context, station_world


def colour_screen_material():
    m = bpy.data.materials.get("display_rgb")
    if m:
        return m
    m = oled_material("display_rgb", color=(1, 1, 1), strength=S()["lighting"]["aging_display_strength"] * 1.3)
    nt = m.node_tree
    rgb = [n for n in nt.nodes if n.type == "RGB"][0]
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_type = "OBJECT"
    at.attribute_name = "pcol"
    for l in list(rgb.outputs[0].links):
        nt.links.new(at.outputs["Color"], l.to_socket)
    return m


def build(seg, profile, threads=None):
    sc, fps, n = begin(profile, seg, threads)
    sp = S()
    slowmo = seg.get("slowmo", 1)
    nref = sp["film"]["ref_serial"]
    zc = sp["line"]["conveyor_height_m"]
    c = coll("SHOT")
    detail = "hero" if profile != "draft" else "medium"
    events = []
    if seg["name"] == "a":
        an = ChartTest("cam_rear")
        t0 = an.cycle_t0(nref) + seg["t_offset"]
        frames, times = frame_times(t0, n, fps, slowmo)
        h = chart_station(an.st, c, detail)
        W = station_world("cam_rear")
        d = an.chart_dist(times)
        B.bake_scalar(h["carriage"], "location", 1, frames, -d)
        # phone standing in the fixture, back camera toward the chart, display toward the camera
        ph = phonemod.build_phone("ph_af", c, upto="back_glass", parent=h["fixture"], lit_display=chart_material())
        ph["root"].rotation_euler = (math.pi / 2, 0, math.pi)
        ph["root"].location = (0, 0.004, 0.08)
        events = [{"t": an.cycle_t0(nref) + k * an.T / 2, "type": "chart_move", "station": "cam_rear"} for k in range(3)]
        st = an.st
        lbl = f"6.{st.index:03d}  Rear camera autofocus calibration"
    elif seg["name"] == "b":
        an = DisplayTest("display_test")
        t0 = an.cycle_t0(nref) + seg["t_offset"]
        frames, times = frame_times(t0, n, fps, slowmo)
        h = display_station(an.st, c, detail)
        W = station_world("display_test")
        B.bake_scalar(h["probe"], "location", 2, frames, an.probe_z(times))
        ph = phonemod.build_phone("ph_disp", c, upto="back_glass", lit_display=colour_screen_material())
        ph["root"].parent = None
        ph["root"].location = (W[0, 3], 0, zc + 0.03 + sp["phone"]["body_mm"][2] / 1000)
        ph["root"].rotation_euler = (math.pi, 0, math.pi / 2)       # display up
        pan = ph["panel"]
        pats = sp["final_test_detail"]["display"]["patterns"]
        idx = an.pattern_index(times)
        cols = np.array([pats[i] if i >= 0 else [0.0, 0.0, 0.0] for i in idx], dtype=float)
        pan["pcol"] = [0.0, 0.0, 0.0]
        B.bake_keys(pan, '["pcol"]', frames, cols, interp="CONSTANT")
        events = [{"t": t, "type": "pattern", "station": "display_test"} for t in times[np.r_[True, np.diff(idx) != 0]]]
        st = an.st
        lbl = f"6.{st.index:03d}  Display brightness / colour"
    else:
        an = ShieldBox("rf_5g")
        t0 = an.cycle_t0(nref) + sp["final_test_detail"]["rf"]["close_at_s"] + seg["t_offset"]
        frames, times = frame_times(t0, n, fps, slowmo)
        h = shield_rack(an.st, c, detail)
        W = station_world("rf_5g")
        k0 = nref % an.st.slots
        for k, door in enumerate(h["doors"]):
            B.bake_scalar(door, "location", 2, frames, an.door_pos(k, times))
            ph = phonemod.build_phone(f"ph_rf{k}", c, upto="back_glass", parent=door.parent)
            ph["root"].location = (0, 0.02, 0.031)
            ph["root"].rotation_euler = (0, 0, math.pi / 2)
        box_obj = h["doors"][k0].parent
        bx = box_obj.location
        events = an.events(times[0], times[-1])
        seg = dict(seg)
        seg["cam"] = [[0.0, [bx[0] + 0.12, bx[1] + 1.05, bx[2] + 0.40], [bx[0], bx[1] + 0.10, bx[2] + 0.17]],
                      [1.0, [bx[0] + 0.10, bx[1] + 1.00, bx[2] + 0.38], [bx[0], bx[1] + 0.10, bx[2] + 0.17]]]
        v = sp["lighting"]["vision"]
        area_light("rf_front", c, (W[0, 3] + bx[0], bx[1] + 0.7, bx[2] + 0.7), look_at_euler((W[0, 3] + bx[0], bx[1] + 0.7, bx[2] + 0.7),
                   (W[0, 3] + bx[0], bx[1], bx[2])), 0.4, v["work_light_w"] * 0.6, color=tuple(v["color_rgb"]), size_y=0.2)
        st = an.st
        lbl = f"6.{st.index:03d}  RF test: 5G  (shield box)"
    hall_context(c, st.x0 - 10, st.x1 + 10, skip={st.id})
    v = sp["lighting"]["vision"]
    area_light("vis", c, (W[0, 3], 0.1, 1.7), (0, 0, 0), 0.6, v["work_light_w"] * 0.8, color=tuple(v["color_rgb"]), size_y=0.3)
    camera_rig(seg, frames, c, W)
    return {"events": events, "t0": t0, "station": st.id, "label": lbl}
