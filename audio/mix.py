"""Assemble the film soundtrack: beds + event sounds on their exact samples, panned by screen
position, slow-motion treatment, loudness-normalised to -16 LUFS, true-peak limited.

python audio/mix.py --profile review
"""
import argparse
import json
import math
import os
import sys

import numpy as np
from scipy import signal
from scipy.io import wavfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from anim.spec import S  # noqa: E402
from audio import synth as Y  # noqa: E402
from audio.events import film_events  # noqa: E402

SR = Y.SR


def db(x):
    return 10 ** (x / 20.0)


# ITU-R BS.1770-4 K-weighting at 48 kHz
_K1 = ([1.53512485958697, -2.69169618940638, 1.19839281085285], [1.0, -1.69065929318241, 0.73248077421585])
_K2 = ([1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621])


def lufs(x):
    """Integrated loudness (LUFS) of a stereo signal (N, 2) at 48 kHz, gated per BS.1770-4."""
    y = signal.lfilter(*_K1, x, axis=0)
    y = signal.lfilter(*_K2, y, axis=0)
    blk, hop = int(0.4 * SR), int(0.1 * SR)
    ms = []
    for i in range(0, len(y) - blk + 1, hop):
        ms.append(np.sum(np.mean(y[i:i + blk] ** 2, axis=0)))
    ms = np.array(ms)
    if not len(ms):
        return -70.0
    l = -0.691 + 10 * np.log10(ms + 1e-12)
    g = ms[l > -70]
    if not len(g):
        return -70.0
    rel = -0.691 + 10 * np.log10(np.mean(g)) - 10
    g2 = ms[(l > -70) & (l > rel)]
    return -0.691 + 10 * np.log10(np.mean(g2) + 1e-12)


def true_peak(x):
    up = signal.resample_poly(x, 4, 1, axis=0)
    return 20 * np.log10(np.max(np.abs(up)) + 1e-12)


def limiter(x, ceiling_db):
    c = db(ceiling_db)
    up = signal.resample_poly(x, 4, 1, axis=0)
    pk = np.max(np.abs(up), axis=1)
    g = np.minimum(1.0, c / np.maximum(pk, 1e-9))
    # smooth gain (fast attack via min filter, 60 ms release)
    from scipy.ndimage import minimum_filter1d
    g = minimum_filter1d(g, size=int(0.004 * SR * 4))
    a = math.exp(-1.0 / (0.06 * SR * 4))
    gs = np.empty_like(g)
    acc = 1.0
    for i, v in enumerate(g):
        acc = v if v < acc else a * acc + (1 - a) * v
        gs[i] = acc
    out = up * gs[:, None]
    return signal.resample_poly(out, 1, 4, axis=0)[: len(x)]


def place(buf, x, t, pan=0.0, gain=1.0):
    i = int(round(t * SR))
    if i >= len(buf) or i + len(x) <= 0:
        return
    a, b = max(0, i), min(len(buf), i + len(x))
    seg = x[a - i: b - i] * gain
    l = math.cos((pan + 1) * math.pi / 4)
    r = math.sin((pan + 1) * math.pi / 4)
    buf[a:b, 0] += seg * l
    buf[a:b, 1] += seg * r


def pan_for(e, seg_info):
    cam = seg_info.get("cam_mid")
    p = e.get("pos")
    if p is None:
        from anim.takt import build_line
        L = build_line()
        sid = e.get("station") or seg_info.get("station")
        if sid in L.by_id:
            p = [L[sid].xc, 0.0, 0.95]
    if not cam or p is None:
        return 0.0
    C = np.array(cam["matrix"])
    rel = np.linalg.inv(C) @ np.r_[p, 1.0]
    if rel[2] >= 0:
        return 0.0
    hf = math.atan(18.0 / cam["lens"])
    return float(np.clip((rel[0] / -rel[2]) / math.tan(hf), -1, 1))


