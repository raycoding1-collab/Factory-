# PROGRESS

Running log of the autonomous build. Newest entries at the top of each section.

## Environment report (2026-11-28)

| Item | Value |
|---|---|
| CPU | 4 cores, Intel Xeon @ 2.10 GHz (AVX-512), 1 thread/core |
| RAM | 15 GiB, no swap |
| Free disk | ~61 GB (per-session allowance) |
| GPU | none (no nvidia-smi, no libEGL) |
| Blender | 5.2.5 LTS, official `bpy` module build from PyPI, in `tools/blender/` (git-ignored) |
| ffmpeg | 6.1.1 (system), libx264 available |
| Fonts | Inter 4.0 (fonts-inter, SIL OFL) already installed |
| Network | download.blender.org, Poly Haven, ambientCG and all section-9 source sites are blocked by the environment's network policy; PyPI works |

Benchmarks (trivial test scene, 4 threads):
- Cycles CPU: ~1.15 s per sample at 1920x1080, ~4.6 s per sample at 3840x2160.
- OIDN denoise: HIGH ~9.7 s at 1080p, FAST/BALANCED ~4.4 s at 1080p (x4 at 4K).
- EEVEE: cannot start headless (no libEGL / GPU), so `draft` uses Cycles at 4 spp.

Consequence: a 4K final frame costs roughly 40-90 s here, so the final render needs the
budget trade-offs from section 6 (decided at milestone 5 with real measurements).
Parallel workers in other cloud sessions are NOT used, to protect the account's weekly usage
limit (the user flagged it); `render/parallel.py` still supports `--worker k/W` splits.

## Milestones

- [x] M1 Graybox (full 310 m line + scale frame) -- review/m1/
- [ ] M2 Robots and takt (motion, plots, collision report, draft cycle videos)
- [ ] M3 Lookdev (hero assembly cell, 4 review stills)
- [ ] M4 All shots in review quality + edit + sound
- [ ] M5 Final render, encode, publish

## Log

- M1 done. 105 stations placed by `anim/takt.py` over exactly 310.0 m (6 bottom + 13 top placement
  modules from the line balance, two 40-slot board testers, 6 leak fixtures, 2,520-phone aging chamber,
  49 test stations). Stills: `review/m1/m1_aerial.png` (11 lines, stage colours: blue SMT, teal board
  test, olive reinforcement, orange assembly, purple checks + final test, grey aging/packaging),
  `m1_plan_310m.png`, `m1_down_the_line.png`, `m1_scale_frame.png` (1 m rod + floor ruler next to a
  real-size cell and SCARA; orthographic top view with 151.1 / 71.8 mm rulers; orthographic side view
  with the 8.06 mm thickness on a 0.5 mm gauge). Tests: 28 pass (S-curves, IK, rig FK = Python FK
  to 1e-6 m, cycle times 0.330 / 0.420 s, takt exits, line balance, phone 151.1 x 71.8 x 8.06 mm).
  Self-review: overview cameras first rendered grey (above the 6 m ceiling) -> cutaway option;
  macro ruler was in perspective -> orthographic views; side view blocked by a guide rail -> near clip.
  Noted for M3: phone-frame scratch layer reads as veins at macro scale (too coarse).

- 2026-11-28 16:50 UTC: environment detected, Blender 5.2.5 installed, spec v1 written.
  Usage-limit resume scheduled for 21:15 UTC.
