---
name: mv-production-workflow
description: Reusable end-to-end MV production, 1:1 reference recreation, and original 2D PV workflow separating strict engineering/QA iron laws (audio/KRC or Whisper-aligned millisecond sync, zero-glitch rendering order, lossless assembly, blind review, no static AI background shortcuts) from freely overridable per-section aesthetic presets, a theme-agnostic golden-parameter effect recipe library (references/effect_recipes.md), and a bundled standard QA script (scripts/mv_qa.py). Use whenever the user asks to plan, storyboard, create, recreate, refine, review, or optimize a music video (MV) or 2D PV in a new session. Enforces mandatory interactive selection/confirmation gates for format, per-section presets, storyboard, environmental fallbacks, and visual/dynamic look-dev preview before full chunk rendering.
---
# MV Production Workflow

A unified workflow for **Mode A (1:1 Reference MV Recreation & Dual-Track Refinement)** and **Mode B (Original 2D / Kinetic PV Production)**. It strictly separates **non-negotiable engineering iron laws** (preventing desync, cut glitches, and lazy static-image shortcuts) from **opt-in, per-section overridable aesthetic presets** and **theme-agnostic motion/typography recipes** (`references/effect_recipes.md`), backed by a bundled QA CLI (`scripts/mv_qa.py`).

## Bundled Resources

- **`references/effect_recipes.md`**: Theme-agnostic golden parameters & minimal code prototypes (C² silky gimbal, beat/lyric zoom breathing, 4-layer Z-parallax ratios, cosine/shared-camera morphs, millisecond KRC/Whisper pop-in overshoot easing, and climax burst archetypes). Load when enabling any proven preset/effect so motion feel hits the target on the first pass without copying previous songs' visual skins.
- **`references/character_and_assets_guide.md`** *(+ visual benchmarks in `references/examples/`)*: Theme-agnostic reusable asset blueprints (neutral-lit re-tintable Blender 3D RGBA loops, 10 GPU atmospheric shader archetypes, continuous world-space terrain math, Windows FFmpeg/PyAV/Whisper reliability notes) AND mandatory **Character Figure & Motion Refinement Standards** (unified mask + outer rim silhouette, close-up profile anatomy checklist, continuous 2-bone analytic IK grounding, 10fps zero-skate stop-motion sprint, and 4 curated visual golden examples). Load whenever an MV includes characters or hybrid 3D/GPU assets.
- **`scripts/mv_qa.py`**: Standard CLI QA tool (`fonts`, `probe`, `eye-safe`, `camera`, `contact-sheet`) with automatic FPS/resolution threshold scaling. Run this directly instead of rewriting QA scripts from scratch.

## Standard Operating Steps (Mandatory Gate Workflow)

Never skip user selection/confirmation to jump straight into rendering code or batch generation. Follow these 5 steps in order:

