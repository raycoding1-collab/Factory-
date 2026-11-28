"""Closed-form IK round trips and joint-limit handling."""
import math

import numpy as np
import pytest

from anim.ik_6axis import SixAxisModel, tool_down, Rz, Ry, Rx
from anim.ik_scara import ScaraModel


def test_scara_ik_roundtrip():
    m = ScaraModel()
    rng = np.random.default_rng(1)
    n = 0
    for _ in range(400):
        q = np.array([rng.uniform(-2.0, 2.0), rng.uniform(-2.2, 2.2),
                      rng.uniform(-0.15, 0.0), rng.uniform(-3, 3)])
        T = m.fk(q)
        q2 = m.ik(T, q)
        assert np.allclose(m.fk(q2), T, atol=1e-9)
        n += 1
    assert n == 400


def test_scara_out_of_reach():
    m = ScaraModel()
    T = np.eye(4)
    T[:3, 3] = [0.5, 0, 0.1]
    with pytest.raises(ValueError):
        m.ik(T)


@pytest.mark.parametrize("reach", [0.58, 0.475])
def test_six_axis_ik_roundtrip(reach):
    m = SixAxisModel(reach=reach)
    rng = np.random.default_rng(2)
    ok = 0
    for _ in range(600):
        q = np.array([rng.uniform(-2.5, 2.5), rng.uniform(-1.2, 1.2), rng.uniform(-1.5, 0.5),
                      rng.uniform(-2.5, 2.5), rng.uniform(-1.9, 1.9), rng.uniform(-3, 3)])
        if abs(math.sin(q[4])) < 0.05:
            continue
        T = m.fk(q)
        q2 = m.ik(T, q)
        assert np.allclose(m.fk(q2), T, atol=1e-8)
        assert m.within_limits(q2)
        ok += 1
    assert ok > 400


def test_six_axis_tool_down_reachable_grid():
    m = SixAxisModel()
    for x in np.linspace(0.2, 0.45, 4):
        for y in np.linspace(-0.2, 0.2, 5):
            T = np.eye(4)
            T[:3, :3] = tool_down(0.3)
            T[:3, 3] = [x, y, 0.05]
            q = m.ik(T)
            assert np.allclose(m.fk(q), T, atol=1e-8)
