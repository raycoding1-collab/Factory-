"""Assemble the full 310 m line from the takt layout (stations + conveyors), at a given
level of detail, and the 10 neighbouring lines as LOD instances."""
import math

import bpy

from anim.takt import build_line
from build import cell as cellmod
from build.common import S, box, coll, cyl, empty, instance_of, library_collection, text
from build.conveyor import board_conveyor, pallet_conveyor
from build.materials import M, emit

SMT_STAGES = {1, 2}


def station_detail(st, detail):
    """detail may be a string or a callable(station) -> string."""
    return detail(st) if callable(detail) else detail


def build_station_generic(st, c, detail, label=True):
    """Fallback builder: enclosure of the right size (machines get specialised builders
    in the shot scripts where they are seen up close)."""
    root = empty(f"ST_{st.id}", (st.xc, 0, 0), c=c, size=0.2)
    lbl = f"{st.stage}.{st.index:03d}  {st.name}" if label else None
    k = st.kind
    if k == "buffer":
        sub = (board_conveyor if st.stage in SMT_STAGES else pallet_conveyor)(f"{st.id}_conv", -st.L / 2, st.L / 2, c,
                                                                                detail="graybox" if detail == "graybox" else "medium")
        sub.parent = root
        if detail != "graybox":
            box(f"{st.id}_cover", (st.L, 0.5, 0.3), (0, 0, S()["line"]["conveyor_height_m"] + 0.05), c, M("polycarbonate"),
                origin="bottom", parent=root)
        return root
    if k == "outfeed":
        sub = pallet_conveyor(f"{st.id}_conv", -st.L / 2, st.L / 2, c, detail="graybox" if detail == "graybox" else "medium")
        sub.parent = root
        return root
    parts = cellmod.cell(f"{st.id}", st.L, st.D, st.H, c, stage=st.stage, detail=detail, label=lbl)
    parts["root"].parent = root
    return root


def build_full_line(c, detail="graybox", y=0.0, builders=None, skip=None):
    """builders: dict station_id -> callable(st, c, detail) for specialised stations."""
    L = build_line()
    sp = S()
    root = empty("LINE", (0, y, 0), c=c, size=0.5)
    builders = builders or {}
    skip = skip or set()
    for st in L.stations:
        if st.id in skip:
            continue
        d = station_detail(st, detail)
        fn = builders.get(st.id) or builders.get(st.kind) or build_station_generic
        o = fn(st, c, d)
        if o is not None:
            o.parent = root
    # inter-station transfer conveyors
    for a, b in zip(L.stations, L.stations[1:]):
        if a.id in skip and b.id in skip:
            continue
        d = station_detail(a, detail)
        dd = "graybox" if d == "graybox" else ("graybox" if d == "far" else "medium")
        fn = board_conveyor if a.stage in SMT_STAGES and b.stage in SMT_STAGES else pallet_conveyor
        o = fn(f"T_{a.id}", a.x1, b.x0, c, detail=dd, legs=True) if fn is pallet_conveyor else fn(f"T_{a.id}", a.x1, b.x0, c, detail=dd)
        o.parent = root
    # empty-pallet return lane behind the machines (stages 3..7)
    x_ret0 = next(s.x0 for s in L.stations if s.stage == 3)
    ret = box("pallet_return", (L.stations[-1].x1 - x_ret0, 0.24, 0.12), ((x_ret0 + L.stations[-1].x1) / 2,
              sp["line"]["return_conveyor_offset_m"], 0.55), c, M("alu_extrusion") if detail != "graybox" else cellmod.stage_mat(7),
              origin="bottom", parent=root)
    return root, L


def neighbour_lines(src_coll, c, n_side=5, skip_index=0):
    """Instance the LOD line collection on the other bays."""
    pitch = S()["line"]["line_pitch_m"]
    out = []
    for k in range(-n_side, n_side + 1):
        if k == skip_index:
            continue
        out.append(instance_of(f"line_inst_{k}", src_coll, (0, k * pitch, 0), c=c))
    return out
