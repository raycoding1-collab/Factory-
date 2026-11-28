"""Zero collisions / floating parts (acceptance).

* numpy: every part hand-off is continuous (no jump at attach / detach), i.e. parts are always
  carried by their parent (tray, tool, phone) and never float or teleport.
* Blender: per-frame BVH overlap between robot links, held parts, guards and products over one
  full cycle of each hero station must be zero outside the intended contacts.
"""
import numpy as np
import pytest

from anim.stations import assembly as A


@pytest.fixture(scope="module")
def H():
    return A.hero_stations()


def _cont(mats, tol=2e-4):
    m = ~np.isnan(mats[:, 0, 0])
    d = np.linalg.norm(np.diff(mats[m][:, :3, 3], axis=0), axis=1)
    return d.max() if len(d) else 0.0


@pytest.mark.parametrize("sid", ["mainboard", "back_glass"])
def test_pickplace_handoffs_continuous(H, sid):
    st = H[sid]
    n = 1000
    p = st.program(n)
    t0 = st.cycle_t0(n)
    for kind in ("attach", "detach"):
        te = t0 + next(e["t"] for e in p.events if e["type"] == kind)
        t = np.linspace(te - 0.01, te + 0.01, 41)
        mats = st.part_pose(n, t)
        assert not np.isnan(mats[:, 0, 0]).any()
        assert _cont(mats) < 2e-4, (sid, kind)       # < 0.2 mm per 0.5 ms sample: no teleport


def test_btb_plug_handoffs_continuous(H):
    st = H["btb"]
    n = 1000
    p = st.program(n)
    t0 = st.cycle_t0(n)
    for nm in st.names:
        for kind in ("attach", "detach"):
            te = t0 + next(e["t"] for e in p.events if e["type"] == kind and e["part"] == nm)
            t = np.linspace(te - 0.01, te + 0.01, 41)
            mats = st.plug_pose(n, nm, t)
            assert _cont(mats) < 2e-4, (nm, kind)
    # force stays within the BTB limit
    fp = [e["force_n"] for e in p.events if e["type"] == "force_peak"]
    from anim.spec import S
    assert len(fp) == 3 and max(fp) <= S()["phone"]["btb"]["contact_force_max_n"]


def test_screw_handoffs_continuous(H):
    st = H["screws_1"]
    n = 1000
    p = st.program(n)
    t0 = st.cycle_t0(n)
    for i in st.screws:
        te = t0 + next(e["t"] for e in p.events if e["type"] == "detach" and e["part"] == f"screw{i}")
        t = np.linspace(te - 0.01, te + 0.01, 41)
        assert _cont(st.screw_pose(n, i, t)) < 2e-4


bpy = pytest.importorskip("bpy")


@pytest.mark.parametrize("sid", ["mainboard", "btb", "screws_1", "adhesive", "back_glass", "press"])
def test_station_cycle_no_collisions(H, sid):
    from build.common import reset_scene
    from render.settings import apply_profile
    from shots.hero_scene import build_station_scene
    from tools.collision import check
    sc = reset_scene()
    apply_profile(sc, "draft", fps=30)
    st = H[sid]
    out = build_station_scene(sid, st.cycle_t0(1000), 180, 30, 1.0, detail="medium", stations=H)
    rep = check(out, step=4)
    assert rep["violations"] == [], rep["violations"][:5]
