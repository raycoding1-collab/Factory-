"""Phone-internal geometry shared by anim/ (numpy) and build/ (Blender).

Phone frame: origin at the display (front) face centre, x across, y along (top = +y),
z through the thickness toward the back.
"""
import math

import numpy as np

from anim.spec import S, mm


def P():
    return S()["phone"]


def dims():
    L, W, T = mm(P()["body_mm"])
    return W, L, T


def z_levels():
    p = P()
    W, L, T = dims()
    cg = p["cover_glass_mm"] / 1000
    dp = p["display_panel_mm"] / 1000
    mp = p["midplate_mm"] / 1000
    bg = p["back_glass_mm"] / 1000
    lay = p["internal_layout_mm"]
    z = {"glass0": 0.0, "glass1": cg, "panel1": cg + dp, "mid0": cg + dp, "mid1": cg + dp + mp, "ring1": T - bg, "back1": T}
    z["board_bottom"] = z["mid1"] + lay["board_standoff"] / 1000
    z["board_top"] = z["board_bottom"] + S()["pcb"]["thickness_mm"] / 1000
    return z


def part_positions():
    p = P()
    W, L, T = dims()
    lay = p["internal_layout_mm"]
    wall = p["frame_wall_mm"] / 1000
    gap = lay["gap"] / 1000
    top_in = L / 2 - wall
    mb_l = lay["mainboard"][1] / 1000
    bat_l = lay["battery"][0] / 1000
    sb_l = lay["subboard"][1] / 1000
    y_mb = top_in - gap - mb_l / 2
    y_bat = y_mb - mb_l / 2 - gap - bat_l / 2
    y_sb = y_bat - bat_l / 2 - gap - sb_l / 2
    ci = p["camera_island"]
    iw, il = mm(ci["size_mm"])
    x_isl = -W / 2 + ci["offset_from_left_mm"] / 1000 + iw / 2
    y_isl = L / 2 - ci["offset_from_top_mm"] / 1000 - il / 2
    return {"mainboard": (0.0, y_mb), "battery": (0.0, y_bat), "subboard": (0.0, y_sb), "island": (x_isl, y_isl)}


def screw_positions():
    x0, y0 = part_positions()["mainboard"]
    xs, ys = part_positions()["subboard"]
    lay = P()["internal_layout_mm"]
    w, l = mm(lay["mainboard"])
    cw, cl = mm(lay["camera_cutout"])
    pts = [(w / 2 - 0.0025, l / 2 - 0.0025), (w / 2 - 0.0025, -l / 2 + 0.0025), (-w / 2 + 0.0025, -l / 2 + 0.0025),
           (-w / 2 + cw + 0.0025, l / 2 - 0.0025), (-w / 2 + 0.0025, l / 2 - cl - 0.0025), (0.004, -l / 2 + 0.003)]
    out = [(x0 + a, y0 + b) for a, b in pts]
    sw = mm(lay["subboard"][0])
    out += [(xs - sw / 2 + 0.003, ys), (xs + sw / 2 - 0.003, ys)]
    return out[: P()["screws"]["count"]]


SCREW_HEAD_H = 0.0005
SCREW_SEAT_GAP = 0.0003      # head bottom above the board top (bracket thickness)


def screw_pose(i):
    """Frame at the screw head TOP centre when seated (phone frame)."""
    x, y = screw_positions()[i]
    T = np.eye(4)
    T[:3, 3] = (x, y, z_levels()["board_top"] + SCREW_SEAT_GAP + SCREW_HEAD_H)
    return T


