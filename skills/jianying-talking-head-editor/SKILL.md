---
name: jianying-talking-head-editor
description: 把一段口播原片一键剪成剪映专业版可二次编辑的标准成品草稿（7 轨：原片/原片人声/顶部黑幕/主标题/人物标签预设/口播字幕/BGM）。当用户说"按标准剪""按之前的方式剪口播""把这段视频剪成成品""给我剪一段口播"或给出视频文件路径要求套用固定包装（黑幕+标题+人物名片+字幕+BGM）时使用。内置剪辑标准：剪掉超过 0.8 秒的停顿、口误与重复说的口播内容（自动检测+Agent通读复核）、主标题不用默认文案而由Agent通读全文为每条视频独立撰写、视频1.15倍速、音画分离+降噪、人声+12.5dB、BGM=Void -10dB无淡入、字幕15号重点标黄每行一句、"评论区扣1"不加字幕、原画质、全要素可编辑。适用于 WorkBuddy / Claude Code / Codex / dsh / Antigravity 等任何能执行 Python 的 agent。
agent_created: true
---

# 剪映口播标准成品工作流

## 用途

把一条口播原片，从零生成一份**剪映专业版可直接打开、每个叠加元素都能二次修改**的成品草稿。全部逻辑是纯 Python 脚本，不依赖任何特定 agent 的工具，任何能跑 Python 的 agent 按本文件操作即可一次出成品。

**产物**：剪映草稿目录（含 `draft_content.json` 等），在剪映草稿列表里按草稿名打开即可；所有元素（黑幕、标题、人物标签、字幕、BGM、人声轨）都是独立轨道/片段。

## 何时使用

- 用户说"按标准剪""按之前的方式剪""按老规矩剪这段口播"
- 给出视频文件路径，要求套用固定包装（顶部黑幕+标题+人物名片+字幕+BGM）
- 要求"我自己能改字幕/改文字/换BGM"的可编辑草稿

## 环境要求与路径自动探测

脚本用 `scripts/env.py` 自动探测以下路径，全部可用环境变量覆盖（跨机器/跨 agent 移植的关键）：

| 依赖 | 环境变量 | 自动探测规则 |
|---|---|---|
| ffmpeg | `JIANYING_FFMPEG` | 剪映安装目录 `Apps/<最高版本>/ffmpeg.exe`，回退 PATH |
| 草稿根目录 | `JIANYING_DRAFT_ROOT` | `~/AppData/Local/JianyingPro/User Data/Projects/com.lveditor.draft` 等 |
| ASR 依赖库 | `JIANYING_ASR_LIBS` | 含 `faster_whisper` 的 site-packages 目录 |
| ASR 模型 | `JIANYING_ASR_MODEL` | `~/.cache/huggingface/.../faster-whisper-small/snapshots/*` |

先运行自检（确认环境齐全）：
```bash
python scripts/env.py
```
若某项缺失，按输出的提示设置对应环境变量，或 `pip install faster-whisper numpy` 并下载 `Systran/faster-whisper-small` 模型。BGM 音频可通过环境变量 `JIANYING_BGM_PATH` 或放置自备无版权音频到 `assets/bgm.mp3`（亦兼容剪映本地音频缓存）；未配置时自动跳过 BGM 轨。

## 完整流程（标准三步：必须由 Agent 通读全文完成去重与起标题）

### 第 1 步：转写 + 静音分析 + 自动重复口播检测

```bash
python scripts/transcribe.py "<原片绝对路径>" --workdir ./jianying_work
```

产出（在 `--workdir` 下）：
- `voice_16k.wav`：抽取的 16k 单声道音频
- `silence_segments.json`：所有 >0.8s 静音段 `[start, end, duration]`
- `asr_words.json`：词级转写（每句含 words 与逐词时间戳）
- `repeat_candidates.json`：由 `scripts/dedup.py` 自动检测出的疑似重复/重录/起头卡壳清单（含每句编号 `utterances`、建议剪掉的 `drops` 与 `suggested_keep`）

### 第 2 步：Agent 通读全文（去重审校 + 独立撰写主标题）并写 `edits.json`

**本步为必做步骤，Agent 必须完整阅读 `asr_words.json` 与 `repeat_candidates.json`，依次完成以下两项核心动作**：

1. **剪掉原片中重复说的口播内容（脚本初筛 + Agent 语义复核）**：
   - 核对 `repeat_candidates.json` 已标出的字面重录（`full_retake`）、说一半重来（`false_start`）、句内重复起头（`intra_repeat`），确认无误剪。
   - **重点补充排查语义重复与口误**：通读全文上下文，找出脚本字面相似度抓不到的「换种说法又重讲了一遍同一句话」、连续多遍 NG 重录、以及片头/片尾废话或说错重来。
   - **保留原则**：多遍重录时，保留**信息最完整、表达最流畅、与后文衔接最自然**的那一遍（通常是最后一遍），把前面重复说的内容全部剪掉；若涉及长空档可抽帧确认画面是否有人说话。
   - 在 `edits.json` 中落盘（二选一）：
     - 方式 A（推荐，最精准）：写 `keep: [[start, end], ...]` 指定最终保留区间；
     - 方式 B（快捷）：不写 `keep`，直接基于静音+自动去重，在 `drop: [[start, end], ...]` 中补充额外要剪掉的重复区间。

