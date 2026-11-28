"""Hero assembly stations (stage 4): motion, part hand-offs and events from the takt.

Everything is expressed in the station frame (origin: station centre on the floor).
For each serial n the station runs one cycle that starts at  o_k + n*T.
"""
import math

import numpy as np

from anim.flow import UnitFlow
from anim.ik_6axis import Rz as Rz3, SixAxisModel, tool_down
from anim.ik_scara import ScaraModel
from anim.profiles import SCurve
from anim.program import Program, pose
from anim.spec import S, mm
from anim.takt import build_line


# ----------------------------------------------------------------------------- helpers
def Hxyz(x, y, z, yaw=0.0):
    T = np.eye(4)
    T[:3, :3] = Rz3(yaw)
    T[:3, 3] = (x, y, z)
    return T


def Tz(d):
    T = np.eye(4)
    T[2, 3] = d
    return T


def Tx(d):
    T = np.eye(4)
    T[0, 3] = d
    return T


def phone_z():
    sp = S()
    return sp["line"]["conveyor_height_m"] + sp["machines"]["pallet_conveyor"]["pallet_m"][2] + sp["cells"]["pallet_nest_h_m"]


def phone_frame(xs):
    """Phone origin frame (display-down) for a pallet stopped at station-local x = xs."""
    return Hxyz(xs, 0.0, phone_z(), math.radians(S()["cells"]["phone_yaw_deg"]))


def mount(kind, sid):
    c = S()["cells"]
    tab = c["scara_mount"] if kind == "scara" else c["six_mount"]
    x, y, z, yaw = tab.get(sid, tab.get("generic"))
    return Hxyz(x, y, z, math.radians(yaw))


def phone_geo():
    """Positions inside the phone (phone frame) from build-independent spec data."""
    from anim import phone_geom
    return phone_geom


# ----------------------------------------------------------------------------- base
class StationAnim:
    """Common station clock + pallet flow."""

    def __init__(self, sid, flow_ids):
        self.L = build_line()
        self.st = self.L[sid]
        self.sid = sid
        self.T = self.L.takt
        self.o = self.st.offset_s
        self.flow = UnitFlow(flow_ids, self.L)

    def serial(self, t):
        return math.floor((t - self.o) / self.T)

    def cycle_t0(self, n):
        return self.o + n * self.T

    def pallet_xs(self, n, t):
        """Station-local x of serial n's pallet."""
        return self.flow.x(n, t) - self.st.xc

    def phone_pose(self, n, t):
        xs = self.pallet_xs(n, t)
        out = np.full((len(xs), 4, 4), np.nan)
        for i, x in enumerate(xs):
            if not np.isnan(x):
                out[i] = phone_frame(x)
        return out

    def exchange_done(self):
        return self.st.exchange_s


class RobotStation(StationAnim):
    """A station whose robot program is generated per serial."""
    kind = "scara"
    tool_len = 0.04

    def __init__(self, sid, flow_ids):
        super().__init__(sid, flow_ids)
        self.B = mount(self.kind, sid)
        self.Binv = np.linalg.inv(self.B)
        self.model = ScaraModel() if self.kind == "scara" else SixAxisModel()
        self._progs = {}

    # tool tip (station frame) -> flange pose (robot frame)
    def flange(self, tip_station):
        if self.kind == "scara":
            return self.Binv @ tip_station @ Tz(self.tool_len)
        return self.Binv @ tip_station @ Tx(-self.tool_len)

    def tip_from_flange(self, F_robot):
        if self.kind == "scara":
            return self.B @ F_robot @ Tz(-self.tool_len)
        return self.B @ F_robot @ Tx(self.tool_len)

    def program(self, n):
        if n not in self._progs:
            self._progs[n] = self.make_program(n)
        return self._progs[n]

    def make_program(self, n):
        raise NotImplementedError

    def sample(self, t):
        """Joint angles for global times t (sorted), concatenating per-serial cycles."""
        t = np.asarray(t, dtype=float)
        q = np.empty((len(t), self.model.n))
        ns = np.floor((t - self.o) / self.T).astype(int)
        for n in np.unique(ns):
            m = ns == n
            p = self.program(int(n))
            q[m] = p.sample(t[m] - self.cycle_t0(int(n)))
        return q

    def events(self, t0, t1):
        ev = []
        for n in range(self.serial(t0) - 1, self.serial(t1) + 1):
            p = self.program(n)
            for e in p.events:
                tg = self.cycle_t0(n) + e["t"]
                if t0 <= tg <= t1:
                    d = dict(e)
                    d.update(t=tg, station=self.sid, serial=n)
                    ev.append(d)
        return ev

    def tool_world(self, q):
        return np.array([self.tip_from_flange(self.model.fk(qq)) for qq in q])


