"""Test stations: 40-slot board tester (6-axis + drawers), leak test fixtures, cosmetic dome,
final-test cells (camera chart, display colour, RF shield box), aging loader, packaging,
AGVs. Station frame as everywhere: origin station centre on the floor, x downstream."""
import math

import numpy as np

from anim.ik_6axis import SixAxisModel, tool_down
from anim.profiles import SCurve
from anim.program import Program
from anim.spec import S
from anim.stations.assembly import Hxyz, Tz, _lift, mount
from anim.takt import build_line, aging_geometry


class Clock:
    def __init__(self, sid):
        self.L = build_line()
        self.st = self.L[sid]
        self.sid = sid
        self.T = self.L.takt
        self.o = self.st.offset_s

    def serial(self, t):
        return math.floor((t - self.o) / self.T)

    def cycle_t0(self, n):
        return self.o + n * self.T

    def tau(self, t):
        return (np.asarray(t, dtype=float) - self.o) % self.T


def _prof_track(t_rel, segments):
    """Piecewise track: segments = [(t_start, SCurve, base)] sorted; returns value at t_rel."""
    v = segments[0][2]
    for ts, prof, base in segments:
        if t_rel >= ts:
            v = base + (prof.pos(t_rel - ts) if prof is not None else 0.0)
    return v