2. **通读全文，为本条视频独立撰写主标题（严禁使用默认/历史标题文案）**：
   - 基于**去重后的最终有效口播全文**，提炼本条视频的核心主题、痛点、反常识观点或结果承诺，每次**新写一个两行主标题**填入 `edits.json` 的 `title` 字段（用 `\n` 分两行）。
   - **标题撰写规范**：
     - **两行结构**：第 1 行自动标黄（放吸睛钩子/核心关键词，建议 **5–9 字**），第 2 行自动标白（补充主题/价值/结果，建议 **6–11 字**），单行不宜过长以免超出顶部黑幕。
     - **贴合内容**：必须紧扣本条视频实际讲的内容，口语化、有传播感，禁止套用固定模板句或旧视频标题。
   - `build_draft.py` 已禁用默认标题；若未提供 `title` 会直接报错拦截。

复制 `scripts/edits.example.json` 为 `edits.json`，按当前原片填写：
- `title`：**必填**，Agent 通读全文后为本条视频新写的两行主标题（`\n` 换行）
- `keep`：保留的原片区间 `[[start,end], ...]`（秒）；可省略（省略时由静音 + 自动重复检测 + `drop` 共同计算）
- `drop`：额外要剪掉的区间 `[[start,end], ...]`（秒），适合在自动去重基础上补充剪掉语义重复/口误段
- `text_fix`：修正本条视频的 ASR 错字
- `highlights`：按本条视频内容挑出的重点标黄词
- `skip_keywords`：整句不加字幕的词（默认含"评论区扣1/扣一"）

### 第 3 步：生成草稿

```bash
python scripts/build_draft.py "<原片绝对路径>" --name "成品草稿名" --workdir ./jianying_work --edits ./jianying_work/edits.json
```

脚本内置自检：所有片段引用的素材 id 必须存在，否则退出码 2。成功后打印草稿路径、采用的主标题、成片时长、已剪掉的重复段、每轨段数与字幕数量。

## 快速半自动（已写好标题时一条命令）

仅当你已经定好标题、且接受脚本仅按「>0.8s 静音 + 字面重复检测」自动剪辑（不含 Agent 语义重复复核）时使用：

```bash
python scripts/run_all.py "<原片绝对路径>" --title "第一行钩子\n第二行补充" --name "成品草稿名" --workdir ./jianying_work
```

`run_all.py` = 转写/静音/字面重复检测 → 自动反推保留区间（扣掉静音与字面重复） → 构建草稿。若 `--no-asr` 则跳过模型（不出字幕，适合只要画面包装，但仍需 `--title`）。

## 剪辑标准（已固化在 build_draft.py，勿随意改）

1. **停顿**：剪掉所有 >0.8s 的静音段。
2. **重复口播与口误**：剪掉所有重复说的口播内容（整句/整段重录、说一半重来、句内卡壳重复、换说法重讲的语义重复），保留最完整、与后文衔接最自然的一遍（`dedup.py` 自动初筛 + Agent 通读复核）。
3. **倍速**：视频 1.15 倍（源时长不变、时间线时长 ÷1.15、speed material=1.15、字幕时间同步 ÷1.15）。
4. **音画分离 + 降噪**：视频段 volume=0；新建 audio 轨「原片人声」引用同一视频文件，`type=video_original_sound`、music_id=视频素材id；人声段 speed=1.15、volume=4.217(+12.5dB)、`intensifies_audio=true`，挂降噪素材 `realtime_denoise`（`denoise_v2`, rate 0.85）+ sound_channel_mapping + vocal_separation。不做人声/伴奏分离。
5. **BGM**：用 Void（`music_id=7534918707950635018`），单段截取铺满成片，不变速，**-10dB**（volume≈0.3162），**无淡入淡出**。
6. **字幕**：字号 15、白字黑描边、重点词标黄、每行一句；命中 `skip_keywords`（"评论区扣1/扣一"）的整句不显示；被剪掉的重复口播段不生成字幕。
7. **标题与人物标签**：主标题两行、字号 15、第 1 行自动标黄第 2 行白字，**禁用默认文案，必须由 Agent 通读全文后每次现写**；人物标签用「预设文本1」原始文字模板（`text_templates`，非仿制），资源时长覆盖全片、动画保持 0.5s 淡入。
8. **画质**：直接引用原片文件，靠 source_timerange 裁剪，不转码。
9. **可编辑**：黑幕/标题/人物标签/字幕/BGM/人声均为独立轨道片段。

## 剪映版本差异处理

- 草稿被剪映打开后会重新加密，`draft_content.json` 变密文属正常；脚本每次从模板重建，不受影响。
- 若在剪映里看不到草稿：确认草稿根目录正确、草稿目录含 `draft_cover.jpg`/`draft_settings`/附属 json（脚本已自动写入）。
- 人物标签若末尾消失：文字模板内部 `attach_info.duration` 必须等于成片时长（脚本已处理）。
- 界面截图工具报 `BitBlt 句柄无效` 时，改用文件层校验 + 抽帧验证，不要反复重试 GUI。

## 资源目录

- `scripts/env.py`：环境自动探测（跨 agent 移植核心）
- `scripts/transcribe.py`：抽 WAV + 静音检测 + 词级转写 + 自动调用重复检测
- `scripts/dedup.py`：重复口播/重录/起头卡壳自动检测器（产出 `repeat_candidates.json`）
- `scripts/build_draft.py`：核心构建器（参数化、强制自定义标题、内置去重与自检）
- `scripts/run_all.py`：半自动一键入口
- `scripts/edits.example.json`：校对配置模板
- `assets/templates/`：剪映草稿 JSON 模板
- `assets/preset5_inner_draft.json`：人物标签「预设文本1」原始模板
- `assets/top_bar_v16.png`：顶部黑幕
- `assets/bgm.mp3`（可选，用户自备无版权 BGM，仓库不附带版权音频）
- `assets/reference_draft_files/`：草稿附属文件（可见性必需）
- `references/jianying_json.md`：剪映草稿 JSON 字段手册（逆向笔记）
