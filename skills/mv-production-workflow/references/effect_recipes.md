# Theme-Agnostic Motion & Typography Effect Recipes

Battle-tested golden parameters and minimal code prototypes distilled from verified 2D PV production. **All formulas below are strictly theme-agnostic**—re-skin colors, fonts, strokes, carrier shapes, and motifs to match the new song's original art direction, and scale time/frame constants to the project's target `fps` and canvas dimensions `(W, H)`.

---

## 1. $C^2$ Silky Gimbal & Beat/Lyric Zoom Breathing

Eliminates sawtooth resets and jerky camera cuts while preserving musical punch.

- **Verified Golden Ranges (`1080p @ 30fps` baseline)**:
  - Base trajectory Gaussian smoothing: `sigma_base = 14.0 * (fps / 30.0)` (~`0.47s`)
  - Beat/lyric impulse smoothing: `sigma_pulse = 4.0 * (fps / 30.0)` (~`0.13s`)
  - Bar anticipation dip lead: `lead_frames = max(1, round(0.133 * fps))` (`4` frames at 30fps)
  - Dynamic zoom breathing range: `zoom ∈ [0.76, 1.58]` (verses gentler `~0.92–1.18`, choruses `~1.15–1.50`)
  - Safe pan & rotation bounds: `pan_x ∈ [-0.107 * W, +0.107 * W]`, `pan_y ∈ [-0.134 * H, +0.134 * H]`, `rot_deg ∈ [-3.5°, +3.5°]`
  - Outro identity ramp: `sigma_outro = 16.0 * (fps / 30.0)` settling smoothly to `(z=1.0, px=0, py=0, rot=0)` before the outro buffer.

```python
import numpy as np
from scipy.ndimage import gaussian_filter1d

def build_silky_camera(raw_px, raw_py, raw_z, raw_rot, beat_imp, bar_imp,
                       lyric_onsets, n_frames, fps=30.0, W=1920, H=1080,
                       outro_start_sec=None):
    s = fps / 30.0
    cam_px  = gaussian_filter1d(raw_px,  sigma=14.0 * s, mode="nearest")
    cam_py  = gaussian_filter1d(raw_py,  sigma=14.0 * s, mode="nearest")
    cam_z   = gaussian_filter1d(raw_z,   sigma=14.0 * s, mode="nearest")
    cam_rot = gaussian_filter1d(raw_rot, sigma=14.0 * s, mode="nearest")

    # Anticipation dip before bar downbeat + vocal line onset surges
    lead = max(1, int(round(0.133 * fps)))
    pre_dip = np.roll(bar_imp, -lead)
    pre_dip[-lead:] = 0.0

    lrc_imp = np.zeros(n_frames, dtype=np.float32)
    surge_len = max(2, int(round(0.267 * fps)))
    for t0, is_climax in lyric_onsets:
        fi = int(round(t0 * fps))
        if 0 <= fi < n_frames:
            lrc_imp[fi:min(n_frames, fi + surge_len)] += (0.11 if is_climax else 0.055)

    pulse = gaussian_filter1d(
        0.050 * beat_imp + 0.045 * bar_imp - 0.030 * pre_dip + lrc_imp,
        sigma=4.0 * s, mode="nearest"
    )

    outro_mask = np.ones(n_frames, dtype=np.float32)
    if outro_start_sec is not None:
        ramp_idx = max(0, int(round((outro_start_sec - 2.0) * fps)))
        outro_mask[ramp_idx:] = 0.0
        outro_mask = gaussian_filter1d(outro_mask, sigma=16.0 * s, mode="nearest")

    cam_z   = np.clip(1.0 + (cam_z - 1.0 + pulse) * outro_mask, 0.76, 1.58)
    cam_px  = np.clip(cam_px  * outro_mask, -0.107 * W, 0.107 * W)
    cam_py  = np.clip(cam_py  * outro_mask, -0.134 * H, 0.134 * H)
    cam_rot = np.clip(cam_rot * outro_mask, -3.5, 3.5)
    return cam_px, cam_py, cam_z, cam_rot
```

