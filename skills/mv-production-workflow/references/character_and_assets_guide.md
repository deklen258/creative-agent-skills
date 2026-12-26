# Reusable Universal Assets & Character Refinement Guide

Theme-agnostic reusable asset blueprints, procedural character-acting prototypes, and curated visual benchmarks distilled from verified MV production (e.g., *Shiroi Hata / 白之旗* v3). **Never copy a prior song's color skin or plot**—reuse only the underlying **re-tintable 3D pass pipelines, GPU shader archetypes, continuous-terrain math, and character anatomy/motion standards**.

---

## Part 1: Universal Reusable Asset Library (Re-Tintable & Theme-Agnostic)

### 1. Neutral-Lit Blender 3D Transparent RGBA Loops (`film_transparent=True`)
Render 3D hero elements in Blender EEVEE with **neutral sculpted ivory/silver lighting** so the GPU compositor can re-tint them dynamically (`tint_rgb`) per section/song (twilight crimson, neon cyan, Guofeng ink-gold, dawn apricot, etc.):

- **Lighting Calibration (Prevents Flat White Clip or Muddy Grey)**:
  - `view_transform = "Standard"`, `exposure = +0.32..+0.45`, world ambient low (`~0.35–0.42`) so cloth fold valleys keep sculptural shadow depth (`lum ~ 150–175`) while sunlit ridges hit `220–250` (never clipped flat `255`).
  - Use **raking grazing side key + back edge rim + soft cool shadow fill** (avoid blast-front lights).
- **Universal Seamless 3D Loop Archetypes**:
  1. **Cloth / Banner / Silk Ribbon Loops** *(wide banner on pole, close-up lens-rush fold wave, gentle slow canopy drape, multi-ribbon orbital banners)*: Prefer **multi-octave analytic traveling waves** (`sin(u*k - ph*m)`) over fragile raw Cloth Sim when exact seamless integer-beat loops and hero framing are required.
  2. **3D Atmospheric Particle Loops** *(leaves, petals, snow, feathers, origami birds, sparks)*: Wrap particle positions by integer loop counts (`(x0 + u * span * int_v) % span`) so `frame_0000` and `frame_N` loop seamlessly.
  3. **Beat-Locked 3D Hero Props** *(swaying lamps, dripping faucets, pendulums, clockwork)*: Set sequence length to an exact musical bar multiple (e.g., `45f = 1.50s` for 120 BPM 3/4 waltz; `60f = 2.00s` for 120 BPM 4/4).
- **Mandatory Asset Hygiene**:
  - Always run a **1-frame `--preview` dark-background contact sheet** across all passes before batch rendering (`references/examples/ex_04_3d_neutral_passes_grid.png`).
  - Always **purge stale `frame_*.png` beyond target count** if re-rendering with fewer frames (stale trailing frames break seamless loops and trigger `EYE_SAFE_QA` luminance jumps!).
  - **Programmatic Pixel-Anchor Measurement**: Measure exact pixel coordinates of prop handles/poles/drop points (`alpha > 60` scan) so character hands and splash rings align pixel-for-pixel instead of eyeballing.

### 2. ModernGL GPU Atmospheric & Finishing Shaders (Palette-Driven, Zero Hardcoded Skins)
All modes read uniform `(u_sky_top, u_sky_mid, u_sky_bot, u_sun_col, u_acc_col)` + `(u_rms, u_beat, u_bar, u_onset, u_centroid)`:
- **10 Reusable Atmospheric Shader Archetypes**:
  1. Proscenium spotlight & ambient dust vignette
  2. Volumetric FBM backlit clouds + radial god-rays
  3. Out-of-focus soft ambient bokeh orbs + dusk mist
  4. Intersecting sweeping theatrical stage spotlights
  5. Real-time concentric water-ripple caustics (synced to bar period)
  6. Slanted window light shafts + animated diagonal rain streaks
  7. Twinkling starfield + textured luminous moon/sun disc halo
  8. Cloud sea + audio-reactive `u_centroid` (vocal pitch proxy) aurora/staff ribbons
  9. Rhythmic staccato architectural light pillars (`u_onset` gated)
  10. Radiant sunrise/dawn sunburst + morning dust motes
