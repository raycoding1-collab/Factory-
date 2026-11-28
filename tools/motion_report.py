"""Export joint position / velocity / acceleration plots for every robot and check them
for limit violations, spikes and discontinuities.  Writes review/m2/plots/*.png and
review/m2/motion_report.md.
"""
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from anim.calibration import _model, scale_for, standard_cycle_program  # noqa: E402
from anim.stations.assembly import hero_stations  # noqa: E402

OUT = os.path.join(ROOT, "review", "m2", "plots")
RATE = 1000.0           # analysis sample rate (Hz); keys are written at render fps


def analyse(name, model, q, dt, accel_limits):
    v = np.gradient(q, dt, axis=0)
    a = np.gradient(v, dt, axis=0)
    j = np.gradient(a, dt, axis=0)
    issues = []
    lim_ok = all(model.within_limits(r) for r in q)
    if not lim_ok:
        issues.append("joint range exceeded")
    vr = np.max(np.abs(v), axis=0) / model.vmax
    if np.any(vr > 1.02):
        issues.append(f"velocity over limit (max {vr.max():.2f}x)")
    ar = np.max(np.abs(a), axis=0) / accel_limits
    if np.any(ar > 1.10):
        issues.append(f"acceleration over limit (max {ar.max():.2f}x)")
    # spikes / discontinuities: a jump in velocity between consecutive samples larger
    # than the acceleration limit allows means a discontinuity
    dv = np.max(np.abs(np.diff(v, axis=0)), axis=0) / (accel_limits * dt)
    if np.any(dv > 1.5):
        issues.append(f"velocity discontinuity ({dv.max():.1f}x a_max*dt)")
    return v, a, j, issues, vr, ar


def plot(name, t, q, v, a, kinds, path):
    fig, ax = plt.subplots(3, 1, figsize=(11, 7.5), sharex=True)
    units = []
    for i, k in enumerate(kinds):
        s = 1.0 if k == "m" else 180 / math.pi
        ax[0].plot(t, q[:, i] * s, lw=1.1, label=f"J{i + 1}")
        ax[1].plot(t, v[:, i] * s, lw=1.1)
        ax[2].plot(t, a[:, i] * s, lw=1.1)
    ax[0].set_ylabel("position\n(deg | m)")
    ax[1].set_ylabel("velocity\n(deg/s | m/s)")
    ax[2].set_ylabel("acceleration\n(deg/s^2 | m/s^2)")
    ax[2].set_xlabel("time in cycle (s)")
    ax[0].legend(ncol=6, fontsize=8, loc="upper right")
    for x in ax:
        x.grid(alpha=0.3)
    fig.suptitle(name)
    fig.tight_layout()
    fig.savefig(path, dpi=90)
    plt.close(fig)


def main():
    os.makedirs(OUT, exist_ok=True)
    rows = []
    jobs = []
    for kind in ("scara", "six_axis"):
        m = _model(kind)
        p = standard_cycle_program(m, scale_for(m))
        jobs.append((f"standard_cycle_{kind}", m, p, 0.0))
    for sid, st in hero_stations().items():
        if hasattr(st, "program"):
            n = 1000
            jobs.append((f"station_{sid}", st.model, st.program(n), 0.0))
    for name, m, p, t0 in jobs:
        dt = 1.0 / RATE
        t = np.arange(0.0, p.duration + dt, dt)
        q = p.sample(t)
        k = scale_for(m)
        amax = m.amax_base * k
        v, a, j, issues, vr, ar = analyse(name, m, q, dt, amax)
        kinds = ["rad", "rad", "m", "rad"] if m.kind == "scara" else ["rad"] * 6
        path = os.path.join(OUT, f"{name}.png")
        plot(f"{name}  (cycle {p.duration:.3f} s)", t, q, v, a, kinds, path)
        rows.append((name, p.duration, vr.max(), ar.max(), "OK" if not issues else "; ".join(issues)))
        print(name, f"{p.duration:.3f}s", "OK" if not issues else issues)
    with open(os.path.join(ROOT, "review", "m2", "motion_report.md"), "w") as f:
        f.write("# Motion report\n\nSampled at 1 kHz from the same programs that are keyed at render fps.\n\n")
        f.write("| Program | Cycle (s) | max v / v_lim | max a / a_lim | Check |\n|---|---|---|---|---|\n")
        for r in rows:
            f.write(f"| {r[0]} | {r[1]:.3f} | {r[2]:.2f} | {r[3]:.2f} | {r[4]} |\n")
        f.write("\nPlots: `review/m2/plots/`.\n")


if __name__ == "__main__":
    main()
