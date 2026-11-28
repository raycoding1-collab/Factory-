"""Hero assembly cells (stage 4) built in line coordinates: enclosure, pallet conveyor,
robot + tool, tray shuttle, up-looking camera, dispenser gantry, press."""
import math

import bpy
import numpy as np

from anim.spec import S
from anim.stations.assembly import mount, phone_frame
from anim.takt import build_line
from build import cell as cellmod
from build.common import box, coll, cyl, empty, np_to_mat, torus
from build.conveyor import pallet_conveyor
from build.grippers import board_vacuum, btb_press, dispense_valve, glass_vacuum, screwdriver
from build.materials import M, emit
from build.robots.scara import build_scara
from build.robots.six_axis import build_six_axis


def station_root(st, c):
    """Station frame in world coordinates (line run along x, line centre y = 0)."""
    return empty(f"STN_{st.id}", (st.xc, 0.0, 0.0), c=c, size=0.1)


def enclosure(st, c, root, detail):
    parts = cellmod.cell(f"{st.id}_cell", st.L, st.D, st.H, c, stage=st.stage, detail=detail,
                         label=f"{st.stage}.{st.index:03d}  {st.name.upper()}")
    parts["root"].parent = root
    return parts


def mount_matrix(kind, sid):
    return mount(kind, sid)


def upcam(name, c, root):
    cs = S()["cells"]
    x, y = cs["upcam_xy_m"]
    zc = cs["table_z_m"]
    u = empty(name, (x, y, zc), c=c, parent=root, size=0.02)
    box(name + "_post", (0.05, 0.05, cs["upcam_focus_z_m"] - zc - 0.09), (0, 0, 0), c, M("alu_extrusion"), bevel=0.002,
        origin="bottom", parent=u)
    hz = cs["upcam_focus_z_m"] - 0.09
    box(name + "_cam", (0.045, 0.045, 0.05), (0, 0, hz - zc), c, M("powder_dark"), bevel=0.003, origin="bottom", parent=u)
    cyl(name + "_lens", 0.012, 0.02, (0, 0, hz - zc + 0.05), c, M("lens_glass"), 32, parent=u)
    ring = torus(name + "_ring", 0.028, 0.004, (0, 0, hz - zc + 0.065), c, M("vision_white"), parent=u, maj=48, mnr=10)
    emit(ring, 0.05)
    return u, ring


def tray_shuttle(name, c, root, part_builder):
    """Linear tray shuttle; the tray child moves along -y by one pitch per cycle."""
    cs = S()["cells"]
    tr = cs["tray"]
    px, py = tr["pick_xy_m"]
    zt = tr["z_m"]
    base = empty(name, (px, py, 0), c=c, parent=root, size=0.02)
    L = tr["pitch_m"] * tr["slots"]
    box(name + "_rail", (0.06, L + 0.1, zt - cs["table_z_m"] - 0.02), (0, -L / 2 + tr["pitch_m"] / 2, cs["table_z_m"]), c,
        M("alu_extrusion"), bevel=0.002, origin="bottom", parent=base)
    carriage = empty(name + "_carriage", (0, 0, 0), c=c, parent=base, size=0.02)
    box(name + "_tray", (0.085, L, 0.012), (0, -L / 2 + tr["pitch_m"] / 2, zt - 0.012), c, M("pom_black"), bevel=0.001,
        origin="bottom", parent=carriage)
    return base, carriage