SOUND = {
    "vacuum_on": lambda e, k: Y.hiss(0.09, 3000, 11000, 0.004, 0.05, seed=k) * 0.5,
    "vacuum_off": lambda e, k: Y.hiss(0.07, 2000, 9000, 0.002, 0.04, seed=k) * 0.7,
    "click": lambda e, k: Y.click(e.get("force_n", 8.0), seed=k) * 1.3,
    "screw_start": lambda e, k: Y.whir(S()["motion"]["screw"]["rundown_s"], S()["motion"]["screw"]["rpm"], seed=k) * 0.7,
    "torque_off": lambda e, k: Y.tick(k, 1800, 0.002) * 1.2,
    "dispense_start": lambda e, k: Y.hiss(2.9, 800, 5000, 0.05, 0.05, seed=k) * 0.25,
    "squeegee_start": lambda e, k: Y.hiss(1.6, 150, 1800, 0.08, 0.15, seed=k) * 0.8,
    "separation": lambda e, k: Y.hiss(1.0, 100, 900, 0.2, 0.3, seed=k) * 0.25,
    "strobe": lambda e, k: Y.tick(k, 6000, 0.0006) * 0.15,
    "drawer_open": lambda e, k: Y.slide(0.35, seed=k) * 0.8,
    "drawer_close": lambda e, k: Y.slide(0.35, seed=k) * 0.8,
    "lid_close": lambda e, k: Y.thunk(k, 110, 0.15) * 0.8,
    "air_fill": lambda e, k: Y.hiss(1.2, 400, 6000, 0.05, 0.6, seed=k) * 0.35,
    "door_close": lambda e, k: Y.hiss(0.25, 500, 5000, 0.01, 0.1, seed=k) * 0.4,
    "door_slam": lambda e, k: Y.thunk(k, 85, 0.25) * 1.1,
    "press_down": lambda e, k: Y.hiss(0.35, 400, 5000, 0.01, 0.15, seed=k) * 0.4,
    "press_hold": lambda e, k: Y.thunk(k, 70, 0.2) * 0.7,
    "press_release": lambda e, k: Y.hiss(0.4, 600, 8000, 0.005, 0.25, seed=k) * 0.5,
    "phone_exit": lambda e, k: Y.thunk(k, 160, 0.1) * 0.5,
    "settle": lambda e, k: Y.tick(k, 900, 0.004) * 0.15,
    "spi_scan": lambda e, k: Y.hiss(1.6, 3000, 9000, 0.1, 0.2, seed=k) * 0.15,
    "chart_move": lambda e, k: Y.whir(0.4, 300, seed=k) * 0.3,
    "pattern": lambda e, k: Y.beep(2600, 0.04) * 0.25,
    "liquidus": lambda e, k: Y.drone(0.8, 48, seed=k) * 0.3,
    "board_enter": lambda e, k: Y.hiss(1.2, 200, 1500, 0.3, 0.4, seed=k) * 0.25,
}


