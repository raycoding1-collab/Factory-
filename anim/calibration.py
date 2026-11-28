"""Calibrate acceleration/jerk so the standard test cycle (up 25 mm -> across 300 mm
-> down 25 mm and back) takes the class cycle time: 0.33 s SCARA, 0.42 s 6-axis.

Max joint velocities stay at their class values (spec); one scale factor k on the
base accelerations (jerk follows through the jerk time a/j) is solved by bisection.
"""
import functools
import math

import numpy as np

from anim.spec import S


def standard_cycle_program(model, k):
    from anim.program import Program, pose  # local import (cycle)
    from anim.ik_6axis import tool_down

    sc = S()["robots"]["standard_cycle"]
    up, across, down = sc["up_m"], sc["across_m"], sc["down_m"]
    _SCALE_OVERRIDE[model.kind] = k
    try:
        if model.kind == "scara":
            x, z = sc["scara_x_m"], model.flange_z0 - sc["scara_z_below_top_m"]
            A = pose(x, -across / 2, z, yaw=0.0)
            B = pose(x, across / 2, z, yaw=0.0)
        else:
            x, z = sc["six_axis_x_m"], sc["six_axis_z_m"]
            A = pose(x, -across / 2, z, R=tool_down())
            B = pose(x, across / 2, z, R=tool_down())
        q0 = model.ik(A)
        p = Program(model, q0, name="std_cycle")
        lift = lambda T, dz: _dz(T, dz)
        for P0, P1 in ((A, B), (B, A)):
            if model.kind == "scara":
                p.arch(P1, up, down)
            else:
                p.lin(lift(P0, up))
                p.ptp(lift(P1, up))
                p.lin(lift(P1, up - down))
        return p
    finally:
        _SCALE_OVERRIDE.pop(model.kind, None)


def _dz(T, dz):
    T2 = T.copy()
    T2[2, 3] += dz
    return T2


_SCALE_OVERRIDE = {}


def target_cycle(kind):
    return S()["robots"][kind]["standard_cycle_s"]


@functools.lru_cache(maxsize=None)
def _solve(kind):
    model = _model(kind)
    target = target_cycle(kind)
    lo, hi = 0.01, 100.0
    for _ in range(60):
        mid = math.sqrt(lo * hi)
        T = standard_cycle_program(model, mid).duration
        if T > target:
            lo = mid
        else:
            hi = mid
    return math.sqrt(lo * hi)


def _model(kind):
    if kind == "scara":
        from anim.ik_scara import ScaraModel
        return ScaraModel()
    from anim.ik_6axis import SixAxisModel
    return SixAxisModel()


def scale_for(model):
    if model.kind in _SCALE_OVERRIDE:
        return _SCALE_OVERRIDE[model.kind]
    return _solve(model.kind)


def report():
    out = {}
    for kind in ("scara", "six_axis"):
        k = _solve(kind)
        m = _model(kind)
        T = standard_cycle_program(m, k).duration
        amax = m.amax_base * k
        out[kind] = {"scale": k, "cycle_s": T, "target_s": target_cycle(kind),
                     "amax": amax.tolist(), "jmax": (amax / m.jerk_time).tolist(),
                     "vmax": m.vmax.tolist()}
    return out


if __name__ == "__main__":
    import json

    from anim import calibration as _mod  # use the package module (shared override state)
    print(json.dumps(_mod.report(), indent=1))