1. **Audio, Reference, Lyric & Original Concept Alignment (Plan + Reasoned Options)**:
   - **Audio, Reference & Lyric Grounding**:
     - *Mode A*: Inspect the reference video first to verify exact cut timestamps, resolution/fps, and dominant HSV peaks.
     - *Mode B*: Measure exact BPM, beat grid, and real breakdown windows via `scipy` on the original audio, and inspect available **KRC** (per-character) or **LRC** (per-line) lyrics. If only line-level `.lrc` is provided, wait until the user confirms per-character sync in Step 2 before running local `faster-whisper` forced alignment (`word_timestamps=True` + language mora/syllable weighting + text-matched LRC guardrails)—unless already requested upfront. Never linearly guess character timing.
   - **Anti-Template Originality & Shot-Density Clause**: For every new original song, design a **brand-new visual motif system, color palette, camera personality, transition metaphor, and typographic language** native to that song's genre and lyrics. Never recycle previous songs' visual skins (e.g., obsidian-gold, blueprint grids, hazard tape, or HUD brackets) unless the user explicitly asks to reuse them. Plan an explicit **section energy curve** (verse vs. pre-chorus vs. chorus vs. breakdown) AND sufficient **shot density (`~4–7s/shot`, ~30–40 distinct camera compositions for a 3–4 min song)** so long verses/choruses stay visually fresh with varied framing scales instead of lingering statically on one scene.
   - **Music-Dimension Preset Heuristics (With Rationale)**: Never blindly turn all presets on or all off. Evaluate **BPM, energy contrast, narrative density, and texture**, and give a **one-line rationale** for each recommended setting (supporting **global baseline + per-section overrides**):
     - *Ballad / Acoustic / Lo-Fi / Dream-Pop*: Disable `blur=0` (allow bokeh, grain, halation), Restrained (`图像 > 字幕`) typography, gentler camera, optional artistic outro.
     - *High-BPM Electronic / Vocaloid / Rock*: Dynamic push-pull gimbal + Overdrive (`极限冲击`) or `字景融合` on choruses, keeping verses restrained/breathable.
     - *Glitch / Punk / Experimental / Hyperpop*: Disable Eye-Safe and $C^2$ silky gimbal in favor of intentional hard cuts, handheld shake, whip-pans, or chromatic glitch.
     - *Guofeng / Traditional / Theatrical*: Ink/calligraphy texture or layered parallax with vertical/editorial `字景融合` typography; allow soft ink wash on verses and sharp stroke accents on choruses.
     - *Retro Jazz / CityPop / Minimalist Graphic*: Crisp Hard-Edge & Eye-Safe (or subtle warm film grain) with rhythmic editorial typography and clean geometric parallax.
   - **Present Selectable Workflow & Preset Options**: Never silently lock in format, presets, or effects. Present all configurable items with your reasoned recommendation plus alternatives:
     1. **Production Mode**: Mode A (1:1 Reference Recreation) vs. Mode B (Original 2D / Kinetic PV)
     2. **Resolution & Frame Rate**: `1920x1080 @ 30fps` (default), `1080x1920` vertical, `2.35:1` widescreen, `24fps` film/anime, `60fps` high-frame-rate, or custom
     3. **Lyric Sync Mode**: Official KRC per-character / LRC + `faster-whisper` vocal forced alignment / line-level LRC / instrumental (no lyrics)
     4. **Optional Aesthetic Presets (Global Baseline + Optional Per-Section Overrides)**:
        - **Preset 1 (Crisp Hard-Edge & Eye-Safe / `blur=0`)**: On / Off / Per-Section (e.g., soft verse → crisp chorus)
        - **Preset 2 ($C^2$ Silky Gimbal & 4-Layer Z-Parallax)**: On / Off / Per-Section / Custom
        - **Preset 3 (Kinetic Typography Intensity)**: Restrained (`图像 > 字幕`) / Overdrive (`极限冲击`) / `字景融合` / Per-Section Mix
        - **Preset 4 (Pure-Black Outro Lock)**: On / Off
        - **Effect Recipe Modules (`references/effect_recipes.md`)**: Explicitly list which theme-agnostic mechanics are recommended to reskin vs. built brand-new.
     5. **Visual Direction, Section Energy Curve & Storyboard**: Confirm or adjust the original motif system, palette, transitions, and lyric-aligned cut table.
2. **Wait for User Selection & Confirmation (Hard Gate 1 — Concept & Presets)**:
   - Actively prompt the user to **select or confirm** all options above before writing rendering code or generating batch videos. Use interactive multiple-choice prompts when available (or a compact decision table) so confirmation takes one low-friction round.
   - **No Silent Degradation Rule**: If any runtime/environment blocker occurs during preparation or rendering (e.g., `faster-whisper` unavailable/offline requiring fallback to `scipy` vocal-band `300–3400 Hz` onset alignment or line-level LRC; missing font glyphs requiring an alternate font; or forced resolution/fps adjustment), **pause and ask the user to choose the fallback option** rather than silently degrading.
