"""Unit (pallet / board) positions along the line as a function of time.

For a run of single-slot stations: serial n waits at the pre-stop q_k = x_k - queue,
exchanges into the stop x_k at o_k + n*T (S-curve), dwells, leaves at o_k + (n+1)*T
(when serial n+1 starts its exchange), travels to q_{k+1} and waits there.
"""
import math

import numpy as np

from anim.profiles import SCurve
from anim.takt import build_line, conveyor_params


class UnitFlow:
    def __init__(self, station_ids, line=None):
        self.L = line or build_line()
        self.st = [self.L[s] for s in station_ids]
        self.T = self.L.takt

    def stop_x(self, k):
        return self.st[k].xc

    def x(self, n, t):
        """x (line coordinate) of serial n at times t; NaN outside the run."""
        t = np.atleast_1d(np.asarray(t, dtype=float))
        out = np.full(t.shape, np.nan)
        T = self.T
        for k, s in enumerate(self.st):
            cv = conveyor_params(s.stage)
            xk = s.xc
            qk = xk - cv["queue_m"]
            t_ex = s.offset_s + n * T                  # exchange-in start
            ex = SCurve(cv["queue_m"], cv["v"], cv["a"], cv["j"])
            t_dep = s.offset_s + (n + 1) * T           # departure
            # waiting at the pre-stop: from arrival (previous travel end) to t_ex
            if k == 0:
                t_arr = t_ex - cv["slack"]
            else:
                prev = self.st[k - 1]
                cvp = conveyor_params(s.stage)
                t_arr = prev.offset_s + (n + 1) * T + prev.travel_s
            m = (t >= t_arr) & (t < t_ex)
            out[m] = qk
            m = (t >= t_ex) & (t < t_ex + ex.T)
            out[m] = qk + ex.pos(t[m] - t_ex)
            m = (t >= t_ex + ex.T) & (t < t_dep)
            out[m] = xk
            if k + 1 < len(self.st):
                nx = self.st[k + 1]
                cvn = conveyor_params(nx.stage)
                dist = nx.xc - cvn["queue_m"] - xk
                tr = SCurve(dist, cvn["v"], cvn["a"], cvn["j"])
                m = (t >= t_dep) & (t < t_dep + tr.T)
                out[m] = xk + tr.pos(t[m] - t_dep)
            else:
                # last station of the run: leave at belt speed
                cvn = cv
                tr = SCurve(2.0, cvn["v"], cvn["a"], cvn["j"])
                m = (t >= t_dep) & (t < t_dep + tr.T)
                out[m] = xk + tr.pos(t[m] - t_dep)
        return out

    def serials_in_window(self, t0, t1, margin=2):
        """Serials that can be visible on this run during [t0, t1]."""
        T = self.T
        n_lo = math.floor((t0 - self.st[-1].offset_s) / T) - margin
        n_hi = math.ceil((t1 - self.st[0].offset_s) / T) + margin
        return list(range(n_lo, n_hi + 1))
