"""SMT stage motion: printer, SPI, placement module, reflow tunnel, AOI.

Station frame: origin at the machine centre on the floor, x downstream (board flow),
y across the line (+y = front), z up. Boards travel on the edge conveyor at the
conveyor height; the board's process position is x = 0.
"""
import math

import numpy as np

from anim.flow import UnitFlow
from anim.profiles import SCurve
from anim.spec import S
from anim.takt import build_line, placement_modules


def board_z():
    return S()["line"]["conveyor_height_m"]


class SmtStation:
    def __init__(self, sid, flow_ids=None):
        self.L = build_line()
        self.st = self.L[sid]
        self.sid = sid
        self.T = self.L.takt
        self.o = self.st.offset_s
        self.flow = UnitFlow(flow_ids or [sid], self.L)

    def serial(self, t):
        return math.floor((t - self.o) / self.T)

    def cycle_t0(self, n):
        return self.o + n * self.T

    def board_xs(self, n, t):
        return self.flow.x(n, t) - self.st.xc

    def tau(self, t):
        return (np.asarray(t, dtype=float) - self.o) % self.T

    @property
    def exchange(self):
        return self.st.exchange_s


# ----------------------------------------------------------------------------- printer
class PrinterAnim(SmtStation):
    """Board lift -> squeegee stroke (alternating blades) -> slow separation -> lower."""

    def __init__(self, sid, flow_ids=None):
        super().__init__(sid, flow_ids)
        pr = S()["machines"]["printer"]
        pd = S()["smt_detail"]["printer"]
        self.pr, self.pd = pr, pd
        self.t_align = self.exchange
        self.lift = SCurve(pd["lift_m"], 0.05, 1.0, 30.0)
        self.t_lift = self.t_align + pd["align_s"]
        self.blade_dn = SCurve(-pd["blade_drop_m"], 0.1, 2.0, 60.0)
        self.t_blade = self.t_lift + self.lift.T
        self.stroke = SCurve(pd["stroke_m"], pr["print_speed_mps"], 0.5, 20.0)
        self.t_stroke = self.t_blade + self.blade_dn.T
        self.t_blade_up = self.t_stroke + self.stroke.T
        self.sep = SCurve(-pr["separation_distance_m"], pr["separation_speed_mps"], 0.02, 1.0)
        self.t_sep = self.t_blade_up + self.blade_dn.T
        self.drop = SCurve(-(pd["lift_m"] - pr["separation_distance_m"]), 0.05, 1.0, 30.0)
        self.t_drop = self.t_sep + self.sep.T
        self.t_done = self.t_drop + self.drop.T
        assert self.t_done <= self.T, f"printer cycle {self.t_done:.2f} s exceeds takt"

    def table_z(self, t):
        """Board support table offset (0 = conveyor level, + = up against the stencil)."""
        tau = self.tau(t)
        z = np.zeros(len(tau))
        for i, x in enumerate(tau):
            if x < self.t_lift:
                z[i] = 0.0
            elif x < self.t_sep:
                z[i] = self.lift.pos(min(x - self.t_lift, self.lift.T))
            elif x < self.t_drop:
                z[i] = self.pd["lift_m"] + self.sep.pos(x - self.t_sep)
            else:
                z[i] = self.pd["lift_m"] - self.pr["separation_distance_m"] + self.drop.pos(x - self.t_drop)
        return z

    def squeegee(self, t):
        """(y position of the print head, front blade drop, rear blade drop) per time."""
        tau = self.tau(t)
        n = np.floor((np.asarray(t, dtype=float) - self.o) / self.T).astype(int)
        half = self.pd["stroke_m"] / 2
        y = np.zeros(len(tau))
        df = np.zeros(len(tau))
        dr = np.zeros(len(tau))
        for i, (x, k) in enumerate(zip(tau, n)):
            fwd = (k % 2 == 0)                 # even serials: front -> back stroke with the front blade
            sgn = -1.0 if fwd else 1.0
            y0 = -sgn * half
            if x < self.t_stroke:
                y[i] = y0
                d = self.blade_dn.pos(x - self.t_blade) if x >= self.t_blade else 0.0
            elif x < self.t_blade_up:
                y[i] = y0 + sgn * self.stroke.pos(x - self.t_stroke)
                d = -self.pd["blade_drop_m"]
            else:
                y[i] = -y0
                d = -self.pd["blade_drop_m"] - self.blade_dn.pos(x - self.t_blade_up) if x < self.t_blade_up + self.blade_dn.T else 0.0
            if fwd:
                df[i] = d
            else:
                dr[i] = d
        return y, df, dr

    def paste_progress(self, t):
        """Fraction of the stroke completed for the current print (0..1)."""
        tau = self.tau(t)
        out = np.clip([(self.stroke.pos(x - self.t_stroke) / self.pd["stroke_m"]) if x >= self.t_stroke else 0.0 for x in tau], 0, 1)
        return np.array(out)

    def events(self, t0, t1):
        ev = []
        for n in range(self.serial(t0) - 1, self.serial(t1) + 1):
            for name, x in (("squeegee_start", self.t_stroke), ("squeegee_stop", self.t_blade_up), ("separation", self.t_sep)):
                tg = self.cycle_t0(n) + x
                if t0 <= tg <= t1:
                    ev.append({"t": tg, "type": name, "station": self.sid, "serial": n})
        return ev