# ----------------------------------------------------------------------------- board tester
class BoardTester(Clock):
    """2 cabinets x (5 x 4) drawers facing each other; 6-axis in the middle swaps boards."""

    def __init__(self, sid="board_cal"):
        super().__init__(sid)
        bt = S()["machines"]["board_tester"]
        self.bt = bt
        self.model = SixAxisModel(reach=S()["robots"]["six_axis"]["reach_variants_m"][1])
        self.B = mount("six_axis", "board_tester")
        self.Binv = np.linalg.inv(self.B)
        self.tool_len = S()["cells"]["tools"]["btb_press"]["length_m"]
        self.drawer = SCurve(bt["drawer_stroke_m"], bt["drawer_vmax"], bt["drawer_amax"], bt["drawer_jmax"])
        self._p = {}

    def slot_geometry(self, k):
        """Drawer slot k (0..39): cabinet side (+1/-1), column, row, and the open-board pose."""
        bt = self.bt
        per = bt["columns"] * bt["rows"]
        cab = 1 if k < per else -1
        j = k % per
        col, row = j % bt["columns"], j // bt["columns"]
        w, h = bt["drawer_pitch_m"]
        x = (col - (bt["columns"] - 1) / 2) * w
        face = S()["board_tester_detail"]["face_y_m"]
        y_closed = cab * face
        y_open = cab * (face - bt["drawer_stroke_m"])
        z = bt["bottom_row_z_m"] + row * h
        return cab, col, row, x, y_closed, y_open, z

    def flange(self, tip):
        return self.Binv @ tip @ np.array([[1, 0, 0, -self.tool_len], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1.0]])

    def tip(self, x, y, z, yaw=0.0):
        T = np.eye(4)
        T[:3, :3] = tool_down(yaw)
        T[:3, 3] = (x, y, z)
        return T

    def program(self, n):
        if n in self._p:
            return self._p[n]
        d = S()["board_tester_detail"]
        mo = S()["motion"]["precision"]
        k = n % self.bt["capacity"]
        cab, col, row, x, yc, yo, z = self.slot_geometry(k)
        zb = z + d["board_rest_m"]
        inp = self.tip(*d["input_xy_m"], d["conveyor_board_z_m"])
        outp = self.tip(*d["output_xy_m"], d["conveyor_board_z_m"])
        drw = self.tip(x, yo, zb, math.pi / 2)
        clear = 0.04
        q0 = self.model.ik(self.flange(_lift(inp, clear)))
        p = Program(self.model, q0, name=f"{self.sid}_6ax")
        p.event("drawer_open", slot=k)
        # tested board (serial n-40) out of the drawer
        p.ptp(self.flange(_lift(drw, clear)))
        p.wait_until(self.drawer.T + 0.05)
        p.lin(self.flange(drw), label="pick_old")
        p.event("vacuum_on", label="old")
        p.event("attach", part="old", serial=n - self.bt["capacity"], to="tool")
        p.dwell(S()["motion"]["vacuum"]["build_time_s"])
        p.lin(self.flange(_lift(drw, clear)))
        p.ptp(self.flange(_lift(outp, clear)))
        p.lin(self.flange(outp))
        p.event("vacuum_off", label="old")
        p.event("detach", part="old", serial=n - self.bt["capacity"], to="output")
        p.dwell(S()["motion"]["vacuum"]["release_time_s"])
        p.lin(self.flange(_lift(outp, clear)))
        # new board (serial n) from the input into the drawer
        p.ptp(self.flange(_lift(inp, clear)))
        p.lin(self.flange(inp))
        p.event("vacuum_on", label="new")
        p.event("attach", part="new", serial=n, to="tool")
        p.dwell(S()["motion"]["vacuum"]["build_time_s"])
        p.lin(self.flange(_lift(inp, clear)))
        p.precise_place(self.flange(drw), vacuum="release", settle_label="drawer")
        p.event("detach", part="new", serial=n, to="drawer")
        p.event("drawer_close", slot=k)
        p.ptp(self.flange(_lift(self.tip(*d["input_xy_m"], d["conveyor_board_z_m"]), clear)))
        assert p.duration + self.drawer.T <= self.T + 1e-9, f"tester cycle {p.duration:.2f}s"
        self._p[n] = p
        return p

    def sample(self, t):
        t = np.asarray(t, dtype=float)
        q = np.empty((len(t), 6))
        ns = np.floor((t - self.o) / self.T).astype(int)
        for n in np.unique(ns):
            m = ns == n
            q[m] = self.program(int(n)).sample(t[m] - self.cycle_t0(int(n)))
        return q

    def drawer_pos(self, k, t):
        """Opening of drawer slot k (0 = closed) at global times t."""
        t = np.asarray(t, dtype=float)
        out = np.zeros(len(t))
        for i, tt in enumerate(t):
            n = self.serial(tt)
            # the drawer of this cycle's slot opens at tau=0 and closes after the place
            for nn in (n, n - 1):
                if nn % self.bt["capacity"] != k:
                    continue
                p = self.program(nn)
                t0 = self.cycle_t0(nn)
                tc = t0 + next(e["t"] for e in p.events if e["type"] == "drawer_close")
                if t0 <= tt < tc:
                    out[i] = self.drawer.pos(tt - t0)
                elif tc <= tt < tc + self.drawer.T:
                    out[i] = self.bt["drawer_stroke_m"] - self.drawer.pos(tt - tc)
        return out

    def test_progress(self, k, t):
        """0..1 test progress of the board in slot k (LED bar), -1 when the drawer is open."""
        t = np.asarray(t, dtype=float)
        cap = self.bt["capacity"]
        out = np.zeros(len(t))
        for i, tt in enumerate(t):
            n = self.serial(tt)
            # latest serial loaded into slot k
            m = n - ((n - k) % cap)
            p = self.program(m)
            tc = self.cycle_t0(m) + next(e["t"] for e in p.events if e["type"] == "drawer_close") + self.drawer.T
            if tt < tc:
                m -= cap
                p = self.program(m)
                tc = self.cycle_t0(m) + next(e["t"] for e in p.events if e["type"] == "drawer_close") + self.drawer.T
            out[i] = np.clip((tt - tc) / self.bt["test_s"], 0, 1)
        return out

    def events(self, t0, t1):
        ev = []
        for n in range(self.serial(t0) - 1, self.serial(t1) + 1):
            for e in self.program(n).events:
                tg = self.cycle_t0(n) + e["t"]
                if t0 <= tg <= t1:
                    d = dict(e)
                    d.update(t=tg, station=self.sid, serial=n)
                    ev.append(d)
        return ev

    def tool_world(self, q):
        return np.array([self.B @ self.model.fk(x) @ np.array([[1, 0, 0, self.tool_len], [0, 1, 0, 0], [0, 0, 1, 0],
                                                               [0, 0, 0, 1.0]]) for x in q])