def rounded_rect_outline(w, l, r, n_corner=8):
    r = min(r, w / 2 - 1e-6, l / 2 - 1e-6)
    pts = []
    cs = [(w / 2 - r, l / 2 - r, 0), (-w / 2 + r, l / 2 - r, 90), (-w / 2 + r, -l / 2 + r, 180), (w / 2 - r, -l / 2 + r, 270)]
    for cx, cy, a0 in cs:
        for i in range(n_corner + 1):
            a = math.radians(a0 + 90 * i / n_corner)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def adhesive_path(n=240):
    """Closed bead path on the top face of the frame wall (phone frame), start bottom-centre."""
    p = P()
    W, L, T = dims()
    wall = p["frame_wall_mm"] / 1000
    r = p["corner_radius_mm"] / 1000
    ins = wall * 0.5
    pts = np.array(rounded_rect_outline(W - 2 * ins, L - 2 * ins, r - ins, 12))
    closed = np.vstack([pts, pts[:1]])
    seg = np.linalg.norm(np.diff(closed, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    t = np.linspace(0, s[-1], n, endpoint=False)
    x = np.interp(t, s, closed[:, 0])
    y = np.interp(t, s, closed[:, 1])
    k = int(np.argmin(np.abs(x) + (y > 0) * 10))
    x, y = np.roll(x, -k), np.roll(y, -k)
    z = np.full(n, z_levels()["ring1"])
    return np.stack([x, y, z], axis=1), s[-1]


def btb_targets():
    """Top centre of each BTB receptacle (phone frame) and its yaw."""
    xm, ym = part_positions()["mainboard"]
    z = z_levels()
    rec = mm(P()["btb"]["receptacle_mm"])
    out = {}
    for nm, x, y, rd in S()["pcb"]["btb_main_top"]:
        out[nm] = (xm + x / 1000, ym + y / 1000, z["board_top"] + rec[2] + 0.00002, math.radians(rd))
    return out


PLUG_LIFT = 0.0012
PLUG_OFFSET = (0.0004, -0.0006)


def plug_pose(nm, seated=True):
    """Frame at the BTB plug TOP centre (phone frame): free (lifted, misaligned) or seated."""
    x, y, zt, rot = btb_targets()[nm]
    pl = mm(P()["btb"]["plug_mm"])
    travel = P()["btb"]["mating_travel_mm"] / 1000
    T = np.eye(4)
    c, s = math.cos(rot), math.sin(rot)
    T[:3, :3] = [[c, -s, 0], [s, c, 0], [0, 0, 1]]
    if seated:
        T[:3, 3] = (x, y, zt + pl[2] - travel)
    else:
        T[:3, 3] = (x + PLUG_OFFSET[0], y + PLUG_OFFSET[1], zt + pl[2] + PLUG_LIFT)
    return T


def part_pose(part):
    """Origin frame of an inserted part in the phone frame."""
    z = z_levels()
    T = np.eye(4)
    if part == "mainboard":
        x, y = part_positions()["mainboard"]
        T[:3, 3] = (x, y, z["board_top"])
    elif part == "subboard":
        x, y = part_positions()["subboard"]
        T[:3, 3] = (x, y, z["board_top"])
    elif part == "back_glass":
        T[:3, 3] = (0.0, 0.0, z["ring1"])
    elif part == "battery":
        x, y = part_positions()["battery"]
        T[:3, 3] = (x, y, z["mid1"])
    else:
        raise KeyError(part)
    return T


def grip_offset(part):
    """Tool-tip frame relative to the part origin when the part is held."""
    T = np.eye(4)
    pcb = S()["pcb"]
    if part == "mainboard":
        _, w, l, x, y = pcb["cans_main_top"][0]
        h = pcb["shield_can_height_mm"] / 1000 + 0.00015 + 0.0008
        T[:3, 3] = (x / 1000, y / 1000, h)
    elif part == "back_glass":
        c, s = math.cos(math.pi / 2), math.sin(math.pi / 2)
        T[:3, :3] = [[c, -s, 0], [s, c, 0], [0, 0, 1]]
        T[:3, 3] = (0.012, -0.022, P()["back_glass_mm"] / 1000)
    elif part == "subboard":
        T[:3, 3] = (0.0, 0.0, 0.0012)
    elif part == "battery":
        T[:3, 3] = (0.0, 0.0, P()["internal_layout_mm"]["battery"][2] / 1000)
    else:
        raise KeyError(part)
    return T


def rest_height(part):
    """Distance from a part's origin down to its lowest point (it rests on that point)."""
    pcb = S()["pcb"]
    if part in ("mainboard", "subboard"):
        bottom = max([ic[3] for ic in pcb["ics_main_bottom"]] + [pcb["sizes_mm"]["1005"][2]]) if part == "mainboard" else 0.0
        return (pcb["thickness_mm"] + bottom) / 1000.0 + 0.0001
    return 0.0001
