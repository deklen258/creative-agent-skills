---
name: blender-cg-action-film
description: >-
  把任意 3D 角色模型（GLB/FBX）从零制作成《最终幻想：圣子降临》电影级动作流畅度的
  Blender Cycles OptiX 光追 CG 动作短片（含全新原创动作与运镜编排、240Hz 物理披风与刀光折射特效、
  实录 BGM/SFX 电影级混音与 16 帧解码成片质检）。当用户说"按电影级 3D 动作 CG 工作流做新视频"
  "做一条电影级 3D 战斗/动作 CG 短片""用这个模型做第一人称/第三人称打斗光追动画"或给出新角色模型、
  参考动作视频、音效库与 BGM 要求复刻同等电影级管线时使用。严禁套用旧片固定动作，每次必须按新角色与需求重新设计动作与分镜。
agent_created: true
---

# Blender Cycles OptiX 电影级 3D 动作 CG 短片工作流

> **铁律 1（动作严禁复用）**：本工作流复用的仅是**光追渲染引擎、物理与特效工具链、连续性审计、实录混音引擎与质检门禁**。**每一条新视频的动作、招式节奏、运镜、表演情绪与高潮终结设计都必须结合新角色骨架、武器比例与参考素材从零重新设计**，严禁直接照搬历史作品的固定关键帧或写死时间轴。
> **铁律 2（技术栈约束）**：全程基于 **Blender 5.x Cycles OptiX + Python + FFmpeg NVENC** 独立电影渲染管线，严禁使用或推荐 Remotion / Hyperframes。

---

## 阶段总览（7 道门禁，缺一不可）

```text
[Stage 0] 环境与资产侦察    -> env_check.py + inspect_rig_and_weapon.py（自动测骨架/轴向/武器剑尖坐标）
[Stage 1] 场景 Look-Dev     -> 搭建风格化光追场景 + PBR 材质升级 + 渲染 4 张 Look-Dev 静态图由用户验收
[Stage 2] 全新动作与分镜设计 -> 按新角色/参考片重新撰写分镜表与 choreography.py（三阶段力学+240Hz布料）
[Stage 3] 数学连续性审计    -> audit_continuity.py 校验全镜头跳变 < 0.01m、无滑步、无穿模
[Stage 4] 3秒核心动作样片   -> 先渲 3 秒高潮片段（60fps + 刀光/冲击波/火星特效），目检+用户验收通过后再扩全片
[Stage 5] 全片 Cycles 渲染  -> 按确认规格（30fps/60fps + 158°曲面运动模糊 + 自动断点续渲）渲染全帧并封装
[Stage 6] 实录 BGM/SFX 混音 -> 试听项目音效库与 BGM -> 生成 audio_plan.json -> studio_audio_mixer.py 混音 -> Agent 自听验收 -> 无损直通封装与 16 帧解码 QA
```

---

## Stage 0：环境自检与角色资产侦察

1. 运行环境探测脚本，确认 Blender 5.x、RTX OptiX GPU、FFmpeg NVENC 与 Python 依赖：
   ```bash
   python scripts/env_check.py
   ```
2. 导入用户的新角色模型（`.glb`/`.gltf`/`.fbx`），**自动测绘骨架层级、旋转模式、世界比例与武器护手/剑尖精确局部坐标**（绝不盲猜坐标）：
   ```bash
   blender -b --python scripts/inspect_rig_and_weapon.py -- --model "<模型路径>" --out ./work/rig_report.json
   ```
   - 若导入的是无骨架静态网格，先按关节位置完成骨骼拆分与权重绑定，再跑一次侦察。
   - 检查输出报告中的武器骨骼名称与 `tip_local` / `guard_local`（后续刀光扫掠面与火星发射点直接读取该实测值）。
3. 复制 [project_manifest.example.json](./templates/project_manifest.example.json) 为当前工程的 `project_manifest.json`，向用户确认 3 项核心偏好（若用户尚未说明）：
   - **视角**：第一人称（FPV 含前景武器/护盾）还是第三人称电影运镜？
   - **美术风格**：保留原作暗黑写实 / 赛博科幻 / 奇幻明亮 / 写实武侠？
   - **成片规格**：时长、`30fps`（标准电影感，推荐）还是 `60fps`（极致丝滑，耗时翻倍）？

---

## Stage 1：场景搭建与 Look-Dev 静态图验收

