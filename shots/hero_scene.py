"""Build + animate one hero assembly station over a time window (used by M2 drafts,
the collision checker and shot 6)."""
import math

import bpy
import numpy as np

from anim.spec import S
from anim.stations import assembly as A
from anim.takt import build_line
from build import phone as phonemod
from build.assembly_cell import build_hero_station
from build.common import coll, empty, curve_tube
from build.conveyor import pallet, pallet_conveyor
from build.materials import M
from shots import bake as B

STATE_BEFORE = {"mainboard": "frame", "btb": "battery", "screws_1": "btb", "adhesive": "screws", "back_glass": "adhesive",
                "press": "back_glass"}


def mainboard_unit(name, c):
    """Mainboard + its reinforcement, origin at the board top-copper centre."""
    root = empty(name, c=c, size=0.01)
    phonemod.mainboard_instance(name + "_board", c, root, loc=(0, 0, 0))
    r = phonemod.reinforcement_part(name + "_reinf", c, root)
    x, y = phonemod.part_positions()["mainboard"]
    r.location = (-x, -y, -phonemod.z_levels()["board_top"])
    return root


def build_station_scene(sid, t0, n_frames, fps, slowmo=1.0, detail="medium", stations=None, margin_m=2.2):
    sp = S()
    L = build_line()
    st = L[sid]
    H = A.hero_stations() if stations is None else stations
    anim = H[sid]
    c = coll(f"SCN_{sid}")
    frames, times = B.frame_times(t0, n_frames, fps, slowmo)
    h = build_station_scene_geometry(sid, c, detail)
    W = np.eye(4)
    W[0, 3] = st.xc
    out = {"handles": h, "frames": frames, "times": times, "events": [], "groups": {}, "collection": c}
    groups = out["groups"]
    groups["ROBOT"] = []
    # ---- robot ---------------------------------------------------------------
    if "robot" in h:
        q = anim.sample(times)
        (B.bake_scara if anim.kind == "scara" else B.bake_six)(h["robot"], frames, q)
        out["q"] = q
        out["events"] += anim.events(times[0], times[-1])
        groups["ROBOT"] = [o for o in _descendants(h["robot"]["root"]) if o.type in ("MESH", "CURVE")]
    # ---- conveyors up/downstream ---------------------------------------------
    up = pallet_conveyor(f"{sid}_conv_up", st.x0 - margin_m, st.x0, c)
    dn = pallet_conveyor(f"{sid}_conv_dn", st.x1, st.x1 + margin_m, c)
    groups["STATIC"] = [o for o in _descendants(h["root"]) if o.type == "MESH" and o not in groups["ROBOT"]]
    # ---- pallets + phones -----------------------------------------------------
    serials = [n for n in anim.flow.serials_in_window(times[0], times[-1])
               if np.any(np.abs(anim.pallet_xs(n, times)) <= st.L / 2 + margin_m)]
    out["serials"] = serials
    state = STATE_BEFORE[sid]
    phones = {}
    zc = sp["line"]["conveyor_height_m"]
    for n in serials:
        xs = anim.pallet_xs(n, times)
        pr = pallet(f"pal_{n}", c, (0, 0, 0))
        mats = np.full((len(times), 4, 4), np.nan)
        for i, x in enumerate(xs):
            if not np.isnan(x) and abs(x) <= st.L / 2 + margin_m:
                M_ = np.eye(4)
                M_[:3, 3] = (st.xc + x, 0.0, zc)
                mats[i] = M_
        B.bake_world(pr, frames, mats)
        ph_off = A.phone_frame(0.0)
        ph_off[:3, 3] = (0, 0, ph_off[2, 3] - zc)
        include = set(phonemod.STAGES[: phonemod.STAGES.index(state) + 1])
        if sid == "btb":
            include.discard("btb")
        parts = phonemod.build_phone(f"ph_{n}", c, include=include, parent=pr)
        if sid == "btb" and "fpc" in parts:
            # the FPCs/plugs of this phone are animated by the station; remove the static ones
            for o in list(_descendants(parts["fpc"])) + [parts["fpc"]]:
                bpy.data.objects.remove(o, do_unlink=True)
            parts.pop("fpc")
        root = parts["root"]
        root.location = tuple(ph_off[:3, 3])
        root.rotation_euler = (0, 0, math.radians(sp["cells"]["phone_yaw_deg"]))
        phones[n] = parts
        groups[f"PHONE_{n}"] = [o for o in _descendants(pr) if o.type == "MESH"]
    out["phones"] = phones
    # ---- station-specific animated parts ---------------------------------------
    if isinstance(anim, A.ScaraPickPlace):
        _pickplace_parts(anim, c, frames, times, W, out)
    elif isinstance(anim, A.BtbBuckle):
        _btb_parts(anim, c, frames, times, W, out, phones)
    elif isinstance(anim, A.ScrewStation):
        _screw_parts(anim, c, frames, times, W, out, phones, h)
    elif isinstance(anim, A.DispenseStation):
        _dispense(anim, c, frames, times, W, out, phones, h)
    elif isinstance(anim, A.PressStation):
        B.bake_scalar(h["press_head"], "location", 2, frames, anim.head_z(times))
        out["events"] += anim.events(times[0], times[-1])
    out["events"].sort(key=lambda e: e["t"])
    return out