3. **Visual & Dynamic Look-Dev Preview (Hard Gate 2) → Parallel Chunk Production**:
   - **Font Check, Character Refinement & Look-Dev Preview (`scripts/mv_qa.py fonts`)**:
     - First run `python3 scripts/mv_qa.py fonts --font <path> --lyrics <file>` to verify 100% lyric glyph coverage (zero tofu boxes `□`). If glyphs are missing, ask the user before swapping fonts.
     - **3D/Procedural Asset Dark-Backdrop Pre-Check**: If rendering Blender 3D RGBA passes or sprite loops, render a 1-frame `--preview` grid composited onto a dark backdrop FIRST to verify lighting/shading contrast, and purge any stale frames beyond target loop count before batch rendering.
     - **Mandatory Character Figure & Motion Refinement Gate** *(whenever characters appear — see `references/character_and_assets_guide.md`)*:
       - Render dedicated **zoomed-in close-up stills** for every hero character portrait/profile to verify unified smooth silhouette mask + single outer backlit rim (zero internal seams), natural hair volume/bangs, refined facial profile & neck proportions.
       - Render **isolated 5–7s dynamic test clips** for every character locomotion shot (walking, stair climbing, running, dancing) to verify **zero air-climbing / zero floating / zero terrain-wrap teleport / zero foot-skate**, accurate prop-to-hand pixel anchoring, and **tempo/amplitude consistency** with the rest of the MV (use continuous 2-bone IK for calm lyrical strolling/stairs, or full-scene stepped stop-motion `on 3s = 10fps` with 1:1 foot-to-scroll lock for energetic stylized running).
     - Render **3–5 diagnostic keyframes** (verse typography, chorus climax, exact cut/transition frame, character close-up, and `字景融合` frame if used) **plus a default 6–8s dynamic preview clip** spanning one chorus vocal phrase and a scene transition (to verify camera feel, char-pop timing, `EYE_SAFE_QA`, and transition smoothness).
     - Fix any defect immediately, then show the keyframes (and dynamic preview clip(s)) to the user for quick look-dev confirmation before full chunk rendering. The user may **one-click skip** the clip (or full look-dev gate) when requesting straight-through rendering (agent still performs full autonomous visual look-dev & fixes internally).
   - **Parallel Chunk Rendering**: Work in isolated directories and cap concurrent render workers at **2** (per **~40–60s** chunk, scaled to target fps—e.g., `~1,200–1,800f` at 30fps). Always verify/kill stale interrupted render processes before retrying.
   - Enforce all **Zero-Glitch Rendering & Compositing Invariants** below and validate every chunk with `scripts/mv_qa.py probe`.
4. **Run Independent Blind Review & Automated QA (Reject on Defect)**:
   - Run `scripts/mv_qa.py` (`probe`, `contact-sheet`, plus enabled `eye-safe` / `camera` checks) against the **muxed H.264 `yuv420p` MP4**.
   - Visually inspect side-by-side reference frames (Mode A) or the **16-frame blind-review contact sheet** covering mid-word character pops and exact cut/transition frames (Mode B). Reject and fix on any defect before promotion.
5. **Lossless Assembly, Cleanup & Final Delivery**:
   - Concatenate verified chunks losslessly (`-c:v copy`) and mux continuous original audio (`AAC 48kHz / 320kbps 2ch`; preserve the original audio tail envelope on full-length tracks, applying a smooth tail fade-out only when trimming a clip or when Preset 4 pure-black outro requires it).
   - Verify exact total frame count, multi-point OpenCV decode, and SHA-256 checksum via `scripts/mv_qa.py probe`; immediately delete intermediate chunk MP4s while keeping the prior master backup until promoted.

---

## Part 1: Engineering Iron Laws (Always Enforced, Zero Aesthetic Lock-In)

