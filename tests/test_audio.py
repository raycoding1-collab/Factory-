"""Sound: every event lands within one frame of its picture frame; loudness and peaks."""
import json
import os

import pytest

from anim.spec import S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.mark.parametrize("profile", ["review", "final"])
def test_mix_sync_and_loudness(profile):
    path = os.path.join(ROOT, "out", "audio", f"mix_{profile}.json")
    if not os.path.exists(path):
        pytest.skip(f"no {profile} mix yet")
    from audio.events import timeline
    rep = json.load(open(path))
    tl, _ = timeline(profile)
    start = {s["tag"]: s["start"] for s in tl}
    sr = S()["audio"]["sample_rate"]
    tol = S()["audio"]["sync_tolerance_frames"]
    for e in rep["placed"]:
        frame_time = start[e["seg"]] + (e["frame"] - 1) / e["fps"]
        assert abs(e["sample"] / sr - frame_time) <= tol / e["fps"] + 1e-9, e
    assert abs(rep["lufs"] - S()["audio"]["target_lufs"]) <= 1.0
    assert rep["true_peak_dbtp"] <= S()["audio"]["true_peak_dbfs"] + 0.05
