"""Master clock, line balance and layout for the whole 310 m line.

Every station is a state machine driven by the 6.0 s takt with its own phase offset.
Serial n enters station k at  t = offset_k + n * takt  (parallel stations put it in
slot n mod S and hold it S takts). A finished phone leaves the line every takt.
"""
import functools
import math

from anim.profiles import SCurve
from anim.spec import S

PARALLEL_KINDS = {"test_rack", "camera_test", "display_test", "board_tester", "leak_test"}
CELL_KINDS = {"cell_scara", "cell_6axis", "cell_gantry", "press", "packaging", "dome"}
SMT_STAGES = {1, 2}


class Station:
    def __init__(self, d, index):
        self.__dict__.update(d)
        self.index = index
        self.test = d.get("test", False)
        self.hero = d.get("hero", False)
        self.process_s = d.get("process_s")
        self.slots = 1
        self.x0 = self.x1 = 0.0
        self.offset_s = 0.0
        self.dwell_s = 0.0
        self.module = d.get("module")  # placement module index

    @property
    def xc(self):
        return 0.5 * (self.x0 + self.x1)

    def __repr__(self):
        return f"<Station {self.id} x={self.x0:.2f}..{self.x1:.2f} slots={self.slots} off={self.offset_s:.1f}>"


def conveyor_params(stage, spec=None):
    sp = spec or S()
    m = sp["machines"]
    if stage in SMT_STAGES:
        b = m["board_conveyor"]
        return {"v": b["speed_mps"], "a": b["accel_mps2"], "j": b["jerk_mps3"], "queue_m": b["queue_m"], "slack": b["queue_slack_s"]}
    p = m["pallet_conveyor"]
    return {"v": p["belt_speed_mps"], "a": p["accel_mps2"], "j": p["jerk_mps3"], "queue_m": p["queue_m"], "slack": p["queue_slack_s"]}


def placement_modules(spec=None):
    sp = spec or S()
    pm = sp["machines"]["placement"]
    takt = sp["takt"]["takt_s"]
    rate = pm["cph_total"] * pm["efficiency"] / 3600.0          # placements/s per module
    per_takt = rate * (takt - pm["board_exchange_s"])
    comps = sp["pcb"]["components"]
    return {
        "bottom": math.ceil(comps["bottom"] / per_takt),
        "top": math.ceil(comps["top"] / per_takt),
        "per_module_per_takt": per_takt,
        "rate_per_s": rate,
    }


def aging_geometry(spec=None):
    sp = spec or S()
    a = sp["layout"]["aging"]
    takt = sp["takt"]["takt_s"]
    in_process = a["dwell_s"] / takt
    need = math.ceil(in_process * (1.0 + a["capacity_margin"]))
    per_column = a["rows"] * 2                                     # two rack walls
    columns = math.ceil(need / per_column)
    capacity = columns * per_column
    length = columns * a["slot_pitch_m"][0]
    return {"in_process": in_process, "capacity": capacity, "columns": columns,
            "rows": a["rows"], "length_m": length}


def _size(st, sp):
    lay, mach, takt = sp["layout"], sp["machines"], sp["takt"]["takt_s"]
    k = st.kind
    if getattr(st, "machine", None) and k != "placement":
        m = mach[st.machine]
        if "size_m" in m:
            return tuple(m["size_m"])
    if k == "placement":
        return tuple(mach["placement"]["size_m"])
    if k == "reflow":
        r = mach["reflow"]
        return (r["length_m"], r["width_m"], r["height_m"])
    if k in CELL_KINDS:
        return tuple(lay["cell_size_m"])
    if k == "vision":
        return tuple(lay["vision_cell_size_m"])
    if k in ("test_rack", "camera_test", "display_test"):
        tc = lay["test_cell"]
        L = max(tc["min_length_m"], tc["base_length_m"] + tc["per_slot_m"] * math.ceil(st.slots / tc["rows"]))
        return (L, lay["cell_size_m"][1], lay["cell_size_m"][2])
    if k == "hold":
        n = math.ceil(lay["pressure_hold_s"] / takt)
        return (n * mach["pallet_conveyor"]["pallet_pitch_m"] + 0.4, st.D, st.H)
    if k == "aging":
        g = aging_geometry(sp)
        a = lay["aging"]
        D = 2 * a["rack_depth_m"] + a["aisle_m"] + 0.4
        return (g["length_m"] + 1.2, D, 2.6)
    return (st.L, st.D, st.H)


def _slots(st, sp):
    takt = sp["takt"]["takt_s"]
    lay, mach = sp["layout"], sp["machines"]
    if st.kind == "board_tester":
        bt = mach["board_tester"]
        need = math.ceil((bt["test_s"] + bt["handling_s"]) / takt)
        assert need <= bt["capacity"], "board tester cannot hold the takt"
        return bt["capacity"]
    if st.kind == "leak_test":
        lt = mach["leak_test"]
        return math.ceil((lt["fill_s"] + lt["stabilise_s"] + lt["measure_s"] + lt["exhaust_s"] + lt["handling_s"]) / takt)
    if st.kind in PARALLEL_KINDS:
        return math.ceil((st.process_s + lay["default_handling_s"]) / takt)
    return 1


