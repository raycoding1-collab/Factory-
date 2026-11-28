"""Test equipment: 40-slot drawer tester, leak-test fixtures, cosmetic dome, AF chart box,
display colour station, RF shield boxes."""
import math

from anim.spec import S
from build import cell as cellmod
from build.common import box, cyl, empty, plane, sphere, text, torus
from build.conveyor import board_conveyor, pallet_conveyor
from build.materials import M, emit
from build.robots.six_axis import build_six_axis
from build.grippers import board_vacuum


def board_tester(st, c, detail="medium"):
    sp = S()
    bt = sp["machines"]["board_tester"]
    bd = sp["board_tester_detail"]
    root = empty(f"STN_{st.id}", (st.xc, 0, 0), c=c, size=0.1)
    w, h = bt["drawer_pitch_m"]
    cab_w = bt["columns"] * w + 0.06
    cab_h = bt["bottom_row_z_m"] + bt["rows"] * h + 0.12
    drawers, leds = {}, {}
    k = 0
    for cab in (1, -1):
        y_face = cab * bd["face_y_m"]
        y_c = cab * (bd["face_y_m"] + bt["cabinet_depth_m"] / 2)
        box(f"{st.id}_cab{cab}", (cab_w, bt["cabinet_depth_m"], cab_h), (0, y_c, 0), c, M("powder_grey"), bevel=0.006, origin="bottom",
            parent=root)
        stack = empty(f"{st.id}_stack{cab}", (cab_w / 2 - 0.05, y_c, cab_h), c=c, parent=root)
        cellmod.stack_light(f"{st.id}_sl{cab}", (0, 0, 0), c, parent=stack)
        for j in range(bt["columns"] * bt["rows"]):
            col, row = j % bt["columns"], j // bt["columns"]
            x = (col - (bt["columns"] - 1) / 2) * w
            z = bt["bottom_row_z_m"] + row * h
            d = empty(f"{st.id}_dr{k}", (x, y_face, z), c=c, parent=root, size=0.01)
            # drawer tray (slides toward the robot = -cab*y); front panel faces the robot
            box(f"{st.id}_drt{k}", (w - 0.012, bt["drawer_stroke_m"] + 0.02, 0.012), (0, cab * (bt["drawer_stroke_m"] / 2 - 0.01), 0), c,
                M("pom_black"), bevel=0.001, origin="bottom", parent=d)
            box(f"{st.id}_drf{k}", (w - 0.006, 0.012, h - 0.008), (0, -cab * 0.006, -0.004), c, M("powder_white"), bevel=0.002,
                origin="bottom", parent=d)
            box(f"{st.id}_drs{k}", (0.07, 0.07, 0.006), (0, cab * 0.04, 0.012), c, M("pom_white"), bevel=0.001, origin="bottom", parent=d)
            box(f"{st.id}_drh{k}", (0.05, 0.008, 0.01), (0, -cab * 0.016, h * 0.55), c, M("alu_anodized"), bevel=0.002, parent=d)
            segs = []
            for s_ in range(bd["led_count"]):
                led = box(f"{st.id}_led{k}_{s_}", (0.008, 0.003, 0.004), (-0.05 + s_ * 0.0125, -cab * 0.0135, h * 0.22), c,
                          M("led_green"), parent=d)
                emit(led, 0.0)
                segs.append(led)
            drawers[k] = d
            leds[k] = segs
            k += 1
    # robot pedestal + 6-axis + input/output conveyor ends
    B = sp["cells"]["six_mount"]["board_tester"]
    box(f"{st.id}_ped", (0.30, 0.30, B[2]), (B[0], B[1], 0), c, M("powder_grey"), bevel=0.006, origin="bottom", parent=root)
    rb = build_six_axis(f"{st.id}_robot", c, base_loc=(B[0], B[1], B[2]), base_yaw=math.radians(B[3]),
                        reach=sp["robots"]["six_axis"]["reach_variants_m"][1])
    rb["root"].parent = root
    from build.grippers import btb_press
    tool, ring = btb_press(f"{st.id}_tool", c, rb["tcp"])
    ix, iy = bd["input_xy_m"]
    ox, oy = bd["output_xy_m"]
    bi = board_conveyor(f"{st.id}_in", -st.L / 2, ix + 0.04, c)
    bi.parent = root
    bi.location = ((-st.L / 2 + ix + 0.04) / 2, 0, 0)
    bo = board_conveyor(f"{st.id}_out", ox - 0.04, st.L / 2, c)
    bo.parent = root
    bo.location = ((ox - 0.04 + st.L / 2) / 2, 0, 0)
    return {"root": root, "robot": rb, "drawers": drawers, "leds": leds, "tool": tool}