1. **Master Technical Spec & Consistency**: Resolution and frame rate are **configurable project variables** set in Step 1 (default `1920x1080 @ 30fps`, freely adjustable for `1080x1920` vertical, `2.35:1` widescreen, `24fps` film/anime, or `60fps` high-frame-rate). Output H.264 `yuv420p`; every chunk and final master must strictly match target resolution, frame rate, and exact total frame count (sum of chunks) with zero drift; mux continuous original audio (`AAC 48kHz 2ch`), never re-encoded per chunk.
2. **Audio & Millisecond Lyric Grounding**: Lock scenes, beats, and character/line lyrics to measured `scipy` audio features and real KRC or user-confirmed `faster-whisper` forced-aligned LRC timestamps (never linearly estimated timings; never silently fall back without user confirmation). When per-character vocal timing is available, pop each character strictly at its vocal millisecond onset `t_ch_start`.
3. **Zero-Glitch Cut & Compositing Order**:
   - **Lyric/Beat-Aligned Cuts**: Place every scene transition on an exact musical phrase, beat, or breakdown boundary—never mid-phrase unless intentionally designed.
   - **Pure Stateless Scene Functions**: Never switch between two unrelated sub-layouts inside a single scene motif via time-conditional `if t < X:` branches (continuous progress-driven evolution within a scene is allowed).
   - **Non-Overlapping Transitions**: Assert transition windows never overlap; pass the exact same camera state to both sides of any cross-blended transition.
   - **Top-Layer Main Subtitle Protection (With `字景融合` Allowed)**: Composite `(Scene A ↔ Scene B + Transition)` FIRST, then render persistent overlays and primary narrative subtitles ONCE on top so main lyrics never blink out or scramble during cuts. Decorative, diegetic, or Z-axis depth-occluded typography may be rendered inside scene layers and transition naturally with the scene.
4. **Muxed-MP4 Calibration & Blind Review**: Measure all final automated metrics against the muxed H.264 `yuv420p` MP4 using `scripts/mv_qa.py`, and visually inspect the blind-review contact sheet before delivering.
5. **No Static AI Background Shortcuts (Strict Iron Law)**: In procedural/2D vector PVs, **never** substitute static AI-generated images (or static image + slow Ken Burns pan/zoom) as lazy backgrounds unless the user themselves explicitly requests mixed-media/illustration assets.
6. **Character Craftsmanship & Physical Grounding (Enforced Whenever Characters Appear)**: Every hero character figure must be visually refined at look-dev (unified smooth silhouette mask with single outer backlit rim and refined close-up facial/hair anatomy—never detached polygons or unrefined placeholder shapes), physically grounded on visible continuous world-space terrain/stairs/architecture (zero modulo terrain teleports, zero climbing thin air, zero foot-skate, pixel-verified prop/hand anchors), and matched in pacing/amplitude to the song's overall mood (see `references/character_and_assets_guide.md`).

---

## Part 2: Optional Aesthetic Presets (Global Baseline + Per-Section Override)

These presets are **opt-in menus, NOT mandatory creative laws** and may be enabled globally OR toggled per musical section (e.g., soft restrained verse → crisp high-impact chorus). When enabled, consult `references/effect_recipes.md` for proven golden parameters.

- **Preset 1 — Crisp Hard-Edge & Eye-Safe Mode** *(disable globally or on specific sections for bokeh, bloom, halation, glitch, or strobe)*:
  - Keep `blur(` = `0`, zero haze/mist veils (`mistVeils = 0`), steady non-flashing backdrop, zero full-screen invert (`255 - rgb`) or giant white-fill strobes.
  - Automated **`EYE_SAFE_QA`** (`scripts/mv_qa.py eye-safe`): `max |ΔLuma| <= 15.0`, `jumps_gt_15 = 0`, `p99 |ΔLuma| <= 6.0 / 255`.