# ----------------------------------------------------------------------------- leak test
class LeakTest(Clock):
    def __init__(self, sid="leak"):
        super().__init__(sid)
        lt = S()["machines"]["leak_test"]
        self.lt = lt
        self.slots = self.st.slots
        self.lid = SCurve(-S()["leak_detail"]["lid_stroke_m"], 0.3, 4.0, 80.0)

    def slot_of(self, n):
        return n % self.slots

    def phase(self, k, t):
        """For fixture k: (lid travel, pressure kPa, state) at global times t.
        state: 0 idle/open, 1 filling, 2 stabilising, 3 measuring, 4 exhausting, 5 pass (lid opening)."""
        lt = self.lt
        t = np.asarray(t, dtype=float)
        lid = np.zeros(len(t))
        pk = np.zeros(len(t))
        state = np.zeros(len(t))
        ld = S()["leak_detail"]
        for i, tt in enumerate(t):
            n = self.serial(tt)
            m = n - ((n - k) % self.slots)          # serial loaded into fixture k most recently
            t0 = self.cycle_t0(m) + ld["load_s"]
            r = tt - t0
            fill, stab, meas, exh = lt["fill_s"], lt["stabilise_s"], lt["measure_s"], lt["exhaust_s"]
            total = fill + stab + meas + exh
            if r < 0:
                lid[i] = 0.0
            elif r < self.lid.T:
                lid[i] = self.lid.pos(r)
            elif r < total + self.lid.T:
                lid[i] = -ld["lid_stroke_m"]
                u = r - self.lid.T
                P = lt["test_pressure_kpa"]
                if u < fill:
                    pk[i] = P * (1 - math.exp(-4 * u / fill))
                    state[i] = 1
                elif u < fill + stab:
                    pk[i] = P * (1 - 0.004 * (u - fill) / stab)
                    state[i] = 2
                elif u < fill + stab + meas:
                    pk[i] = P * (0.996 - 0.0006 * (u - fill - stab) / meas)
                    state[i] = 3
                else:
                    pk[i] = P * 0.9954 * math.exp(-5 * (u - fill - stab - meas) / exh)
                    state[i] = 4
            elif r < total + 2 * self.lid.T:
                lid[i] = -ld["lid_stroke_m"] - self.lid.pos(r - total - self.lid.T)
                state[i] = 5
            else:
                state[i] = 5
        return lid, pk, state

    def events(self, t0, t1):
        ev = []
        ld = S()["leak_detail"]
        for n in range(self.serial(t0) - 1, self.serial(t1) + 1):
            tg = self.cycle_t0(n) + ld["load_s"]
            if t0 <= tg <= t1:
                ev.append({"t": tg, "type": "lid_close", "station": self.sid, "serial": n, "slot": self.slot_of(n)})
            if t0 <= tg + self.lid.T <= t1:
                ev.append({"t": tg + self.lid.T, "type": "air_fill", "station": self.sid, "serial": n})
        return ev


class Dome(Clock):
    def __init__(self, sid="cosmetic"):
        super().__init__(sid)
        cd = S()["machines"]["cosmetic_dome"]
        self.cd = cd
        self.lift = SCurve(S()["dome_detail"]["lift_m"], 0.3, 3.0, 60.0)
        self.t_up = self.st.exchange_s
        self.t_cap0 = self.t_up + self.lift.T + 0.05
        self.dt = (cd["cycle_s"] - self.lift.T * 2 - 0.1) / cd["captures"]
        self.t_down = self.t_cap0 + cd["captures"] * self.dt
        assert self.t_down + self.lift.T <= self.T

    def table_z(self, t):
        tau = self.tau(t)
        z = np.zeros(len(tau))
        L = S()["dome_detail"]["lift_m"]
        for i, x in enumerate(tau):
            if x < self.t_up:
                z[i] = 0
            elif x < self.t_down:
                z[i] = self.lift.pos(x - self.t_up)
            else:
                z[i] = L - self.lift.pos(x - self.t_down)
        return z

    def captures(self, t0, t1):
        ev = []
        for n in range(self.serial(t0) - 1, self.serial(t1) + 1):
            for j in range(self.cd["captures"]):
                tg = self.cycle_t0(n) + self.t_cap0 + j * self.dt + self.dt * 0.4
                if t0 <= tg <= t1:
                    ev.append({"t": tg, "type": "strobe", "station": self.sid, "serial": n, "ring": j % 4, "capture": j})
        return ev