def build_station_scene_geometry(sid, c, detail):
    return build_hero_station(sid, c, detail)


def _descendants(o):
    out = []
    stack = list(o.children)
    while stack:
        x = stack.pop()
        out.append(x)
        stack.extend(x.children)
    return out


def _pickplace_parts(anim, c, frames, times, W, out):
    h = out["handles"]
    n0, n1 = anim.serial(times[0]), anim.serial(times[-1])
    slots = anim.tray["slots"]
    groups = out["groups"]
    for n in range(n0 - 1, n1 + slots):
        mats = anim.part_pose(n, times)
        if np.all(np.isnan(mats[:, 0, 0])):
            continue
        if anim.part == "mainboard":
            o = mainboard_unit(f"part_mb_{n}", c)
        else:
            o = phonemod.back_glass_part(f"part_bg_{n}", c, None)
        world = np.einsum("ij,njk->nik", W, mats)
        B.bake_world(o, frames, world)
        groups[f"PART_{n}"] = [x for x in _descendants(o) if x.type == "MESH"]
    # tray shuttle index
    ns = np.floor((times - anim.o) / anim.T)
    B.bake_scalar(h["tray_carriage"], "location", 1, frames, (ns - ns[0]) * anim.tray["pitch_m"] + anim.tray_offset(times))
    # up-camera strobe + vacuum cup compression
    ev = [e for e in out["events"] if e["type"] == "strobe"]
    peak = S()["lighting"]["vision"]["strobe_strength"] / S()["emissive"]["vision_white"]["strength"]
    fps = 1.0 / (times[1] - times[0]) if len(times) > 1 else 30.0
    B.bake_emit(h["upcam_ring"], frames, B.strobe_levels(frames, times, ev, fps, 1.0, peak, base=0.05))
    comp = S()["motion"]["vacuum"]["cup_compression_m"]
    cups = h["tool_extra"]
    grip = np.zeros(len(times))
    for n in range(n0 - 1, n1 + 2):
        p = anim.program(n)
        t0 = anim.cycle_t0(n)
        ta = t0 + next(e["t"] for e in p.events if e["type"] == "attach")
        td = t0 + next(e["t"] for e in p.events if e["type"] == "detach")
        grip[(times >= ta) & (times <= td)] = 1.0
    d = S()["cells"]["tools"][anim.tool]["cup_d_m"]
    for cup in cups:
        B.bake_scalar(cup, "scale", 2, frames, 1.0 - grip * comp / (d * 0.9))


