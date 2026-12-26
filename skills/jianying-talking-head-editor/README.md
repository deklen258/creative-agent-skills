# 跨 Agent 安装与使用说明

这个 skill 是一套**纯 Python 工作流**，不依赖任何特定 agent 的专有工具。核心是
`scripts/` 下的 5 个脚本 + `assets/` 素材；`SKILL.md` 是给 agent 读的流程说明。
任何能「读目录里的 SKILL.md + 执行 Python」的 agent 都能用。

## 一、安装（按你用的 agent 选一种）

把整个 `jianying-talking-head-editor/` 目录放到对应位置：

| Agent | 放置位置（目录形式） |
|---|---|
| WorkBuddy | `~/.workbuddy-ai/skills/jianying-talking-head-editor/` |
| Claude Code | 项目里 `.claude/skills/jianying-talking-head-editor/`，或全局 `~/.claude/skills/...` |
| Codex (OpenAI) | 项目里 `AGENTS.md` 同级放本目录，并在 AGENTS.md 注明「口播剪辑读该目录 SKILL.md」 |
| dsh / 通用 agent | 任意目录，运行时在提示里指明「先读 <目录>/SKILL.md 再按流程执行」 |
| Antigravity / Cursor 类 | 项目规则文件（`.cursorrules` / AGENTS.md）里指向本目录的 SKILL.md |

若拿到的是 `jianying-talking-head-editor.zip`，先解压得到同名目录再放置。

## 二、依赖准备（换机器时做一次）

脚本用 `scripts/env.py` 自动探测，通常无需手工配置。在新机器上先自检：

```bash
python scripts/env.py
```

若某项显示缺失，按提示设置环境变量（或用命令行参数覆盖）：

- `JIANYING_FFMPEG`：剪映自带 ffmpeg.exe（或任意 ffmpeg）
- `JIANYING_DRAFT_ROOT`：剪映草稿根 `.../com.lveditor.draft`
- `JIANYING_ASR_LIBS`：含 `faster_whisper` 包的目录（`pip install faster-whisper numpy` 后可省略）
- `JIANYING_ASR_MODEL`：`faster-whisper-small` 模型快照目录（含 `model.bin`）

黑幕、草稿模板与脱敏后的通用人物名片模板已随 skill 打包；因版权原因公开仓库不附带商业 BGM 音频，请将自备无版权音乐放到 `assets/bgm.mp3` 或通过环境变量 `JIANYING_BGM_PATH` 指定（未配置时脚本会自动跳过 BGM 轨）。

## 三、用法（agent 实际操作命令）

在 agent 会话里，让它先读 `SKILL.md`，然后：

```bash
# 1) 转写 + 静音分析 + 自动重复口播检测（产出 wav/silence/asr_words/repeat_candidates）
python scripts/transcribe.py "<原片绝对路径>" --workdir ./jianying_work

# 2) Agent 通读 asr_words.json 与 repeat_candidates.json，复制 edits.example.json 为 edits.json：
#    - 必须为本条视频独立撰写两行主标题写入 title（已禁用默认标题）
#    - 核对并补充裁剪重复说的口播内容（填 keep 或 drop）

# 3) 生成成品草稿
python scripts/build_draft.py "<原片绝对路径>" --name "成品名" \
    --workdir ./jianying_work --edits ./jianying_work/edits.json
```

要"一条命令快速生成"（仅按停顿 + 字面重复自动剪、需手动传 `--title`）：

```bash
python scripts/run_all.py "<原片绝对路径>" --title "第一行钩子\n第二行补充" \
    --name "成品名" --workdir ./jianying_work
```

## 四、产物与验证

- 产物：剪映草稿根目录 `<草稿名>/`，打开剪映即可在草稿列表看到。
- 脚本成功时打印 JSON（草稿路径、时长、每轨段数、字幕清单），并自检素材引用；
  退出码 2 表示引用缺失。
- 常见现象：草稿被剪映打开后 `draft_content.json` 变密文（正常）；
  看不到草稿时确认草稿根目录与 `draft_cover.jpg` 等附属文件存在（脚本已自动写）。

## 五、维护

剪辑标准变更时，只需改 `scripts/build_draft.py` 顶部的常量区（BGM_DB / VOICE_DB /
VIDEO_SPEED / 字幕字号等）与 `SKILL.md` 的"剪辑标准"章节，两处保持一致即可。
