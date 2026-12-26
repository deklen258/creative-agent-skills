# Creative Agent Skills

**面向 AI Coding Agents 的三合一音视频 / 3D CG 工业级创作技能合集**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Agent Compatible](https://img.shields.io/badge/Compatible-Claude%20Code%20%7C%20Codex%20%7C%20Antigravity%20%7C%20Cursor-purple.svg)](#installation--安装方式)

A portable collection of 3 production-tested **Agent Skills** (`SKILL.md` + Python engines + QA scripts + technical references) designed for **any AI agent capable of reading Markdown instructions and executing Python** (Antigravity, Claude Code, Codex, Cursor, WorkBuddy, etc.).

All pipelines run on **native Python + ModernGL / Blender Cycles OptiX / FFmpeg / Jianying Pro** — zero browser-recording bottlenecks and zero heavyweight web-video framework lock-in.

---

## Included Skills / 收录技能一览

| Skill | Core Stack | What It Builds | Key Highlights |
|---|---|---|---|
| **[`mv-production-workflow`](skills/mv-production-workflow/SKILL.md)** | Python + ModernGL GLSL 330 + Blender EEVEE + FFmpeg + Whisper/KRC | End-to-end 2D/3D stylized Music Videos & PVs | Millisecond lyric/beat sync, zero-glitch rendering order, theme-agnostic shader/effect recipe library, interactive confirmation gates, automated QA (`scripts/mv_qa.py`) |
| **[`blender-cg-action-film`](skills/blender-cg-action-film/SKILL.md)** | Blender 5.x Cycles OptiX + Python + FFmpeg NVENC | Film-grade 3D CG action shorts from any `.glb`/`.fbx` rig | Mandatory original choreography per character, mathematical motion continuity audit, 240 Hz cloth/blade/spark physics, multi-track studio BGM/SFX mixer, 16-frame decoded visual QA |
| **[`jianying-talking-head-editor`](skills/jianying-talking-head-editor/SKILL.md)** | Python + Faster-Whisper + FFmpeg + Jianying Pro Draft JSON | Editable 7-track Jianying Pro talking-head video drafts | Auto silence/repeat detection + agent full-transcript review, 1.15× pacing, vocal separation/denoise (+12.5 dB), customizable speaker card & dynamic keyword-highlighted subtitles |

---

## Visual Reference Samples (`mv-production-workflow`) / 风格与转场参考示例

| Character & Stop-Motion Study | Transitions & Match-Cut Study |
|---|---|
| ![Stop-motion study](skills/mv-production-workflow/references/examples/ex_02_stopmotion_run_zero_skate.png) | ![Transitions T01-T06](skills/mv-production-workflow/references/examples/ex_05_transitions_T01_T06.png) |

---

## Installation / 安装方式

Clone this repository and copy any skill folder under `skills/` into your agent's skill directory:

```bash
git clone https://github.com/deklen258/creative-agent-skills.git
```

| Agent / Tool | Recommended Skill Directory |
|---|---|
| **Antigravity** | `~/.gemini/config/skills/<skill-name>/` |
| **Claude Code** | `~/.claude/skills/<skill-name>/` or `.claude/skills/<skill-name>/` |
| **Codex** | Place alongside project `AGENTS.md` and reference `<skill-name>/SKILL.md` |
| **Cursor / Generic Python Agents** | Point your rules file (`.cursorrules` / `AGENTS.md`) to `<skill-name>/SKILL.md` |

---

## Quick Verification / 环境自检命令

### 1. `blender-cg-action-film`
```bash
python skills/blender-cg-action-film/scripts/env_check.py
```

### 2. `jianying-talking-head-editor`
```bash
python skills/jianying-talking-head-editor/scripts/env.py
```
> **Note on Assets & Copyright**: Public repository assets exclude third-party copyrighted BGM audio and personal speaker card data. Provide your own royalty-free audio via `JIANYING_BGM_PATH` (or `skills/jianying-talking-head-editor/assets/bgm.mp3`) and customize the placeholder speaker card in `assets/preset5_inner_draft.json` or directly inside Jianying Pro.

### 3. `mv-production-workflow`
```bash
python skills/mv-production-workflow/scripts/mv_qa.py --help
```

---

## Repository Structure / 目录结构

```text
creative-agent-skills/
├── README.md
├── LICENSE
└── skills/
    ├── mv-production-workflow/
    │   ├── SKILL.md
    │   ├── references/             # Effect recipes, character/asset guide, visual examples
    │   └── scripts/mv_qa.py        # Automated decoded-frame & audio-sync QA script
    ├── blender-cg-action-film/
    │   ├── SKILL.md
    │   ├── README.md
    │   ├── references/             # Motion bible & Blender 5 Cycles OptiX gotchas
    │   ├── scripts/                # Core CG engine, continuity audit, audio mixer, QA
    │   └── templates/              # Project manifest, choreography & audio plan templates
    └── jianying-talking-head-editor/
        ├── SKILL.md
        ├── README.md
        ├── assets/                 # Sanitized draft templates & speaker card template
        ├── references/             # Jianying draft JSON format specification
        └── scripts/                # env, transcribe, dedup, build_draft, run_all
```

---

## License

Released under the [MIT License](LICENSE).