class SpiAnim(SmtStation):
    def __init__(self, sid, flow_ids=None):
        super().__init__(sid, flow_ids)
        sd = S()["smt_detail"]["spi"]
        self.sd = sd
        self.scan = SCurve(sd["scan_len_m"], S()["machines"]["spi"]["scan_speed_mps"], 1.0, 20.0)
        self.ret = SCurve(-sd["scan_len_m"], 0.4, 3.0, 60.0)
        self.t_scan = self.exchange + 0.2
        self.t_ret = self.t_scan + self.scan.T + 0.1
        assert self.t_ret + self.ret.T <= self.T

    def head_y(self, t):
        tau = self.tau(t)
        y0 = -self.sd["scan_len_m"] / 2
        out = np.full(len(tau), y0)
        for i, x in enumerate(tau):
            if self.t_scan <= x < self.t_scan + self.scan.T:
                out[i] = y0 + self.scan.pos(x - self.t_scan)
            elif self.t_scan + self.scan.T <= x < self.t_ret:
                out[i] = -y0
            elif x >= self.t_ret:
                out[i] = -y0 + self.ret.pos(x - self.t_ret)
        return out

    def scanning(self, t):
        tau = self.tau(t)
        return ((tau >= self.t_scan) & (tau < self.t_scan + self.scan.T)).astype(float)


# ----------------------------------------------------------------------------- placement
def _comps(side, module):
    """Component list (board-centred, metres, with panel offsets) placed by this module."""
    from anim import pcb_layout
    return pcb_layout.module_components(side, module)