---

## 2. 4-Layer Z-Parallax Depth Stack (Crisp 2.5D Without Blur)

Gives strong spatial depth even when `blur = 0` is enabled.

| Layer | Role | Zoom Delta Multiplier | Pan Multiplier | Compositing Order |
| :--- | :--- | :--- | :--- | :--- |
| **L1 — Deep Background** | Counter-parallax grids, sky, textures | `0.72x` (`1 + 0.72*(z-1)`) | `0.48x` | Rendered first inside scene |
| **L2 — Main World** | Primary scene geometry / motifs / `字景融合` mid-text | `1.00x` | `1.00x` | Rendered second inside scene |
| **L3 — Frame-Break Foreground** | Corner silhouettes, passing shapes, Z-tunnel words | `1.45x–2.10x` | `1.45x–2.10x` | Rendered third inside scene (can occlude `字景融合` text) |
| **L4 — Top Protected Overlay** | Primary narrative subtitles & persistent HUD | `0.00x` (locked) | `0.00x` | Rendered **ONCE AFTER** `(Scene A ↔ Scene B)` morph |

---

## 3. Non-Overlapping Shared-Camera Cross-Morph & Preset 5 Element-Reassembly Engine

### 3A. Shared-Camera Cross-Morph Invariant
Prevents double-jump cuts and mid-transition layout flipping while keeping transitions `EYE_SAFE_QA` compliant.
- **Half-window**: `MORPH_HALF = 0.22s–0.34s` (total `0.44s–0.68s`; wider `±0.28s–0.34s` recommended when transitioning between high-contrast brightness scenes so `|ΔLuma|` stays well below `10.0`).
- **Mandatory spacing assertion**: `assert boundary[i + 1] - boundary[i] > 2.2 * MORPH_HALF`.
- **Eye-Safe Cross-Dissolve Curve**: Use **cosine blend** `e_blend = 0.5 - 0.5 * cos(pi * u)` (peak slope `π/2 ≈ 1.57`, cutting peak `|ΔLuma|` nearly in half vs quintic `1.875`) for the base `(Scene A ↔ Scene B)` image blend and feathered curtain wipes, while reserving `ease_in_out_quint(u)` for the 240-node particle swirl choreography.
- **Shared camera rule**: Compute `(px, py, z, rot)` ONCE for frame `f_idx`, render `img_a = render_scene(motif_a, ..., cam)` and `img_b = render_scene(motif_b, ..., cam)` with the **exact same camera state**, blend via `e_blend`, overlay the Element-Reassembly Morph (if enabled), and only THEN draw L4 primary subtitles on top.

### 3B. Preset 5 — 240-Node Element-Reassembly Morph Engine
Elements detach from Scene A's silhouette, swirl smoothly along polar vectors, and snap seamlessly into Scene B's exact silhouette—zero blur, zero white flash, eye-safe luminance.

- **Verified Golden Parameters**:
  - Node count: `N_NODES = 240` deterministic geometric anchor points `(xy[N,2], sizes[N], colors[N])` sampled along each scene's primary silhouette (cached per motif).
  - Position easing: quintic smoothstep `e = ease_in_out_quint(u)`.
  - Midpoint polar swirl peak: `swirl = math.sin(u * math.pi)`, screen-center tangential rotation `ang = swirl * 0.48` rad (`~27.5°`).
  - Connecting vector threads: link adjacent reassembling nodes `(i -> i+2, step=4)` with `line_width = max(1.2, 1.6 * H / 1080)` and `alpha = 0.34 * swirl`.
  - Midpoint element swell & color handoff: `sz = (sz_a*(1-e) + sz_b*e) * (0.85 + 0.55 * swirl)`; swap node color cleanly at `e >= 0.5`, alpha `0.88`, local spin `rot = ang * 3.0 + i * 0.17`.
  - **Reskin Carrier Shapes Per Song**: Replace the default shard polygon with song-native shapes—petals (ballad/Guofeng), ink droplets (calligraphy), pixel blocks (chiptune/glitch), stars/sparkles (pop), musical notes, or geometric diamonds/bars (electronic/editorial).

