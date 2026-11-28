"""Procedural machine sounds (numpy / scipy). All generators are deterministic."""
import numpy as np
from scipy import signal

SR = 48000


def _rng(seed):
    return np.random.default_rng(seed)


def env(n, a=0.002, r=0.05, sr=SR):
    t = np.arange(n) / sr
    e = np.minimum(1.0, t / max(a, 1e-6)) * np.exp(-t / max(r, 1e-6))
    return e


def band(x, lo, hi, sr=SR, order=4):
    sos = signal.butter(order, [lo, hi], btype="band", fs=sr, output="sos")
    return signal.sosfilt(sos, x)


def lowpass(x, f, sr=SR, order=4):
    sos = signal.butter(order, f, btype="low", fs=sr, output="sos")
    return signal.sosfilt(sos, x)


def highpass(x, f, sr=SR, order=2):
    sos = signal.butter(order, f, btype="high", fs=sr, output="sos")
    return signal.sosfilt(sos, x)


def pink(n, seed=0):
    w = _rng(seed).standard_normal(n)
    b = [0.049922035, -0.095993537, 0.050612699, -0.004408786]
    a = [1, -2.494956002, 2.017265875, -0.522189400]
    return signal.lfilter(b, a, w)


def hvac(dur, hum_hz=(50, 100, 150), seed=1):
    n = int(dur * SR)
    t = np.arange(n) / SR
    air = lowpass(pink(n, seed), 1800) * 0.6 + band(pink(n, seed + 1), 200, 4000) * 0.15
    mod = 1 + 0.08 * np.sin(2 * np.pi * 0.13 * t + 1.0)
    hum = sum(np.sin(2 * np.pi * f * t + i) * (0.25 / (i + 1)) for i, f in enumerate(hum_hz))
    return (air * mod + hum * 0.6) / 3.0


def rumble(dur, seed=2):
    n = int(dur * SR)
    t = np.arange(n) / SR
    r = lowpass(np.cumsum(_rng(seed).standard_normal(n)), 120)
    r = r / (np.max(np.abs(r)) + 1e-9)
    belt = band(pink(n, seed + 3), 300, 1200) * 0.2 * (1 + 0.3 * np.sin(2 * np.pi * 3.1 * t))
    return r * 0.8 + belt


def servo(speed, fps, base_hz=520.0, seed=3, pitch=1.0):
    """speed: per-frame normalised joint speed (0..1). Pitch and level follow it."""
    dur = len(speed) / fps
    n = int(dur * SR)
    t = np.arange(n) / SR
    sp = np.interp(t, np.arange(len(speed)) / fps, speed)
    sp = lowpass(sp, 30, order=2)
    f = base_hz * pitch * (0.55 + 0.9 * np.clip(sp, 0, 1.5))
    ph = 2 * np.pi * np.cumsum(f) / SR
    tone = np.sin(ph) * 0.5 + np.sin(2 * ph) * 0.25 + np.sin(3.01 * ph) * 0.12
    hiss = band(_rng(seed).standard_normal(n), 2000, 9000) * 0.08
    amp = np.clip(sp, 0, 1.2) ** 1.2
    return (tone + hiss) * amp


def hiss(dur, lo=2500, hi=11000, attack=0.01, release=0.12, seed=4):
    n = int(dur * SR)
    x = band(_rng(seed).standard_normal(n), lo, hi)
    e = np.minimum(1, np.arange(n) / (attack * SR)) * np.minimum(1, (n - np.arange(n)) / (release * SR))
    return x * e * 0.5


def click(force=8.0, seed=5):
    n = int(0.03 * SR)
    t = np.arange(n) / SR
    x = _rng(seed).standard_normal(n) * np.exp(-t / 0.0007)
    ring = np.sin(2 * np.pi * 4200 * t) * np.exp(-t / 0.004) * 0.6 + np.sin(2 * np.pi * 7300 * t) * np.exp(-t / 0.002) * 0.3
    return (highpass(x, 1500) + ring) * (force / 10.0)


def tick(seed=6, hz=3000, dec=0.0015):
    n = int(0.012 * SR)
    t = np.arange(n) / SR
    return (highpass(_rng(seed).standard_normal(n), 2000) * np.exp(-t / dec) + np.sin(2 * np.pi * hz * t) * np.exp(-t / 0.003)) * 0.5


def thunk(seed=7, f0=90, dur=0.18):
    n = int(dur * SR)
    t = np.arange(n) / SR
    body = np.sin(2 * np.pi * f0 * t * (1 - 0.3 * t / dur)) * np.exp(-t / 0.05)
    nz = lowpass(_rng(seed).standard_normal(n), 2500) * np.exp(-t / 0.01) * 0.4
    return body + nz


def whir(dur, rpm=600, seed=8):
    n = int(dur * SR)
    t = np.arange(n) / SR
    motor = 380 + 60 * np.minimum(1, t / 0.05)
    ph = 2 * np.pi * np.cumsum(motor) / SR
    x = np.sin(ph) * 0.4 + np.sin(2 * ph) * 0.3 + np.sin(5 * ph) * 0.1
    x += band(_rng(seed).standard_normal(n), 1500, 6000) * 0.15
    rot = 1 + 0.25 * np.sin(2 * np.pi * rpm / 60 * t)
    e = np.minimum(1, t / 0.02) * np.minimum(1, (n - np.arange(n)) / (0.015 * SR))
    return x * rot * e


def beep(f=2800, dur=0.08):
    n = int(dur * SR)
    t = np.arange(n) / SR
    e = np.minimum(1, t / 0.003) * np.minimum(1, (n - np.arange(n)) / (0.004 * SR))
    return np.sin(2 * np.pi * f * t) * e * 0.4


def slide(dur=0.35, seed=9):
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = band(_rng(seed).standard_normal(n), 400, 3000) * np.sin(np.pi * t / dur) ** 2 * 0.4
    end = np.zeros(n)
    th = thunk(seed, 140, 0.08)
    end[-len(th):] += th * 0.5
    return x + end


def chatter(times_s, dur, seed=10, pitch=1.0):
    """Placement-head chatter: one tiny transient per nozzle pick/place."""
    n = int(dur * SR)
    x = np.zeros(n)
    r = _rng(seed)
    for ts in times_s:
        i = int(ts * SR)
        tk = tick(int(r.integers(1e6)), hz=2400 * pitch * r.uniform(0.9, 1.1), dec=0.0012 / pitch)
        j = min(n, i + len(tk))
        if 0 <= i < n:
            x[i:j] += tk[: j - i] * r.uniform(0.5, 1.0)
    return x


def drone(dur, f=55.0, seed=11):
    """Low cinematic swell for slow-motion segments."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * f * t) * 0.5 + np.sin(2 * np.pi * f * 1.5 * t) * 0.2 + lowpass(pink(n, seed), 300) * 0.4
    e = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 0.7
    return x * e


def stretch(x, factor):
    """Slow down by `factor` (pitch drops with it, like a varispeed tape)."""
    if factor == 1:
        return x
    n = int(len(x) * factor)
    return signal.resample(x, n)
