"""Build all review segments and render each mid-frame small -> review/contact_sheet.png."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from anim.spec import S  # noqa: E402

BL = os.path.join(ROOT, "tools", "blender", "blender")
PY = os.path.join(ROOT, "tools", "blender", "venv", "bin", "python")


def main(res="480x270", frac=0.5, only=None, out_name="contact_sheet.png"):
    tags = []
    for sh in S()["shots"]:
        for sg in sh["segments"]:
            tag = f"s{sh['id']:02d}{sg['name']}"
            if only and tag not in only:
                continue
            p = subprocess.run([BL, "-b", "-P", os.path.join(ROOT, "shots", "run_segment.py"), "--", "--shot", str(sh["id"]), "--seg",
                                sg["name"], "--profile", "review"], capture_output=True, text=True)
            if "SAVED" not in p.stdout:
                print("BUILD FAILED", tag, p.stdout[-1500:], p.stderr[-1500:], flush=True)
                continue
            meta = json.load(open(os.path.join(ROOT, "out", "segments", f"{tag}_review.json")))["info"]
            f = max(1, int(meta["frames"] * frac))
            od = os.path.join(ROOT, "cache", "sheet", tag)
            os.makedirs(od, exist_ok=True)
            for x in os.listdir(od):
                os.remove(os.path.join(od, x))
            subprocess.run([BL, "-b", os.path.join(ROOT, "cache", "blend", f"{tag}_review.blend"), "-P",
                            os.path.join(ROOT, "render", "render.py"), "--", "--start", str(f), "--end", str(f), "--out", od,
                            "--threads", "4", "--res", res], capture_output=True)
            src = os.path.join(od, f"f_{f:04d}.png")
            if os.path.exists(src):
                lab = os.path.join(od, "lab.png")
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-vf",
                                f"drawtext=fontfile=/usr/share/fonts/opentype/inter/Inter-SemiBold.otf:text='{tag}':fontcolor=yellow:fontsize=18:x=6:y=6",
                                "-pix_fmt", "rgb24", lab], check=True)
                tags.append(lab)
                print("ok", tag, flush=True)
    cols = 4
    while len(tags) % cols:
        tags.append(tags[-1])
    args = ["ffmpeg", "-y", "-loglevel", "error"]
    for t in tags:
        args += ["-i", t]
    rows = len(tags) // cols
    fg = ";".join(f"{''.join(f'[{r * cols + c}]' for c in range(cols))}hstack=inputs={cols}[r{r}]" for r in range(rows))
    fg += ";" + "".join(f"[r{r}]" for r in range(rows)) + f"vstack=inputs={rows}"
    args += ["-filter_complex", fg, os.path.join(ROOT, "review", out_name)]
    subprocess.run(args, check=True)


if __name__ == "__main__":
    only = set(sys.argv[1].split(",")) if len(sys.argv) > 1 and sys.argv[1] else None
    main(only=only)
