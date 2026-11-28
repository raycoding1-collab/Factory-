"""Film timeline and event placement: maps each segment's simulation-time events (exported by
anim/ through shots/run_segment.py) to film time and frames."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from anim.spec import S  # noqa: E402


def timeline(profile):
    """Ordered segments with film start time, duration, fps, slowmo and their metadata."""
    profile = S()["render"]["profiles"][profile].get("render_from", profile)
    out = []
    t = 0.0
    for sh in S()["shots"]:
        for seg in sh["segments"]:
            tag = f"s{sh['id']:02d}{seg['name']}"
            path = os.path.join(ROOT, "out", "segments", f"{tag}_{profile}.json")
            meta = json.load(open(path)) if os.path.exists(path) else {"info": {}, "events": []}
            info = meta["info"]
            fps = info.get("fps", S()["render"]["profiles"][profile]["fps"])
            frames = info.get("frames", int(round(seg["dur"] * fps)))
            dur = frames / fps
            out.append({"tag": tag, "shot": sh["id"], "title": sh["title"], "seg": seg, "start": t, "dur": dur, "fps": fps,
                        "frames": frames, "slowmo": seg.get("slowmo", 1), "info": info, "events": meta["events"]})
            t += dur
    return out, t


def film_events(profile):
    """All events with their film time (seconds) and film frame (at the segment's fps)."""
    tl, total = timeline(profile)
    ev = []
    for s in tl:
        t0 = s["info"].get("t0")
        if t0 is None:
            continue
        for e in s["events"]:
            ft = s["start"] + (e["t"] - t0) * s["slowmo"]
            if s["start"] - 1e-9 <= ft < s["start"] + s["dur"]:
                d = dict(e)
                d.update(film_t=ft, seg=s["tag"], slowmo=s["slowmo"], frame=round((ft - s["start"]) * s["fps"]) + 1, fps=s["fps"])
                ev.append(d)
    ev.sort(key=lambda e: e["film_t"])
    return ev, tl, total