# ----------------------------------------------------------------------------- SCARA pick & place
class ScaraPickPlace(RobotStation):
    """Pick a part from a tray shuttle, stop over the up-looking camera, place into the phone."""
    kind = "scara"

    def __init__(self, sid, flow_ids, part, tool="board_vacuum"):
        super().__init__(sid, flow_ids)
        c = S()["cells"]
        self.part = part
        self.tool = tool
        self.tool_len = c["tools"][tool]["length_m"]
        self.tray = c["tray"]
        from anim import phone_geom as pg
        self.pg = pg
        # part pose in the phone frame and the grip point (relative to the part origin)
        self.part_in_phone = pg.part_pose(part)
        self.grip_in_part = pg.grip_offset(part)
        self.home_yaw = 0.0
        self.q_home = None

    def pick_tip(self):
        """Tool-tip pose at the fixed pick nest of the tray shuttle (part lies as in the phone)."""
        px, py = self.tray["pick_xy_m"]
        Rp = phone_frame(0.0)[:3, :3]
        P = np.eye(4)
        P[:3, :3] = Rp
        P[:3, 3] = (px, py, self.tray["z_m"] + self.pg.rest_height(self.part))
        return P @ self.grip_in_part, P

    def place_tip(self):
        Ph = phone_frame(0.0)
        Part = Ph @ self.part_in_phone
        return Part @ self.grip_in_part, Part

    def make_program(self, n):
        c = S()["cells"]
        mo = S()["motion"]
        pick_tip, _ = self.pick_tip()
        place_tip, _ = self.place_tip()
        ux, uy = c["upcam_xy_m"]
        cam_tip = pick_tip.copy()
        cam_tip[:3, 3] = (ux, uy, c["upcam_focus_z_m"])
        lift = c["arch_lift_m"]
        clear = mo["precision"]["approach_clearance_m"]
        hover_pick = pick_tip @ Tz(clear)
        q0 = self.model.ik(self.flange(hover_pick))
        p = Program(self.model, q0, name=f"{self.sid}_scara")
        # 1) pick (vacuum grip) at the tray nest
        p.precise_place(self.flange(pick_tip), vacuum="grip", settle_label="pick",
                        attach={"part": f"{self.part}", "serial": n, "to": "tool"})
        # 2) arch to the up-looking camera, flash, dwell
        p.arch(self.flange(cam_tip), up=lift, down=lift + (self.flange(pick_tip)[2, 3] + mo["precision"]["retract_m"]
                                                             - self.flange(cam_tip)[2, 3]))
        p.event("strobe", label="upcam")
        p.dwell(mo["precision"]["vision_dwell_s"], label="upcam")
        # 3) wait for the pallet to be located, then place precisely
        p.wait_until(self.exchange_done())
        hover_place = place_tip @ Tz(clear)
        F_hover = self.flange(hover_place)
        p.arch(F_hover, up=lift, down=lift + (p.model.fk(p.q)[2, 3] - F_hover[2, 3]))
        p.dwell(mo["precision"]["vision_dwell_s"], label="vision")
        p.event("vision", label="place")
        F_pre = self.flange(place_tip @ Tz(mo["precision"]["final_approach_m"]))
        p.lin(F_pre, label="decel")
        v = mo["precision"]["final_approach_speed_mps"]
        p.lin(self.flange(place_tip), vmax=v, amax=v * 20, label="final_approach")
        p.event("contact", label="place")
        p.event("vacuum_off", label="place")
        p.event("detach", part=self.part, serial=n, to="phone")
        p.dwell(mo["vacuum"]["release_time_s"], label="release")
        p.lin(self.flange(place_tip @ Tz(mo["precision"]["retract_m"])), label="retract")
        # 4) back to the pick hover for the next cycle
        p.arch(self.flange(hover_pick), up=lift, down=lift + (p.model.fk(p.q)[2, 3] - self.flange(hover_pick)[2, 3]))
        assert p.duration <= self.T, f"{self.sid}: cycle {p.duration:.2f}s exceeds takt"
        return p

    def part_pose(self, n, t, q=None):
        """Pose (station frame) of serial n's part: in tray -> on tool -> in phone."""
        p = self.program(n)
        t0 = self.cycle_t0(n)
        ev = {e["type"]: e["t"] for e in p.events if e["type"] in ("attach", "detach")}
        ta, td = t0 + ev["attach"], t0 + ev["detach"]
        out = np.full((len(t), 4, 4), np.nan)
        _, part_at_pick = self.pick_tip()
        tray_x = self.tray_offset(t)
        grip_inv = np.linalg.inv(self.grip_in_part)
        for i, tt in enumerate(t):
            if tt < ta:
                # still in the tray: the shuttle brings it to the nest during the previous cycle
                k = n - self.serial(tt)              # slots ahead of the nest
                if k > self.tray["slots"] - 1 or k < 0:
                    continue
                P = part_at_pick.copy()
                P[1, 3] += -k * self.tray["pitch_m"] + (tray_x[i] if k > 0 else 0.0)
                out[i] = P
            elif tt < td:
                qq = p.sample([tt - t0])[0]
                out[i] = self.tip_from_flange(self.model.fk(qq)) @ grip_inv
            else:
                ph = self.phone_pose(n, [tt])[0]
                if not np.isnan(ph[0, 0]):
                    out[i] = ph @ self.part_in_phone
        return out

    def tray_offset(self, t):
        """Tray shuttle offset within a cycle: 0 until the part has been lifted off the nest, then
        an S-curve index of one pitch so the next part reaches the nest by the next cycle."""
        tr = self.tray
        prof = SCurve(tr["pitch_m"], tr["index_vmax"], tr["index_amax"], tr["index_jmax"])
        t = np.asarray(t, dtype=float)
        tau = (t - self.o) % self.T
        p = self.program(self.serial(t[0]))
        t_idx = next(e["t"] for e in p.events if e["type"] == "attach") + S()["cells"]["tray"].get("index_delay_s", 0.15)
        assert t_idx + prof.T <= self.T
        return prof.pos(np.clip(tau - t_idx, 0, None))