- **Preset 2 — $C^2$ Silky Gimbal & 4-Layer Z-Parallax** *(override for handheld shake, whip-pans, stop-motion, or intentional hard-cut editing)*:
  - Precompute one global `(pan_x, pan_y, zoom, rot_deg)` trajectory smoothed with `scipy.ndimage.gaussian_filter1d` (zero `%` wraps, zero sawtooth resets) + optional beat/lyric zoom pulses and 4-layer Z-parallax (see `references/effect_recipes.md`).
  - Automated **`CAMERA_SMOOTH_QA`** (`scripts/mv_qa.py camera`): `1080p @ 30fps` baseline `max |ΔPan| < 16 px/f`, `max |ΔZoom| < 0.032 /f`, `max |ΔRot| < 0.35 °/f`, auto-scaled by `30 / fps` and canvas size.
- **Preset 3 — Kinetic Typography Intensity Tier** *(global or per-section)*:
  - **Restrained (`图像 > 字幕`)**: Compact/editorial lower-third or accent typography leaving 80%+ focus on artwork.
  - **Overdrive (`极限冲击`)**: Full-poster scale kinetic typography driving visual impact alongside scenes.
  - **Scene-Embedded & Z-Occluded Mix (`字景融合`)**: Pairs top-layer main subtitle protection with decorative, diegetic, or foreground-occluded display typography rendered inside scene layers.
- **Preset 4 — Pure-Black Outro Lock** *(opt-in for clean black ending)*:
  - Final pure-black tail (e.g., 5s scaled to target fps) verified at `max_pixel = 0` and `flow = 0.0`. Leave a **~0.2s pure-black buffer** (5–7 frames at 30fps, scaled to target fps) before the outro boundary so H.264 P-frames settle cleanly to exact `0`.

---

## Part 3: Mode A — 1:1 Reference Recreation & Dual-Track Refinement

Apply these additional standards when faithfully recreating a reference video:
- **Native Color Calibration**: Use only HSV hue-preserving calibration and proportional luminance scaling; avoid raw RGB shifts that break dominant HSV peaks.
- **Decoupled Windowing**: Isolate static color/luma edits inside `+/-0.14s to 0.18s` raised-cosine windows clear of optical-flow windows; use zero-static-offset motion compensation (`sin(2*pi*u)`).
- **Dual-Track Quantitative Scale**:
  - `Static` (integer local-second samples): `Comp = 0.45 * C + 0.45 * S - 0.015 * L`
  - `Motion10` (half-second `dt=0.133s`, `round(0.133 * fps)`-frame Farneback dense optical flow—`4` frames at 30fps, capped `9.90`): `Dual = 0.5 * Static + 0.5 * Motion10`
- **Promotion Rule**: Overwrite stage/master only after beating baseline under the same methodology and passing blind review.

---

## Standard Prompt Templates

### Template A: Concept, Reasoned Per-Section Presets & Storyboard (Step 1–2)

```text
项目目标：制作/复刻《{歌曲名}》（模式：{Mode A 1:1复刻 / Mode B 原创2D PV}，音频/参考源：{文件或链接}，时长：{时长}，总帧数：{总帧数}，画幅与帧率：{默认 1920x1080 @ 30fps，可改 1080x1920 / 2.35:1 / 24fps / 60fps}）
音频与歌词基准：实测 BPM={BPM} | 真实停顿段={停顿区间} | 歌词源={KRC毫秒逐字 / LRC+Whisper本地人声强制对齐 / LRC逐句 / 纯音乐}
原创视觉方向与能量曲线（严禁照搬旧片皮肤，默认严禁静态图背景）：{为本曲量身定制的美术风格、色盘、核心视觉母题、转场隐喻、运镜性格，以及主歌/副歌/间奏的强度错落}
待我选择/确认的可选预设与配方模块（支持全局基准 + 按乐段覆写，请给出推荐项与一句话理由）：
- 护眼零频闪 / blur=0：{全局开 / 全局关 / 分段覆写}（理由：...）
- C² 丝滑云台与多层景深：{全局开 / 全局关 / 分段覆写}（理由：...）
- 字幕强度：{图像>字幕 / 极限冲击 / 字景融合 / 分段混搭}（理由：...）
- 纯黑尾声：{开启 / 关闭}（理由：...）
- 效果配方库（references/effect_recipes.md）：{列出建议换皮复用的通用技法，或说明全部原创}
分段规划：{Stage 1..N 起止秒数（对齐KRC/Whisper乐句/停顿边界）、精确帧数、段落预设覆写、镜头语言与核心画面}
请先输出完整概念对齐表、带理由的可选项清单与分镜表，等我选择确认后再写代码；若遇任何环境/字体/对齐降级请先问我再执行；全量渲染前请先出 3–5 帧定妆照 + 6–8 秒副歌转场动态小样（可由我选择跳过）供我确认。
```

