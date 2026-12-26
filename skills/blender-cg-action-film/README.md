# `blender-cg-action-film` — Blender Cycles OptiX 电影级 3D 动作 CG 工作流技能

一套面向 Antigravity / 任意 Python Agent 的可复用 3D 光追动作 CG 工业管线技能：将任意 `.glb`/`.fbx` 角色模型从零打造为《最终幻想：圣子降临》级动作流畅度的光追动作短片，并内置**动作必原创**铁律、数学连续性审计、240Hz 物理布料/刀光/火星特效、实录 BGM/SFX 混音与 16 帧解码成片质检。

## 快速跨机部署

```bash
# 克隆到本机 Antigravity 全局技能目录（Windows 示例）
git clone <YOUR_REMOTE_URL> "%USERPROFILE%\.gemini\config\skills\blender-cg-action-film"

# 环境自检（自动探测 Blender 5.x + RTX OptiX + FFmpeg NVENC + Python 依赖）
python "%USERPROFILE%\.gemini\config\skills\blender-cg-action-film\scripts\env_check.py"
```

## 目录说明

- `SKILL.md`：7 阶段制作 SOP、质量门禁与 Git 版本管理规范
- `scripts/`：环境探测、骨架/剑尖自动测绘、Cycles OptiX 核心引擎、连续性数学审计、配置驱动实录混音器、母带封装与 16 帧 QA 拼图器
- `templates/`：新项目清单、全新原创动作模块脚手架、`audio_plan.json` 混音模板
- `references/`：Blender 5.x Cycles OptiX 踩坑提速手册、《圣子降临》级动作运镜法则
