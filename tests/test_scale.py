"""Real-world scale checks (acceptance: the phone measures 151.1 x 71.8 x 8.06 mm)."""
import math

import numpy as np
import pytest

bpy = pytest.importorskip("bpy")

from anim.spec import S  # noqa: E402
from anim.takt import build_line  # noqa: E402
from build.common import coll, reset_scene  # noqa: E402


def _bbox(objs):
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in objs:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        M = np.array(ev.matrix_world)
        v = np.array([tuple(x.co) for x in me.vertices])
        ev.to_mesh_clear()
        if len(v):
            pts.append((M[:3, :3] @ v.T).T + M[:3, 3])
    p = np.vstack(pts)
    return p.min(0), p.max(0)


def test_phone_dimensions():
    from build.phone import build_phone
    reset_scene()
    c = coll("t")
    parts = build_phone("P", c, upto="back_glass")
    bpy.context.view_layer.update()
    body = [o for o in c.objects if o.type == "MESH" and any(k in o.name for k in ("_frame_front", "_frame_ring", "_disp_glass", "_back_glass"))]
    assert len(body) == 4
    lo, hi = _bbox(body)
    size_mm = (hi - lo) * 1000
    L, W, T = S()["phone"]["body_mm"]
    assert size_mm[0] == pytest.approx(W, abs=0.01)
    assert size_mm[1] == pytest.approx(L, abs=0.01)
    assert size_mm[2] == pytest.approx(T, abs=0.01)


def test_line_and_machine_dimensions():
    L = build_line()
    pm = S()["machines"]["placement"]["size_m"]
    mods = [s for s in L.stations if s.kind == "placement"]
    assert all((s.L, s.D, s.H) == tuple(pm) for s in mods)
    assert L.stations[-1].x1 == pytest.approx(310.0)


def test_robot_reach_class():
    from anim.ik_scara import ScaraModel
    from anim.ik_6axis import SixAxisModel
    sc = S()["robots"]
    assert ScaraModel().a1 + ScaraModel().a2 == pytest.approx(sc["scara"]["reach_m"])
    assert 0.25 <= sc["scara"]["reach_m"] <= 0.35
    for r in sc["six_axis"]["reach_variants_m"]:
        assert SixAxisModel(reach=r).reach == pytest.approx(r)