# ----------------------------------------------------------------------------- BTB buckling (6-axis)
class BtbBuckle(RobotStation):
    kind = "six_axis"

    def __init__(self, sid, flow_ids):
        super().__init__(sid, flow_ids)
        self.tool_len = S()["cells"]["tools"]["btb_press"]["length_m"]
        from anim import phone_geom as pg
        self.pg = pg
        self.names = [nm for nm, *_ in S()["pcb"]["btb_main_top"]]

    def make_program(self, n):
        mo = S()["motion"]
        btb = S()["phone"]["btb"]
        Ph = phone_frame(0.0)
        clear = mo["precision"]["approach_clearance_m"]
        p = None
        for i, nm in enumerate(self.names):
            free = Ph @ self.pg.plug_pose(nm, seated=False)       # plug top centre, lifted
            seat = Ph @ self.pg.plug_pose(nm, seated=True)
            yaw = math.atan2(seat[1, 0], seat[0, 0])
            Rd = tool_down(yaw)
            def tip(P):
                T = np.eye(4)
                T[:3, :3] = Rd
                T[:3, 3] = P[:3, 3]
                return T
            if p is None:
                q0 = self.model.ik(self.flange(tip(free) @ np.diag([1, 1, 1, 1.0]) @ _up(0.03)))
                p = Program(self.model, q0, name=f"{self.sid}_6ax")
                p.wait_until(self.exchange_done())
            # pick the free plug with the vacuum pin
            p.ptp(self.flange(_lift(tip(free), clear)), label="approach")
            p.dwell(mo["precision"]["vision_dwell_s"], label="vision")
            p.event("vision", label=nm)
            p.lin(self.flange(tip(free)), label="pick")
            p.event("vacuum_on", label=nm)
            p.event("attach", part=nm, serial=n, to="tool")
            p.dwell(mo["vacuum"]["build_time_s"], label="grip")
            # align over the receptacle, slow final approach, force press, click
            contact = _lift(tip(seat), btb["mating_travel_mm"] / 1000.0)
            p.lin(self.flange(_lift(contact, mo["precision"]["final_approach_m"])), label="align")
            p.dwell(mo["precision"]["vision_dwell_s"] * 0.6, label="vision2")
            p.event("vision", label=nm + "_align")
            v = mo["precision"]["final_approach_speed_mps"]
            p.lin(self.flange(contact), vmax=v, amax=v * 20, label="final_approach")
            p.event("contact", label=nm)
            p.lin(self.flange(tip(seat)), vmax=v * 0.5, amax=v * 10, label="press")
            p.event("click", label=nm, force_n=btb["contact_force_target_n"])
            p.event("force_peak", label=nm, force_n=btb["contact_force_target_n"])
            p.dwell(mo["precision"]["press_hold_s"], label="force_hold")
            p.event("vacuum_off", label=nm)
            p.event("detach", part=nm, serial=n, to="phone")
            p.dwell(mo["precision"]["release_s"], label="release")
            p.lin(self.flange(_lift(tip(seat), mo["precision"]["retract_m"])), label="retract")
        # park above the first connector of the next phone
        free0 = Ph @ self.pg.plug_pose(self.names[0], seated=False)
        Tpark = np.eye(4)
        Tpark[:3, :3] = tool_down(math.atan2(free0[1, 0], free0[0, 0]))
        Tpark[:3, 3] = free0[:3, 3]
        p.ptp(self.flange(_lift(Tpark, 0.03)), label="park")
        assert p.duration <= self.T, f"{self.sid}: cycle {p.duration:.2f}s exceeds takt"
        return p

    def plug_pose(self, n, nm, t):
        """Station-frame pose of plug `nm` of serial n (free -> on tool -> seated)."""
        p = self.program(n)
        t0 = self.cycle_t0(n)
        ta = t0 + next(e["t"] for e in p.events if e["type"] == "attach" and e["part"] == nm)
        td = t0 + next(e["t"] for e in p.events if e["type"] == "detach" and e["part"] == nm)
        free = self.pg.plug_pose(nm, seated=False)
        seat = self.pg.plug_pose(nm, seated=True)
        out = np.full((len(t), 4, 4), np.nan)
        # plug pose relative to the tool tip at pick time
        q_pick = p.sample([ta - t0])[0]
        Ph0 = phone_frame(0.0)
        rel = np.linalg.inv(self.tip_from_flange(self.model.fk(q_pick))) @ (Ph0 @ free)
        for i, tt in enumerate(t):
            ph = self.phone_pose(n, [tt])[0]
            if tt < ta:
                if not np.isnan(ph[0, 0]):
                    out[i] = ph @ free
            elif tt < td:
                qq = p.sample([tt - t0])[0]
                out[i] = self.tip_from_flange(self.model.fk(qq)) @ rel
            else:
                if not np.isnan(ph[0, 0]):
                    out[i] = ph @ seat
        return out