def _btb_parts(anim, c, frames, times, W, out, phones):
    groups = out["groups"]
    for n, parts in phones.items():
        ph_root = parts["root"]
        for nm in anim.names:
            mats = anim.plug_pose(n, nm, times)
            if np.all(np.isnan(mats[:, 0, 0])):
                continue
            plug = phonemod.btb_plug(f"plug_{n}_{nm}", c, None)
            world = np.einsum("ij,njk->nik", W, mats)
            B.bake_world(plug, frames, world)
            groups[f"PART_{n}_{nm}"] = [plug] + [x for x in _descendants(plug) if x.type == "MESH"]
            # FPC ribbon from its fixed root (in the phone) to the plug, end hooked to the plug
            free = phonemod.plug_pose(nm, seated=False)
            start = {"btb_display": (0.0, -0.012, None), "btb_battery": (0.0, -0.010, None),
                     "btb_subflex": (0.002, -0.03, None)}[nm]
            z = phonemod.z_levels()
            sx, sy = free[0, 3] + start[0], free[1, 3] + start[1]
            sz = z["mid1"] + 0.0001 if nm == "btb_display" else (z["mid1"] + 0.0046 if nm == "btb_battery" else z["board_top"] + 0.0002)
            end = free[:3, 3]
            mid = ((sx + end[0]) / 2, (sy + end[1]) / 2, max(sz, end[2]) + 0.0012)
            rib = phonemod.fpc_ribbon(f"fpc_{n}_{nm}", [(sx, sy, sz), mid, (end[0], end[1] - 0.0004, end[2] + 0.0001)], c, ph_root,
                                      width=0.0019 * 1.6 if nm != "btb_display" else 0.0052)
            _hook_end(rib, plug, ph_root, frames)


def _hook_end(rib, plug, ph_root, frames):
    """Hook the ribbon's last Bezier point to the plug so the FPC bends as the plug moves."""
    bpy.context.view_layer.update()
    hk = rib.modifiers.new("HookPlug", "HOOK")
    hk.object = plug
    n_pts = len(rib.data.splines[0].bezier_points)
    last = n_pts - 1
    hk.vertex_indices_set([last * 3, last * 3 + 1, last * 3 + 2])
    # rest: plug at its first frame pose
    scn = bpy.context.scene
    scn.frame_set(int(frames[0]))
    bpy.context.view_layer.update()
    hk.matrix_inverse = (rib.matrix_world.inverted() @ plug.matrix_world).inverted()
    hk.center = rib.data.splines[0].bezier_points[last].co
    rib.modifiers.move(len(rib.modifiers) - 1, 0)


def _screw_parts(anim, c, frames, times, W, out, phones, h):
    groups = out["groups"]
    for n in phones:
        for i in anim.screws:
            mats = anim.screw_pose(n, i, times)
            if np.all(np.isnan(mats[:, 0, 0])):
                continue
            root, objs = phonemod.screws_part(f"scr_{n}_{i}", c, None, n=1)
            o = objs[0]
            o.parent = None
            o.location = (0, 0, 0)
            world = np.einsum("ij,njk->nik", W, mats)
            off = np.eye(4)
            off[2, 3] = -phonemod.SCREW_HEAD_H
            B.bake_world(o, frames, world @ off)
            bpy.data.objects.remove(root, do_unlink=True)
            groups[f"PART_{n}_s{i}"] = [o]
    B.bake_scalar(h["tool_extra"], "rotation_euler", 2, frames, anim.spindle_angle(times))


def _dispense(anim, c, frames, times, W, out, phones, h):
    pos, _ = anim.tip(times)
    # gantry axes: x carriage along x, y carriage along y, z carriage (needle tip) -> local offsets
    x0 = h["xcar"].location.copy()
    B.bake_scalar(h["xcar"], "location", 0, frames, pos[:, 0])
    B.bake_scalar(h["ycar"], "location", 1, frames, pos[:, 1] - x0[1])
    B.bake_scalar(h["zcar"], "location", 2, frames, pos[:, 2] - x0[2])
    out["events"] += anim.events(times[0], times[-1])
    pts, _ = phonemod.adhesive_path()
    d = S()["motion"]["dispense"]["bead_d_m"]
    for n, parts in phones.items():
        bead = curve_tube(f"bead_{n}", [tuple(p + np.array([0, 0, d * 0.35])) for p in pts[::4]] + [tuple(pts[0] + [0, 0, d * 0.35])],
                          d / 2, c, M("adhesive"), parent=parts["root"], bevel_res=3)
        bead.data.bevel_factor_mapping_end = "SPLINE"
        t0 = anim.cycle_t0(n)
        frac = np.clip((times - t0 - anim.t_disp) / anim.bead.T, 0, 1)
        s = np.array([float(anim.bead.pos(min(max(tt - t0 - anim.t_disp, 0), anim.bead.T))) / anim.s[-1] for tt in times])
        frac = np.where(times < t0 + anim.t_disp, 0.0, s)
        B.bake_scalar(bead.data, "bevel_factor_end", None, frames, np.maximum(frac, 1e-4))