@functools.lru_cache(maxsize=None)
def build_line():
    sp = S()
    takt = sp["takt"]["takt_s"]
    ln = sp["line"]
    lay = sp["layout"]
    mods = placement_modules(sp)
    # expand placement entries into modules
    raw = []
    for d in lay["stations"]:
        if d["kind"] == "placement":
            n = mods[d["side"]]
            for i in range(n):
                e = dict(d)
                e["id"] = f"{d['id']}{i + 1:02d}"
                e["name"] = f"{d['name']} #{i + 1}"
                e["module"] = i
                raw.append(e)
        else:
            raw.append(d)
    stations = [Station(d, i) for i, d in enumerate(raw)]
    for st in stations:
        st.slots = _slots(st, sp)
        st.L, st.D, st.H = _size(st, sp)
    # x layout: fixed lengths + gaps, remainder goes to buffers by weight
    gaps = []
    for a, b in zip(stations, stations[1:]):
        gaps.append(ln["stage_gap_m"] if a.stage != b.stage else ln["transfer_gap_m"])
    fixed = sum(s.L for s in stations) + sum(gaps)
    remainder = ln["length_m"] - fixed
    if remainder < 0:
        raise ValueError(f"stations do not fit in {ln['length_m']} m (over by {-remainder:.1f} m)")
    wsum = sum(getattr(s, "weight", 0) for s in stations if s.kind == "buffer")
    for s in stations:
        if s.kind == "buffer":
            s.L += remainder * s.weight / wsum
    x = 0.0
    for i, s in enumerate(stations):
        s.x0, s.x1 = x, x + s.L
        x = s.x1 + (gaps[i] if i < len(gaps) else 0.0)
    # time: dwell per station and cumulative phase offsets
    mach = sp["machines"]
    v_tunnel = lay["board_pitch_m"] / takt
    t = 0.0
    for i, s in enumerate(stations):
        s.offset_s = t
        cv = conveyor_params(s.stage)
        s.queue_m = cv["queue_m"]
        s.exchange_s = SCurve(cv["queue_m"], cv["v"], cv["a"], cv["j"]).T
        if s.kind in PARALLEL_KINDS:
            s.dwell_s = s.slots * takt
        elif s.kind in ("reflow", "tunnel"):
            s.dwell_s = s.L / v_tunnel
        elif s.kind == "hold":
            s.dwell_s = math.ceil(lay["pressure_hold_s"] / takt) * takt
        elif s.kind == "aging":
            s.dwell_s = lay["aging"]["dwell_s"]
        elif s.kind == "buffer":
            pitch = lay["board_pitch_m"] if s.stage in SMT_STAGES else lay["buffer_pitch_m"]
            s.dwell_s = max(1, math.floor(s.L / pitch)) * takt
        else:
            s.dwell_s = takt
        if i < len(gaps):
            nxt = stations[i + 1]
            cv = conveyor_params(nxt.stage)
            x_from = s.x1 if s.kind in ("reflow", "tunnel", "buffer", "aging") else s.xc
            x_to = nxt.x0 if nxt.kind in ("reflow", "tunnel", "buffer", "aging") else nxt.xc - cv["queue_m"]
            s.travel_s = SCurve(max(x_to - x_from, 1e-6), cv["v"], cv["a"], cv["j"]).T
            transfer = s.travel_s + cv["slack"]
        else:
            s.travel_s = 0.0
            transfer = 0.0
        t += s.dwell_s + transfer
    return Line(stations, takt, t)


class Line:
    def __init__(self, stations, takt, flow_time):
        self.stations = stations
        self.by_id = {s.id: s for s in stations}
        self.takt = takt
        self.flow_time = flow_time            # entry of serial n -> exit of serial n

    def __getitem__(self, k):
        return self.by_id[k]

    # --- clock ------------------------------------------------------------
    def serial_at(self, sid, t):
        """Serial whose cycle at station `sid` is running at time t (newest loaded)."""
        s = self.by_id[sid]
        return math.floor((t - s.offset_s) / self.takt)

    def cycle_start(self, sid, n):
        return self.by_id[sid].offset_s + n * self.takt

    def phase(self, sid, t):
        s = self.by_id[sid]
        return (t - s.offset_s) % self.takt

    def exit_time(self, n):
        return self.flow_time + n * self.takt

    def exits_between(self, t0, t1):
        n0 = math.ceil((t0 - self.flow_time) / self.takt)
        out = []
        n = n0
        while self.exit_time(n) < t1:
            out.append((n, self.exit_time(n)))
            n += 1
        return out

    def flow_events(self, t0, t1, stations=None):
        ev = []
        for s in self.stations:
            if stations and s.id not in stations:
                continue
            n0 = math.ceil((t0 - s.offset_s) / self.takt)
            n = n0
            while s.offset_s + n * self.takt < t1:
                te = s.offset_s + n * self.takt
                ev.append({"t": te, "type": "unit_in", "station": s.id, "serial": n,
                           "slot": n % s.slots, "x": s.xc})
                n += 1
        for n, te in self.exits_between(t0, t1):
            ev.append({"t": te, "type": "phone_exit", "station": "outfeed", "serial": n,
                       "x": self.by_id["outfeed"].x1})
        ev.sort(key=lambda e: e["t"])
        return ev

    def summary(self):
        tests = sum(1 for s in self.stations if s.test)
        return {
            "stations": len(self.stations),
            "test_stations": tests,
            "length_m": self.stations[-1].x1,
            "flow_time_s": self.flow_time,
            "units_per_hour": 3600.0 / self.takt,
            "placement_modules": placement_modules(),
            "aging": aging_geometry(),
            "wip_units": self.flow_time / self.takt,
        }


def line():
    return build_line()


if __name__ == "__main__":
    import json
    L = build_line()
    print(json.dumps(L.summary(), indent=1))
    for s in L.stations:
        print(f"{s.index:3d} {s.id:14s} st{s.stage} {s.kind:12s} x={s.x0:7.2f}-{s.x1:7.2f} L={s.L:5.2f} slots={s.slots:3d} dwell={s.dwell_s:8.1f} off={s.offset_s:9.1f}")
