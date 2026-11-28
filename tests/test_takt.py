"""Line balance and the master clock."""
import math

import numpy as np
import pytest

from anim.spec import S
from anim.takt import aging_geometry, build_line, placement_modules


def test_line_length_and_counts():
    L = build_line()
    sp = S()
    assert L.stations[0].x0 == pytest.approx(0.0)
    assert L.stations[-1].x1 == pytest.approx(sp["line"]["length_m"], abs=1e-6)
    assert sum(s.test for s in L.stations) == sp["factory"]["test_stations"] == 49
    assert 3600.0 / L.takt == pytest.approx(sp["takt"]["units_per_hour"])
    stages = [s.stage for s in L.stations]
    assert stages == sorted(stages) and set(stages) == set(range(1, 8))
    for a, b in zip(L.stations, L.stations[1:]):
        assert b.x0 > a.x1  # no overlap, always a transfer gap


def test_phone_exits_every_takt_within_one_frame():
    L = build_line()
    tol = S()["takt"]["exit_tolerance_frames"]
    for fps in (30, 60):
        ex = L.exits_between(L.flow_time, L.flow_time + 3600.0)
        frames = np.array([round(t * fps) for _, t in ex])
        d = np.diff(frames)
        assert len(ex) == 600
        assert np.all(np.abs(d - L.takt * fps) <= tol)


def test_single_slot_stations_fit_takt():
    sp = S()
    L = build_line()
    ex_pallet = sp["machines"]["pallet_conveyor"]["exchange_s"]
    for s in L.stations:
        if s.slots == 1 and s.process_s is not None:
            budget = L.takt if s.stage == 1 else L.takt - ex_pallet
            assert s.process_s <= budget + 1e-9, (s.id, s.process_s, budget)


def test_parallel_slots_cover_process_time():
    sp = S()
    L = build_line()
    for s in L.stations:
        if s.slots > 1:
            assert s.slots * L.takt >= (s.process_s or 0)
    bt = sp["machines"]["board_tester"]
    for sid in ("board_cal", "board_fct"):
        assert L[sid].slots == 40 == sp["factory"]["board_tester_capacity"]
        assert 40 * L.takt >= bt["test_s"] + bt["handling_s"]


def test_placement_line_balance():
    sp = S()
    pm = placement_modules()
    comps = sp["pcb"]["components"]
    assert pm["bottom"] * pm["per_module_per_takt"] >= comps["bottom"]
    assert pm["top"] * pm["per_module_per_takt"] >= comps["top"]
    assert (pm["bottom"] - 1) * pm["per_module_per_takt"] < comps["bottom"]
    assert (pm["top"] - 1) * pm["per_module_per_takt"] < comps["top"]


def test_aging_capacity():
    g = aging_geometry()
    assert g["capacity"] > S()["factory"]["aging_chamber_capacity_min"]
    assert g["capacity"] >= g["in_process"]


def test_reflow_dwell_matches_profile():
    sp = S()
    L = build_line()
    prof = sp["machines"]["reflow"]["profile"]
    assert L["reflow_t"].dwell_s == pytest.approx(prof[-1][0], rel=1e-6)
    temps = np.array(prof)
    slopes = np.diff(temps[:, 1]) / np.diff(temps[:, 0])
    assert np.max(slopes) <= sp["machines"]["reflow"]["ramp_max_c_per_s"]
    assert 235 <= temps[:, 1].max() <= 250
