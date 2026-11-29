"""Parallel chunked rendering of segments.

Splits each segment's frames into N chunks (default 20) and renders each chunk in its own
headless Blender process; jobs run concurrently with threads per process so that
jobs x threads ~= available cores (memory permitting). Resumable (skips existing frames),
logs progress, can render one segment or a frame range, and supports a multi-container
split with --worker k --workers W (each container renders chunks k, k+W, ...).

python render/parallel.py --profile review --segments s06a,s06b [--chunks 20] [--jobs 4]
       [--frames 10-40] [--worker 0 --workers 1]
"""
import argparse
import concurrent.futures as cf
import glob
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLENDER = os.path.join(ROOT, "tools", "blender", "blender")
LOG = os.path.join(ROOT, "out", "render_progress.log")


def log(msg):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def mem_gb():
    with open("/proc/meminfo") as f:
        for l in f:
            if l.startswith("MemAvailable"):
                return int(l.split()[1]) / 1e6
    return 8.0


def seg_meta(tag, profile):
    with open(os.path.join(ROOT, "out", "segments", f"{tag}_{profile}.json")) as f:
        return json.load(f)["info"]


def chunks(frames, n):
    if not frames:
        return []
    k = max(1, min(n, len(frames)))
    q, r = divmod(len(frames), k)              # exactly k near-equal chunks
    out, i = [], 0
    for j in range(k):
        m = q + (1 if j < r else 0)
        out.append(frames[i:i + m])
        i += m
    return out


def render_chunk(blend, out, fr, threads, samples=0, res="", profile=""):
    cmd = [BLENDER, "-b", blend, "-P", os.path.join(ROOT, "render", "render.py"), "--", "--start", str(fr[0]), "--end", str(fr[-1]),
           "--out", out, "--threads", str(threads)]
    if profile:
        cmd += ["--profile", profile]
    if samples:
        cmd += ["--samples", str(samples)]
    if res:
        cmd += ["--res", res]
    t = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        return fr, False, p.stderr[-2000:], time.time() - t
    return fr, True, "", time.time() - t


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="review")
    ap.add_argument("--segments", required=True, help="comma list of segment tags, e.g. s06a,s06b")
    ap.add_argument("--chunks", type=int, default=20)
    ap.add_argument("--jobs", type=int, default=0)
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--frames", default="")
    ap.add_argument("--samples", type=int, default=0)
    ap.add_argument("--res", default="")
    ap.add_argument("--worker", type=int, default=0)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--mem-per-job-gb", type=float, default=3.0)
    a = ap.parse_args(argv)
    cores = os.cpu_count() or 4
    jobs = a.jobs or max(1, min(a.chunks, cores, int(mem_gb() // a.mem_per_job_gb)))
    threads = a.threads or max(1, cores // jobs)
    log(f"parallel: profile={a.profile} cores={cores} jobs={jobs} threads/job={threads} chunks={a.chunks} "
        f"worker={a.worker}/{a.workers}")
    for tag in a.segments.split(","):
        meta = seg_meta(tag, a.profile)
        blend = os.path.join(ROOT, "cache", "blend", f"{tag}_{a.profile}.blend")
        out = os.path.join(ROOT, "frames", a.profile, tag)
        os.makedirs(out, exist_ok=True)
        for f in glob.glob(os.path.join(out, "*.png")):
            if os.path.getsize(f) == 0:
                os.remove(f)                       # partial frame from an interrupted run
        frames = list(range(1, meta["frames"] + 1))
        if a.frames:
            lo, hi = map(int, a.frames.split("-"))
            frames = [f for f in frames if lo <= f <= hi]
        todo = [f for f in frames if not os.path.exists(os.path.join(out, f"f_{f:04d}.png"))]
        # each chunk reloads the scene (~40 s): keep chunks >= 8 frames, at least one per job, and a whole multiple of
        # the job count so no chunk is left running alone on one core while the others sit idle
        per = max(1, min(a.chunks // jobs, round(len(todo) / (8 * jobs))))
        n_ck = min(len(todo), jobs * per)
        cks = chunks(todo, n_ck)
        cks = [c for i, c in enumerate(cks) if i % a.workers == a.worker]
        if not cks:
            log(f"{tag}: nothing to do ({len(frames)} frames present)")
            continue
        log(f"{tag}: {len(todo)} frames to render in {len(cks)} chunks")
        t0 = time.time()
        done = 0
        with cf.ThreadPoolExecutor(max_workers=jobs) as ex:
            futs = [ex.submit(render_chunk, blend, out, ck, threads, a.samples, a.res, a.profile) for ck in cks]
            for fu in cf.as_completed(futs):
                fr, ok, err, dt = fu.result()
                done += len(fr)
                if ok:
                    log(f"{tag}: chunk {fr[0]}-{fr[-1]} done in {dt:.0f}s ({dt / len(fr):.1f} s/frame), {done}/{len(todo)}")
                else:
                    log(f"{tag}: chunk {fr[0]}-{fr[-1]} FAILED: {err}")
        el = time.time() - t0
        log(f"{tag}: finished {len(todo)} frames in {el:.0f}s ({el / max(1, len(todo)):.2f} s/frame wall)")


if __name__ == "__main__":
    main()
