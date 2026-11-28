"""Jerk-limited 7-segment S-curve motion profiles (rest-to-rest, double-S).

Reference: Biagiotti & Melchiorri, "Trajectory Planning for Automatic Machines and
Robots", sec. 3.4. Every axis, conveyor, gantry, drawer and AGV in the film moves
with one of these profiles.
"""
import math

import numpy as np


class SCurve:
    """Rest-to-rest move of signed displacement `h` with limits (vmax, amax, jmax)."""

    def __init__(self, h, vmax, amax, jmax):
        if vmax <= 0 or amax <= 0 or jmax <= 0:
            raise ValueError("limits must be positive")
        self.h = float(h)
        self.sign = 1.0 if h >= 0 else -1.0
        d = abs(self.h)
        self.vmax, self.amax, self.jmax = vmax, amax, jmax
        if d < 1e-15:
            self.Tj = self.Ta = self.Tv = 0.0
            self.vpeak = 0.0
            self._build(0.0, 0.0, 0.0, 0.0)
            return
        # Phase 1: assume vmax is reached.
        if vmax * jmax >= amax ** 2:
            Tj = amax / jmax
            Ta = Tj + vmax / amax
        else:
            Tj = math.sqrt(vmax / jmax)
            Ta = 2.0 * Tj
        Tv = d / vmax - Ta
        vp = vmax
        if Tv < 0.0:  # vmax not reached: no cruise
            Tv = 0.0
            Tj = amax / jmax
            if d >= 2.0 * amax ** 3 / jmax ** 2:
                vp = amax * (-Tj + math.sqrt(Tj * Tj + 4.0 * d / amax)) / 2.0
                Ta = Tj + vp / amax
            else:
                vp = (d * math.sqrt(jmax) / 2.0) ** (2.0 / 3.0)
                Tj = math.sqrt(vp / jmax)
                Ta = 2.0 * Tj
        self.Tj, self.Ta, self.Tv, self.vpeak = Tj, Ta, Tv, vp
        self._build(Tj, Ta, Tv, jmax)

    def _build(self, Tj, Ta, Tv, J):
        Tc = max(Ta - 2.0 * Tj, 0.0)
        segs = [(Tj, J), (Tc, 0.0), (Tj, -J), (Tv, 0.0), (Tj, -J), (Tc, 0.0), (Tj, J)]
        self.durations = np.array([s[0] for s in segs])
        self.jerks = np.array([s[1] for s in segs])
        self.t_bounds = np.concatenate([[0.0], np.cumsum(self.durations)])
        self.T = float(self.t_bounds[-1])
        # integrate boundary states (p, v, a) exactly
        p = v = a = 0.0
        st = []
        for T, j in segs:
            st.append((p, v, a))
            p = p + v * T + a * T * T / 2.0 + j * T ** 3 / 6.0
            v = v + a * T + j * T * T / 2.0
            a = a + j * T
        self.states = np.array(st)
        self.p_end = p  # equals |h| up to rounding

    @property
    def duration(self):
        return self.T

    def eval(self, t):
        """Return (pos, vel, acc, jerk) arrays at times t (clamped to [0, T])."""
        t = np.clip(np.asarray(t, dtype=float), 0.0, self.T)
        if self.T == 0.0:
            z = np.zeros_like(t)
            return z, z, z, z
        idx = np.clip(np.searchsorted(self.t_bounds, t, side="right") - 1, 0, 6)
        tau = t - self.t_bounds[idx]
        p0, v0, a0 = self.states[idx, 0], self.states[idx, 1], self.states[idx, 2]
        j = self.jerks[idx]
        p = p0 + v0 * tau + a0 * tau ** 2 / 2.0 + j * tau ** 3 / 6.0
        v = v0 + a0 * tau + j * tau ** 2 / 2.0
        a = a0 + j * tau
        # remove the rounding residual so the move lands exactly on h
        scale = abs(self.h) / self.p_end if self.p_end > 0 else 0.0
        s = self.sign * scale
        return p * s, v * s, a * s, j * s

    def pos(self, t):
        return self.eval(t)[0]


def unit_profile(deltas, vmax, amax, jmax):
    """Synchronised multi-axis profile: one normalised S-curve s(t) in [0, 1].

    deltas, vmax, amax, jmax: per-axis arrays. All axes start and stop together
    and move on a straight line in their joint space; each axis respects its limits.
    """
    d = np.abs(np.asarray(deltas, dtype=float))
    moving = d > 1e-12
    if not np.any(moving):
        return SCurve(0.0, 1.0, 1.0, 1.0)
    vs = np.min(np.asarray(vmax, float)[moving] / d[moving])
    as_ = np.min(np.asarray(amax, float)[moving] / d[moving])
    js = np.min(np.asarray(jmax, float)[moving] / d[moving])
    return SCurve(1.0, vs, as_, js)


def scurve_time(h, vmax, amax, jmax):
    return SCurve(h, vmax, amax, jmax).T
