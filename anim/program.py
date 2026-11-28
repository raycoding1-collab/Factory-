"""Robot programs: sequences of jerk-limited moves sampled into joint trajectories.

A Program is built step by step (ptp, lin, dwell, events, precision approach with
force press). `sample(times)` returns joint angles at arbitrary times; the Blender
side keyframes those values directly at render frame times (no IK solver drift,
no sparse-key interpolation).
"""
import math

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from anim.calibration import scale_for
from anim.profiles import SCurve, unit_profile
from anim.spec import S


class Segment:
    __slots__ = ("kind", "t0", "T", "q0", "q1", "prof", "P0", "P1", "slerp", "label")

    def __init__(self, kind, t0, T, q0, q1, prof=None, P0=None, P1=None, slerp=None, label=None):
        self.kind, self.t0, self.T, self.q0, self.q1 = kind, t0, T, q0, q1
        self.prof, self.P0, self.P1, self.slerp, self.label = prof, P0, P1, slerp, label


class Program:
    def __init__(self, model, q0, name="robot", speed=1.0):
        self.model = model
        self.name = name
        self.q = np.array(q0, dtype=float)
        self.q_start = self.q.copy()
        self.t = 0.0
        self.segs = []
        self.events = []
        k = scale_for(model)
        self.vmax = model.vmax * speed
        self.amax = model.amax_base * k * speed ** 2
        self.jmax = self.amax / model.jerk_time
        if hasattr(model, "cart_vmax"):
            self.cvmax = model.cart_vmax * speed
            self.camax = model.cart_amax * k * speed ** 2
        else:  # SCARA: cartesian limits derived from its vertical axis
            self.cvmax = model.vmax[2] * speed
            self.camax = model.amax_base[2] * k * speed ** 2
        self.cjmax = self.camax / model.jerk_time

    # ------------------------------------------------------------------ steps
    def ptp(self, target, speed=1.0, label=None):
        q1 = self._to_q(target)
        dq = q1 - self.q
        prof = unit_profile(dq, self.vmax * speed, self.amax * speed ** 2, self.jmax * speed ** 3)
        self.segs.append(Segment("joint", self.t, prof.T, self.q.copy(), q1, prof, label=label))
        self.t += prof.T
        self.q = q1
        return self

    def arch(self, target, up, down=None, overlap=None, label=None):
        """SCARA gate/arch motion: lift `up`, horizontal PTP, descend `down`, with the
        vertical moves overlapping the horizontal one (fraction `overlap`)."""
        assert self.model.kind == "scara"
        q1 = self._to_q(target)
        down = up if down is None else down
        ov = S()["robots"]["scara"]["arch_overlap"] if overlap is None else overlap
        i3 = 2
        pu = SCurve(up, self.vmax[i3], self.amax[i3], self.jmax[i3])
        pd = SCurve(-down, self.vmax[i3], self.amax[i3], self.jmax[i3])
        dq = q1 - self.q
        dq[i3] = 0.0
        ph = unit_profile(dq, self.vmax, self.amax, self.jmax)
        th0 = (1.0 - ov) * pu.T
        td0 = max(pu.T, th0 + ph.T - ov * pd.T)
        T = max(th0 + ph.T, td0 + pd.T)
        seg = Segment("arch", self.t, T, self.q.copy(), q1, prof=(pu, ph, pd, th0, td0), label=label)
        self.segs.append(seg)
        self.t += T
        q_end = q1.copy()
        q_end[i3] = self.q[i3] + up - down
        self.q = q_end
        return self

    def lin(self, T_target, vmax=None, amax=None, jmax=None, label=None):
        P0 = self.model.fk(self.q)
        P1 = np.array(T_target, dtype=float)
        dist = float(np.linalg.norm(P1[:3, 3] - P0[:3, 3]))
        r0 = Rotation.from_matrix(P0[:3, :3])
        r1 = Rotation.from_matrix(P1[:3, :3])
        ang = float((r0.inv() * r1).magnitude())
        v = vmax or self.cvmax
        a = amax or self.camax
        j = jmax or (a / self.model.jerk_time)
        # treat 0.1 m of travel ~ 1 rad of re-orientation for the shared profile
        length = max(dist, ang * 0.1)
        prof = SCurve(1.0, v / max(length, 1e-9), a / max(length, 1e-9), j / max(length, 1e-9))
        slerp = Slerp([0.0, 1.0], Rotation.concatenate([r0, r1]))
        # solve the end configuration by walking the path (keeps branch continuity)
        q = self.q.copy()
        for s in np.linspace(0, 1, 9)[1:]:
            q = self.model.ik(_interp_pose(P0, P1, slerp, s), q)
        self.segs.append(Segment("lin", self.t, prof.T, self.q.copy(), q, prof, P0, P1, slerp, label))
        self.t += prof.T
        self.q = q
        return self

    def dwell(self, s, label=None):
        if s > 0:
            self.segs.append(Segment("dwell", self.t, s, self.q.copy(), self.q.copy(), label=label))
            self.t += s
        return self

    def event(self, name, **data):
        self.events.append({"t": self.t, "type": name, "robot": self.name, **data})
        return self

    def wait_until(self, t, label="wait"):
        if t > self.t:
            self.dwell(t - self.t, label)
        return self

    # ----------------------------------------------------- precision behaviour
    def precise_place(self, T_final, contact_force=None, settle_label="place", vacuum=None, attach=None):
        """Fast approach -> decelerate -> vision dwell -> slow final approach over the last
        ~2 mm -> contact -> (optional force press) -> release -> fast retract."""
        m = S()["motion"]["precision"]
        clear = m["approach_clearance_m"]
        final = m["final_approach_m"]
        up = np.eye(4)
        up[:3, 3] = [0, 0, 1]
        T_hover = _offset_z(T_final, clear)
        T_pre = _offset_z(T_final, final)
        self.ptp(T_hover, label="approach")
        self.event("settle", label=settle_label)
        self.dwell(m["vision_dwell_s"], label="vision")
        self.event("vision", label=settle_label)
        self.lin(T_pre, label="decel")
        v = m["final_approach_speed_mps"]
        self.lin(T_final, vmax=v, amax=v * 20, label="final_approach")
        self.event("contact", label=settle_label)
        if contact_force is not None:
            btb = S()["phone"]["btb"]
            travel = btb["mating_travel_mm"] / 1000.0
            self.lin(_offset_z(T_final, -travel), vmax=v * 0.5, amax=v * 10, label="press")
            self.event("click", label=settle_label, force_n=contact_force)
            self.event("force_peak", label=settle_label, force_n=contact_force)
            self.dwell(m["press_hold_s"], label="force_hold")
        if vacuum == "release":
            self.event("vacuum_off", label=settle_label)
            self.dwell(S()["motion"]["vacuum"]["release_time_s"], label="release")
        elif vacuum == "grip":
            self.event("vacuum_on", label=settle_label)
            self.dwell(S()["motion"]["vacuum"]["build_time_s"], label="grip")
            if attach is not None:
                self.event("attach", **attach)      # the part is held from here (before the retract)
        else:
            self.dwell(m["release_s"], label="release")
        self.lin(_offset_z(T_final, m["retract_m"]), label="retract")
        return self

    def _to_q(self, target):
        t = np.asarray(target, dtype=float)
        if t.shape == (4, 4):
            return self.model.ik(t, self.q)
        return t.copy()

    # --------------------------------------------------------------- sampling
    def sample(self, times):
        times = np.atleast_1d(np.asarray(times, dtype=float))
        out = np.empty((len(times), self.model.n))
        order = np.argsort(times)
        q_ref = self.q_start.copy()
        bounds = np.array([s.t0 for s in self.segs] + [self.t])
        for i in order:
            t = times[i]
            if not self.segs or t <= 0:
                out[i] = self.q_start if t <= 0 or not self.segs else self.segs[0].q0
                continue
            if t >= self.t:
                out[i] = self.q
                continue
            k = int(np.searchsorted(bounds, t, side="right") - 1)
            sg = self.segs[k]
            tau = t - sg.t0
            if sg.kind == "dwell":
                q = sg.q0
            elif sg.kind == "arch":
                pu, ph, pd, th0, td0 = sg.prof
                q = sg.q0 + (sg.q1 - sg.q0) * float(ph.pos(tau - th0))
                q[2] = sg.q0[2] + float(pu.pos(tau)) + float(pd.pos(tau - td0))
            elif sg.kind == "joint":
                s = sg.prof.pos(tau)
                q = sg.q0 + (sg.q1 - sg.q0) * s
            else:
                s = float(sg.prof.pos(tau))
                q = self.model.ik(_interp_pose(sg.P0, sg.P1, sg.slerp, s), q_ref)
            out[i] = q
            q_ref = q
        return out

    @property
    def duration(self):
        return self.t


def _interp_pose(P0, P1, slerp, s):
    T = np.eye(4)
    T[:3, :3] = slerp([s]).as_matrix()[0]
    T[:3, 3] = P0[:3, 3] + (P1[:3, 3] - P0[:3, 3]) * s
    return T


def _offset_z(T, dz):
    T2 = np.array(T, dtype=float).copy()
    T2[2, 3] += dz
    return T2


def pose(x, y, z, R=None, yaw=None):
    T = np.eye(4)
    if R is not None:
        T[:3, :3] = R
    elif yaw is not None:
        c, s = math.cos(yaw), math.sin(yaw)
        T[:3, :3] = [[c, -s, 0], [s, c, 0], [0, 0, 1]]
    T[:3, 3] = [x, y, z]
    return T