- **Cinema Finishing Shader (`POST_GRADE_FRAG`)**:
  - High-threshold optical halation bloom (`smoothstep(0.80, 0.99, lum)`, `bloom_str = 0.10..0.14`) — adds glow without blowing out 3D cloth creases!
  - Static screen-space organic paper/canvas fiber weave (`~0.016`, zero temporal flicker) + subtle fine film grain (`0.018`) + gentle vignette.

### 3. Continuous World-Space Terrain & Shot-Pacing Blueprint
- **Zero-Teleport Continuous Scrolling Ground**: NEVER use `%` modulo shift on a non-periodic vertex array (`sin(k * 1.4)` with `% 480` teleports the entire ground on wrap!). Always evaluate terrain analytically as `y = terrain_world(screen_x + scroll_dist)` with monotonic `scroll_dist = t_local * speed` and query exact `ground_y = terrain_world(char_x + scroll_dist)` under the character's feet.
- **High-Freshness Shot Density**: Aim for **4–7 seconds per shot (`~30–40` distinct shots for a 3–4 min song)** aligned strictly to lyric lines/sub-phrases, varying framing scale (macro → close-up → medium → low-angle hero → bird's-eye → panorama) and never repeating identical chorus templates.
- **Variable CJK Serif/Sans Typography**: Verify 100% glyph coverage with `scripts/mv_qa.py fonts` (`NotoSerifSC-VF.ttf` covers JP kana/kanji + Simplified CN with `wght` 200..900).
- **Windows Toolchain Reliability Notes**:
  - `faster-whisper` + PyAV 19+: Resample decoded audio to `16kHz float32` NumPy via `scipy.signal.resample_poly` and pass directly to `model.transcribe(audio_16k, ...)` (avoids `av.open(metadata_errors=...)` crash).
  - FFmpeg rawvideo stdin pipe: Redirect `stderr` to a log file, **never** `stderr=subprocess.PIPE` (deadlocks on Windows once buffer fills).

---

## Part 2: Character Figure & Motion Refinement Standards (Mandatory When Characters Appear)

Whenever an MV features a human/stylized character (silhouette, paper-puppet, anime cutout, or 3D figure), treat character craftsmanship as a **dedicated look-dev & motion gate** before full chunk rendering.

### 1. Unified Silhouette Mask + Single Outer Backlit Rim (Zero Internal Seams)
- **Anti-Pattern**: Stroking head, neck, torso, coat, arms, and legs as separate outlined polygons produces ugly overlapping wireframe seams and detached floating heads.
- **Standard Recipe**: Rasterize ALL character curves/limbs (smoothed with closed Catmull-Rom splines) onto ONE tight local alpha mask `mask`, then derive ONE clean `1.5–2px` directional backlit rim strictly along the outer contour via shifted-mask subtraction (`rim = clip(mask - shift(mask), 0, 255)`).

### 2. Close-Up Profile & Head Anatomy Refinement Checklist
Close-up character portraits/profiles **must** be inspected at zoomed-in crop resolution before batch rendering:
- **Head & Hair Volume**: Full rounded cranium hair mass (never a bald egg dome with a thin stick ponytail); soft downward-curving forehead bangs (`前髪`) + cheek-framing locks (`もみあげ`); 6–8 layered wind-swept hair ribbons of varying lengths/widths including fine flyaway wisps.
- **Facial Profile Proportions**: Subtle brow hollow + tiny delicate eyelash tuft (instantly reads lyrical/feminine) → gentle concave nasal bridge → petite upturned nose tip → softly parted lips → refined chin → clean under-jawline into a **slender proportional neck (`~0.38–0.42` of head depth)** + tailored collar/scarf.

### 3. Physical Grounding & Tempo-Consistency Rules
- **Zero Air-Climbing / Zero Floating Props**: Every standing, walking, climbing, or running character must sit on clearly visible, physically connected architecture (ladder rungs, continuous terrain, solid stair treads, balcony deck), and every held flagpole/prop must connect pixel-accurately to hands AND anchor solidly into ground/roof.
- **Tempo & Amplitude Continuity Across Scenes**: Match locomotion speed and limb amplitude to the MV's emotional register. If a character has a long vertical distance to climb in a lyrical scene, **start mid-stair/mid-way** so they take calm, unhurried steps (`~1.0–1.2s/step`, modest `14–16px` foot lift) matching the rest of the MV rather than rushing double-time with exaggerated high kicks.

### 4. Two Proven Character Locomotion Paradigms

#### Paradigm A — Unified Continuous 2-Bone Analytic IK (`solve_2bone_ik`)
Best for **lyrical strolling, stair climbing, handrail gliding, reaching, and smooth pose transitions** (zero phase-switch snap, zero foot slip!):
```python
import math

def solve_2bone_ik(ax, ay, bx, by, l1, l2, bend_sign=-1.0):
    """Screen-space (+X right, +Y down) 2-bone IK.
    bend_sign=-1.0: forward knee (+X facing); bend_sign=+1.0: downward/backward elbow.
    """
    dx, dy = bx - ax, by - ay
    d = max(abs(l1 - l2) + 2.0, min(l1 + l2 - 1.0, math.hypot(dx, dy)))
    cos_a = max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2.0 * l1 * d)))
    ang = math.atan2(dy, dx) + bend_sign * math.acos(cos_a)
    return ax + l1 * math.cos(ang), ay + l1 * math.sin(ang)
```
- Pin the supporting foot strictly to the exact world tread/ground `(x, y)` (`0.0px` slip), arc the swinging foot smoothly over the edge (`15px` restrained lift for strolling), and drive the front hand along the exact handrail line via the same 2-bone IK solver!

#### Paradigm B — Full-Scene Stepped Stop-Motion (`on 3s = 10fps`, Zero Foot-Skate)
Best for **energetic running/dashing in paper-cut, theatrical, or stylized 2D PVs** where smooth trig-wave leg loops look comical or "treadmill-like":
- Step the **character, scrolling terrain, foreground props, and held 3D banner TOGETHER** on the same stepped clock (`sm_step = f_idx // 3`, `t_sm = sm_step * 3 / fps`, giving exactly **5 stop-motion frames per 0.50s beat** at 120 BPM!).
- Author 5 crisp half-cycle key poses (`Contact -> Down -> Push-Off -> Airborne Leap -> Reach`) where the planted foot moves `+D -> 0 -> -D` across Steps `0 -> 1 -> 2` while the ground scrolls by **EXACTLY `D` pixels per step** → **0px foot-skate**, crisp handmade stop-motion craft jitter (`±1.4px` per step hold), and tile-dust sparks on footstrike!

---

## Part 3: Curated Visual Golden Examples (`references/examples/`)

Inspect these verified benchmarks when calibrating character anatomy, locomotion grounding, and 3D pass shading in future MVs:

1. **Refined Close-Up Side-Profile Silhouette** — `references/examples/ex_01_profile_closeup_refined.png`
   - *What it demonstrates*: Unified smooth Catmull-Rom mask + single outer backlit rim, downward-curving bangs, subtle upper eyelash, petite nose/lips/chin, slender neck, Showa collar & 8-layer wind-swept hair across 3 lighting moods (autumn dusk, rain, dawn).
2. **10fps (on 3s) Zero-Foot-Skate Stop-Motion Rooftop Sprint** — `references/examples/ex_02_stopmotion_run_zero_skate.png`
   - *What it demonstrates*: 5-step half-cycle (`Contact +36 → Down 0 → Push-Off -36 → Airborne Leap → Reach`) locked 1:1 to continuous world-space roof scroll, sculpted mid-calf boots, heroic `-10.5°` tilted 3D banner, and footstrike dust sparks.
3. **Continuous 2-Bone IK Unhurried Maiden Stair Stroll & Balcony Poise** — `references/examples/ex_03_ik_maiden_stroll_balcony.png`
   - *What it demonstrates*: Mid-stair entry for calm `~1.1s/step` pacing matching the MV's strolling mood, tread-welded IK boots (`15px` gentle lift), fingertip handrail glide seamlessly opening into a restrained horizon gesture, solidly anchored 3D flagpole, and open-sky vertical Z-occluded kanji.
4. **Neutral-Lit Re-Tintable Blender 3D RGBA Asset Contact Sheet** — `references/examples/ex_04_3d_neutral_passes_grid.png`
   - *What it demonstrates*: 8 sculpted EEVEE RGBA passes inspected on dark twilight backdrop before batch rendering (luminous `210–235` silk highlights with cool-slate shadow folds, seamless Bezier curved faucet, 3D swaying lamp, tumbling leaves & flapping origami birds).
