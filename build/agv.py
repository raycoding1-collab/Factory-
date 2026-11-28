"""Latent-lifting AGV with lidar, status light strip and a material cart on top."""
import math

from anim.spec import S
from build.common import box, cyl, empty
from build.materials import M, emit


def build_agv(name, c, with_cart=True):
    a = S()["logistics"]["agv"]
    L, W, H = a["size_m"]
    root = empty(name, c=c, size=0.1)
    box(name + "_body", (L, W, H - 0.04), (0, 0, 0.04), c, M("powder_dark"), bevel=0.02, origin="bottom", parent=root)
    box(name + "_bumper", (L + 0.02, W + 0.02, 0.05), (0, 0, 0.03), c, M("rubber_black"), bevel=0.01, origin="bottom", parent=root)
    for sx in (-1, 1):
        s = box(f"{name}_strip{sx}", (0.005, W * 0.7, 0.012), (sx * (L / 2 + 0.011), 0, H * 0.55), c, M("agv_strip"), parent=root)
        emit(s, 1.0)
    cyl(name + "_lidar", 0.035, 0.05, (L / 2 - 0.08, 0, H), c, M("ic_mold"), 24, parent=root)
    if with_cart:
        box(name + "_cart", (L * 0.9, W * 0.95, 0.9), (0, 0, H + 0.02), c, M("alu_extrusion"), bevel=0.01, origin="bottom", parent=root)
        for k in range(4):
            box(f"{name}_tray{k}", (L * 0.85, W * 0.9, 0.025), (0, 0, H + 0.12 + k * 0.2), c, M("pom_black"), origin="bottom", parent=root)
    return root
