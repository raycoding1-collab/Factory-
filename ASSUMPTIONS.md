# ASSUMPTIONS

Every number the film uses lives in `spec/line_spec.yaml`. Values marked `# A` there are **not**
from the researched brief; this file explains each one. Grouped by spec section.

## 0. Environment and process

| Item | Choice | Why |
|---|---|---|
| Blender build | `bpy` 5.2.5 LTS wheel from PyPI, wrapped as `tools/blender/blender` | `download.blender.org` is blocked by this environment's network policy (HTTP 403 at the proxy). The `bpy` wheel is the Blender Foundation's own build of the same 5.2.5 code (Cycles, OIDN, compositor). `tools/install_blender.sh` reproduces it. |
| Draft engine | Cycles at 4 spp | EEVEE cannot start headless here (no GPU, `libEGL.so.1` missing). |
| Source re-check | Not possible | Every section-9 host (vnexpress, notebookcheck, euronews, malaymail, sina, asmpt, epson, abb, mi.com, uspto) fails DNS under the network policy. The brief's researched figures are used as given. Class-typical robot data below is from general industry knowledge and is labelled as such. |
| CC0 textures | None downloaded, all textures procedural | Poly Haven and ambientCG are blocked. Procedural shaders are fully reproducible and resolution-independent (macro-safe), so `assets/` holds only generated images. |
| Render workers | Single container (4 cores) | Spawning extra cloud sessions as render workers would spend the account's weekly usage limit, which the user flagged. `render/parallel.py` still supports a `--worker k/W` split for multi-container use. |
| Font | Inter 4.0 (system package `fonts-inter`, SIL OFL 1.1) | Required by the brief, already installed. |

## 1. Line and hall

| Value | Spec key | Reason |
|---|---|---|
| Conveyor working height 0.90 m | `line.conveyor_height_m` | Brief's assumption; standard standing-work / SMEMA-class transport height (0.90 ± 0.05 m). |
| Bay width and line pitch 12 m | `line.bay_width_m`, `line_pitch_m` | Brief's assumption. 11 lines × 12 m ≈ 132 m hall width, plausible for 81,000 m² across floors. |
| Transfer conveyor 0.60 m between stations | `line.transfer_gap_m` | Typical pallet-transfer module length; leaves room for stoppers and RFID readers. |
| 3.0 m cross aisle between stages | `line.stage_gap_m` | AGV docks and service crossings between process blocks. |
| Remaining length → buffers | `layout.stations[*].weight` | The stations + gaps total ~259 m; the rest of the 310 m goes to 5 buffer conveyors (board buffers, pre-aging, outfeed accumulation), which real lines use to decouple stoppages. |
| AGV lane at +3.4 m, return lane at −1.55 m, walkway at −3.6 m | `line.*_offset_m` | Front-side material supply (machines "call" for material), rear empty-pallet return. |
| Ceiling 6.0 m, 12 × 12 m column grid, 0.6 m columns | `hall.*` | Typical electronics-plant clean hall. |
| FFU 1.2 × 0.6 m, 25 % of ceiling cells | `hall.hepa_*` | Standard 4 × 2 ft fan-filter units; ISO 7–8 coverage ratio. |
| Cable trays at 3.4 m, ducts at 4.6 m | `hall.*` | Above machine tops (≤ 2.6 m) with service clearance. |
| ESD floor light grey, roughness 0.32 | `hall.floor` | Typical ESD epoxy; light floor reads the machine light in lights-out mode. |
| Air volumetric density 0.00035 m⁻¹, 0.6 specks/m³ | `hall.air` | "Faintest volumetric if any"; positive-pressure filtered air. |
| Exit markers, safety colours | `hall.markings` | ISO 3864 yellow/black safety; white lane lines. |

## 2. Logistics

