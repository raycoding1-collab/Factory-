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

- v2 quality pass (2026-11-29, overnight, user feedback "make it a 9 or 10"): self-review of the
  540p/2-4 spp cut scored it ~6-7/10 (soft, waxy, unreadable macros). Changes: 720p at 6/8 spp with
  fast GI (ASSUMPTIONS 8c), all macro cameras made legible (f/32, less magnification), printer and
  cosmetic-inspection cuts reframed, sharpening in the edit. Render runs as a resumable queue
  (`tools/render_queue.py`, order in `tools/render_queue.txt`); v1 frames kept in `frames/review_v1`
  as a per-cut fallback for the edit.
  Result (2026-11-29 08:32 UTC): all 23 cuts re-rendered at 720p (1,290 frames, ~7.5 h on 4 cores;
  the 2-hour background limit was handled with bounded 10-minute render windows, `tools/render_window.sh`).
  Cosmetic cut 7b reframed again (exterior dome view, phone rises in); glossy-only reflection cards on every
  cut but 6c; gradfun deband + unsharp in the edit. Deliverable `release/dark_factory_4k60.mp4`:
  3840x2160, 60 fps, 46.0 s (2,760 frames), H.264 two-pass 16.0 Mb/s + AAC 320k, 94.5 MB (under GitHub's
  100 MB file limit; LFS and Releases are unavailable from this environment), sound -16.1 LUFS / -1.2 dBTP
  measured on the MP4. Tests: 34 passed, 1 skipped (the slow full-station collision sweep deselected;
  review/m2/collision_report.json: 0 violations on the 6 hero assembly stations). Remaining weak cuts: 3a (board macro still abstract), 8c (shield box
  dark; door travel reads as opening, see ASSUMPTIONS 8c), 10b (outfeed rail dim). Stills: review/m4/.

- [x] M1 Graybox (full 310 m line + scale frame) -- review/m1/
- [ ] M2 Robots and takt (motion, plots, collision report, draft cycle videos)
- [ ] M3 Lookdev (hero assembly cell, 4 review stills)
- [ ] M4 All shots in review quality + edit + sound
- [ ] M5 Final render, encode, publish

## NEXT STEPS (resume here)

1. Check `out/overnight.log` (detached queue: M3 stills -> `review/m3/`, budget -> `out/budget.json`,
   shot 6 review render -> `frames/review/s06*`, previews -> `out/review/`). M2 drafts/collisions:
   `review/m2/` (contact sheets, `collision_report.json`, `motion_report.md`).
2. Commit M2 + M3 results; review M3 stills (6b camera was moved to a side view; verify the pin press).
3. Look-check the other shots at 960x540 (`look.py`-style single frames): 1, 2a/b/c, 3a/b, 4a/b/c, 5, 7, 8, 9, 10.
   Known: 3a camera pulled back, 4b tunnel fill lowered; untested since.
4. Apply the budget decision (PROGRESS "Render budget") with the measured s/frame; launch
   `python tools/build.py --profile review --all` (render) in the background, then
   `python audio/mix.py --profile review`, `python render/edit.py --profile review --film` (M4),
   `python render/edit.py --profile final --film` (M5, 4K60 from the review frames).
5. Publish: LFS (lfs.github.com) is blocked by the network policy and no tool can create a GitHub
   Release, so commit the final MP4 encoded to < 100 MB (two-pass) under `release/` and say so.

## Log

- 2026-11-28 21:16-22:05 UTC (window 2): container had been restarted while paused (untracked
  `nohup` work dies with it) -> long renders now run as tracked background tasks, relaunched every
  2 h; `render/parallel.py` resumes from existing frames.
  Lookdev: hero cell lights-out look (focused 10 W vision bar light, dimmed LED bars, dark LOD hall,
  per-cut EV), contact sheet of all 23 cuts (`review/contact_sheet.png`) and two fix rounds:
  2b dropped (separation happens under the foil; bricks are shown in the SPI macro 2c), 4b board was
  buried inside the reflow lower body (fixed), 6d camera rides the dispenser (needle rig), exit shot
  boxes now lit by a strip light and collected after the line end, 5a/7b/8c/10b reframed.
  Budget measured (warm, uncontended): 8 spp 1080p = 90 s/frame; after light-path cuts, no light
  sampling on minor emitters and 4 spp: 48 s @1080p, 24 s @1440x810 (4 jobs x 1 thread ~23.5 s).
  Decision: render 1440x810, 4 spp + OIDN HIGH, 30 fps for real-time cuts up to 50 mm, 60 fps for
  macro/slow-motion; 1,764 frames x ~24 s ~= 11.8 h. Edits upscale (Lanczos) to 1080p30 (review)
  and 2160p60 (final). Full render started 22:05 UTC (`out/render_progress.log`).

- 2026-11-28 18:20 UTC: paused at the user's usage limit (97 %). Resume scheduled 21:15 UTC.
  M2: mainboard, BTB, screws, adhesive = 0 collisions (back glass + press were rendering).

- M2 (in progress): motion for the six hero assembly stations (mainboard SCARA pick/place with
  up-camera alignment, BTB 6-axis buckling at 8 N <= 10 N, blow-fed screwdriving, Cartesian
  adhesive dispensing, back-glass SCARA, pneumatic press), SMT (printer, SPI, dual-gantry revolver
  placement with per-nozzle timing, reflow tunnel + wetting, AOI strobes), board tester (6-axis +
  40 drawers), leak test, dome, AF chart, display colour, RF shield boxes, aging loader, packaging,
  AGVs. Pallet flow with pre-stop queues and S-curve exchanges (no overlaps, tested).
  Self-review fixes: (1) parts teleported 57 mm at pick-up because `attach` fired after the retract
  -> attach now at vacuum build (continuity test added); (2) tray shuttle moved the part away just
  before the pick -> indexes only after lift-off; (3) adhesive cycle overran the takt -> 150 mm/s +
  pre-positioning; (4) SCARA standard cycle needed >30 g with sequential moves -> arch motion
  (overlap 0.7) with realistic joint speeds; (5) printer shot camera only saw the mirror stencil ->
  split into stroke / separation (board-level) / SPI cuts; (6) tunnel fill light 1000x too strong.
  Render budget decided (see "Render budget" below).

## Render budget (decided before lookdev, confirmed at M5)

Measured: Cycles CPU ~4.6 s per sample at 4K on this 4-core box, OIDN HIGH ~40 s per 4K frame.
Native 4K would cost ~50-90 s/frame -> 30-45 h for the film even after the brief's trade-offs.
Applied, in the brief's order, plus one more that this machine forces:
1. low samples (8 spp adaptive) with strong denoising (OIDN HIGH);
2. 30 fps for wide segments (lens <= 35 mm, real time); 60 fps kept for medium/macro/slow-motion;
3. no shot trimmed (not needed once 4 applies);
4. render at 1920x1080 and Lanczos-upscale to the 3840x2160 / 60 fps deliverable.
One render pass (`review` profile) feeds both the M4 review edit (1080p30) and the M5 final edit
(4K60). ~1,914 frames x ~19 s = ~10 h projected (to be re-measured on 3 representative frames).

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
