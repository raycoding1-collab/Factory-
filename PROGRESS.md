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

- [ ] M1 Graybox (full 310 m line + scale frame)
- [ ] M2 Robots and takt (motion, plots, collision report, draft cycle videos)
- [ ] M3 Lookdev (hero assembly cell, 4 review stills)
- [ ] M4 All shots in review quality + edit + sound
- [ ] M5 Final render, encode, publish

## Log

- 2026-11-28 16:50 UTC: environment detected, Blender 5.2.5 installed, spec v1 written.
  Usage-limit resume scheduled for 21:15 UTC.
