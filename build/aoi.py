"""AOI / SPI / X-ray internals: gantry inspection head with ring lights, coaxial light,
camera; SPI fringe projector line."""
import math

from anim.spec import S
from build import cell as cellmod
from build.common import box, cyl, empty, torus
from build.conveyor import board_conveyor
from build.materials import M, emit


def build_inspection(st, c, detail="medium", kind="aoi"):
    sp = S()
    zc = sp["line"]["conveyor_height_m"]
    root = empty(f"STN_{st.id}", (st.xc, 0, 0), c=c, size=0.1)
    parts = cellmod.cell(f"{st.id}_cell", st.L, st.D, st.H, c, stage=st.stage, detail=detail,
                         label=f"1.{st.index:03d}  {st.name.upper()}")
    parts["root"].parent = root
    conv = board_conveyor(f"{st.id}_conv", -st.L / 2, st.L / 2, c)
    conv.parent = root
    conv.location = (0, 0, 0)
    hz = sp["smt_detail"]["aoi"]["head_z_m"]
    for sy in (-1, 1):
        box(f"{st.id}_rail{sy}", (st.L * 0.85, 0.05, 0.05), (0, sy * 0.28, hz + 0.15), c, M("alu_extrusion"), bevel=0.003, parent=root)
    gx = empty(f"{st.id}_gx", (0, 0, 0), c=c, parent=root, size=0.02)
    box(f"{st.id}_beam", (0.08, 0.62, 0.06), (0, 0, hz + 0.15), c, M("powder_white"), bevel=0.006, parent=gx)
    head = empty(f"{st.id}_head", (0, 0, 0), c=c, parent=gx, size=0.02)
    h = {"root": root, "cell": parts, "gx": gx, "head": head}
    if kind in ("aoi", "xray"):
        box(f"{st.id}_camera", (0.07, 0.07, 0.14), (0, 0, hz), c, M("powder_dark"), bevel=0.006, origin="bottom", parent=head)
        cyl(f"{st.id}_lens", 0.022, 0.03, (0, 0, hz - 0.03), c, M("black_anodized"), 32, parent=head)
        rings = {}
        for k, (col, R, z) in enumerate((("vision_white", 0.045, hz - 0.06), ("vision_red", 0.06, hz - 0.075),
                                          ("vision_blue", 0.075, hz - 0.09))):
            o = torus(f"{st.id}_ring{k}", R, 0.006, (0, 0, z - 0.0), c, M(col), parent=head, maj=64, mnr=10)
            emit(o, 0.02)
            rings[col] = o
        h["rings"] = rings
        coax = box(f"{st.id}_coax", (0.05, 0.05, 0.004), (0, 0, hz - 0.045), c, M("vision_white"), parent=head)
        emit(coax, 0.02)
        h["coax"] = coax
    if kind == "spi":
        box(f"{st.id}_proj", (0.12, 0.06, 0.08), (0, 0, hz), c, M("powder_dark"), bevel=0.005, origin="bottom", parent=head)
        line = box(f"{st.id}_fringe", (S()["pcb"]["panel_mm"][0] / 1000 * 1.1, 0.00025, 0.00002),
                   (0, 0, zc + sp["pcb"]["thickness_mm"] / 1000 + sp["pcb"]["stencil_thickness_mm"] / 1000 * 1.2), c,
                   M("spi_fringe"), parent=None)
        emit(line, 0.0)
        h["line"] = line
    if kind == "xray":
        box(f"{st.id}_tube", (0.12, 0.12, 0.25), (0, 0, zc - 0.35), c, M("powder_safety"), bevel=0.01, origin="bottom", parent=root)
    return h
