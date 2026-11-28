"""Shared SMT scene helpers: panels (substrate + pads + paste/components) on the conveyor."""
import math

import bpy
import numpy as np

from anim.pcb_layout import _pads_for, generate
from anim.spec import S
from build import pcb as pcbmod
from build.common import box, coll, empty, gn_points_instancer
from build.materials import M
from shots import bake as B


def panel(name, c, state="bare", appear_paste=None, comp_filter=None, appear_comp=None, parent=None, sides=("top",)):
    """A full panel (mainboard + sub-board + rails). Origin = top copper surface, panel centre.
    state: bare | pasted | placed | reflowed. appear_*: frame arrays aligned with the lists returned."""
    sp = S()
    lay = sp["pcb"]["panel_layout_mm"]
    pw, pl = sp["pcb"]["panel_mm"]
    rail = sp["pcb"]["panel_rail_mm"]
    t = sp["pcb"]["thickness_mm"] / 1000
    root = empty(name, c=c, parent=parent, size=0.01)
    for sy in (-1, 1):
        box(f"{name}_rail{sy}", (pw / 1000, rail / 1000, t), (0, sy * (pl / 2 - rail / 2) / 1000, -t), c, M("soldermask"), origin="bottom",
            parent=root)
    for sx in (-1, 1):
        box(f"{name}_end{sx}", (rail / 1000, (pl - 2 * rail) / 1000, t), (sx * (pw / 2 - rail / 2) / 1000, 0, -t), c, M("soldermask"),
            origin="bottom", parent=root)
    info = {}
    for which in ("main", "sub"):
        ox, oy = lay[which]
        holder = empty(f"{name}_{which}", (ox / 1000, oy / 1000, 0), c=c, parent=root, size=0.005)
        pcbmod.board_substrate(f"{name}_{which}_sub", which, c, parent=holder)
        comps = generate(which, "top")
        if comp_filter is not None:
            sel = [i for i, cp in enumerate(comps) if comp_filter(which, cp)]
        else:
            sel = list(range(len(comps)))
        cl = [comps[i] for i in sel]
        ap = None
        if appear_comp is not None:
            ap = {k: appear_comp(which, cl[k]) for k in range(len(cl))}
        st = state
        objs = pcbmod.populate(f"{name}_{which}_pop", cl if state in ("placed", "reflowed") else comps, c, parent=holder, state=st,
                               appear=ap)
        if state in ("placed", "reflowed"):
            pcbmod.shield_cans(f"{name}_{which}_can", which, "top", c, parent=holder) if state == "reflowed" else None
        info[which] = {"holder": holder, "comps": cl}
    return root, info


def paste_bricks(name, c, parent, appear_fn):
    """Paste bricks (stencil deposits) for the whole top side, each appearing at appear_fn(x, y) frame."""
    sp = S()
    lay = sp["pcb"]["panel_layout_mm"]
    pcb = sp["pcb"]
    from build.common import rng
    r = rng("paste", name)
    lib = pcbmod.library()
    P, SCL, ROT, IDX, APP = [], [], [], [], []
    for which in ("main", "sub"):
        ox, oy = lay[which]
        for cp in generate(which, "top"):
            if cp["kind"] == "ic" and cp.get("name") != "soc":
                continue
            for (x, y, a, b) in _pads_for(cp):
                X, Y = x + ox / 1000, y + oy / 1000
                h = pcb["stencil_thickness_mm"] / 1000 * (1 + r.uniform(-1, 1) * pcb["paste_height_jitter"])
                P.append((X, Y, 0.000018))
                SCL.append((a * pcb["paste_shrink"], b * pcb["paste_shrink"], h))
                ROT.append((0, 0, r.normal(0, 0.01)))
                IDX.append(pcbmod.LIB.index("paste"))
                APP.append(appear_fn(X, Y))
    o = gn_points_instancer(name, np.array(P), lib, c, attrs={"scl": np.array(SCL), "rot": np.array(ROT), "idx": np.array(IDX)},
                            appear_frame=np.array(APP, dtype=float))
    o.parent = parent
    return o