class PlacementPlan(SmtStation):
    def __init__(self, sid, flow_ids=None):
        super().__init__(sid, flow_ids)
        sp = S()
        self.pm = sp["machines"]["placement"]
        self.pd = sp["smt_detail"]["placement"]
        self.side = self.st.side
        self.module = self.st.module
        self.comps = _comps(self.side, self.module)          # list of dicts with 'panel_xy'
        self.dt = 3600.0 / self.pm["cph_per_head"]          # 75 ms per component per head
        # schedule: heads alternate collect / place; each batch <= nozzles
        nz = self.pm["nozzles_per_head"]
        self.batches = []
        idx = list(range(len(self.comps)))
        # nearest-neighbour order on the board (shorter head travel)
        order = _nn_order([self.comps[i]["panel_xy"] for i in idx])
        idx = [idx[i] for i in order]
        b = 0
        while idx:
            self.batches.append((b % 2, idx[:nz]))
            idx = idx[nz:]
            b += 1
        self._build_schedule()

    def _build_schedule(self):
        pd = self.pd
        tr = pd["travel_s"]
        half = self.dt / 2           # a pick or a place each take half of the 75 ms cycle per component
        t_board = self.exchange      # board located
        head_free = {0: t_board - tr - pd["collect_lead_s"], 1: t_board - tr - pd["collect_lead_s"] + 0.75}
        board_free = t_board
        self.ops = []                # (head, kind, t_start, comp_index, nozzle)
        for head, batch in self.batches:
            t = head_free[head]
            for k, ci in enumerate(batch):
                self.ops.append((head, "pick", t, ci, k))
                t += half
            t += tr
            t = max(t, board_free)
            for k, ci in enumerate(batch):
                self.ops.append((head, "place", t, ci, k))
                t += half
            board_free = t
            t += tr
            head_free[head] = t
        self.t_last = board_free
        assert self.t_last <= self.T + 1e-9, f"{self.sid}: placement {self.t_last:.2f} s exceeds takt"

    def place_time(self, ci):
        return next(t for h, k, t, c, _ in self.ops if k == "place" and c == ci)

    def head_state(self, head, t):
        """Head XY (station frame), turret angle, nozzle stroke for global times t."""
        pd = self.pd
        T = self.T
        tau = self.tau(t)
        n_ops = [o for o in self.ops if o[0] == head]
        half = self.dt / 2
        bank_y = pd["feeder_y_m"] * (1 if head == 0 else -1)
        park = np.array([0.0, bank_y * 0.8])
        xy = np.zeros((len(tau), 2))
        ang = np.zeros(len(tau))
        z = np.zeros(len(tau))
        pts = []
        for (h, kind, ts, ci, k) in n_ops:
            if kind == "pick":
                fx = self.comps[ci]["feeder_x"]
                pts.append((ts, np.array([fx, bank_y]), kind, k))
            else:
                pts.append((ts, np.array(self.comps[ci]["panel_xy"]), kind, k))
        stroke = self.pm["nozzle_stroke_m"]
        step = 2 * math.pi / self.pm["nozzles_per_head"]
        for i, x in enumerate(tau):
            # find the op in progress / last op
            j = None
            for m, (ts, p, kind, k) in enumerate(pts):
                if ts <= x:
                    j = m
                else:
                    break
            if j is None:
                xy[i] = pts[0][1] if pts else park
                ang[i] = 0.0
                continue
            ts, p, kind, k = pts[j]
            u = (x - ts) / half
            if u < 1.0:
                # Z stroke down-up as a smooth pulse in the second half of the micro-cycle
                zz = math.sin(math.pi * min(1.0, max(0.0, (u - 0.35) / 0.65))) if u > 0.35 else 0.0
                z[i] = -stroke * zz
                prev = pts[j - 1][1] if j > 0 else p
                s = _smooth(min(1.0, u / 0.35))
                xy[i] = prev + (p - prev) * s if (j > 0 and pts[j - 1][2] == kind) else p
                ang[i] = (k + _smooth(min(1.0, u / 0.35)) if True else k) * step
            else:
                # travelling between the feeder bank and the board
                nxt = pts[j + 1] if j + 1 < len(pts) else None
                if nxt is not None and nxt[2] != kind:
                    dur = nxt[0] - (ts + half)
                    s = _smooth(min(1.0, (x - ts - half) / max(dur, 1e-6)))
                    xy[i] = p + (nxt[1] - p) * s
                else:
                    xy[i] = p
                ang[i] = (k + 1) * step
        return xy, ang, z

    def loaded(self, head, t):
        """(N, nozzles) bool: which nozzles carry a component at times t."""
        tau = self.tau(t)
        nz = self.pm["nozzles_per_head"]
        out = np.zeros((len(tau), nz), dtype=bool)
        picks = {}
        for (h, kind, ts, ci, k) in self.ops:
            if h != head:
                continue
            if kind == "pick":
                picks.setdefault(ci, [ts + self.dt / 2 * 0.7, None, k])
            else:
                picks[ci][1] = ts + self.dt / 2 * 0.7
        for ci, (a, b, k) in picks.items():
            out[(tau >= a) & (tau < b), k] = True
        return out

    def events(self, t0, t1):
        ev = []
        for n in range(self.serial(t0) - 1, self.serial(t1) + 1):
            for (h, kind, ts, ci, k) in self.ops:
                tg = self.cycle_t0(n) + ts + self.dt / 2 * 0.7
                if t0 <= tg <= t1:
                    ev.append({"t": tg, "type": "nozzle_" + kind, "station": self.sid, "serial": n, "head": h})
        return ev


def _smooth(u):
    """Rest-to-rest quintic (C2) used for the sub-30 ms micro-moves of the head."""
    u = min(1.0, max(0.0, u))
    return u * u * u * (10 - 15 * u + 6 * u * u)


