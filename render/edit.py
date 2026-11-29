"""Edit + encode with ffmpeg: per-segment previews, and the full film (all segments, HUD,
slow-motion labels, end card, sound mix) encoded once to H.264 MP4.

python render/edit.py --profile review --segments s06a,s06b --preview
python render/edit.py --profile final --film
"""
import argparse
import json
import math
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from anim.spec import S  # noqa: E402
from anim.takt import build_line  # noqa: E402
from audio.events import timeline  # noqa: E402

FONT = "/usr/share/fonts/opentype/inter/Inter-Regular.otf"
FONT_B = "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf"
if not os.path.exists(FONT_B):
    FONT_B = FONT


def _esc(p):
    return p.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def hud_filters(seg, W, H, tmpdir):
    """drawtext chain for one segment: station label, takt-cycle clock, slow-motion label."""
    info = seg["info"]
    sp = S()
    T = sp["takt"]["takt_s"]
    f = []
    sz = max(14, H // 48)
    pad = H // 30
    os.makedirs(tmpdir, exist_ok=True)
    if info.get("label"):
        lab = os.path.join(tmpdir, f"{seg['tag']}_label.txt")
        open(lab, "w").write(info["label"].upper())
        f.append(f"drawtext=fontfile='{_esc(FONT)}':textfile='{_esc(lab)}':fontcolor=white@0.78:fontsize={sz}:x={pad}:y=h-{pad}-th")
    if sp["film"]["hud"] and info.get("t0") is not None and seg["shot"] != 1:
        st = info.get("station")
        L = build_line()
        o = L[st].offset_s if st in L.by_id else 0.0
        ph0 = (info["t0"] - o) % T
        sm = seg["slowmo"]
        clk = os.path.join(tmpdir, f"{seg['tag']}_clock.txt")
        # cycle phase in the anchor station's 6 s takt, from the true simulation time
        open(clk, "w").write(
            "TAKT 6.00 s    CYCLE %{eif:floor(mod(" + f"{ph0:.6f}" + "+t/" + str(sm) + "," + f"{T}" + ")):d}.%{eif:floor(mod((" +
            f"{ph0:.6f}" + "+t/" + str(sm) + ")*100,100)):d:2} s")
        f.append(f"drawtext=fontfile='{_esc(FONT)}':textfile='{_esc(clk)}':expansion=normal:fontcolor=white@0.72:fontsize={sz}:"
                  f"x=w-tw-{pad}:y={pad}")
    if seg["slowmo"] > 1:
        sl = os.path.join(tmpdir, f"{seg['tag']}_slow.txt")
        open(sl, "w").write(f"{seg['slowmo']}× SLOW MOTION")
        f.append(f"drawtext=fontfile='{_esc(FONT_B)}':textfile='{_esc(sl)}':fontcolor=white@0.85:fontsize={sz}:x={pad}:y={pad}")
    return f


def end_card(W, H, fps, dur, tmpdir):
    """Black card: large numbers, small labels, gentle fade in/out (drawtext, Inter)."""
    sp = S()
    stats = sp["film"]["stats"]
    big, small = H // 8, H // 36
    f = [f"color=c=black:s={W}x{H}:r={fps}:d={dur}"]
    n = len(stats)
    for i, (num, lab) in enumerate(stats):
        cx = f"(w*{(i + 0.5) / n:.4f})"
        tn = os.path.join(tmpdir, f"end_num{i}.txt")
        tl = os.path.join(tmpdir, f"end_lab{i}.txt")
        open(tn, "w").write(num)
        open(tl, "w").write(lab.upper())
        f.append(f"drawtext=fontfile='{_esc(FONT_B)}':textfile='{_esc(tn)}':fontcolor=white:fontsize={big}:x={cx}-tw/2:y=h*0.42-th")
        f.append(f"drawtext=fontfile='{_esc(FONT)}':textfile='{_esc(tl)}':fontcolor=white@0.7:fontsize={small}:x={cx}-tw/2:y=h*0.42+{small}")
    f.append(f"fade=t=in:st=0:d=0.6,fade=t=out:st={dur - 0.7}:d=0.7")
    return ",".join(f)


def frame_profile(profile):
    return S()["render"]["profiles"][profile].get("render_from", profile)


def seg_input(seg, profile):
    d = os.path.join(ROOT, "frames", frame_profile(profile), seg["tag"])
    n = seg["info"].get("frames") or 0
    have = len(os.listdir(d)) if os.path.isdir(d) else 0
    v1 = os.path.join(ROOT, "frames", frame_profile(profile) + "_v1", seg["tag"])
    if have < n and os.path.isdir(v1) and len(os.listdir(v1)) >= n:
        print("edit: falling back to v1 frames for", seg["tag"], f"({have}/{n} v2 frames)")
        d = v1
    return ["-framerate", str(seg["fps"]), "-start_number", "1", "-i", os.path.join(d, "f_%04d.png")]


def encode_args(profile):
    e = S()["render"]["encode"]
    return ["-c:v", e["codec"], "-preset", e["preset"], "-crf", str(e["crf"]), "-pix_fmt", e["pix_fmt"], "-movflags", "+faststart"]


def preview(profile, tags):
    tl, _ = timeline(frame_profile(profile))
    p = S()["render"]["profiles"][profile]
    W, H = p.get("edit_resolution", p["resolution"])
    out = os.path.join(ROOT, "out", profile)
    os.makedirs(out, exist_ok=True)
    tmp = os.path.join(ROOT, "cache", "edit")
    for seg in tl:
        if seg["tag"] not in tags:
            continue
        vf = ",".join([f"scale={W}:{H}:flags=lanczos"] + hud_filters(seg, W, H, tmp))
        mp4 = os.path.join(out, f"{seg['tag']}.mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error"] + seg_input(seg, profile) + ["-vf", vf] + encode_args(profile) + [mp4],
                       check=True)
        print("preview", mp4)


