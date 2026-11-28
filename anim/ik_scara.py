"""4-axis SCARA: closed-form forward and inverse kinematics.

Kinematic chain (must match build/robots/scara.py):
  base --Rz(q1) at (0,0,h1)--> arm1 --a1 along x, Rz(q2)--> arm2
       --a2 along x, Tz(q3)--> quill --Rz(q4)--> flange (tool points -z)
Joint units: q1,q2,q4 rad; q3 m (0 = top of stroke, negative = down).
"""
import math

import numpy as np

from anim.spec import S


class ScaraModel:
    kind = "scara"
    n = 4

    def __init__(self, spec=None):
        sp = spec or S()
        r = sp["robots"]["scara"]
        g = sp["build"]["scara_geom"]
        self.a1, self.a2 = r["a1_m"], r["a2_m"]
        bx, by, bh = r["base_m"]
        self.base_size = (bx, by, bh)
        self.h1 = bh                       # J1 arm plane height above mount
        self.dz2 = g["dz2_m"]                          # arm2 sits above arm1
        self.flange_z0 = self.h1 + self.dz2 - g["flange_below_arm2_m"]   # flange z at q3 = 0
        L = r["joint_limits"]
        self.lim = np.array([
            np.radians(L["j1_deg"]), np.radians(L["j2_deg"]), L["j3_m"], np.radians(L["j4_deg"])])
        v = r["vmax"]
        self.vmax = np.array([math.radians(v["j1"]), math.radians(v["j2"]), v["j3"], math.radians(v["j4"])])
        a = r["amax_base"]
        self.amax_base = np.array([math.radians(a["j1"]), math.radians(a["j2"]), a["j3"], math.radians(a["j4"])])
        self.jerk_time = r["jerk_time_s"]
        self.reach = r["reach_m"]

    # --- kinematics -------------------------------------------------------
    def fk(self, q):
        q1, q2, q3, q4 = q
        x = self.a1 * math.cos(q1) + self.a2 * math.cos(q1 + q2)
        y = self.a1 * math.sin(q1) + self.a2 * math.sin(q1 + q2)
        z = self.flange_z0 + q3
        yaw = q1 + q2 + q4
        c, s = math.cos(yaw), math.sin(yaw)
        T = np.eye(4)
        T[:3, :3] = [[c, -s, 0], [s, c, 0], [0, 0, 1]]
        T[:3, 3] = [x, y, z]
        return T

    def ik(self, T, q_prev=None, elbow=None):
        """Closed form. T: 4x4 flange pose in robot base frame (tool axis vertical)."""
        x, y, z = T[0, 3], T[1, 3], T[2, 3]
        yaw = math.atan2(T[1, 0], T[0, 0])
        r2 = x * x + y * y
        c2 = (r2 - self.a1 ** 2 - self.a2 ** 2) / (2 * self.a1 * self.a2)
        if c2 > 1.0 + 1e-9 or c2 < -1.0 - 1e-9:
            raise ValueError(f"SCARA target out of reach: r={math.sqrt(r2):.4f} m")
        c2 = min(1.0, max(-1.0, c2))
        sols = []
        for e in ((elbow,) if elbow else (1, -1)):
            s2 = e * math.sqrt(max(0.0, 1 - c2 * c2))
            q2 = math.atan2(s2, c2)
            q1 = math.atan2(y, x) - math.atan2(self.a2 * s2, self.a1 + self.a2 * c2)
            q3 = z - self.flange_z0
            q4 = yaw - q1 - q2
            q = np.array([q1, q2, q3, q4])
            q[0] = _wrap_near(q[0], 0.0)
            ref = q_prev if q_prev is not None else np.zeros(4)
            q[3] = _wrap_near(q[3], ref[3])
            if self.within_limits(q):
                sols.append(q)
        if not sols:
            raise ValueError("SCARA IK: no solution within joint limits")
        if q_prev is None:
            return sols[0]
        return min(sols, key=lambda s: np.sum(np.abs(s - q_prev)))

    def within_limits(self, q, tol=1e-9):
        return bool(np.all(q >= self.lim[:, 0] - tol) and np.all(q <= self.lim[:, 1] + tol))


def _wrap_near(a, ref):
    return a + 2 * math.pi * round((ref - a) / (2 * math.pi))