def build_mix(profile):
    sp = S()
    au = sp["audio"]
    ev, tl, total = film_events(profile)
    total += sp["film"]["end_card_s"]
    n = int(math.ceil(total * SR))
    buf = np.zeros((n, 2))
    # beds per segment (short crossfades at cuts)
    for s in tl:
        dur = s["dur"] + 0.06
        a = int(s["start"] * SR)
        bed = Y.hvac(dur, tuple(au["hvac_hum_hz"]), seed=s["shot"]) * db(au["hvac_level_db"]) * 6
        if s["shot"] not in (1, 9):
            bed += Y.rumble(dur, seed=s["shot"] + 50) * db(au["conveyor_level_db"]) * 4
        if s["slowmo"] > 1:
            bed = Y.lowpass(bed, 900) * 0.8 + Y.drone(dur, 41.2, seed=s["shot"]) * 0.05
        f = np.ones(len(bed))
        k = int(0.03 * SR)
        f[:k] = np.linspace(0, 1, k)
        f[-k:] = np.linspace(1, 0, k)
        bed *= f
        b = min(n, a + len(bed))
        buf[a:b, 0] += bed[: b - a]
        buf[a:b, 1] += bed[: b - a] * 0.97
        # robot servo whine following the joint speed of the shot's robot (if exported)
        spd = s["info"].get("servo")
        if spd:
            pitch = au["slowmo_pitch_factor"] if s["slowmo"] > 1 else 1.0
            sv = Y.servo(np.array(spd), s["fps"], au["servo_base_hz"], seed=s["shot"], pitch=pitch) * db(au["servo_level_db"]) * 3
            place(buf, sv, s["start"], 0.0)
        # placement chatter at real speed (pitched down in slow motion)
        pl = [e for e in s["events"] if e["type"].startswith("nozzle_")]
        if pl and s["info"].get("t0") is not None:
            ts = [(e["t"] - s["info"]["t0"]) * s["slowmo"] for e in pl]
            ts = [t for t in ts if 0 <= t < s["dur"]]
            pitch = au["slowmo_pitch_factor"] if s["slowmo"] > 1 else 1.0
            ch = Y.chatter(ts, s["dur"], seed=s["shot"], pitch=pitch) * 0.35
            place(buf, ch, s["start"], 0.0)
    # sustained process sounds for cuts where a continuous process runs through the whole cut
    LOOPS = {"adhesive": lambda d: Y.hiss(d, 800, 5000, 0.05, 0.08, seed=21) * 0.22,
             "reflow_t": lambda d: Y.lowpass(Y.pink(int(d * SR), 22), 700) * 0.35,
             "aging": lambda d: Y.hvac(d, (100, 200, 300), seed=23) * 0.25,
             "spi_t": lambda d: Y.hiss(d, 3000, 9000, 0.1, 0.1, seed=24) * 0.10,
             "aoi_t": lambda d: Y.hiss(d, 2000, 6000, 0.1, 0.1, seed=25) * 0.06}
    for s in tl:
        sid = s["info"].get("station")
        if sid in LOOPS:
            x = LOOPS[sid](s["dur"])
            if s["slowmo"] > 1:
                x = Y.lowpass(x, 1500) * 0.8
            place(buf, x, s["start"], pan_for({"station": sid}, s["info"]), 1.0)
    placed = []
    for k, e in enumerate(ev):
        fn = SOUND.get(e["type"])
        if fn is None:
            continue
        x = fn(e, k)
        if e["slowmo"] > 1:
            x = Y.stretch(x, 1.0 / au["slowmo_pitch_factor"])
        seg = next(s for s in tl if s["tag"] == e["seg"])
        place(buf, x, e["film_t"], pan_for(e, seg["info"]), 1.0)
        placed.append({"type": e["type"], "film_t": e["film_t"], "frame": e["frame"], "fps": e["fps"], "seg": e["seg"],
                       "sample": int(round(e["film_t"] * SR))})
    # loudness normalisation + true-peak limiting
    raw = buf.copy()
    gain = au["target_lufs"] - lufs(raw)
    for _ in range(4):                      # normalise -> limit, iterate until on target
        buf = limiter(raw * db(gain), au["true_peak_dbfs"] - 0.3)
        L2 = lufs(buf)
        if abs(L2 - au["target_lufs"]) < 0.15:
            break
        gain += au["target_lufs"] - L2
    tp = true_peak(buf)
    os.makedirs(os.path.join(ROOT, "out", "audio"), exist_ok=True)
    wav = os.path.join(ROOT, "out", "audio", f"film_{profile}.wav")
    wavfile.write(wav, SR, buf.astype(np.float32))
    rep = {"lufs": L2, "true_peak_dbtp": tp, "duration_s": total, "events_placed": len(placed), "placed": placed}
    json.dump(rep, open(os.path.join(ROOT, "out", "audio", f"mix_{profile}.json"), "w"), indent=0)
    print(f"mix: {wav}  {L2:.2f} LUFS  true peak {tp:.2f} dBTP  events {len(placed)}")
    return rep


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="review")
    a = ap.parse_args()
    build_mix(a.profile)