| Value | Reason |
|---|---|
| AGV 1.00 × 0.70 × 0.30 m, 1.2 m/s, 0.5 m/s², 1.0 m/s³, 4 per line | Compact latent-lifting AGV class used for line-side material supply. |
| Track cart 0.8 × 0.6 × 1.1 m, 0.8 m/s | Tugger/track-guided cart class. |

## 3. Product

| Value | Reason |
|---|---|
| Corner radius 8.6 mm, edge radius 1.1 mm | Typical flat 6.3" flagship proportions; original design. |
| Stack-up: cover glass 0.60, display 0.65, midplate 0.60, back glass 0.70, adhesive 0.10 mm | Industry-typical; sums with internal cavity to the 8.06 mm body thickness. |
| Frame wall 1.6 mm, display black border 1.35 mm | Typical aluminium middle frame / narrow-bezel OLED. |
| Camera island 30 × 38 mm, R 8, raised 1.8 mm, lenses Ø14/10/10 mm, flash Ø4 mm | Original design (not a copy of any product). Bump excluded from the 8.06 mm body thickness, as manufacturers state it. |
| Internal layout: mainboard 64 × 50 mm L-shaped (32 × 36 mm camera cutout), battery 74 × 64 × 4.6 mm, sub-board 64 × 16 mm, 1.5 mm gaps, 0.6 mm board standoff | Fits the inner cavity (68.6 × 147.9 mm); battery volume ≈ 21.8 cm³ ≈ 4,800 mAh at ~750 Wh/L. |
| 8 × M1.4 × 2.5 mm screws, Ø2.2 head, 2.0 N·cm | Typical phone fasteners (M1.2–M1.4 per brief). |
| BTB 0.35 mm pitch, 40 pins, receptacle 8.2 × 2.3 × 0.8 mm, plug 7.6 × 1.9 × 0.6 mm, 3 connectors, 8 N target (≤ 10 N), 0.25 mm snap travel | 0.35 mm-pitch board-to-board class (brief's assumption); force below the 10 N limit. |
| FPC 0.12 mm thick, 8.6 mm wide, min bend radius 1.0 mm | Typical polyimide flex. |

## 4. PCB

| Value | Reason |
|---|---|
| Board 0.8 mm HDI, dark green soldermask | Typical phone mainboard. |
| Panel 90 × 110 mm with 5 mm rails, one phone set (mainboard + sub-board) per panel | One panel per takt keeps the 6 s heartbeat visible in SMT; 90 mm + 10 mm gap = 100 mm board pitch in tunnel ovens. |
| Components: 1,100 top + 500 bottom; mix 0201 56 %, 0402 30 %, 0603 8 %, 1005 3 %, ICs 3 % | Flagship-class density (1,500–2,000 parts per phone). |
| SoC 12 × 12 mm PoP, 0.35 mm ball pitch; IC table; shield cans; BTB positions | Typical layout; positions are original. |
| Stencil 80 µm, aperture 0.9 × pad, ±8 % brick height | Standard fine-pitch stencil; height scatter is the imperfection pass. |
| Mainboard share 82 % of components | Sub-board carries USB/audio/antenna parts. |

## 5. Machines

| Value | Reason |
|---|---|
| Placement efficiency 0.75, board exchange 1.5 s | IPC-9850 real vs. benchmark rate; single-lane exchange. Gives 90 placements per module per takt → **6 bottom + 13 top modules** (computed by `anim/takt.py`). |
| Gantry 2.0 m/s, 30 m/s², 1500 m/s³ | Linear-motor gantry class. |
| Revolver nozzle circle 42 mm, nozzle stroke 3.5 mm, feeder pitch 10.5 mm, 2 mm tape pitch, 7" reels | Generic collect-and-place head; standard 8 mm tape feeders. |
| Printer 1.25 × 1.50 × 1.45 m, 80 mm/s print, 60°, 55 N, separation 2 mm/s over 2 mm, 5.3 s cycle | Fast fine-pitch printer class (core cycle ≈ 5 s). |
| SPI 1.00 × 1.40 m, 4.8 s; AOI 1.10 × 1.40 m, 40 mm FOV, 0.3 s/FOV, 2 ms strobe; X-ray 1.5 × 1.6 × 1.8 m | Inline inspection class. |
| Reflow 6.5 m (brief: ~6–7 m), 1.45 m wide, 10 + 3 zones of 0.45 m, entry 0.5 m | Board speed = 100 mm / 6 s = 1.0 m/min → 390 s in oven, 270 s heated. |
| SAC305 profile keypoints (peak 245 °C, TAL ≈ 60 s, max ramp 2 °C/s) | Standard lead-free profile within 235–250 °C and 1–3 °C/s. |
| Paste coalescence 0.30 s | Wetting happens in well under a second once liquidus is crossed. |
| Underfill dispense + 3 m cure tunnel (180 s) | Common for phone BGA reliability. |
| UV laser depaneling 1.6 m, 4.6 s | Inline laser depaneling class. |
| Board tester: 2 cabinets × (5 × 4) drawers, 150 × 130 mm pitch, 170 mm stroke, 225 s test + 12 s handling | 40 slots × 6 s = 240 s ≥ 237 s, so exactly one 40-slot tester holds the takt (matches the 40-board testers in the brief). |
| Leak test: pressure decay, 5 + 10 + 10 + 5 s + 6 s handling at 30 kPa → 6 fixtures | Typical IP68 production leak test. |
| Cosmetic dome Ø0.42 m, 12 captures, 4.5 s | Multi-angle dome inspection. |
| Pallet conveyor 0.40 m/s, 1.2 s exchange, pallet 250 × 180 × 15 mm at 300 mm pitch | Twin-belt pallet conveyor class. |
| Final-test durations (20–60 s per test) and 6 s handling | Typical; slots = ceil((test + handling) / takt). |
| Aging 4 h → 2,400 phones in process, 2,520 capacity (2 walls × 10 rows × 126 columns) | 4 h × 600/h = 2,400. Matches "more than 2,400 phones". |
| Pressure hold 60 s (10 pallet positions) | Back-glass adhesive pressure hold. |
| Stage-4 sub-steps (frame load → mainboard → sub-board → cameras → battery → BTB → screws ×2 → speaker → adhesive → back glass → press → hold) and extra test/packaging steps | Industry-typical sequence. Together with SMT and test steps the layout has 105 stations and exactly **49 test stations**. |

## 6. Robots

| Value | Reason |
|---|---|
| SCARA link split 200 + 150 mm (350 mm reach), base 150 × 210 × 180 mm | 350 mm variant within the 250–350 mm class. |
| SCARA joint limits ±140°, ±141°, 150 mm, ±360° | Class-typical. |
| SCARA joint speeds 750 °/s, 900 °/s, 1.4 m/s, 2600 °/s | Class-typical; with 600 °/s the 0.33 s cycle would need > 30 g at the tool, which is not credible. |
| SCARA arch overlap 0.7 | Real standard cycles use arch (gate) motion: horizontal motion overlaps lift and descent. |
| SCARA calibrated: k = 2.45 → J1 ≈ 24,500 °/s², J3 ≈ 44 m/s², jerk time 18 ms | Solved by `anim/calibration.py` so the standard cycle = 0.330 s. |
| Standard-cycle path centre x = 0.28 m (SCARA), x = 0.40 m, z = 0.10 m (6-axis) | Favourable zone, as class cycle times are measured. |
| 6-axis geometry d1 0.327, a2 0.280, d4 0.300, d6 0.064 m | Class-typical compact arm; wrist-centre reach a2 + d4 = 0.58 m. The 0.475 m variant scales the links. |
| 6-axis limits ±230, −115/+113, −205/+55, ±230, ±125, ±400 °; speeds 460/380/280/560/450/750 °/s | Class-typical compact-arm figures. |
| 6-axis calibrated: k = 5.26 → J1 ≈ 36,800 °/s², jerk time 22 ms, Cartesian 4 m/s | Solved so the standard cycle = 0.420 s. |
| Precision: 100 ms vision dwell, 15 mm hover, last 2 mm at 12 mm/s, 50 ms force ramp, 120 ms hold, 40 ms release, 30 mm retract | Within the brief's 50–150 ms dwell; slow final approach per brief. |
| Vacuum cup compression 0.6 mm, 40 ms build / 30 ms release | Bellows-cup class. |
| Settle vibration 5 µm, 28 Hz, 12 s⁻¹ damping | ≤ repeatability, effectively invisible as required. |
| Screwdriver 600 rpm, 0.45 s rundown, 50 ms torque-off | Small-screw electric driver class. |
| Dispense 150 mm/s, Ø0.5 mm bead; dispenser pre-positions during the pallet exchange | Back-cover adhesive dispensing class; 120 mm/s would not fit the 426 mm bead into the takt. |

## 7. Look

| Value | Reason |
|---|---|
| Emission strengths (vision, strobe, screens, stack lights, aging displays) | Tuned for AgX with exposure 0 EV in lights-out mode; screens ~200–400 cd/m² equivalent relative to the vision lights. |
| Bloom threshold 1.0, strength 0.08; vignette 0.14; lateral CA 0.0035; grain 1.5 % | "Very subtle, not noticeable as an effect". |
| Light paths: 8 total, 3 diffuse, 4 glossy, 8 transmission, clamp indirect 8, filter glossy 0.8, no caustics | Keeps CPU render time viable without visible bias in these scenes. |
| PBR values in `materials:` (IOR, roughness, anisotropy, coat) | Plausible measured ranges (anodised Al roughness 0.25–0.4, PC IOR 1.585, glass 1.52, soldermask clear-coat). |
| Per-instance variation 2–6 % | "A few percent between identical parts". |

## 8. Film

| Value | Reason |
|---|---|
| End card 3 s after shot 10 (total ≈ 49 s) | The shot list adds up to 46 s; the end card needs its own hold. |
| Slow-motion factors 8× (placement), 4× (solder wetting, BTB) | 8× would show only 0.19 s of wetting / BTB press in the allotted screen time; 4× shows the whole event. Labelled on screen. |
| Hero assembly shown as a sequence of adjacent stations, each with its own phone | Real lines split these steps into one station per takt; the shot cuts between them. |

## 8b. Render budget (decided under the session's time limit)

| Value | Reason |
|---|---|
| Render 960x540, 2 spp + OIDN HIGH, 30 fps for every cut, light paths 6/2/3/4/4 | The user asked to finish inside one 5-hour usage window on a 4-core CPU (no GPU). Measured 90 s/frame at 1080p/8 spp; the full-quality plan (1440x810, 4 spp, 60 fps macros) projected 11.8 h. These settings fit ~3 h. |
| Final file 3840x2160 @ 60 fps, Lanczos-upscaled and frame-doubled from the 960x540 @ 30 fps render | Keeps the requested deliverable format; the effective detail is that of the render resolution (stated in PROGRESS.md and the hand-off). |
| Shots trimmed: 1 (5 -> 4 s), 3a (2.5 -> 2 s), 3b (3.5 -> 3 s), 5 (4 -> 3.5 s), 9 (4 -> 3.5 s); cut 2b dropped | Brief's trade-off 3; total 43.5 s + 3 s end card. |
| Final MP4 two-pass size-targeted to < 100 MB and committed under `release/` | Git LFS (lfs.github.com) is blocked by the network policy and no available tool can create a GitHub Release; GitHub rejects files > 100 MB. |

### 8c. v2 quality pass (user asked for a 9-10/10 film, overnight)

| Value | Reason |
|---|---|
| Render 1280x720, 6 spp (wide) / 8 spp (macro, medium, slow-motion) + OIDN HIGH, fast GI (AO after 1 diffuse bounce), glossy 2 | Measured on the hero cell (single thread, 720p): 8 spp 155 s -> 126 s with fast GI (-19 %), visually equivalent; adaptive sampling gave no gain at these counts. 1080p/8 spp (345 s/frame) would need ~31 h. |
| Macro cameras stopped down to f/32 and pulled back 1.5-2.2x along their view axis | At 100 mm and ~6 cm focus the thin-lens DOF was sub-millimetre, so every macro cut read as blur. Depth of field at a given magnification depends only on the f-number, so lower magnification + f/32 (no diffraction in a path tracer) makes the connectors, nozzles, joints and needle legible. |
| Printer cut 2a: 35 mm medium view of the squeegee head over the stencil | The previous low cameras were filled by the mirror-steel blade. |
| Cosmetic cut 7b: 35 mm exterior 3/4 view of the dome, starting 0.55 s before the first capture | The in-dome camera only saw the interior lit during the 12 ms strobes (mostly black frames); outside, the phone is seen rising on the lifter into the dome. |
| Glossy-only reflection cards (`lighting.reflection_cards`, render time, placed in units of the focus distance) | Product-photography highlights on glass and metal edges without changing the diffuse light or the lights-out look. Every cut except 6c (rendered before the cards existed). |
| Edit: `gradfun` deband at render resolution before the upscale (`film.deband`, strength 3, radius 32) | 8-bit frames showed contour bands on soft defocused gradients; the filter changes any pixel by at most 2 of 255 levels and leaves detail alone. |
| Edit: unsharp mask after the Lanczos upscale (`film.sharpen`) | Restores edge contrast lost to the 720p render and OIDN. |
| Known: the RF shield-box door panel (cut 8c) travels down to reveal the box interior, so in the cut it reads as the door opening | Fixing it needs a full-height door stroke, which collides with the second rack row; left for a later pass. |

### 8d. v3: de-dreamed look + GitHub Actions render (user: "the video feels like some weird dream")

| Value | Reason |
|---|---|
| `lighting.mode: lit` (bright clean room, exposure -0.8) instead of `lights_out` | The near-black hall (world 0.0004) with spotlight pools made machines float in black voids, which read as a dream. Real footage of unmanned lines shows lit white rooms; "lights-out" describes the unmanned operation. |
| Machine-interior LED ceiling panel per cell in lit mode (`build.cell.lit_panel_w_per_m2: 40`, area light under the roof) | Real machines light their own work area; the two 2 cm LED strips left the cell interiors black. An area light is also far less noisy than emissive strips. |
| No dust specks; glare 0.05, vignette 0.07, chromatic aberration 0.001 | Floating specks, bloom, dark corners and colour fringes all added to the dreamlike feel. |
| Slow-motion sound at real pitch (`slowmo_pitch_factor: 1.0`) | Octave-down machine sound in slow motion is a classic dream cue. |
| Render on GitHub-hosted runners (`.github/workflows/render.yml`): 20 jobs at once (public repository: free, 4 vCPU / 16 GB each), more jobs run in rounds; contiguous cost-balanced frame ranges per job (`tools/ci_plan.py`, costs from the v2 render log) | 20x the cores of the 4-core session container, so the film renders natively at 1080p with 16 (wide) / 24 (macro) samples (`ci` profile) in about 2-3 hours instead of 720p/6-8 spp overnight. The encode job publishes the 4K60 film as a GitHub Release (allowed to the workflow token), which the brief asked for. |

## 9. Audio

| Value | Reason |
|---|---|
| 50 Hz mains hum family | Chinese grid frequency. |
| Levels (HVAC −30 dB, conveyor −34 dB, servo −26 dB), servo base 520 Hz, slow-motion pitch 0.5 | Mix starting points before the −16 LUFS normalisation. |