def build_hero_station(sid, c, detail="medium"):
    """Build one stage-4 hero station; returns dict of handles for baking."""
    L = build_line()
    st = L[sid]
    root = station_root(st, c)
    h = {"root": root, "station": st}
    h["cell"] = enclosure(st, c, root, detail)
    conv = pallet_conveyor(f"{sid}_conv", -st.L / 2, st.L / 2, c)
    conv.parent = root
    conv.location = (0, 0, 0)
    if sid in ("mainboard", "back_glass", "screws_1"):
        B = mount_matrix("scara", sid)
        tool = {"mainboard": board_vacuum, "back_glass": glass_vacuum, "screws_1": screwdriver}[sid]
        rb = build_scara(f"{sid}_scara", c, base_loc=tuple(B[:3, 3]), base_yaw=math.atan2(B[1, 0], B[0, 0]))
        rb["root"].parent = root
        # pedestal under the SCARA (mount height above the table)
        zt = S()["cells"]["table_z_m"]
        box(f"{sid}_pedestal", (0.24, 0.26, B[2, 3] - zt), (B[0, 3], B[1, 3], zt), c, M("powder_grey"), bevel=0.004,
            origin="bottom", parent=root)
        trool, extra = tool(f"{sid}_tool", c, rb["tcp"])
        h["robot"] = rb
        h["tool"] = trool
        h["tool_extra"] = extra
        if sid in ("mainboard", "back_glass"):
            h["upcam"], h["upcam_ring"] = upcam(f"{sid}_upcam", c, root)
            h["tray"], h["tray_carriage"] = tray_shuttle(f"{sid}_tray", c, root, None)
        if sid == "screws_1":
            # screw feeder box behind the robot (blow feed)
            box(f"{sid}_feeder", (0.16, 0.12, 0.14), (-0.25, -0.5, zt), c, M("powder_white"), bevel=0.006, origin="bottom", parent=root)
    elif sid == "btb":
        B = mount_matrix("six_axis", sid)
        rb = build_six_axis(f"{sid}_robot", c, base_loc=tuple(B[:3, 3]), base_yaw=math.atan2(B[1, 0], B[0, 0]))
        rb["root"].parent = root
        trool, ring = btb_press(f"{sid}_tool", c, rb["tcp"])
        h["robot"], h["tool"], h["tool_ring"] = rb, trool, ring
    elif sid == "adhesive":
        d = S()["cells"]["dispenser"]
        zt = S()["cells"]["table_z_m"]
        top = 1.20
        # gantry: two uprights, X beam (along the line), Y carriage, Z carriage
        for sx in (-1, 1):
            box(f"{sid}_upright{sx}", (0.06, 0.06, top - zt), (sx * 0.30, -0.30, zt), c, M("alu_extrusion"), bevel=0.002,
                origin="bottom", parent=root)
        beam = box(f"{sid}_xbeam", (0.70, 0.08, 0.08), (0, -0.30, top), c, M("alu_extrusion"), bevel=0.003, parent=root)
        xcar = empty(f"{sid}_xcar", (0, -0.30, top), c=c, parent=root, size=0.02)
        box(f"{sid}_xblock", (0.10, 0.10, 0.06), (0, 0, -0.07), c, M("powder_white"), bevel=0.004, parent=xcar)
        ybeam = box(f"{sid}_ybeam", (0.05, 0.40, 0.04), (0, 0.20, -0.10), c, M("alu_anodized"), bevel=0.002, parent=xcar)
        ycar = empty(f"{sid}_ycar", (0, 0, 0), c=c, parent=xcar, size=0.02)
        box(f"{sid}_yblock", (0.07, 0.07, 0.07), (0, 0, -0.12), c, M("powder_white"), bevel=0.004, parent=ycar)
        zcar = empty(f"{sid}_zcar", (0, 0, 0), c=c, parent=ycar, size=0.02)
        valve = dispense_valve(f"{sid}_valve", c, zcar)
        h.update(xcar=xcar, ycar=ycar, zcar=zcar)
    elif sid == "press":
        pr = S()["cells"]["press"]
        zt = S()["cells"]["table_z_m"]
        top = 1.35
        box(f"{sid}_frame_back", (0.30, 0.05, top - zt), (0, -0.20, zt), c, M("powder_grey"), bevel=0.004, origin="bottom", parent=root)
        box(f"{sid}_frame_top", (0.30, 0.25, 0.05), (0, -0.09, top), c, M("powder_grey"), bevel=0.004, parent=root)
        cyl(f"{sid}_cyl", 0.04, 0.16, (0, 0, top - 0.18), c, M("alu_anodized"), 40, parent=root, bevel=0.003)
        head = empty(f"{sid}_head", (0, 0, 0), c=c, parent=root, size=0.02)
        # pad bottom touches the back glass at full stroke; frame-shaped silicone pad (6 mm strips)
        # presses the adhesive zone and clears the camera island
        T_ph = S()["phone"]["body_mm"][2] / 1000
        z_pad = phone_frame(0)[2, 3] + T_ph + pr["stroke_m"]
        pl, pw, ph = pr["pad_m"]          # along the phone length (station x), width (station y), height
        cyl(f"{sid}_rod", 0.012, top - 0.18 - z_pad - ph - 0.012, (0, 0, z_pad + ph + 0.012), c, M("steel_stainless"), 24, parent=head)
        box(f"{sid}_platen", (pl + 0.02, pw + 0.02, 0.012), (0, 0, z_pad + ph), c, M("alu_brushed"), bevel=0.002, origin="bottom",
            parent=head)
        strip = 0.006
        for sx in (-1, 1):
            box(f"{sid}_padx{sx}", (strip, pw, ph), (sx * (pl / 2 - strip / 2), 0, z_pad), c, M("silicone_cup"), bevel=0.001,
                origin="bottom", parent=head)
            box(f"{sid}_pady{sx}", (pl - 2 * strip, strip, ph), (0, sx * (pw / 2 - strip / 2), z_pad), c, M("silicone_cup"), bevel=0.001,
                origin="bottom", parent=head)
        h["press_head"] = head
    return h