```python
import math
import numpy as np

def ease_in_out_quint(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return 16.0 * (u ** 5) if u < 0.5 else 1.0 - ((-2.0 * u + 2.0) ** 5) * 0.5

def compute_reassembly_nodes(xy_a, sz_a, col_a, xy_b, sz_b, col_b, u: float, W=1920, H=1080):
    """Return per-frame reassembling node positions, sizes, rotations, colors, and swirl intensity."""
    u = max(0.0, min(1.0, u))
    e = ease_in_out_quint(u)
    swirl = math.sin(u * math.pi)
    cx, cy = W * 0.5, H * 0.5

    px = xy_a[:, 0] + (xy_b[:, 0] - xy_a[:, 0]) * e
    py = xy_a[:, 1] + (xy_b[:, 1] - xy_a[:, 1]) * e

    ang = swirl * 0.48
    ca, sa = math.cos(ang), math.sin(ang)
    rx, ry = px - cx, py - cy
    fx = cx + rx * ca - ry * sa
    fy = cy + rx * sa + ry * ca

    sz = (sz_a * (1.0 - e) + sz_b * e) * (0.85 + 0.55 * swirl)
    rot = ang * 3.0 + np.arange(len(sz)) * 0.17
    cols = col_b if e >= 0.5 else col_a
    # Draw subtle connecting threads (alpha = 0.34 * swirl) + song-native carrier shapes at (fx, fy, sz, rot, cols)
    return fx, fy, sz, rot, cols, swirl
```

---

## 4. Millisecond Per-Character Pop-In & Echo Ring (KRC / Whisper-Aligned)

Delivers crisp, musical per-character kinetic typography with zero premature reveal.

- **Strict onset**: If `el = t - t_ch < 0.0`, skip drawing the character completely.
- **Pop-in duration**: `0.20s` (`u = clamp01(el / 0.20)`), using `ease_out_back(u)` with `c1 = 1.70158`.
- **Overshoot scale**:
  - Hero / Chorus slam: `pop_scale = 1.55–1.85`, settling to `1.00` (`+0.08` while actively sung `0 <= el <= d_ch + 0.06`, else `+0.03 * beat_imp`).
  - Verse / Editorial line: `pop_scale = 1.22–1.38`.
- **Expanding hollow echo ring** *(opt-in for high-energy lines)*: Active while `u < 0.85`; scale `1.05 + 0.85 * u`, alpha `215 * (1.0 - u) * fade`, stroke `max(2, round(3 * H / 1080))`.
- **Active-syllable accent flash**: Use accent fill color while `is_sung_now and u < 0.72`, then settle cleanly to primary fill color; fade line out smoothly over the final `0.16s`.

```python
def ease_out_back(u: float, c1: float = 1.70158) -> float:
    c3 = c1 + 1.0
    return 1.0 + c3 * ((u - 1.0) ** 3) + c1 * ((u - 1.0) ** 2)

def char_pop_scale(el: float, d_ch: float, beat_imp: float, pop_scale: float = 1.60) -> float:
    u = max(0.0, min(1.0, el / 0.20))
    is_sung = (0.0 <= el <= d_ch + 0.06)
    if u < 1.0:
        sc = pop_scale - (pop_scale - 1.0) * ease_out_back(u)
        return max(0.88, min(pop_scale + 0.15, sc))
    return 1.0 + (0.08 if is_sung else 0.03 * beat_imp)
```

---

## 5. Climax Burst & Editorial Typography Archetypes (Reskin Per Song)

Use selectively on choruses, drops, or hook lines—never spam across quiet verses.