def film(profile, audio=True, target_mb=None):
    tl, total = timeline(frame_profile(profile))
    sp = S()
    p = sp["render"]["profiles"][profile]
    W, H = p.get("edit_resolution", p["resolution"])
    fps = p["fps"]
    tmp = os.path.join(ROOT, "cache", "edit")
    os.makedirs(tmp, exist_ok=True)
    args = ["ffmpeg", "-y", "-loglevel", "error"]
    chains = []
    k = 0
    for seg in tl:
        args += seg_input(seg, profile)
        hud = hud_filters(seg, W, H, tmp)
        shp = sp["film"].get("sharpen")
        us = f",unsharp={shp['size']}:{shp['size']}:{shp['amount']}" if shp else ""
        db = sp["film"].get("deband")
        gf = f",gradfun=strength={db['strength']}:radius={db['radius']}" if db else ""
        ch = f"[{k}:v]fps={fps}{gf},scale={W}:{H}:flags=lanczos{us},setsar=1" + ("," + ",".join(hud) if hud else "") + f",format=yuv420p[v{k}]"
        chains.append(ch)
        k += 1
    ec = sp["film"]["end_card_s"]
    chains.append(end_card(W, H, fps, ec, tmp) + f",format=yuv420p[v{k}]")
    n_v = k + 1
    concat = "".join(f"[v{i}]" for i in range(n_v)) + f"concat=n={n_v}:v=1:a=0[vout]"
    fg = ";".join(chains + [concat])
    script = os.path.join(tmp, f"film_{profile}.fg")
    open(script, "w").write(fg)
    wav = os.path.join(ROOT, "out", "audio", f"film_{frame_profile(profile)}.wav")
    snd = audio and os.path.exists(wav)
    if snd:
        args += ["-i", wav]                        # every input before the filter graph and the output maps
    args += ["-filter_complex_script", script, "-map", "[vout]"]
    if snd:
        args += ["-map", f"{k}:a", "-c:a", "aac", "-b:a", f"{sp['render']['encode']['audio_bitrate_k']}k", "-shortest"]
    out = os.path.join(ROOT, "out", profile)
    os.makedirs(out, exist_ok=True)
    mp4 = os.path.join(out, f"dark_factory_{profile}.mp4")
    if target_mb:
        # size-targeted two-pass H.264 (GitHub's 100 MB file limit; LFS/Releases unavailable here)
        dur = total + sp["film"]["end_card_s"]
        abr = sp["render"]["encode"]["audio_bitrate_k"]
        vk = int(target_mb * 8000 / dur - abr)
        e = sp["render"]["encode"]
        base = ["-c:v", e["codec"], "-preset", e["preset"], "-b:v", f"{vk}k", "-maxrate", f"{int(vk * 1.5)}k", "-bufsize", f"{vk * 2}k",
                "-pix_fmt", e["pix_fmt"], "-r", str(fps)]
        logp = os.path.join(tmp, "x264pass")
        p1 = [a for a in args if a not in ()]
        # pass 1: video only
        cut = p1.index("-filter_complex_script")
        p1v = p1[:cut + 4]
        subprocess.run(p1v + base + ["-pass", "1", "-passlogfile", logp, "-an", "-f", "null", "/dev/null"], check=True)
        subprocess.run(args + base + ["-pass", "2", "-passlogfile", logp, "-movflags", "+faststart", mp4], check=True)
    else:
        args += encode_args(profile) + ["-r", str(fps), mp4]
        subprocess.run(args, check=True)
    print("film", mp4, f"{os.path.getsize(mp4) / 1e6:.1f} MB")
    return mp4


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="review")
    ap.add_argument("--segments", default="")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--film", action="store_true")
    ap.add_argument("--no-audio", action="store_true")
    ap.add_argument("--target-mb", type=float, default=0)
    a = ap.parse_args()
    if a.preview:
        preview(a.profile, set(a.segments.split(",")))
    if a.film:
        film(a.profile, audio=not a.no_audio, target_mb=a.target_mb or None)
