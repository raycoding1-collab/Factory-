"""Measurement rulers for the scale-test frame (1 m and 151.1 mm)."""
import math

from build.common import box, empty, text
from build.materials import M


def ruler(name, length, c, loc=(0, 0, 0), rot=(0, 0, 0), minor=0.01, major=0.1, width=None, label_every=None, unit="cm",
          text_size=None):
    width = width or max(0.012, length * 0.03)
    root = empty(name, loc, rot, c=c, size=0.02)
    t = width * 0.08
    box(name + "_bar", (length, width, t), (length / 2, 0, 0), c, M("label_white"), origin="bottom", parent=root)
    n = int(round(length / minor))
    for i in range(n + 1):
        x = min(i * minor, length)
        is_major = abs((x / major) - round(x / major)) < 1e-6
        h = width * (0.55 if is_major else 0.28)
        box(f"{name}_t{i}", (max(minor * 0.12, length * 0.0008), h, t * 0.3), (x, -width / 2 + h / 2, t), c, M("powder_dark"),
            origin="bottom", parent=root)
        if is_major and label_every and (i % int(round(label_every / minor)) == 0):
            val = x * (100 if unit == "cm" else 1000)
            text(f"{name}_n{i}", f"{val:.0f}", text_size or width * 0.3, (x, width * 0.2, t * 1.4), c=c, mat=M("powder_dark"),
                 parent=root)
    # end mark exactly at `length`
    box(f"{name}_end", (max(minor * 0.15, length * 0.001), width, t * 0.35), (length, 0, t), c, M("stack_red"), origin="bottom",
        parent=root)
    return root
