"""Blender rigs reproduce the Python forward kinematics exactly."""
import numpy as np
import pytest

bpy = pytest.importorskip("bpy")

from build.common import reset_scene, coll  # noqa: E402
from build.robots import scara as bscara, six_axis as bsix  # noqa: E402


def _world(o):
    bpy.context.view_layer.update()
    return np.array(o.matrix_world)


def test_scara_rig_matches_fk():
    reset_scene()
    c = coll("t")
    j = bscara.build_scara("S", c, base_loc=(1.0, 2.0, 0.85), base_yaw=0.4)
    m = j["model"]
    B = _world(j["root"])
    rng = np.random.default_rng(3)
    for _ in range(25):
        q = np.array([rng.uniform(-2, 2), rng.uniform(-2, 2), rng.uniform(-0.15, 0), rng.uniform(-3, 3)])
        bscara.apply_q(j, q)
        assert np.allclose(_world(j["j4"]), B @ m.fk(q), atol=1e-6)


@pytest.mark.parametrize("reach", [0.58, 0.475])
def test_six_axis_rig_matches_fk(reach):
    reset_scene()
    c = coll("t")
    j = bsix.build_six_axis("R", c, base_loc=(-1.0, 0.5, 0.8), base_yaw=-0.7, reach=reach)
    m = j["model"]
    B = _world(j["root"])
    rng = np.random.default_rng(4)
    for _ in range(25):
        q = rng.uniform(-1.5, 1.5, 6)
        bsix.apply_q(j, q)
        assert np.allclose(_world(j["tcp"]), B @ m.fk(q), atol=1e-6)