调用 [cg_engine.py](./scripts/cg_engine.py) 中的核心能力构建场景，并强制遵循 [blender5_cycles_gotchas.md](./references/blender5_cycles_gotchas.md) 的光追提速规范：
- **Cycles OptiX 黄金配置**：`samples=40` + OptiX 降噪 + `adaptive_threshold=0.022` + `use_persistent_data=True` + 2.14:1 遮幅 `use_border=True`（跳过上下黑边光线，提速约 17%）。
- **材质升级**：为导入的 4K PBR 模型叠加光追 `Ambient Occlusion (samples=4)` 缝隙暗化、微划痕法线、各向异性湿润金属高光与布料丝绒光泽（`Sheen`）；若含发光弱点/伤口，必须用未变形静止坐标（Rest Position）做严格区域裁切，防止溢色到盾牌或手臂。
- **体积光雾避坑**：大空间大气雾必须使用**均匀 `Principled Volume`**（`volume_bounces=0`），避免异质 3D 噪波导致单帧 120s+ 降速。
- **验收门禁**：渲染 3–4 张不同景别（开场定场、近景材质细节、战斗高潮、片尾氛围）拼成 `lookdev_sheet.jpg`，**Agent 必须用视觉工具亲自检查后再发给用户确认**，通过后才进入动作阶段。

---

## Stage 2：全新动作、运镜与特效编排（必做原创设计）

**严禁照抄旧片时间轴或动作函数！** 先完整阅读 [advent_children_motion_bible.md](./references/advent_children_motion_bible.md)，再以 [choreography_module.example.py](./templates/choreography_module.example.py) 为骨架，为本片独立撰写 `choreography.py`：

1. **分镜节拍表先对齐**：先向用户简明列出本片的幕次拆分（起势 → 交锋/闪避 → 情绪爆点/转折 → 决胜终结 → 余韵落版），明确每个高潮时刻的秒数。
2. **圣子降临级力学规范**：
   - **6 节动力链**：每次重斩/挥击必须由「蹬地/重心下沉 → 骨盆/脊柱蓄力扭转 → 肩 → 肘 → 腕 → 武器惯性滞后」依次传递，禁用僵硬同步旋转。
   - **预备（Anticipation）→ 爆冲（Action）→ 吃力顿挫（Hit-Stop/Drag）→ 惯性回弹（Follow-Through）**：受击、格挡、破甲、跪地必须有弹簧阻尼与重量感。
   - **零滑步与零穿模**：角色转身/前进必须有明确落脚支撑相位；第一人称闪避/错身冲刺采用宽弧 C2 贝塞尔轨迹绕开敌方碰撞体积。
   - **240Hz 二级物理**：使用 `cg_engine.SpringChainSolver` 驱动披风、衣摆、飘带、长发，禁止机械正弦摆动。
3. **实体物理级 VFX（挂接 `cg_engine.py`）**：
   - **240Hz 实测刀光扫掠面**：按招式拆分为**互不重叠的独立网格段**（`transparent_max_bounces=32` + 噪波羽化尾迹），严禁单条长条带自交产生黑条。
   - **薄刃空气折射冲击波**：`minor_radius <= 0.03`、`IOR ≈ 1.045`，拒绝厚重白圈。
   - **弹道地面反弹火星**：4 倍子步重力 + 阻力 + 湿润地面弹性反弹，带速度拉伸。

---

## Stage 3：数学连续性审计（渲染前零成本排雷）

在任何长渲染前，运行 [audit_continuity.py](./scripts/audit_continuity.py) 扫描全片逐帧（60fps 基准）状态：
```bash
python scripts/audit_continuity.py --choreography ./work/choreography.py --fps 60 --duration 15.0
```
**硬通过标准**（非刻意硬切镜头处）：
- 相邻帧位移跳变：`dCam < 0.05m`、`dRoot < 0.05m`、段边界接缝 `< 0.008m`；
- 视角与焦距连续：`dLook < 0.06m`、`dFov < 1.5°`；
- 手持武器无瞬移：`dWeapon < 0.04m`。
若存在超标点，立即修复曲线后再进 Stage 4。

---

## Stage 4：3 秒核心动作 + 特效样片验收门禁

不要直接开渲全片！先从高潮交锋段截取 **3 秒（180 帧 @ 60fps 或 90 帧 @ 30fps）**，打开 3 子步曲面三维运动模糊（`shutter = 0.44 * step`，即 `158°` 电影快门）与全套刀光/火星/冲击波特效渲染样片：
- 用 [master_and_qa.py](./scripts/master_and_qa.py) 导出样片 MP4 与抽帧 QA 拼图；
- **Agent 先目检 QA 图**（查穿模、火星穿镜、黑边、刀光自交），确认无瑕疵后交用户审核；
- 若用户提出动作或特效意见，只迭代这 3 秒，直到用户确认「流畅度与特效达标」。

---

## Stage 5：全片光追渲染与电影母带封装

1. 扩写全片 `.blend` 并渲染 2–4 张重点新镜头抽检帧（如起手、破甲、终结），目检无穿帮后再启动全帧渲染。
2. 后台执行全帧渲染（`cg_engine.render_frame_range` 自动跳过已存在且 `>20KB` 的帧，天然支持**断点续渲**）。
3. 运行 [master_and_qa.py](./scripts/master_and_qa.py) 完成：
   - 电影 2.14:1 遮幅黑边 + 极细装饰金线 + 平滑淡入淡出 + 本片专属落版标题卡；
   - FFmpeg `h264_nvenc -preset p7 -cq 14` 高码率母带编码；
   - 自动抽取 **16 帧解码成片 QA 拼图**，**Agent 必须亲自逐格视觉复核后再交付**。

