"""End effectors. Each tool is built under a TCP empty whose origin is the tool tip
(SCARA tools hang down along -z; 6-axis tools point along the flange +x axis)."""
import math

from build.common import S, box, cyl, empty, sphere, torus, curve_tube
from build.materials import M, emit


def _cup(name, c, parent, d, loc=(0, 0, 0), rot=(0, 0, 0)):
    """Silicone bellows cup: tip at loc, body above (+z in the parent's frame)."""
    root = empty(name, loc, rot, c=c, parent=parent, size=0.003)
    cyl(name + "_lip", d / 2, d * 0.18, (0, 0, 0), c, M("silicone_cup"), 32, parent=root, r_top=d * 0.36)
    torus(name + "_bel1", d * 0.33, d * 0.07, (0, 0, d * 0.25), c, M("silicone_cup"), parent=root, maj=32, mnr=8)
    torus(name + "_bel2", d * 0.30, d * 0.07, (0, 0, d * 0.40), c, M("silicone_cup"), parent=root, maj=32, mnr=8)
    cyl(name + "_fit", d * 0.22, d * 0.9, (0, 0, d * 0.45), c, M("steel_stainless"), 16, parent=root)
    return root


def board_vacuum(name, c, tcp):
    t = S()["cells"]["tools"]["board_vacuum"]
    L = t["length_m"]
    root = empty(name, (0, 0, 0), c=c, parent=tcp, size=0.005)
    # flange adaptor + black-anodised bracket + two cups
    cyl(name + "_adapt", 0.018, 0.012, (0, 0, L - 0.012), c, M("black_anodized"), 32, parent=root, bevel=0.001)
    box(name + "_bar", (0.012, 0.036, 0.006), (0, 0, L - 0.018), c, M("black_anodized"), bevel=0.001, parent=root)
    cups = []
    for i, (x, y) in enumerate(t["cups"]):
        cyl(f"{name}_stem{i}", 0.002, L - 0.026, (x, y, 0.006), c, M("steel_stainless"), 12, parent=root)
        cups.append(_cup(f"{name}_cup{i}", c, root, t["cup_d_m"], (x, y, 0.0)))
    curve_tube(name + "_hose", [(0.0, 0.006, L - 0.01), (0.01, 0.02, L + 0.02), (0.0, 0.03, L + 0.06)], 0.002, c, M("hose_blue"),
               parent=root)
    return root, cups


def glass_vacuum(name, c, tcp):
    t = S()["cells"]["tools"]["glass_vacuum"]
    L = t["length_m"]
    pw, pl = t["plate_m"]
    root = empty(name, (0, 0, 0), c=c, parent=tcp, size=0.005)
    cyl(name + "_adapt", 0.02, 0.012, (0, 0, L - 0.012), c, M("black_anodized"), 32, parent=root, bevel=0.001)
    box(name + "_plate", (pw, pl, 0.004), (0, 0, L - 0.02), c, M("alu_anodized"), bevel=0.0015, parent=root)
    cups = []
    for i, (x, y) in enumerate(t["cups"]):
        cyl(f"{name}_stem{i}", 0.0025, L - 0.032, (x, y, 0.01), c, M("steel_stainless"), 12, parent=root)
        cups.append(_cup(f"{name}_cup{i}", c, root, t["cup_d_m"], (x, y, 0.0)))
    return root, cups


def screwdriver(name, c, tcp):
    t = S()["cells"]["tools"]["screwdriver"]
    L = t["length_m"]
    d = t["body_d_m"]
    root = empty(name, (0, 0, 0), c=c, parent=tcp, size=0.005)
    cyl(name + "_motor", d / 2, 0.07, (0, 0, L - 0.075), c, M("powder_white"), 40, parent=root, bevel=0.003)
    cyl(name + "_nose", d * 0.22, 0.045, (0, 0, L - 0.12), c, M("steel_stainless"), 32, parent=root, bevel=0.001)
    cyl(name + "_tube_in", 0.0025, 0.03, (0.006, 0, L - 0.11), c, M("pom_white"), 12, parent=root, rot=(0, 0.35, 0))
    curve_tube(name + "_feed", [(0.012, 0, L - 0.09), (0.04, 0.0, L - 0.04), (0.06, 0.02, L + 0.08)], 0.0025, c, M("pom_white"),
               parent=root)
    spin = empty(name + "_spin", (0, 0, 0), c=c, parent=root, size=0.003)
    cyl(name + "_bit", 0.0011, L - 0.12, (0, 0, 0.0), c, M("steel_stainless"), 12, parent=spin)
    box(name + "_bitflat", (0.0016, 0.0004, 0.004), (0, 0, 0.0), c, M("screw_steel"), origin="bottom", parent=spin)
    return root, spin


def btb_press(name, c, tcp):
    """6-axis tool: axis along the flange +x. Press pin with vacuum tip + side camera."""
    t = S()["cells"]["tools"]["btb_press"]
    L = t["length_m"]
    root = empty(name, (0, 0, 0), c=c, parent=tcp, size=0.005)
    # tool tip at the TCP origin; the tool body extends back toward the flange (-x)
    cyl(name + "_flange", 0.02, 0.01, (-L, 0, 0), c, M("black_anodized"), 32, rot=(0, math.pi / 2, 0), parent=root)
    box(name + "_body", (L * 0.55, 0.03, 0.03), (-L * 0.62, 0, 0), c, M("black_anodized"), bevel=0.003, parent=root)
    box(name + "_fsensor", (0.012, 0.026, 0.026), (-L * 0.30, 0, 0), c, M("alu_anodized"), bevel=0.002, parent=root)
    cyl(name + "_pin", t["pin_d_m"] / 2 * 2.5, L * 0.22, (-L * 0.24, 0, 0), c, M("steel_stainless"), 16, rot=(0, math.pi / 2, 0),
        parent=root)
    cyl(name + "_tip", t["pin_d_m"] / 2, L * 0.03, (-L * 0.03, 0, 0), c, M("silicone_cup"), 16, rot=(0, math.pi / 2, 0), parent=root)
    cam = box(name + "_cam", (0.03, 0.018, 0.018), (-L * 0.55, 0.0, 0.03), c, M("powder_dark"), bevel=0.002, parent=root)
    ring = torus(name + "_camring", 0.008, 0.0015, (-L * 0.36, 0.0, 0.03), c, M("vision_white"), rot=(0, math.pi / 2, 0), parent=root,
                 maj=24, mnr=6)
    emit(ring, 0.3)
    return root, ring


def dispense_valve(name, c, parent):
    """Jet/needle valve on the gantry Z carriage; needle tip at the parent origin."""
    root = empty(name, (0, 0, 0), c=c, parent=parent, size=0.005)
    cyl(name + "_needle", 0.00035, 0.012, (0, 0, 0), c, M("steel_stainless"), 12, parent=root)
    cyl(name + "_hub", 0.0025, 0.006, (0, 0, 0.012), c, M("pom_white"), 16, parent=root)
    box(name + "_valve", (0.03, 0.03, 0.05), (0, 0, 0.018), c, M("alu_anodized"), bevel=0.002, origin="bottom", parent=root)
    cyl(name + "_syringe", 0.011, 0.09, (0.0, 0.026, 0.03), c, M("polycarbonate"), 24, parent=root)
    cyl(name + "_syringe_fill", 0.0095, 0.07, (0.0, 0.026, 0.032), c, M("adhesive"), 24, parent=root)
    return root