- **Wireframe Rush**: Hollow stroked glyph rushes from `2.15x → 1.00x` over `0.24s` with damped overshoot, then snaps to solid fill.
- **Split-Blade Slice**: Diagonal/horizontal cut separates top & bottom glyph halves by `±0.18 * font_size`, snapping together cleanly on beat over `0.18s`.
- **Z-Axis Tunnel Stagger**: Peripheral background/foreground keywords rush radially past screen corners at `1.6x–2.2x` parallax depth on downbeats.
- **Editorial Poster Layouts** *(map 1–2 per section for visual variety)*:
  - *Dual-Row Ghost Wall*: Oversized low-opacity echo backdrop behind crisp foreground hero text.
  - *Center Mega-Slam*: Dominant hero phrase (`~10%–18%` canvas height) anchored at center with a song-native geometric ribbon or accent bar.
  - *Reticle / Frame-Locked*: Centered phrase framed by song-native corner marks/brackets.
  - *Angled Stamp / Ribbon*: Tilted (`±3° to ±6°`) kinetic band for sharp rhythmic punctuation.

---

## 6. High-Energy Kinetic & Graphic GPU Transition Library (12 Theme-Agnostic Recipes)

For high-BPM Electronic, Vocaloid, Rock, or Kinetic Typography PVs where **Preset 1 (Eye-Safe) and Preset 2 ($C^2$ Silky Gimbal) are intentionally disabled** (globally or on high-energy sections). Built for pure **ModernGL GLSL 330 + Blender EEVEE** pipelines (zero Remotion/Hyperframes), strictly theme-agnostic via `u_bg_col`, `u_drip_col`, `u_sh_col` uniforms.

- **Kinetic Pacing Grammar**: Replace linear/smooth fades with steep **`Expo.Out` / `Quart.InOut` curves**, **19-tap shutter velocity/spin motion blur**, **2–4 frame Hit-Stop holds** for legibility, and **pure-white highlight mix** (`mix(lifted, vec3(1.0), w_fac)`) instead of raw RGB multiplication (which causes muddy yellow/cyan saturation clipping on vivid backgrounds).
- **The 12 Reusable GPU Transition Archetypes** *(visual benchmarks archived in `references/examples/ex_05_transitions_T01_T06.png` & `ex_06_transitions_T07_T12.png`)*:
  1. **Directional Whip-Blur & Double-Exposure Cross-Slam**: 19-tap directional velocity blur (`vel_a/vel_b`) + opposing double-exposure UV ghost offset (`±0.045 UV`) bridging 3D hard-lit scenes into bold 2D typography.
  2. **Spin-Zoom Overexposure Flash Return**: Aggressive radial zoom (`1.0→4.2x`) + spin blur (`-0.26 rad`) peaking in a clean 2–3 frame pure-white highlight blow-out back into 3D/2D hero shots.
  3. **Pixel-Mosaic Collapse → Polar Starburst**: Quantize `floor(uv * grid) / grid` stepping `220 → 22` blocks into a bright circular orb, hold 3–4 frames, then explode outward with spinning tapered polar beams & concentric shockwave rings.
  4. **Polar Implosion + Manga Halftone Starburst Flash**: Spin-implode Scene A to center, then erupt cel-shaded 3D/2D hero objects over GPU polar **Halftone dot-screen wedge rays** (`dot_freq ~74`, radial falloff, foreground diff-keying so rays sit cleanly behind subjects) + 2-frame white impact flash.
  5. **Whip-Out + Multi-Layer Translucent Liquid Wave Rise**: Horizontal shutter-blur whip clearing Scene A while 4 phase-offset translucent sine waves (with bright foam crest strokes) surge up from bottom carrying buoyant Scene B elements.
  6. **Turbulent Liquid Corrosion + Ink-Splash Burst**: 4-octave FBM UV warp + metaball threshold erosion (`smoothstep` foam frontier) boiling Scene A away while a dynamic foreground vessel/cloud burst & radial spinning droplets wipe into Scene B.
  7. **Sticky Viscous Liquid Drip Curtain Wipe (SDF Metaball Capsules)**: Use **18 vertical rounded SDF capsules** (`sd_vcap`) merged with smooth-min (`smin(..., k=0.036)`)—NOT high-frequency sine sums (which produce spiky sawtooth edges)—pouring down to seal the frame briefly (`u=0.46..0.54`) then draining downward via inverted `d_void` valleys + detached falling teardrop beads.
  8. **Vertical Wax-Melt Displacement → Beat Flash → 3D Perspective Tunnel**: Column-wise multi-frequency upward UV pull (`v_uv.y += melt * col_drip`) liquefying crisp typewriter/editorial text downward into glossy icicle strands, snapping through a 3-frame white flash into a wide-angle (`FOV 84°`) 3D perspective text corridor.
  9. **3D Tunnel Spherical Fisheye Bulge + Mirror-Water Flip**: Barrel/fisheye lens compression (`p / (1 + 1.45*bulge*r²)`) + gentle center twist paired with a rippling bottom 23% horizontal mirror-water floor plane reflecting the tumbling flip.
  10. **Retro Scanline Glitch & Geometric Rhombus Matrix Split**: Horizontal strip jitter (`floor(uv.y * 46)`) + RGB horizontal offset + analog scanlines snapping cleanly to a minimalist centered square that rotates `45°` and horizontally clones into a cascading wireframe diamond lattice.
  11. **GPU Raymarched 360° Sweeping Infinite Flat Long Shadow → Spiral Vortex**: 160-step screen-space raymarch along `-u_dir` over an RGBA title sprite casting a razor-sharp aliasing-free flat long shadow that rotates `360°` as the title spins out into an exponential Archimedean spiral vortex (`r = a*(exp(b*u)-1)`).
  12. **Mega-Text Whip → Negative-Space Cutout Banner → Anime Radial Speedline Portal Dive**: Oversized shadowed whip-pan slamming into an inverted pure-white horizontal banner with tilted background-colored cutout letters, immediately triggering procedural manga radial speedlines (`135` hashed angular spokes) + shrinking 3D diamond portal dive.