# ----------------------------------------------------------------------------- final test
class ChartTest(Clock):
    """Rear-camera AF calibration: chart carriage steps between near / far focus distances."""

    def __init__(self, sid="cam_rear"):
        super().__init__(sid)
        d = S()["final_test_detail"]["chart"]
        self.d = d
        self.move = SCurve(d["far_m"] - d["near_m"], 0.6, 4.0, 80.0)

    def chart_dist(self, t):
        tau = self.tau(t)
        d = self.d
        out = np.full(len(tau), d["far_m"])
        per = self.T / 2
        for i, x in enumerate(tau):
            u = x % per
            near_phase = (x // per) % 2 == 0
            base, sgn = (d["far_m"], -1) if near_phase else (d["near_m"], 1)
            out[i] = base + sgn * self.move.pos(min(u, self.move.T))
        return out


class DisplayTest(Clock):
    """Colorimeter probe lowers onto the screen; the panel steps through test patterns."""

    def __init__(self, sid="display_test"):
        super().__init__(sid)
        d = S()["final_test_detail"]["display"]
        self.d = d
        self.probe = SCurve(-d["probe_stroke_m"], 0.2, 3.0, 60.0)

    def pattern_index(self, t):
        tau = self.tau(t)
        d = self.d
        k = np.floor((tau - d["first_pattern_s"]) / d["pattern_s"]).astype(int)
        return np.clip(k, -1, len(d["patterns"]) - 1)

    def probe_z(self, t):
        tau = self.tau(t)
        d = self.d
        z = np.zeros(len(tau))
        t_dn = d["first_pattern_s"] - self.probe.T - 0.05
        t_up = d["first_pattern_s"] + d["pattern_s"] * len(d["patterns"])
        for i, x in enumerate(tau):
            if x < t_dn:
                z[i] = 0
            elif x < t_up:
                z[i] = self.probe.pos(x - t_dn)
            else:
                z[i] = -d["probe_stroke_m"] - self.probe.pos(x - t_up)
        return z


class ShieldBox(Clock):
    """RF shield box: phone drawer slides in, door slams shut (pneumatic), test, reopen."""

    def __init__(self, sid="rf_5g"):
        super().__init__(sid)
        d = S()["final_test_detail"]["rf"]
        self.d = d
        self.door = SCurve(-d["door_stroke_m"], d["door_vmax"], d["door_amax"], d["door_jmax"])

    def door_pos(self, box, t):
        """Door travel of box `box` (0 open, negative closing)."""
        t = np.asarray(t, dtype=float)
        out = np.zeros(len(t))
        d = self.d
        slots = self.st.slots
        for i, tt in enumerate(t):
            n = self.serial(tt)
            m = n - ((n - box) % slots)
            t_cl = self.cycle_t0(m) + d["close_at_s"]
            t_op = t_cl + self.door.T + self.st.process_s
            if tt < t_cl:
                # previous phone of this box still testing?
                mp = m - slots
                tp_op = self.cycle_t0(mp) + d["close_at_s"] + self.door.T + self.st.process_s
                if tt < tp_op:
                    out[i] = -d["door_stroke_m"]
                elif tt < tp_op + self.door.T:
                    out[i] = -d["door_stroke_m"] - self.door.pos(tt - tp_op)
                else:
                    out[i] = 0.0
            elif tt < t_cl + self.door.T:
                out[i] = self.door.pos(tt - t_cl)
            else:
                out[i] = -d["door_stroke_m"]
        return out

    def events(self, t0, t1):
        ev = []
        for n in range(self.serial(t0) - 1, self.serial(t1) + 1):
            tg = self.cycle_t0(n) + self.d["close_at_s"]
            if t0 <= tg <= t1:
                ev.append({"t": tg, "type": "door_close", "station": self.sid, "serial": n, "box": n % self.st.slots})
            if t0 <= tg + self.door.T <= t1:
                ev.append({"t": tg + self.door.T, "type": "door_slam", "station": self.sid, "serial": n})
        return ev


# ----------------------------------------------------------------------------- packaging / exit
class PhoneInBox(Clock):
    def __init__(self, sid="phone_in_box"):
        super().__init__(sid)
        self.model = SixAxisModel(reach=S()["robots"]["six_axis"]["reach_variants_m"][1])
        self.B = mount("six_axis", "phone_in_box")
        self.Binv = np.linalg.inv(self.B)
        self.tool_len = S()["cells"]["tools"]["glass_vacuum"]["length_m"]
        self._p = {}

    def flange(self, tip):
        return self.Binv @ tip @ np.array([[1, 0, 0, -self.tool_len], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1.0]])

    def program(self, n):
        if n in self._p:
            return self._p[n]
        d = S()["packaging_detail"]
        zc = S()["line"]["conveyor_height_m"]
        pick = Hxyz(0, 0, 0)
        pick[:3, :3] = tool_down(0.0)
        pick[:3, 3] = (0.0, 0.0, zc + d["phone_pick_dz_m"])
        place = pick.copy()
        place[:3, 3] = (d["box_xy_m"][0], d["box_xy_m"][1], zc + d["box_place_dz_m"])
        clear = 0.05
        q0 = self.model.ik(self.flange(_lift(pick, clear)))
        p = Program(self.model, q0, name=f"{self.sid}_6ax")
        p.wait_until(self.st.exchange_s)
        p.lin(self.flange(pick))
        p.event("vacuum_on")
        p.event("attach", part="phone", serial=n, to="tool")
        p.dwell(S()["motion"]["vacuum"]["build_time_s"])
        p.lin(self.flange(_lift(pick, clear)))
        p.ptp(self.flange(_lift(place, clear)))
        p.precise_place(self.flange(place), vacuum="release", settle_label="box")
        p.event("detach", part="phone", serial=n, to="box")
        p.ptp(self.flange(_lift(pick, clear)))
        assert p.duration <= self.T
        self._p[n] = p
        return p

    def sample(self, t):
        t = np.asarray(t, dtype=float)
        q = np.empty((len(t), 6))
        ns = np.floor((t - self.o) / self.T).astype(int)
        for n in np.unique(ns):
            m = ns == n
            q[m] = self.program(int(n)).sample(t[m] - self.cycle_t0(int(n)))
        return q

    def tool_world(self, q):
        return np.array([self.B @ self.model.fk(x) @ np.array([[1, 0, 0, self.tool_len], [0, 1, 0, 0], [0, 0, 1, 0],
                                                               [0, 0, 0, 1.0]]) for x in q])