def leak_fixtures(st, c, detail="medium"):
    sp = S()
    ld = sp["leak_detail"]
    zc = sp["line"]["conveyor_height_m"]
    root = empty(f"STN_{st.id}", (st.xc, 0, 0), c=c, size=0.1)
    parts = cellmod.cell(f"{st.id}_cell", st.L, st.D, st.H, c, stage=5, detail=detail, label=f"5.{st.index:03d}  LEAK TEST")
    parts["root"].parent = root
    lids, leds, screens = [], [], []
    n = st.slots
    for k in range(n):
        x = (k - (n - 1) / 2) * ld["pitch_m"]
        fx = empty(f"{st.id}_fx{k}", (x, -0.30, sp["cells"]["table_z_m"]), c=c, parent=root, size=0.02)
        box(f"{st.id}_base{k}", (0.24, 0.14, 0.06), (0, 0, 0), c, M("alu_anodized"), bevel=0.003, origin="bottom", parent=fx)
        box(f"{st.id}_nest{k}", (0.165, 0.085, 0.012), (0, 0, 0.06), c, M("pom_black"), bevel=0.001, origin="bottom", parent=fx)
        for sx in (-1, 1):
            cyl(f"{st.id}_post{k}{sx}", 0.008, 0.20, (sx * 0.10, 0.0, 0.06), c, M("steel_stainless"), 16, parent=fx)
        cyl(f"{st.id}_cyl{k}", 0.025, 0.08, (0, 0, 0.27), c, M("alu_anodized"), 32, parent=fx, bevel=0.002)
        lid = empty(f"{st.id}_lid{k}", (0, 0, 0), c=c, parent=fx, size=0.02)
        box(f"{st.id}_lidplate{k}", (0.22, 0.12, 0.025), (0, 0, 0.122), c, M("alu_brushed"), bevel=0.003, origin="bottom", parent=lid)
        box(f"{st.id}_seal{k}", (0.17, 0.09, 0.006), (0, 0, 0.116), c, M("rubber_black"), bevel=0.001, origin="bottom", parent=lid)
        cyl(f"{st.id}_rod{k}", 0.006, 0.12, (0, 0, 0.147), c, M("steel_stainless"), 16, parent=lid)
        led = cyl(f"{st.id}_led{k}", 0.006, 0.004, (0.09, 0.07, 0.03), c, M("led_green"), 16, rot=(-math.pi / 2, 0, 0), parent=fx)
        emit(led, 0.0)
        lids.append(lid)
        leds.append(led)
    return {"root": root, "cell": parts, "lids": lids, "leds": leds}