```glsl
// Golden Prototype: Smooth Rounded SDF Viscous Drip Curtain (Zero Sawtooth Spikes!)
float sd_vcap(vec2 p, float x0, float y0, float y1, float r) {
    float cy = clamp(p.y, min(y0, y1), max(y0, y1));
    return length(p - vec2(x0, cy)) - r;
}
float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}
// Merge base sheet `p.y - sheet_bot` with 18 `sd_vcap` columns via `smin(..., 0.036)` for pour-in,
// and merge top void `p.y - sheet_top` with inverted `sd_vcap` columns for glossy drain-out webbing!
```

---

## 7. 3D Mixed-Media Match-Cut Chains, Polarity Inversions & AE Optical Finishing

Distilled from 1:1 Blender 5.3 + ModernGL recreation of high-craft 3D/AE mixed-media PVs (e.g., `p.h.` 3D casino/traffic-light/chains study; visual benchmark archived in `references/examples/ex_07_3d_matchcut_1to1_study.png`).

- **Circular / Iconic Prop Match-Cut Chain (Visual Threading Across Unrelated Worlds)**:
  - Anchor the audience's eye on **one recurring geometric silhouette** (e.g., a spinning circular disc / token) positioned at dead center across hard cuts so wildly different 3D worlds fuse effortlessly:
    `Macro Tabletop Prop (DOF) → Concentric Radial Kaleidoscope → Sky Falling Prop → Blazing Solar Orb → Glowing Traffic-Light Lens → Spotlight Floating Disc → Backlit Matte Sphere → Clenched Silhouette Fist`.
  - **Rule**: Keep the outgoing circular object and incoming circular anchor within `±5%` screen radius and `<30px` center offset across the cut frame; pair with a 2-frame optical bloom flash when jumping between dark and bright worlds.