def _lift(T, dz):
    T2 = T.copy()
    T2[2, 3] += dz
    return T2


def _up(dz):
    return np.eye(4)


# ----------------------------------------------------------------------------- screwdriving
class ScrewStation(RobotStation):
    kind = "scara"

    def __init__(self, sid, flow_ids, screws):
        super().__init__(sid, flow_ids)
        self.tool_len = S()["cells"]["tools"]["screwdriver"]["length_m"]
        self.screws = screws                     # indices into phone screw positions
        from anim import phone_geom as pg
        self.pg = pg

    def make_program(self, n):
        mo = S()["motion"]
        sc = S()["cells"]["screw"]
        Ph = phone_frame(0.0)
        clear = mo["precision"]["approach_clearance_m"]
        p = None
        self.spin = []                           # (t_start, t_end) of rundowns
        for k, i in enumerate(self.screws):
            head_final = Ph @ self.pg.screw_pose(i)                   # head top, seated
            start = _lift(head_final, sc["preinsert_m"])
            if p is None:
                q0 = self.model.ik(self.flange(_lift(start, clear + 0.02)))
                p = Program(self.model, q0, name=f"{self.sid}_scara")
                p.event("screw_feed", label=f"s{i}")
                p.wait_until(self.exchange_done())
            else:
                p.event("screw_feed", label=f"s{i}")
            p.arch(self.flange(_lift(start, clear)), up=0.0, down=0.0) if False else p.ptp(self.flange(_lift(start, clear)))
            p.event("settle", label=f"s{i}")
            v = mo["precision"]["final_approach_speed_mps"]
            p.lin(self.flange(_lift(start, mo["precision"]["final_approach_m"])), label="decel")
            p.lin(self.flange(start), vmax=v * 2, amax=v * 40, label="engage")
            p.event("attach", part=f"screw{i}", serial=n, to="tool")
            # rundown: Z follows the thread while the spindle turns
            ts = p.t
            p.event("screw_start", label=f"s{i}")
            rd = mo["screw"]["rundown_s"]
            p.lin(self.flange(head_final), vmax=sc["preinsert_m"] / rd * 1.6, amax=0.05, label="rundown")
            p.event("torque_off", label=f"s{i}")
            p.event("detach", part=f"screw{i}", serial=n, to="phone")
            p.dwell(mo["screw"]["torque_off_s"], label="torque_off")
            self.spin.append((ts, p.t))
            p.lin(self.flange(_lift(head_final, mo["precision"]["retract_m"])), label="retract")
        p.ptp(self.flange(_lift(Ph @ self.pg.screw_pose(self.screws[0]), clear + 0.02 + sc["preinsert_m"])), label="park")
        assert p.duration <= self.T, f"{self.sid}: cycle {p.duration:.2f}s exceeds takt"
        return p

    def spindle_angle(self, t):
        """Screwdriver spindle angle (rad) at global times t (spins only during rundown)."""
        rpm = S()["motion"]["screw"]["rpm"]
        w = rpm / 60.0 * 2 * math.pi
        t = np.asarray(t, dtype=float)
        out = np.zeros(len(t))
        for i, tt in enumerate(t):
            n = self.serial(tt)
            base = n * len(self.screws) * w * S()["motion"]["screw"]["rundown_s"]
            p = self.program(n)
            tau = tt - self.cycle_t0(n)
            acc = 0.0
            for (a, b) in [(e1, e2) for (e1, e2) in _spins(p)]:
                acc += w * max(0.0, min(tau, b) - a)
            out[i] = base + acc
        return out

    def screw_pose(self, n, i, t):
        p = self.program(n)
        t0 = self.cycle_t0(n)
        ta = t0 + next(e["t"] for e in p.events if e["type"] == "attach" and e["part"] == f"screw{i}")
        td = t0 + next(e["t"] for e in p.events if e["type"] == "detach" and e["part"] == f"screw{i}")
        out = np.full((len(t), 4, 4), np.nan)
        for j, tt in enumerate(t):
            ph = self.phone_pose(n, [tt])[0]
            if tt < ta - 0.25:
                continue                          # still in the blow-feed tube
            if tt < td:
                qq = p.sample([min(tt, ta) - t0 if tt < ta else tt - t0])[0]
                out[j] = self.tip_from_flange(self.model.fk(qq))
            elif not np.isnan(ph[0, 0]):
                out[j] = ph @ self.pg.screw_pose(i)
        return out