def _nn_order(pts):
    pts = np.asarray(pts)
    n = len(pts)
    if n == 0:
        return []
    left = set(range(1, n))
    order = [0]
    while left:
        last = pts[order[-1]]
        j = min(left, key=lambda i: (pts[i][0] - last[0]) ** 2 + (pts[i][1] - last[1]) ** 2)
        order.append(j)
        left.remove(j)
    return order


# ----------------------------------------------------------------------------- reflow
class ReflowAnim:
    def __init__(self, sid):
        self.L = build_line()
        self.st = self.L[sid]
        self.sid = sid
        self.T = self.L.takt
        lay = S()["layout"]
        self.v = lay["board_pitch_m"] / self.T
        self.prof = np.array(S()["machines"]["reflow"]["profile"], dtype=float)

    def t_in(self, n):
        return self.st.offset_s + n * self.T

    def board_xs(self, n, t):
        """Station-local x of serial n's board (entry at the tunnel start)."""
        t = np.asarray(t, dtype=float)
        x = -self.st.L / 2 + self.v * (t - self.t_in(n))
        x[(x < -self.st.L / 2 - 1.0) | (x > self.st.L / 2 + 1.0)] = np.nan
        return x

    def temperature(self, n, t):
        tt = np.asarray(t, dtype=float) - self.t_in(n)
        return np.interp(tt, self.prof[:, 0], self.prof[:, 1])

    def liquidus_time(self, n):
        liq = S()["machines"]["reflow"]["liquidus_c"]
        p = self.prof
        for (a, ta), (b, tb) in zip(p[:-1], p[1:]):
            if ta < liq <= tb:
                return self.t_in(n) + a + (liq - ta) / (tb - ta) * (b - a)
        raise ValueError("profile never reaches liquidus")

    def wetting(self, n, t, delay=0.0):
        """0 = paste, 1 = fully wetted fillet (coalescence after the liquidus crossing)."""
        w = S()["machines"]["reflow"]["wetting_duration_s"]
        u = (np.asarray(t, dtype=float) - self.liquidus_time(n) - delay) / w
        u = np.clip(u, 0, 1)
        return u * u * (3 - 2 * u)


class AoiAnim(SmtStation):
    def __init__(self, sid, flow_ids=None):
        super().__init__(sid, flow_ids)
        a = S()["machines"]["aoi"]
        pw, pl = S()["pcb"]["panel_mm"]
        fw = a["fov_mm"][0]
        nx = math.ceil(pw / fw)
        ny = math.ceil(pl / fw)
        xs = [(-pw / 2 + fw / 2 + i * (pw - fw) / max(1, nx - 1)) / 1000 for i in range(nx)]
        ys = [(-pl / 2 + fw / 2 + j * (pl - fw) / max(1, ny - 1)) / 1000 for j in range(ny)]
        self.fovs = []
        for i, x in enumerate(xs):
            for y in (ys if i % 2 == 0 else ys[::-1]):
                self.fovs.append((x, y))
        self.ft = a["fov_time_s"]
        self.t_start = self.exchange + 0.1

    def head_xy(self, t):
        tau = self.tau(t)
        out = np.zeros((len(tau), 2))
        F = np.array(self.fovs)
        for i, x in enumerate(tau):
            k = (x - self.t_start) / self.ft
            if k < 0:
                out[i] = F[0]
            elif k >= len(F) - 1:
                out[i] = F[-1] + (F[0] - F[-1]) * _smooth(min(1.0, (k - len(F) + 1) / 2.0))
            else:
                j = int(k)
                u = k - j
                out[i] = F[j] + (F[j + 1] - F[j]) * _smooth(min(1.0, u / 0.6))
        return out

    def strobes(self, t0, t1):
        ev = []
        for n in range(self.serial(t0) - 1, self.serial(t1) + 1):
            for j in range(len(self.fovs)):
                for k, col in enumerate(("white", "rgb")):
                    tg = self.cycle_t0(n) + self.t_start + j * self.ft + self.ft * (0.62 + 0.15 * k)
                    if t0 <= tg <= t1:
                        ev.append({"t": tg, "type": "strobe", "station": self.sid, "serial": n, "light": col})
        return ev