- **Hard-Beat Lighting Polarity Inversion (`Dark Spotlight → Blinding Backlit Fog Silhouette`)**:
  - Hold the **exact same 3D architectural geometry and camera angle** across a musical snare/drop beat, while flipping lighting polarity instantaneously: dark obsidian void + sharp overhead `/\` spotlight on white blocks → blazing misty high-key backlit sky (`world strength ~1.45`) turning those exact blocks into stark dark silhouettes. Zero camera jump, maximum emotional shock.
- **Narrative Symbol Callback Transformation**:
  - Introduce a benign everyday graphic icon early (e.g., a glowing green Emergency Exit sign over cash bills), re-introduce it mid-clip as a full-screen backlit transition wipe sliding over dark 3D metallic chains, and pay it off in the finale transformed into a **menacing matte-black blood-red glowing icon** on dark textured felt with horizontal-slice RGB glitch credits above it.
- **Blender 5.3 + GPU Optical Finishing Pairings**:
  - **Macro Tabletop Shallow DOF**: Overhead `48–52mm` lens with `f/1.0–1.15` aperture tracking the exact dynamic distance `(cam.location - hero_prop.location).length` so background props melt into warm bokeh whenever the hero prop bounces toward camera.
  - **Pure Unlit Silhouette Materials**: For stark black 3D foreground silhouettes against bright/colored grunge backdrops (e.g., clenched fist behind chrome chains), use an `Emission(color=(0,0,0), strength=0.0)` shader rather than dark `Principled BSDF` (which catches unwanted grey specular highlights).
  - **Micro-Glitch Beat Accents**: Drop a 4-frame desaturated retro pixel-mosaic (`blocks_y ~52`, `sat ~0.32`, radial chromatic aberration `0.015`) or horizontal-strip credit slice glitch (`5` random `3–11px` strips rolled `±14px` with `±3px` R/B channel shift) strictly on percussion transients.
  - **AgX Emissive Guard**: When rendering glowing emissive 3D housings (traffic lights, neon signs) in Blender EEVEE, use `AgX` tone-mapping with conservative exposure (`-0.25..0.0`) and add optical bloom in the GPU post-shader (`bloom_thr ~0.58`) so 3D bevels and side hoods never clip to flat blown-out yellow/white.
  - **Bullet-Time Free-Fall Speed-Ramp + `ZYX` Disc Rotation & Recessed Occlusion**:
    - Never drop flat 3D discs on a uniform linear fall or default `XYZ` Euler (where world `Z` spin turns a camera-facing cylinder sideways edge-on!). Set `obj.rotation_mode = 'ZYX'` so local `Z` spins the circular face in-plane like a wheel first, `Y` adds subtle 3D bank, and `X` (`rx ~80–87°` face-on or `54–68°` tilted oval) keeps the face cleanly readable throughout bullet-time.
    - Pair a **real perforated 3D faceplate cavity** (chip drops physically behind the aperture rim so entry/exit occlusion is 100% geometric) with **8× velocity contrast**: fast gravity entry (`dz ~0.22/f` with motion blur) → crisp weightless slow-mo suspension (`dz ~0.013–0.018/f`, razor sharp) → explosive gravity resume out the bottom rim (`dz ~0.30+/f`) chased by a 4-frame motion-blurred camera whip-pan.
  - **AE Beat-Slam Impact Physics (`END` Shutter Motion Blur + Overshoot/Recoil + 1-Frame Pre-Cut Impact Flash)**:
    - In Blender EEVEE (`BLENDER_EEVEE_NEXT`), set `motion_blur_position = 'END'` (equivalent to After Effects `-180°` shutter phase) and `motion_blur_steps = 4` (prevents fast-moving sharp tips from tearing into detached ghost specks!), bake `LINEAR` keyframes across the full shot, and let F-curves drive sub-frame blur. With `'END'` shutter, a sudden beat-hit slam (`f_beat`) streaks violently into frame from behind and locks razor-sharp ON the exact beat frame instead of lagging half a frame late.
    - Choreograph high-impact beat drops as a **4-stage kinetic pulse**: (1) dead-calm anticipation (`f_beat - 5..-1`), (2) 1-frame explosive surge (`f_beat`) + 1-frame wide overshoot (`f_beat + 1`) + 1-frame sharp recoil hit-stop (`f_beat + 2`), (3) slow tense inward buildup during the vocal dip, and (4) **1-frame stark color-flip crush lock** (`f_drop - 1`, e.g., blood-crimson sky as fingers snap completely shut) slamming directly into the hard-cut bass explosion (`f_drop`) with staggered motion-blurred foreground props (`+12%` exposure punch + `0.016` radial chromatic aberration + exponential camera shake `exp(-i * 0.65)`).