def _spins(p):
    st = [e["t"] for e in p.events if e["type"] == "screw_start"]
    en = [e["t"] for e in p.events if e["type"] == "torque_off"]
    return list(zip(st, en))


# ----------------------------------------------------------------------------- dispensing gantry
class DispenseStation(StationAnim):
    """3-axis Cartesian dispenser: bead along the frame rim at constant speed."""

    def __init__(self, sid, flow_ids):
        super().__init__(sid, flow_ids)
        from anim import phone_geom as pg
        self.pg = pg
        d = S()["cells"]["dispenser"]
        self.home = np.array(d["home_xyz_m"])
        path_phone, self.length = pg.adhesive_path()
        Ph = phone_frame(0.0)
        P = np.c_[path_phone, np.ones(len(path_phone))] @ Ph.T
        self.path = P[:, :3]
        self.path[:, 2] += d["needle_gap_m"]
        self.path_closed = np.vstack([self.path, self.path[:1]])
        seg = np.linalg.norm(np.diff(self.path_closed, axis=0), axis=1)
        self.s = np.concatenate([[0], np.cumsum(seg)])
        mo = S()["motion"]["dispense"]
        self.v = mo["speed_mps"]
        # timeline (cycle-relative)
        e = self.exchange_done()
        self.t_move = 0.15                  # pre-position during the pallet exchange
        start = self.path[0] + np.array([0, 0, 0.004])
        self.m1 = SCurve(1.0, d["vmax"] / np.linalg.norm(start - self.home), d["amax"] / np.linalg.norm(start - self.home),
                         d["jmax"] / np.linalg.norm(start - self.home))
        self.start = start
        self.down = SCurve(-0.004, 0.05, 1.0, 20.0)
        self.t_down = max(self.t_move + self.m1.T, e)
        self.t_disp = self.t_down + self.down.T + 0.05
        self.bead = SCurve(self.s[-1], self.v, d["amax"] * 0.25, d["jmax"] * 0.25)
        self.t_end = self.t_disp + self.bead.T
        self.up = SCurve(0.004, 0.05, 1.0, 20.0)
        self.m2 = self.m1
        self.t_back = self.t_end + 0.05 + self.up.T
        assert self.t_back + self.m2.T <= self.T, "dispense cycle exceeds takt"

    def tip(self, t):
        """Needle tip position (station frame) at global times t, plus bead fraction."""
        t = np.asarray(t, dtype=float)
        pos = np.empty((len(t), 3))
        frac = np.zeros(len(t))
        tau = (t - self.o) % self.T
        for i, tt in enumerate(tau):
            if tt < self.t_move:
                pos[i] = self.home
            elif tt < self.t_down:
                pos[i] = self.home + (self.start - self.home) * self.m1.pos(min(tt - self.t_move, self.m1.T))
            elif tt < self.t_disp:
                pos[i] = self.start + np.array([0, 0, self.down.pos(tt - self.t_down)])
            elif tt < self.t_end:
                s = float(self.bead.pos(tt - self.t_disp))
                pos[i] = [np.interp(s, self.s, self.path_closed[:, k]) for k in range(3)]
                frac[i] = s / self.s[-1]
            elif tt < self.t_back:
                frac[i] = 1.0
                pos[i] = self.path[0] + np.array([0, 0, self.up.pos(min(tt - self.t_end - 0.05, self.up.T)) if tt > self.t_end + 0.05 else 0])
            else:
                frac[i] = 1.0
                pos[i] = self.start + (self.home - self.start) * self.m2.pos(tt - self.t_back)
        return pos, frac

    def events(self, t0, t1):
        ev = []
        for n in range(self.serial(t0) - 1, self.serial(t1) + 1):
            for name, tt in (("dispense_start", self.t_disp), ("dispense_stop", self.t_end)):
                tg = self.cycle_t0(n) + tt
                if t0 <= tg <= t1:
                    ev.append({"t": tg, "type": name, "station": self.sid, "serial": n})
        return ev


