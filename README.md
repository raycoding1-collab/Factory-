# Dark Factory: one smartphone line, procedurally

A physically grounded 3D animation of one complete smartphone production line (SMT through
packaging, 310 m, one phone every 6.0 s) built entirely from Python in headless Blender 5.2 LTS.
Every number comes from `spec/line_spec.yaml`. Values that are not from the researched brief are
justified in `ASSUMPTIONS.md`. Progress and decisions: `PROGRESS.md`.

Unbranded: generic machines with class-correct dimensions and kinematics, an original phone
design (151.1 × 71.8 × 8.06 mm), invented UI. No logos.

## Rebuild from nothing

```bash
bash tools/install_blender.sh                       # Blender 5.2.5 (bpy) + numpy/scipy/matplotlib into tools/blender/
python tools/build.py --profile review --shot 6     # build + render shot 6 (all its cuts) and a preview mp4
python tools/build.py --profile review --all --edit # every shot, sound mix, full edit
python tools/build.py --profile final  --all --edit # 4K deliverable
```

`tools/blender/blender` mirrors Blender's CLI (`blender -b [file.blend] -P script.py -- args`).

Other entry points:

| Command | What it does |
|---|---|
| `python -m anim.takt` | line balance + layout of all 105 stations over 310 m |
| `python -m anim.calibration` | solved acceleration/jerk for the 0.33 s / 0.42 s standard cycles |
| `tools/blender/blender -b -P tools/milestone1.py` | graybox stills + scale-test frame |
| `tools/blender/blender -b -P tools/milestone2.py -- --render` | one 6 s cycle per hero station: draft video + collision report |
| `python tools/motion_report.py` | joint position/velocity/acceleration plots + spike checks |
| `python render/parallel.py --profile final --segments s06a,s06b` | chunked parallel rendering (resumable, `--worker k --workers W` for several containers) |
| `python audio/mix.py --profile final` | procedural soundtrack from the animation's event log |
| `python render/edit.py --profile final --film` | edit, HUD, end card, encode |
| `tools/blender/venv/bin/python -m pytest -q tests` | all acceptance tests |

## How it works

* **Master clock** (`anim/takt.py`): every station is a state machine on the 6.0 s takt with its own
  phase offset. Serial *n* starts its cycle at station *k* at `offset_k + n·6.0 s`; parallel stations
  (board testers, leak test, final test, aging) hold units for `slots × takt`, with slots computed
  from process time. A finished phone leaves the line exactly every 6.0 s.
* **Motion** (`anim/profiles.py`, `anim/program.py`): 7-segment jerk-limited S-curves for every
  axis, conveyor, gantry, drawer and AGV. Closed-form IK for the SCARA and the spherical-wrist
  6-axis (`anim/ik_*.py`). Robot programs implement fast approach → vision dwell → slow last 2 mm →
  contact → force press (BTB ≤ 10 N) → release → retract. Joint angles are sampled at render frame
  times and keyed directly.
* **Hand-offs**: parts are always in a tray, on a tool, in a phone or on a pallet; parenting switches
  exactly at the contact frame (tested for continuity).
* **Look**: Cycles, AgX (Medium High Contrast), 180° motion blur, lights-out lighting from machine
  vision lights, screens and stack lights; compositor lens finish (bloom, vignette, lateral CA,
  grain).
* **Sound** (`audio/`): numpy/scipy synthesis driven by the same event log, placed on exact
  samples, −16 LUFS, true peak ≤ −1 dBTP.

## Layout

```
spec/line_spec.yaml        single source of truth
anim/                      takt, profiles, IK, programs, stations/* (pure numpy, testable)
build/                     Blender geometry: hall, conveyors, machines, robots, phone, PCB, materials
shots/                     shot_01..10 (+ run_segment, hero_scene, common)
render/                    settings, render, parallel, edit, encode.sh
audio/                     events, synth, mix
tests/                     scale, cycle times, takt, kinematics, rig, collisions, audio
tools/                     build.py, milestone scripts, collision checker, motion report
review/                    milestone stills (committed); frames/ and out/ are not committed
```