def dome_station(st, c, detail="medium"):
    sp = S()
    cd = sp["machines"]["cosmetic_dome"]
    dd = sp["dome_detail"]
    zc = sp["line"]["conveyor_height_m"]
    root = empty(f"STN_{st.id}", (st.xc, 0, 0), c=c, size=0.1)
    parts = cellmod.cell(f"{st.id}_cell", st.L, st.D, st.H, c, stage=5, detail=detail, label=f"5.{st.index:03d}  COSMETIC")
    parts["root"].parent = root
    R = cd["diameter_m"] / 2
    zd = zc + 0.03 + dd["lift_m"] + 0.02
    dome = empty(f"{st.id}_dome", (0, 0, zd), c=c, parent=root, size=0.02)
    # hemisphere shell (inside white diffuse) + LED rings at 4 elevations + top camera
    from build.common import mesh_from, obj_from_mesh
    verts, faces = [], []
    nu, nv = 48, 12
    for j in range(nv + 1):
        el = (math.pi / 2) * j / nv
        for i in range(nu):
            a = 2 * math.pi * i / nu
            verts.append((R * math.cos(el) * math.cos(a), R * math.cos(el) * math.sin(a), R * math.sin(el)))
    for j in range(nv):
        for i in range(nu):
            a, b = j * nu + i, j * nu + (i + 1) % nu
            faces.append((a, b, b + nu, a + nu))
    me = mesh_from("dome_shell", verts, faces, smooth=True)
    sh = obj_from_mesh(f"{st.id}_shell", me, c, M("powder_white"), parent=dome)
    sol = sh.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness = 0.004
    rings = []
    for k in range(dd["rings"]):
        el = math.radians(8 + k * 20)
        o = torus(f"{st.id}_ring{k}", R * math.cos(el) * 0.97, 0.004, (0, 0, R * math.sin(el) * 0.97), c, M("vision_white"), parent=dome,
                  maj=64, mnr=8)
        emit(o, 0.0)
        rings.append(o)
    box(f"{st.id}_topcam", (0.06, 0.06, 0.09), (0, 0, R + 0.01), c, M("powder_dark"), bevel=0.004, origin="bottom", parent=dome)
    table = empty(f"{st.id}_table", (0, 0, 0), c=c, parent=root, size=0.02)
    box(f"{st.id}_lifter", (0.18, 0.10, 0.02), (0, 0, zc + 0.01), c, M("alu_anodized"), bevel=0.002, origin="bottom", parent=table)
    cyl(f"{st.id}_liftrod", 0.012, 0.2, (0, 0, zc - 0.19), c, M("steel_stainless"), 16, parent=table)
    return {"root": root, "cell": parts, "rings": rings, "table": table, "dome_z": zd}


def chart_station(st, c, detail="medium"):
    sp = S()
    ch = sp["final_test_detail"]["chart"]
    zc = sp["line"]["conveyor_height_m"]
    root = empty(f"STN_{st.id}", (st.xc, 0, 0), c=c, size=0.1)
    parts = cellmod.cell(f"{st.id}_cell", st.L, st.D, st.H, c, stage=6, detail=detail, label=f"6.{st.index:03d}  CAMERA AF")
    parts["root"].parent = root
    from build.screens import chart_material
    zf = zc + 0.10
    fx = empty(f"{st.id}_fixture", (0, 0, zf), c=c, parent=root, size=0.02)
    box(f"{st.id}_fixbase", (0.20, 0.12, 0.02), (0, 0, -0.02), c, M("black_anodized"), bevel=0.002, origin="bottom", parent=fx)
    rail = box(f"{st.id}_rail", (0.06, 0.5, 0.03), (0, -0.30, 0.0), c, M("alu_extrusion"), bevel=0.002, parent=fx)
    carriage = empty(f"{st.id}_chartcar", (0, 0, 0), c=c, parent=fx, size=0.02)
    w, h = ch["size_m"]
    box(f"{st.id}_lightbox", (w + 0.03, 0.03, h + 0.03), (0, -0.015, 0.0), c, M("powder_dark"), bevel=0.003, parent=carriage)
    chart = plane(f"{st.id}_chart", w, h, (0, 0.0005, 0.0), c, chart_material(), rot=(math.pi / 2, 0, 0), parent=carriage)
    return {"root": root, "cell": parts, "carriage": carriage, "fixture": fx}


