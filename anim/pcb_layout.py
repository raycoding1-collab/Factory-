"""Deterministic board layout (numpy only): components, pads, placement-module split.
Shared by build/pcb.py (geometry) and anim/stations/smt.py (placement motion)."""
import functools
import math

import numpy as np

from anim.spec import S


def rng(*key):
    import hashlib
    h = hashlib.sha1(("%d|" % S()["meta"]["seed"] + "|".join(map(str, key))).encode()).digest()
    return np.random.default_rng(int.from_bytes(h[:8], "little"))


def board_outline(which):
    """Return (w, l, cutout(x0,y0,x1,y1) or None) in mm, board-centred coordinates."""
    lay = S()["phone"]["internal_layout_mm"]
    if which == "main":
        w, l = lay["mainboard"]
        cw, cl = lay["camera_cutout"]
        return w, l, (-w / 2, l / 2 - cl, -w / 2 + cw, l / 2)
    w, l = lay["subboard"]
    return w, l, None


def _inside(x, y, w, l, cut, margin):
    if abs(x) > w / 2 - margin or abs(y) > l / 2 - margin:
        return False
    if cut and cut[0] - margin <= x <= cut[2] + margin and cut[1] - margin <= y <= cut[3] + margin:
        return False
    return True


@functools.lru_cache(maxsize=None)
def _generate(which, side):
    """Deterministic component list for one board side.

    Returns dict of arrays (positions in metres, board-centred, z=0 at the copper surface):
      kind ('chip_cap'|'chip_res'|'ic'), size (L,W,H), pos (x,y), rot (rad), code, module (placement module)
    plus pads/paste lists.
    """
    sp = S()
    pcb = sp["pcb"]
    w, l, cut = board_outline(which)
    r = rng("pcb", which, side)
    comps_total = pcb["components"][side]
    share = pcb["share_mainboard"] if which == "main" else 1 - pcb["share_mainboard"]
    n_target = int(round(comps_total * share))
    g = pcb["grid_mm"]
    nx, ny = int(w / g) + 1, int(l / g) + 1
    occ = np.zeros((nx, ny), dtype=bool)

    def mark(x, y, a, b, keep):
        i0 = max(0, int((x - a / 2 - keep + w / 2) / g))
        i1 = min(nx, int((x + a / 2 + keep + w / 2) / g) + 1)
        j0 = max(0, int((y - b / 2 - keep + l / 2) / g))
        j1 = min(ny, int((y + b / 2 + keep + l / 2) / g) + 1)
        if occ[i0:i1, j0:j1].any():
            return False
        occ[i0:i1, j0:j1] = True
        return True

    out = []
    key = {"main": {"top": "ics_main_top", "bottom": "ics_main_bottom"}, "sub": {"top": "ics_sub_top"}}
    ics = pcb.get(key[which].get(side, ""), []) if side in key[which] else []
    centres = []
    for name, iw, il, ih, x, y in ics:
        mark(x, y, iw, il, 0.3)
        out.append(dict(kind="ic", name=name, size=(il / 1000, iw / 1000, ih / 1000), pos=(x / 1000, y / 1000), rot=0.0, code="ic"))
        centres.append((x, y, max(iw, il)))
    btbs = pcb["btb_main_top"] if (which == "main" and side == "top") else []
    bt = sp["phone"]["btb"]["receptacle_mm"]
    for name, x, y, rd in btbs:
        a, b = (bt[0], bt[1]) if rd == 0 else (bt[1], bt[0])
        mark(x, y, a, b, 0.3)
        out.append(dict(kind="btb", name=name, size=(bt[0] / 1000, bt[1] / 1000, bt[2] / 1000), pos=(x / 1000, y / 1000),
                        rot=math.radians(rd), code="btb"))
        centres.append((x, y, 6.0))
    if not centres:
        centres = [(0.0, 0.0, 10.0)]
    n_ic = sum(1 for o in out if o["kind"] in ("ic", "btb"))
    n_pass = max(0, n_target - n_ic)
    mix = pcb["mix"]
    codes = [c for c in ("0201", "0402", "0603", "1005")]
    probs = np.array([mix[c] for c in codes])
    probs = probs / probs.sum()
    ext = pcb["pad_extension"]
    keep = pcb["keepout_mm"]
    sig = pcb["cluster_sigma_mm"]
    tries = 0
    placed = 0
    while placed < n_pass and tries < n_pass * 60:
        tries += 1
        cx, cy, cs = centres[r.integers(len(centres))]
        ang = r.uniform(0, 2 * math.pi)
        rad = cs / 2 + abs(r.normal(0, sig)) + 0.5
        x = cx + rad * math.cos(ang)
        y = cy + rad * math.sin(ang)
        code = codes[r.choice(len(codes), p=probs)]
        L_, W_, H_ = pcb["sizes_mm"][code]
        rot90 = r.random() < 0.5
        a, b = (L_ * ext[0], W_ * ext[1]) if not rot90 else (W_ * ext[1], L_ * ext[0])
        if not _inside(x, y, w, l, cut, max(a, b) / 2 + 0.3):
            continue
        # snap to a placement grid (real CAD) before jitter
        x = round(x / 0.05) * 0.05
        y = round(y / 0.05) * 0.05
        if not mark(x, y, a, b, keep):
            continue
        kind = "chip_cap" if r.random() < 0.62 else "chip_res"
        out.append(dict(kind=kind, size=(L_ / 1000, W_ / 1000, H_ / 1000), pos=(x / 1000, y / 1000),
                        rot=(math.pi / 2 if rot90 else 0.0), code=code))
        placed += 1
    # placement modules: small chips on early (fast) modules, ICs/BTBs on the last ones
    from anim.takt import placement_modules
    nm = placement_modules()[side]
    order = sorted(range(len(out)), key=lambda i: (out[i]["kind"] in ("ic", "btb"), out[i]["size"][0], i))
    per = math.ceil(len(out) / nm)
    for rank, i in enumerate(order):
        out[i]["module"] = min(nm - 1, rank // per)
        out[i]["seq"] = rank % per
    return out


def _pads_for(c):
    """Pad rectangles (x, y, a, b) in metres for one component (board coords)."""
    pcb = S()["pcb"]
    x, y = c["pos"]
    L_, W_, H_ = c["size"]
    rot = c["rot"]
    pads = []
    if c["kind"] in ("chip_cap", "chip_res"):
        pl = L_ * 0.45
        pw = W_ * pcb["pad_extension"][1]
        off = L_ * 0.5 * 0.85
        for s in (-1, 1):
            dx, dy = s * off * math.cos(rot), s * off * math.sin(rot)
            a, b = (pl, pw) if abs(math.cos(rot)) > 0.5 else (pw, pl)
            pads.append((x + dx, y + dy, a, b))
    elif c["kind"] == "ic" and c.get("name") == "soc":
        p = pcb["soc_ball_pitch_mm"] / 1000
        n = int(c["size"][0] / p) - 1
        for i in range(n):
            for j in range(n):
                pads.append((x + (i - (n - 1) / 2) * p, y + (j - (n - 1) / 2) * p, p * 0.55, p * 0.55))
    elif c["kind"] == "ic":
        # QFN-style perimeter pads
        p = 0.0004
        for side_ in range(4):
            n = max(3, int(c["size"][0] / p) - 2)
            for i in range(n):
                t = (i - (n - 1) / 2) * p
                hx, hy = c["size"][0] / 2, c["size"][1] / 2
                if side_ == 0:
                    pads.append((x + t, y - hy + 0.0002, 0.0002, 0.0005))
                elif side_ == 1:
                    pads.append((x + t, y + hy - 0.0002, 0.0002, 0.0005))
                elif side_ == 2:
                    pads.append((x - hx + 0.0002, y + t * c["size"][1] / c["size"][0], 0.0005, 0.0002))
                else:
                    pads.append((x + hx - 0.0002, y + t * c["size"][1] / c["size"][0], 0.0005, 0.0002))
    elif c["kind"] == "btb":
        pitch = S()["phone"]["btb"]["pitch_mm"] / 1000
        n = S()["phone"]["btb"]["pins"] // 2
        for row in (-1, 1):
            for i in range(n):
                t = (i - (n - 1) / 2) * pitch
                if abs(rot) < 0.1:
                    pads.append((x + t, y + row * c["size"][1] * 0.45, pitch * 0.5, 0.0004))
                else:
                    pads.append((x + row * c["size"][1] * 0.45, y + t, 0.0004, pitch * 0.5))
    return pads




def generate(which="main", side="top"):
    import copy
    return copy.deepcopy(_generate(which, side))


def module_components(side, module):
    """Components a placement module places on one panel: panel coordinates + feeder slot."""
    sp = S()
    pl = sp["pcb"]["panel_layout_mm"]
    fd = sp["smt_detail"]["placement"]
    nfeed = sp["machines"]["placement"]["feeders"] // 2
    pitch = sp["machines"]["placement"]["feeder_pitch_mm"] / 1000
    out = []
    for which in ("main", "sub"):
        if which == "sub" and side == "bottom":
            continue
        ox, oy = pl[which]
        for c in generate(which, side):
            if c["module"] != module:
                continue
            d = dict(c)
            d["board"] = which
            d["panel_xy"] = (c["pos"][0] + ox / 1000, c["pos"][1] + oy / 1000)
            key = f"{c['kind']}_{c['code']}_{c.get('name', '')}"
            slot = int(rng("feeder", key).integers(0, nfeed))
            d["feeder_x"] = (slot - (nfeed - 1) / 2) * pitch
            out.append(d)
    return out
