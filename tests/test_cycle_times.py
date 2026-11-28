"""Motion profiles and robot calibration cycles (acceptance: within +-5 %)."""
import math

import numpy as np
import pytest

from anim.calibration import _model, scale_for, standard_cycle_program, target_cycle
from anim.profiles import SCurve, unit_profile


@pytest.mark.parametrize("h,v,a,j", [
    (0.3, 2.0, 30.0, 1500.0),      # cruise reached
    (0.002, 2.0, 30.0, 1500.0),    # short: a not reached
    (0.05, 2.0, 30.0, 1500.0),     # a reached, v not reached
    (-0.17, 0.5, 3.0, 60.0),       # negative, drawer class
    (1.0, 1.2, 0.5, 1.0),          # AGV class
])
def test_scurve_limits_and_endpoints(h, v, a, j):
    p = SCurve(h, v, a, j)
    t = np.linspace(0, p.T, 4001)
    pos, vel, acc, jerk = p.eval(t)
    assert pos[0] == pytest.approx(0.0, abs=1e-12)
    assert pos[-1] == pytest.approx(h, rel=1e-9, abs=1e-12)
    assert vel[0] == pytest.approx(0, abs=1e-9) and vel[-1] == pytest.approx(0, abs=1e-6 * v)
    assert np.max(np.abs(vel)) <= v * (1 + 1e-9)
    assert np.max(np.abs(acc)) <= a * (1 + 1e-9)
    assert np.max(np.abs(jerk)) <= j * (1 + 1e-9)
    # continuity: no jumps in position/velocity/acceleration
    dt = t[1] - t[0]
    assert np.max(np.abs(np.diff(vel))) <= a * dt * 1.01 + 1e-12
    assert np.max(np.abs(np.diff(acc))) <= j * dt * 1.01 + 1e-12
    # monotonic position (rest-to-rest never reverses)
    d = np.diff(pos) * np.sign(h)
    assert np.all(d >= -1e-12)


def test_unit_profile_synchronises_axes():
    dq = np.array([1.0, -0.5, 0.0, 2.0])
    vm = np.array([10.0, 10.0, 1.0, 1.0])
    am = np.array([100.0, 100.0, 10.0, 10.0])
    jm = am / 0.02
    p = unit_profile(dq, vm, am, jm)
    t = np.linspace(0, p.T, 2001)
    s, sd, sdd, _ = p.eval(t)
    for i in range(4):
        assert np.max(np.abs(dq[i] * sd)) <= vm[i] * (1 + 1e-9)
        assert np.max(np.abs(dq[i] * sdd)) <= am[i] * (1 + 1e-9)
    assert s[-1] == pytest.approx(1.0)


@pytest.mark.parametrize("kind", ["scara", "six_axis"])
def test_standard_cycle_time(kind):
    """Up 25 mm -> across 300 mm -> down 25 mm and back: 0.33 s SCARA, 0.42 s 6-axis (+-5 %)."""
    m = _model(kind)
    prog = standard_cycle_program(m, scale_for(m))
    target = target_cycle(kind)
    assert abs(prog.duration - target) / target <= 0.05, (kind, prog.duration)


@pytest.mark.parametrize("kind", ["scara", "six_axis"])
def test_standard_cycle_respects_joint_limits(kind):
    m = _model(kind)
    k = scale_for(m)
    prog = standard_cycle_program(m, k)
    fps = 2000.0
    t = np.arange(0, prog.duration, 1 / fps)
    q = prog.sample(t)
    for row in q:
        assert m.within_limits(row)
    v = np.diff(q, axis=0) * fps
    assert np.all(np.max(np.abs(v), axis=0) <= m.vmax * 1.02)
    # the path really is 25 / 300 / 25 mm
    P = np.array([m.fk(r)[:3, 3] for r in q[:: max(1, len(q) // 400)]])
    assert np.ptp(P[:, 2]) == pytest.approx(0.025, abs=2e-4)
    assert np.ptp(P[:, 1]) == pytest.approx(0.300, abs=2e-4)
