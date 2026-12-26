# -*- coding: utf-8 -*-
"""全自动一键：原片 → 转写/静音/重复检测 → (可选校对) → 剪映草稿。

用法: python run_all.py <原片路径> --title "第一行\\n第二行" [--name 草稿名]
         [--workdir 工作目录] [--edits edits.json] [--no-asr]
典型：
    python run_all.py "C:/path/to/原片.mp4" --title "第一行\\n第二行" --name "我的成品" --workdir ./out

流程：
  1) transcribe.py：抽 16k WAV，检测 >0.8s 静音，词级转写，并自动生成 repeat_candidates.json
  2) 若给 --edits 用其 keep/drop；否则按静音段 + repeat_candidates.json 自动去重反推保留区间
  3) build_draft.py：生成 7 轨可编辑草稿并自检（必须提供 --title 或 edits.json 中的 title）
注：标准流程推荐先跑 transcribe.py，由 Agent 通读 asr_words.json 全文后新写主标题、
    审核字面+语义重复并写入 edits.json，再跑 build_draft.py（见 SKILL.md）。
"""
import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(cmd):
    print(">>> " + " ".join(str(x) for x in cmd), flush=True)
    r = subprocess.run([str(x) for x in cmd])
    if r.returncode != 0:
        raise SystemExit("步骤失败，退出码 %d" % r.returncode)


def main():
    ap = argparse.ArgumentParser(description="原片到剪映成品草稿全自动流水线")
    ap.add_argument("video")
    ap.add_argument("--name")
    ap.add_argument("--title", help="主标题文案（两行用 \\n 分隔；也可写在 edits.json 的 title 中）")
    ap.add_argument("--workdir", default="./jianying_work")
    ap.add_argument("--edits")
    ap.add_argument("--keep-repeats", action="store_true", help="跳过自动重复口播裁剪")
    ap.add_argument("--no-asr", action="store_true", help="跳过词级转写（仍做静音分析；无 asr 则不加字幕）")
    ap.add_argument("--ffmpeg")
    ap.add_argument("--draft-root")
    args = ap.parse_args()

    wd = Path(args.workdir).resolve()
    wd.mkdir(parents=True, exist_ok=True)

    # 1) 转写 + 静音 + 自动重复检测
    tcmd = [sys.executable, HERE / "transcribe.py", args.video, "--workdir", wd]
    if args.ffmpeg:
        tcmd += ["--ffmpeg", args.ffmpeg]
    if args.no_asr:
        tcmd += ["--skip-asr"]
    run(tcmd)

    # 2) 构建
    bcmd = [sys.executable, HERE / "build_draft.py", args.video, "--workdir", wd]
    if args.name:
        bcmd += ["--name", args.name]
    if args.title is not None:
        bcmd += ["--title", args.title]
    if args.edits:
        bcmd += ["--edits", args.edits]
    if args.keep_repeats:
        bcmd += ["--keep-repeats"]
    if args.ffmpeg:
        bcmd += ["--ffmpeg", args.ffmpeg]
    if args.draft_root:
        bcmd += ["--draft-root", args.draft_root]
    if args.no_asr:
        # 无字幕模式：写一个空转写，保证 build 能跑
        empty = wd / "asr_words.json"
        if not empty.exists():
            empty.write_text("[]", encoding="utf-8")
        bcmd += ["--asr", empty]
    run(bcmd)


if __name__ == "__main__":
    main()