# ----------------------------------------------------------------------------- press
class PressStation(StationAnim):
    def __init__(self, sid, flow_ids):
        super().__init__(sid, flow_ids)
        pr = S()["cells"]["press"]
        self.pr = pr
        self.down = SCurve(-pr["stroke_m"], pr["vmax"], pr["amax"], pr["jmax"])
        self.t_down = self.exchange_done() + 0.1
        self.t_hold = self.t_down + self.down.T
        self.t_up = self.t_hold + pr["hold_s"]
        assert self.t_up + self.down.T <= self.T

    def head_z(self, t):
        """Pad travel (0 = top, negative = down) at global times t."""
        tau = (np.asarray(t, dtype=float) - self.o) % self.T
        z = np.zeros(len(tau))
        for i, tt in enumerate(tau):
            if tt < self.t_down:
                z[i] = 0.0
            elif tt < self.t_hold:
                z[i] = self.down.pos(tt - self.t_down)
            elif tt < self.t_up:
                z[i] = -self.pr["stroke_m"]
            else:
                z[i] = -self.pr["stroke_m"] - self.down.pos(tt - self.t_up)
        return z

    def events(self, t0, t1):
        ev = []
        for n in range(self.serial(t0) - 1, self.serial(t1) + 1):
            for name, tt in (("press_down", self.t_down), ("press_hold", self.t_hold), ("press_release", self.t_up)):
                tg = self.cycle_t0(n) + tt
                if t0 <= tg <= t1:
                    ev.append({"t": tg, "type": name, "station": self.sid, "serial": n,
                               **({"force_n": self.pr["force_n"]} if name == "press_hold" else {})})
        return ev


HERO_RUN = ["mainboard", "subboard", "mb_vision", "camera_mods", "cam_mod_chk", "battery", "battery_chk", "btb",
            "btb_chk", "screws_1", "screws_2", "screw_chk", "speaker", "speaker_chk", "adhesive", "bead_chk",
            "back_glass", "press"]


def hero_stations():
    return {
        "mainboard": ScaraPickPlace("mainboard", HERO_RUN, "mainboard", "board_vacuum"),
        "btb": BtbBuckle("btb", HERO_RUN),
        "screws_1": ScrewStation("screws_1", HERO_RUN, [0, 1, 2, 3]),
        "adhesive": DispenseStation("adhesive", HERO_RUN),
        "back_glass": ScaraPickPlace("back_glass", HERO_RUN, "back_glass", "glass_vacuum"),
        "press": PressStation("press", HERO_RUN),
    }