---

## Stage 6：实录 BGM + SFX 电影级混音与无损重封装

若工作区存在实录音效包或 BGM（禁止直接套用粗陋合成音）：
1. **先盘点并试听素材**：扫描所有 `.wav/.mp3` 并用 `read_file` 亲耳试听候选 BGM 乐句结构和核心打击/剑鸣/环境音效，记下每个素材的 `onset`（起音点）与主调性，避免跨调和声打架。
2. **编写本片专属 `audio_plan.json`**（参考 [audio_plan.example.json](./templates/audio_plan.example.json)）：
   - **BGM 乐句卡点编排**：将长 BGM 拆成首尾呼应的 3–5 个乐句，让高潮强拍精确对准招式爆发帧；若某段需要反差张力（如白屏/慢动作），支持**保留 BGM 并施加低通模糊化（如 `340–440Hz` LP + 混响扩散 + 降音量）**，而非生硬切死。
   - **多轨分层**：`bgm`（主配乐 + 瞬态侧链避让）+ `ambience`（雨/风/火盆环境底噪）+ `sfx`（步法/重击/刀光/格挡/破甲/收剑，按 `onset` 精确到 `±5ms`）+ `post_fx`（科技感/寒芒特写提示音等）。
3. **混音 + 自听验收 + 无损重封装**：
   ```bash
   python scripts/studio_audio_mixer.py --plan ./work/audio_plan.json --out ./work/master_audio.wav --remux-video "<无声或旧音轨MP4>" --out-video "<最终成片MP4>"
   ```
   - 脚本自动输出总响度（目标 `-14 ~ -15.5 dBFS`）、真峰值（`-1.0 dBFS` 软限幅）与特写段电平；
   - **强制自听验收**：Agent 必须用 `read_file` 听一遍生成的 `master_audio.wav`，检查乐句衔接、和声冲突、音量平衡与提示音辨识度，调整满意后再交付无损直通（`-c:v copy`）重封装的最终 MP4！

---

## Git 版本管理规范（每条新片推荐开库）

为避免数 GB 的渲染序列帧与 `.blend` 撑爆仓库，每个作品目录独立初始化 Git 仓库，严格遵循**「代码与配方入 Git、大资产记录 SHA-256 清单或走 Git LFS、中间帧与成品进 `.gitignore`」**：

- **必须追踪**：`*.py` 场景/动作/特效/混音脚本、`project_manifest.json`、`audio_plan.json`、`ASSETS_MANIFEST.json`、以及轻量级 QA 验收拼图（`*_sheet.jpg`、`*_qa.jpg`）。
- **必须忽略**：渲染序列帧目录（`preview/*_frames/`）、`*.blend` / `*.blend1`、导出的 `*.mp4` 与合成 `*.wav`（成品 `.mp4` 随 Tag 挂入 GitHub/Gitee Releases）。
- **分支与标签节奏**：
  - Look-Dev 验收通过 → `git tag v0.1-lookdev`
  - 每次大改动作、终结招式或混音 → 开 `feat/<主题>` 分支验证无误再合并 `main`（禁止靠复制 `v2/v3/v4` 文件名管版本）
  - 3 秒样片通过 → `git tag v0.2-3s-vfx`；全片光追定版 → `git tag v1.0-render`；实录混音定版 → `git tag v1.1-studio-audio`

---

## 配套资源索引

- [scripts/env_check.py](./scripts/env_check.py)：跨项目环境与 GPU / FFmpeg 自检
- [scripts/inspect_rig_and_weapon.py](./scripts/inspect_rig_and_weapon.py)：Blender 骨架、轴向与武器剑尖自动测绘
- [scripts/cg_engine.py](./scripts/cg_engine.py)：Blender 5.x Cycles OptiX 光追、240Hz 物理链、刀光/火星/冲击波通用库
- [scripts/audit_continuity.py](./scripts/audit_continuity.py)：全片数学连续性 & 跳帧自动审计器
- [scripts/studio_audio_mixer.py](./scripts/studio_audio_mixer.py)：配置驱动的 48kHz 电影级 BGM/SFX 混音与 `-c:v copy` 封装器
- [scripts/master_and_qa.py](./scripts/master_and_qa.py)：遮幅、片尾落版、NVENC 编码与 16 帧解码 QA 拼图生成器
- [references/blender5_cycles_gotchas.md](./references/blender5_cycles_gotchas.md)：Blender 5.x + RTX OptiX 踩坑与提速秘籍
- [references/advent_children_motion_bible.md](./references/advent_children_motion_bible.md)：电影级战斗动作与运镜设计法则