class AgvPath:
    """AGV running a rectangular loop on the line's AGV lane with jerk-limited moves and
    dwell at docking points."""

    def __init__(self, k, x0, x1, y, phase=0.0, dwell=4.0):
        a = S()["logistics"]["agv"]
        self.prof = SCurve(x1 - x0, a["vmax"], a["amax"], a["jmax"])
        self.x0, self.x1, self.y = x0, x1, y
        self.dwell = dwell
        self.period = 2 * (self.prof.T + dwell)
        self.phase = phase

    def pose(self, t):
        t = (np.asarray(t, dtype=float) + self.phase) % self.period
        x = np.empty(len(t))
        yaw = np.zeros(len(t))
        T, d = self.prof.T, self.dwell
        for i, u in enumerate(t):
            if u < T:
                x[i] = self.x0 + self.prof.pos(u)
            elif u < T + d:
                x[i] = self.x1
            elif u < 2 * T + d:
                x[i] = self.x1 - self.prof.pos(u - T - d)
                yaw[i] = 0.0
            else:
                x[i] = self.x0
        return x, np.full(len(t), self.y), yaw


def aging_slots():
    """Slot centres (aging-station frame): wall (+1/-1), column, row -> (x, y, z)."""
    a = S()["layout"]["aging"]
    g = aging_geometry()
    out = []
    for wall in (1, -1):
        for col in range(g["columns"]):
            for row in range(a["rows"]):
                x = -g["length_m"] / 2 + (col + 0.5) * a["slot_pitch_m"][0]
                y = wall * (a["aisle_m"] / 2 + a["rack_depth_m"] * 0.5)
                z = a["first_row_z_m"] + row * a["slot_pitch_m"][1]
                out.append((wall, col, row, x, y, z))
    return out