### Template B: Iteration / Refinement (After Approval)

```text
【精修任务：{阶段/版本名}（{旧版} -> {新版}）】
本轮目标：{需改进的视觉、运镜、字效或双轨指标}
工程铁律：音画与 KRC/Whisper 对齐 LRC 精确同步；无状态纯场景函数；顶层主字幕防转场闪断（允许字景融合内嵌文字）；严禁静态图背景；全片画幅与帧率严格一致；保留旧版备份；最多 2 并发分块渲染；遇异常降级先确认。
本曲生效的预设与配方：{列出本曲全局及分乐段生效的美学预设与配方模块}
交付要求：调用 scripts/mv_qa.py 输出标准 QA 指标、ffprobe 精确帧数与音轨校验、16 帧盲审拼图（含逐字弹出与转场帧）及 SHA-256。
```

### Template C: Independent Blind Review

```text
【独立盲审：{阶段/版本名}（{旧版} -> {新版}）】
审核材料：scripts/mv_qa.py 自动 QA 报告 + 16 帧盲审拼图（含逐字弹出中段与精确转场帧）/ 原片并排对比图
核查维度：
1. 工程完整性（切镜对齐乐句、主字幕转场不闪断、无场景中途翻面、无静态图偷懒背景、target resolution/fps 一致、exact frames & AAC 48kHz 2ch）
2. 原创审美与曲风契合度（视觉母题、色彩、字效与镜头语言贴合本曲，主歌/副歌有呼吸落差，无廉价套模板感）
3. 本曲启用的可选 QA 门禁（如 EYE_SAFE_QA、CAMERA_SMOOTH_QA、纯黑尾声或 Mode A Static/Motion10）
请给出明确结论（VERDICT: PASS 或 VERDICT: REJECT + 退回原因）。
```

## Pre-Generation Checklist

- [ ] Audio BPM/breakdowns (`scipy`) and official KRC or user-confirmed `faster-whisper` forced-aligned LRC verified (Mode B), or reference cuts/resolution/HSV verified (Mode A). No silent fallbacks.
- [ ] Hard Gate 1 passed: user explicitly selected/confirmed production mode, resolution/fps, lyric sync, global/per-section presets & recipe modules (with genre rationale), original visual direction/energy curve, and storyboard.
- [ ] Hard Gate 2 passed: `scripts/mv_qa.py fonts` verified zero missing glyphs; any 3D/sprite passes verified via dark-backdrop `--preview` (zero stale frames); if characters appear, close-up anatomy & locomotion clips passed dedicated grounding/zero-skate/tempo refinement (`references/character_and_assets_guide.md`); 3–5 look-dev keyframes + 6–8s chorus/transition dynamic preview rendered (defects fixed) and confirmed by user (or explicitly skipped by user).
- [ ] Engineering invariants clean: stateless scene functions, non-overlapping transitions, top-layer main subtitle protection (`字景融合` allowed), no static AI background shortcuts, max 2 concurrent chunk workers, no stale background processes.
- [ ] Muxed MP4 passes `scripts/mv_qa.py` (`probe`, `contact-sheet`, enabled `eye-safe` / `camera` gates scaled to target fps/resolution), 16-frame blind-review inspection, SHA-256 archival, and intermediate chunk cleanup.
