"""Compact 6-axis arm with spherical wrist: closed-form FK / IK.

Chain (must match build/robots/six_axis.py), zero pose = upper arm vertical,
forearm and tool pointing +x:
  Rz(q1) . Tz(d1) . Ry(q2) . Tz(a2) . Ry(q3) . Tz(a3) . Tx(x4) . Rx(q4) . Tx(d4-x4)
         . Ry(q5) . Rx(q6) . Tx(d6)
Positive rotation about y tilts the forward direction downward (right-hand rule).
"""
import math

import numpy as np

from anim.spec import S


def Rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def Ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def Rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def H(R=None, p=None):
    T = np.eye(4)
    if R is not None:
        T[:3, :3] = R
    if p is not None:
        T[:3, 3] = p
    return T


class SixAxisModel:
    kind = "six_axis"
    n = 6

    def __init__(self, spec=None, reach=None):
        r = (spec or S())["robots"]["six_axis"]
        g = r["geometry"]
        self.d1, self.a2, self.a3, self.d4, self.d6 = g["d1"], g["a2"], g["a3"], g["d4"], g["d6"]
        if reach is not None and abs(reach - (self.a2 + self.d4)) > 1e-9:
            k = reach / (self.a2 + self.d4)       # scaled variant (475 mm class)
            self.a2 *= k
            self.d4 *= k
            self.d1 *= 0.5 + 0.5 * k
        self.x4 = 0.30 * self.d4                  # where the axis-4 roll joint sits on the forearm
        self.lim = np.radians(np.array(r["joint_limits_deg"], dtype=float))
        self.vmax = np.radians(np.array(r["vmax_deg"], dtype=float))
        self.amax_base = np.radians(np.array(r["amax_base_deg"], dtype=float))
        self.jerk_time = r["jerk_time_s"]
        self.cart_vmax = r["cartesian_vmax"]
        self.cart_amax = r["cartesian_amax"]
        self.reach = self.a2 + self.d4
        self.L = math.hypot(self.d4, self.a3)
        self.phi = math.atan2(self.a3, self.d4)

    # --- kinematics -------------------------------------------------------
    def frames(self, q):
        """World->link transforms for links 1..6 and the flange (list of 7 4x4)."""
        q1, q2, q3, q4, q5, q6 = q
        T1 = H(Rz(q1))
        T2 = T1 @ H(None, [0, 0, self.d1]) @ H(Ry(q2))
        T3 = T2 @ H(None, [0, 0, self.a2]) @ H(Ry(q3))
        T4 = T3 @ H(None, [self.x4, 0, self.a3]) @ H(Rx(q4))
        T5 = T4 @ H(None, [self.d4 - self.x4, 0, 0]) @ H(Ry(q5))
        T6 = T5 @ H(Rx(q6))
        Tf = T6 @ H(None, [self.d6, 0, 0])
        return [T1, T2, T3, T4, T5, T6, Tf]

    def fk(self, q):
        return self.frames(q)[-1]

    def ik(self, T, q_prev=None):
        R = T[:3, :3]
        p = T[:3, 3]
        W = p - self.d6 * R[:, 0]
        q1f = math.atan2(W[1], W[0])
        rf = math.hypot(W[0], W[1])
        s = W[2] - self.d1
        D2 = rf * rf + s * s
        k = (D2 - self.a2 ** 2 - self.L ** 2) / (2 * self.a2 * self.L)
        if abs(k) > 1.0 + 1e-9:
            raise ValueError(f"6-axis target out of reach (|W|={math.sqrt(D2):.4f} m)")
        k = max(-1.0, min(1.0, k))
        sols = []
        for q1, r in ((q1f, rf), (q1f + math.pi, -rf)):      # front / back (over-the-base) shoulder
            for beta in (math.asin(k), math.pi - math.asin(k)):
                q3 = self.phi - beta
                A = self.a2 + self.L * math.sin(beta)
                B = self.L * math.cos(beta)
                q2 = math.atan2(A * r - B * s, B * r + A * s)
                R03 = Rz(q1) @ Ry(q2 + q3)
                M = R03.T @ R
                cb = max(-1.0, min(1.0, M[0, 0]))
                b = math.acos(cb)
                ref4 = q_prev[3] if q_prev is not None else 0.0
                if abs(math.sin(b)) < 1e-6:          # wrist singularity: keep q4, solve q6
                    a = ref4
                    c = math.atan2(-M[1, 2], M[1, 1]) - a if cb > 0 else math.atan2(M[1, 2], M[1, 1]) + a
                    wrists = [(a, b, c)]
                else:
                    a = math.atan2(M[1, 0], -M[2, 0])
                    c = math.atan2(M[0, 1], M[0, 2])
                    wrists = [(a, b, c), (a + math.pi, -b, c + math.pi)]
                for a, b, c in wrists:
                    q = np.array([q1, q2, q3, a, b, c])
                    ref = q_prev if q_prev is not None else np.zeros(6)
                    for i in (0, 1, 3, 5):
                        q[i] = _wrap_near(q[i], ref[i])
                        q[i] = _wrap_into(q[i], self.lim[i])
                    q[2] = _wrap_into(_wrap_near(q[2], ref[2]), self.lim[2])
                    q[1] = _wrap_into(q[1], self.lim[1])
                    if self.within_limits(q):
                        sols.append(q)
        if not sols:
            raise ValueError("6-axis IK: no solution within joint limits")
        ref = q_prev if q_prev is not None else np.array([0, 0, 0.3, 0, 0.8, 0])
        w = np.array([1.0, 1.0, 1.0, 0.6, 0.6, 0.3])
        return min(sols, key=lambda q: float(np.sum(w * np.abs(q - ref))))

    def within_limits(self, q, tol=1e-9):
        return bool(np.all(q >= self.lim[:, 0] - tol) and np.all(q <= self.lim[:, 1] + tol))


def _wrap_near(a, ref):
    return a + 2 * math.pi * round((ref - a) / (2 * math.pi))


def _wrap_into(a, lim):
    for k in (0, -1, 1):
        b = a + 2 * math.pi * k
        if lim[0] <= b <= lim[1]:
            return b
    return a


def tool_down(yaw=0.0):
    """Rotation for a tool whose axis (flange +x) points straight down, rotated by yaw."""
    return Rz(yaw) @ Ry(math.pi / 2)