def display_station(st, c, detail="medium"):
    sp = S()
    zc = sp["line"]["conveyor_height_m"]
    root = empty(f"STN_{st.id}", (st.xc, 0, 0), c=c, size=0.1)
    parts = cellmod.cell(f"{st.id}_cell", st.L, st.D, st.H, c, stage=6, detail=detail, label=f"6.{st.index:03d}  DISPLAY")
    parts["root"].parent = root
    probe = empty(f"{st.id}_probe", (0, 0, 0), c=c, parent=root, size=0.02)
    pz = zc + 0.03 + 0.065
    cyl(f"{st.id}_probebody", 0.022, 0.09, (0, 0, pz), c, M("powder_dark"), 40, parent=probe, bevel=0.003)
    cyl(f"{st.id}_probetip", 0.016, 0.012, (0, 0, pz - 0.012), c, M("rubber_black"), 40, parent=probe)
    box(f"{st.id}_probearm", (0.03, 0.25, 0.03), (0, -0.12, pz + 0.07), c, M("alu_extrusion"), bevel=0.002, parent=probe)
    return {"root": root, "cell": parts, "probe": probe}


def shield_rack(st, c, detail="medium", n_boxes=None):
    """Row of RF shield boxes (front doors slide down) on a rack along the station."""
    sp = S()
    rf = sp["final_test_detail"]["rf"]
    bx, by, bz = rf["box_m"]
    root = empty(f"STN_{st.id}", (st.xc, 0, 0), c=c, size=0.1)
    n = n_boxes or st.slots
    per_row = math.ceil(n / 2)
    doors = []
    for k in range(n):
        row, col = k // per_row, k % per_row
        x = (col - (per_row - 1) / 2) * (bx + 0.03)
        z = 0.55 + row * (bz + 0.05)
        b = empty(f"{st.id}_box{k}", (x, -0.45, z), c=c, parent=root, size=0.02)
        # shell: back, sides, top, bottom; front opening closed by the door
        box(f"{st.id}_bk{k}", (bx, 0.01, bz), (0, -by / 2, 0), c, M("powder_grey"), origin="bottom", parent=b)
        for sx in (-1, 1):
            box(f"{st.id}_sd{k}{sx}", (0.01, by, bz), (sx * bx / 2, 0, 0), c, M("powder_grey"), origin="bottom", parent=b)
        box(f"{st.id}_tp{k}", (bx, by, 0.01), (0, 0, bz), c, M("powder_grey"), origin="bottom", parent=b)
        box(f"{st.id}_bt{k}", (bx, by, 0.01), (0, 0, 0), c, M("powder_grey"), origin="bottom", parent=b)
        # absorber cones inside
        for i in range(4):
            for j in range(3):
                cyl(f"{st.id}_ab{k}_{i}{j}", 0.025, 0.06, (-bx / 2 + 0.06 + i * 0.1, -by / 2 + 0.01, 0.06 + j * 0.1), c,
                    M("rf_absorber"), 4, rot=(-math.pi / 2, 0, math.pi / 4), parent=b, r_top=0.001)
        box(f"{st.id}_fix{k}", (0.17, 0.09, 0.02), (0, 0.02, 0.01), c, M("pom_white"), origin="bottom", parent=b)
        door = empty(f"{st.id}_door{k}", (0, by / 2, 0), c=c, parent=b, size=0.02)
        box(f"{st.id}_dp{k}", (bx + 0.01, 0.012, bz), (0, 0.006, 0), c, M("alu_brushed"), bevel=0.002, origin="bottom", parent=door)
        box(f"{st.id}_dg{k}", (bx * 0.9, 0.004, 0.01), (0, -0.0, bz - 0.02), c, M("rubber_black"), parent=door)
        cyl(f"{st.id}_dcyl{k}", 0.012, bz + 0.06, (bx / 2 + 0.02, 0.02, -0.03), c, M("alu_anodized"), 16, parent=b)
        led = cyl(f"{st.id}_led{k}", 0.005, 0.004, (bx / 2 - 0.03, by / 2 + 0.013, bz - 0.03), c, M("led_amber"), 16,
                  rot=(-math.pi / 2, 0, 0), parent=b)
        emit(led, 1.0)
        doors.append(door)
    return {"root": root, "doors": doors}
