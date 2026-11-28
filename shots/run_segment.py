"""Build one segment's scene, save it as .blend and write its event log + metadata.

tools/blender/blender -b -P shots/run_segment.py -- --shot 6 --seg a --profile review
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import bpy  # noqa: E402

from shots.common import run_shot_module, seg_fps, seg_frames, segments  # noqa: E402


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--shot", type=int, required=True)
    ap.add_argument("--seg", required=True)
    ap.add_argument("--profile", default="review")
    ap.add_argument("--out", default=os.path.join(ROOT, "cache", "blend"))
    a = ap.parse_args(argv)
    seg = next(s for s in segments(a.shot) if s["name"] == a.seg)
    mod = run_shot_module(a.shot)
    info = mod.build(seg, a.profile)
    sc = bpy.context.scene
    info.update(shot=a.shot, seg=a.seg, profile=a.profile, fps=seg_fps(seg, a.profile), frames=seg_frames(seg, a.profile),
                slowmo=seg.get("slowmo", 1), dur=seg["dur"])
    # camera at mid-segment (for panning sounds by screen position)
    mid = (sc.frame_start + sc.frame_end) // 2
    sc.frame_set(mid)
    cam = sc.camera
    info["cam_mid"] = {"matrix": [list(r) for r in cam.matrix_world], "lens": cam.data.lens}
    sc.frame_set(sc.frame_start)
    os.makedirs(a.out, exist_ok=True)
    tag = f"s{a.shot:02d}{a.seg}_{a.profile}"
    ev = info.pop("events", [])
    meta_dir = os.path.join(ROOT, "out", "segments")
    os.makedirs(meta_dir, exist_ok=True)
    with open(os.path.join(meta_dir, f"{tag}.json"), "w") as f:
        json.dump({"info": info, "events": ev}, f, indent=0, default=float)
    path = os.path.join(a.out, f"{tag}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=False)
    print("SAVED", path, "events", len(ev))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
