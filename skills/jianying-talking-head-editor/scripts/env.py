# -*- coding: utf-8 -*-
"""环境自动探测：定位剪映安装目录、草稿根目录、ffmpeg、ASR 依赖与模型。

设计目标：跨 agent / 跨会话可移植。优先用候选路径自动探测；
用户可用环境变量覆盖任何一个：
  JIANYING_APP_DIR      剪映安装目录（含 ffmpeg.exe 的版本目录）
  JIANYING_DRAFT_ROOT   草稿根目录（com.lveditor.draft）
  JIANYING_ASR_LIBS     faster-whisper 等包所在目录（sys.path 插入）
  JIANYING_ASR_MODEL    faster-whisper small 模型快照目录
  JIANYING_FFMPEG       ffmpeg.exe 完整路径
  JIANYING_BGM_PATH     可选：自定义无版权 BGM 音频路径（.mp3/.wav）
  JIANYING_CACHE_ROOT   可选：剪映本地 Cache 目录（用于解析预设模板字体/特效缓存）
"""
import os
import sys
import glob
import shutil
import re
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
ASSETS = SKILL_ROOT / "assets"

USER_HOME = Path(os.environ.get("USERPROFILE", str(Path.home())))


def _first_existing(cands, kind="dir"):
    for c in cands:
        if c is None:
            continue
        p = Path(c).expanduser()
        if (p.is_dir() if kind == "dir" else p.is_file()):
            return p
    return None


def find_ffmpeg():
    env = os.environ.get("JIANYING_FFMPEG")
    if env and Path(env).is_file():
        return Path(env)
    # 剪映内置 ffmpeg：AppData/Local/JianyingPro/Apps/<ver>/ffmpeg.exe
    def _ver_key(path):
        m = re.search(r"(\d+)\.(\d+)\.(\d+)", str(path))
        return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)

    cands = []
    for base in [
        USER_HOME / "AppData/Local/JianyingPro/Apps",
        USER_HOME / "AppData/Local/JianyingPro",
    ]:
        cands += sorted(glob.glob(str(base / "*" / "ffmpeg.exe")), key=_ver_key, reverse=True)
        cands.append(base / "ffmpeg.exe")
    cands += [USER_HOME / "ffmpeg.exe"]
    found = _first_existing(cands, "file")
    if found:
        return found
    # PATH 里的 ffmpeg
    w = shutil.which("ffmpeg")
    if w:
        return Path(w)
    return None


def find_draft_root():
    env = os.environ.get("JIANYING_DRAFT_ROOT")
    if env and Path(env).is_dir():
        return Path(env)
    cands = [
        USER_HOME / "AppData/Local/JianyingPro/User Data/Projects/com.lveditor.draft",
        USER_HOME / "Documents/JianyingPro Drafts",
        USER_HOME / "JianyingPro Drafts",
    ]
    return _first_existing(cands, "dir")


def find_asr_libs():
    """faster-whisper、numpy、av 等第三方包目录（含 faster_whisper 子目录）。"""
    env = os.environ.get("JIANYING_ASR_LIBS")
    if env and (Path(env) / "faster_whisper").is_dir():
        return Path(env)
    cands = [
        SKILL_ROOT / "asr_libs",
    ]
    # 从所有工作区里找 asr_libs
    cands += sorted(glob.glob(str(USER_HOME / "WorkBuddy AI/*/jianying_auto/asr_libs")), reverse=True)
    for c in cands:
        p = Path(c)
        if (p / "faster_whisper").is_dir():
            return p
    # 系统 python 是否直接装了 faster_whisper
    try:
        import faster_whisper  # noqa
        return None  # 已在 sys.path 中
    except ImportError:
        return None


def find_asr_model():
    env = os.environ.get("JIANYING_ASR_MODEL")
    if env and (Path(env) / "model.bin").is_file():
        return Path(env)
    base = USER_HOME / ".cache/huggingface/hub/models--Systran--faster-whisper-small/snapshots"
    found = sorted(glob.glob(str(base / "*" / "model.bin")), reverse=True)
    if found:
        return Path(found[0]).parent
    # 本地 skill 内也可能放模型
    found = sorted(glob.glob(str(SKILL_ROOT / "models/**/model.bin")), reverse=True)
    if found:
        return Path(found[0]).parent
    return None


def find_cache_root():
    env = os.environ.get("JIANYING_CACHE_ROOT")
    if env:
        return Path(env).expanduser()
    return USER_HOME / "AppData/Local/JianyingPro/User Data/Cache"


def find_bgm():
    """BGM 音频：优先 JIANYING_BGM_PATH，其次 assets/bgm.mp3 或剪映本地缓存；若缺失则返回 None（跳过 BGM 轨）。"""
    env = os.environ.get("JIANYING_BGM_PATH")
    if env and Path(env).expanduser().is_file():
        return Path(env).expanduser()
    for cand in (
        ASSETS / "bgm.mp3",
        ASSETS / "void_bgm.mp3",
        find_cache_root() / "music/3bab1630e15936a6e5d98b7deda95357.mp3",
    ):
        if cand.is_file():
            return cand
    return None


def ensure_asr_importable():
    """把 ASR 依赖目录插入 sys.path，返回 (ok, msg)。"""
    libs = find_asr_libs()
    if libs and str(libs) not in sys.path:
        sys.path.insert(0, str(libs))
    try:
        import numpy  # noqa
        import faster_whisper  # noqa
        return True, "ASR 依赖可用；库目录=%s" % (libs or "系统 Python")
    except Exception as e:
        return False, ("faster_whisper/numpy 不可用：%s。请设置 JIANYING_ASR_LIBS "
                       "指向含 faster_whisper 的 site-packages 目录，或 pip install "
                       "faster-whisper numpy（模型需 Systran/faster-whisper-small）。" % e)


def summary():
    return {
        "skill_root": str(SKILL_ROOT),
        "assets": str(ASSETS),
        "ffmpeg": str(find_ffmpeg() or ""),
        "draft_root": str(find_draft_root() or ""),
        "asr_libs": str(find_asr_libs() or ""),
        "asr_model": str(find_asr_model() or ""),
        "bgm": str(find_bgm() or ""),
    }


if __name__ == "__main__":
    import json
    print(json.dumps(summary(), ensure_ascii=False, indent=2))
    ok, msg = ensure_asr_importable()
    print("ASR:", "OK" if ok else "MISSING", msg)
