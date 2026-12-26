# -*- coding: utf-8 -*-
"""从原片一键生成「口播标准包装」剪映草稿（7 轨、全要素可编辑）。

直接被任意 agent 调用，不依赖 WorkBuddy 专有工具：
    python build_draft.py <原片路径> [--name 草稿名] [--edits edits.json] [--workdir 工作目录]

剪辑点来源优先级：
  1) --edits JSON 里的 keep 区间（人工/agent 校对结果，推荐；若同时提供 drop 也会扣掉）
  2) 未给 keep 时，自动用 <workdir>/silence_segments.json 反推非静音段，
     并自动扣除 repeat_candidates.json（重复口播/起头重说）与 edits.drop（Agent 补充语义去重）

标准（已固化，除 edits 覆盖外不改）：
  停顿>0.8s剪掉；口误/重复口播剪掉；视频1.15倍速；音画分离+降噪；人声+12.5dB；
  BGM=Void 单段截取 -10dB 无淡入淡出；字幕15号/重点标黄/每行一句/扣1不加；
  标题15号（无默认文案，必须由 Agent 通读全文后为本条视频新写，第一行标黄第二行白字）；
  人物标签=预设文本1原始模板；顶部黑幕；原画质引用不转码；全部可编辑。
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import env  # noqa: E402
import dedup  # noqa: E402

HERE = Path(__file__).resolve().parent
ASSETS = env.ASSETS

# ---- 固定标准参数（用户 2026-11-29 最终确认，勿随意改）----
PAUSE_THRESHOLD_S = 0.8
BGM_DB = -10.0
VOICE_DB = 12.5
SUBTITLE_SIZE = 15.0
TITLE_SIZE = 15.0
MAX_CHARS_PER_LINE = 10
VIDEO_SPEED = 1.15
WIDTH, HEIGHT = 1080, 1920
FPS = 30.0
BGM_MUSIC_ID = "7534918707950635018"

# 默认高亮词 / 修正 / 跳过（可由 edits.json 覆盖）
DEFAULT_HIGHLIGHTS = ["不讲课只实操", "AI时代", "线下训练营", "技术交给我们",
                      "30到50岁", "AI赋能", "满血版智能体", "抓往AI机会"]
DEFAULT_SKIP_KEYWORDS = ["评论区扣1", "评论区扣一"]
DEFAULT_TEXT_FIX = {
    "智能剔": "智能体", "卧儿的排版": "我来排版",
    "咱们线下见证章": "咱们线下见证", "正式拼资源": "正是拼资源",
}
# 主标题不再提供默认文案：必须由 Agent 通读全文后每次现写（通过 edits.json["title"] 或 --title 传入）

YELLOW = (1.0, 0.86, 0.0)
WHITE = (1.0, 1.0, 1.0)
BLACK = (0.0, 0.0, 0.0)


def db_to_volume(db):
    return 10 ** (db / 20.0)


def uid():
    return uuid.uuid4().hex


# ---------- 基础构造 ----------
def probe_duration(ffmpeg, path):
    out = subprocess.run([str(ffmpeg), "-i", str(path)], capture_output=True, text=True,
                         encoding="utf-8", errors="ignore").stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out)
    if not m:
        raise RuntimeError("无法探测时长: %s" % path)
    return int((int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])) * 1_000_000)


def new_speed(content, speed=1.0):
    sid = uid()
    content["materials"]["speeds"].append({
        "curve_speed": None, "id": sid, "mode": 0, "speed": speed, "type": "speed"})
    return sid


def base_segment(material_id, start_us, duration_us, speed_id):
    return {
        "enable_adjust": True, "enable_color_correct_adjust": False,
        "enable_color_curves": True, "enable_color_match_adjust": False,
        "enable_color_wheels": True, "enable_lut": True, "enable_smart_color_adjust": False,
        "last_nonzero_volume": 1.0, "reverse": False, "track_attribute": 0,
        "track_render_index": 0, "visible": True, "id": uid(), "material_id": material_id,
        "target_timerange": {"start": start_us, "duration": duration_us},
        "source_timerange": {"start": 0, "duration": duration_us},
        "common_keyframes": [], "keyframe_refs": [], "speed": 1.0, "volume": 1.0,
        "extra_material_refs": [speed_id], "is_tone_modify": False,
    }


def video_material(path, material_name, w, h, dur):
    mid = uid()
    return {
        "audio_fade": None, "category_id": "", "category_name": "local", "check_flag": 63487,
        "crop": {"upper_left_x": 0.0, "upper_left_y": 0.0, "upper_right_x": 1.0,
                 "upper_right_y": 0.0, "lower_left_x": 0.0, "lower_left_y": 1.0,
                 "lower_right_x": 1.0, "lower_right_y": 1.0},
        "crop_ratio": "free", "crop_scale": 1.0,
        "duration": dur, "height": h, "id": mid, "local_material_id": "",
        "material_id": mid, "material_name": material_name, "media_path": "",
        "path": str(path), "type": "video", "width": w,
    }


def clip(alpha=1.0, scale_x=1.0, scale_y=1.0, x=0.0, y=0.0, rotation=0.0):
    return {
        "alpha": alpha, "flip": {"horizontal": False, "vertical": False},
        "rotation": rotation, "scale": {"x": scale_x, "y": scale_y},
        "transform": {"x": x, "y": y},
    }


def make_style(start, end, color, size, bold=False, border=None):
    st = {
        "fill": {"alpha": 1.0, "content": {
            "render_type": "solid", "solid": {"alpha": 1.0, "color": list(color)}}},
        "range": [start, end], "size": size, "bold": bold,
        "italic": False, "underline": False, "strokes": [],
    }
    if border:
        st["strokes"].append({
            "content": {"solid": {"alpha": 1.0, "color": list(border["color"])}},
            "width": border["width"]})
    return st


def text_material(text, *, size=SUBTITLE_SIZE, color=WHITE, bold=True,
                  align=1, border=None, max_width=0.9, styles=None):
    mid = uid()
    if styles is None:
        styles = [make_style(0, len(text), color, size, bold, border)]
    return {
        "id": mid, "content": json.dumps({"styles": styles, "text": text}, ensure_ascii=False),
        "typesetting": 0, "alignment": align, "letter_spacing": 0.0,
        "line_spacing": 0.02, "line_feed": 1, "line_max_width": max_width,
        "force_apply_line_max_width": False,
        "type": "subtitle", "global_alpha": 1.0,
        "check_flag": 7 | (8 if border else 0),
    }


def highlight_styles(text, highlights, size=SUBTITLE_SIZE, border=None):
    spans = []
    for kw in highlights:
        pos = 0
        while True:
            i = text.find(kw, pos)
            if i < 0:
                break
            spans.append((i, i + len(kw)))
            pos = i + len(kw)
    if not spans:
        return [make_style(0, len(text), WHITE, size, True, border)]
    spans.sort()
    merged = []
    for s, e in spans:
        if merged and s < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    styles, cursor = [], 0
    for s, e in merged:
        if s > cursor:
            styles.append(make_style(cursor, s, WHITE, size, True, border))
        styles.append(make_style(s, e, YELLOW, size, True, border))
        cursor = e
    if cursor < len(text):
        styles.append(make_style(cursor, len(text), WHITE, size, True, border))
    return styles


def audio_material(path, dur, name, music_id=None):
    mid = uid()
    return {
        "app_id": 0, "category_id": "", "category_name": "local", "check_flag": 3,
        "copyright_limit_type": "none", "duration": dur, "effect_id": "", "formula_id": "",
        "id": mid, "local_material_id": mid, "music_id": music_id or mid, "name": name,
        "path": str(path), "source_platform": 0, "type": "music", "wave_points": [],
    }


def original_sound_material(video_material_id, video_path, dur, name="原片人声"):
    """音画分离：从视频剥离出的原声素材 type=video_original_sound。"""
    mid = uid()
    return {
        "ai_music_enter_from": "", "ai_music_generate_scene": 0, "ai_music_type": 0,
        "aigc_audio_generate_info": None, "aigc_audio_type": "none", "aigc_history_id": "",
        "aigc_item_id": "", "app_id": 0, "category_id": "", "category_name": "local",
        "check_flag": 3, "cloned_model_type": "", "copyright_limit_type": "none",
        "duration": dur, "effect_id": "", "formula_id": "", "id": mid,
        "intensifies_path": "", "is_ai_clone_tone": False, "is_ai_clone_tone_post": False,
        "is_ai_generate_content": False, "is_text_edit_overdub": False, "is_ugc": False,
        "local_material_id": mid, "lyric_type": 0, "mock_tone_speaker": "",
        "moyin_emotion": "", "music_id": video_material_id, "music_source": "",
        "name": name, "path": str(video_path), "pgc_id": "", "pgc_name": "",
        "query": "", "request_id": "", "resource_id": "", "search_id": "",
        "similiar_music_info": {"original_song_id": "", "original_song_name": ""},
        "sound_separate_type": "", "source_from": "", "source_platform": 0,
        "team_id": "", "text_id": "", "third_resource_id": "", "tone_category_id": "",
        "tone_category_name": "", "tone_effect_id": "", "tone_effect_name": "",
        "tone_emotion_name_key": "", "tone_emotion_role": "", "tone_emotion_scale": 0.0,
        "tone_emotion_selection": "", "tone_emotion_style": "", "tone_platform": "",
        "tone_second_category_id": "", "tone_second_category_name": "", "tone_speaker": "",
        "tone_type": "", "tts_benefit_info": None, "tts_generate_scene": 0,
        "tts_language_info": None, "tts_task_id": "", "type": "video_original_sound",
        "unique_id": "", "video_id": "", "wave_points": [],
    }


def denoise_material(content):
    did = uid()
    content["materials"]["realtime_denoises"].append({
        "id": did, "type": "realtime_denoise", "is_denoise": True,
        "denoise_mode": 0, "denoise_rate": 0.85, "path": "",
        "sami_name": "denoise_v2", "sami_version": "1.0", "sami_type": 2,
    })
    return did


def make_track(track_type, name):
    return {"attribute": 0, "flag": 0, "id": uid(), "is_default_name": False,
            "name": name, "segments": [], "type": track_type}


# ---------- 主标题校验 ----------
def resolve_title(cli_title, edits):
    """强制使用 Agent 通读全文后新写的主标题，禁止回退到固定默认文案。"""
    raw = cli_title if cli_title is not None else (edits or {}).get("title")
    if isinstance(raw, str):
        raw = raw.replace("\\n", "\n").strip()
    if not raw or raw.startswith("<必填") or raw.upper().startswith("TODO"):
        raise RuntimeError(
            "未提供主标题（已禁用默认标题文案）。"
            "请先通读 asr_words.json 全文，为本条视频独立撰写两行主标题，"
            "写入 edits.json 的 \"title\" 字段（用 \\n 分行）或通过 --title 传入。"
        )
    return raw


def make_title_styles(title_text, border):
    """两行标题：第一行标黄，第二行（及之后）标白；单行则全黄。"""
    if "\n" in title_text:
        nl = title_text.index("\n")
        styles = []
        if nl > 0:
            styles.append(make_style(0, nl, YELLOW, TITLE_SIZE, True, border))
        if nl < len(title_text):
            styles.append(make_style(nl, len(title_text), WHITE, TITLE_SIZE, True, border))
        return styles
    return [make_style(0, len(title_text), YELLOW, TITLE_SIZE, True, border)]


# ---------- 剪辑点 ----------
def _collect_auto_repeat_drops(workdir, asr_path):
    """读取或现场生成 repeat_candidates.json 中的重复/重录裁剪区间。"""
    rp = Path(workdir) / "repeat_candidates.json"
    if rp.exists():
        data = json.loads(rp.read_text(encoding="utf-8"))
        return [(float(d["start"]), float(d["end"])) for d in data.get("drops", [])]
    if asr_path and Path(asr_path).exists():
        asr = json.loads(Path(asr_path).read_text(encoding="utf-8"))
        _, drops = dedup.detect_repeats(asr)
        return [(float(d["start"]), float(d["end"])) for d in drops]
    return []


def resolve_keep(edits, workdir, video_dur_s, asr_path=None, keep_repeats=False):
    """返回 (keep_intervals, applied_drops)。

    优先级：
      1) edits.keep：直接采用；若同时给了 edits.drop，再扣掉 drop 区间
      2) 未给 edits.keep：从 silence_segments.json 反推非静音区间（含末段），
         并自动扣除 repeat_candidates.json 的重复口播区间与 edits.drop 区间
    """
    edits = edits or {}
    manual_drops = [(float(a), float(b)) for a, b in edits.get("drop", [])]

    keep = edits.get("keep")
    if keep:
        base = [(max(0.0, float(a)), min(video_dur_s, float(b))) for a, b in keep]
        if manual_drops:
            base = dedup.subtract_intervals(base, manual_drops, min_len=0.1)
        else:
            base = [(round(a, 3), round(b, 3)) for a, b in base if b - a >= 0.1]
        return base, manual_drops

    sp = Path(workdir) / "silence_segments.json"
    if not sp.exists():
        raise RuntimeError("未提供 keep 且找不到 %s；请先运行 transcribe.py 或写 edits.json" % sp)
    sil = json.loads(sp.read_text(encoding="utf-8"))
    blocks = dedup.blocks_from_silence(sil, total_dur_s=video_dur_s, min_block=0.35)

    applied_drops = []
    use_auto_dedup = (not keep_repeats) and (edits.get("use_auto_dedup", True) is not False)
    if use_auto_dedup:
        applied_drops.extend(_collect_auto_repeat_drops(workdir, asr_path))
    applied_drops.extend(manual_drops)
    applied_drops = dedup.merge_intervals(applied_drops, gap_tol=0.02)

    if applied_drops:
        blocks = dedup.subtract_intervals(blocks, applied_drops, min_len=0.35)
    blocks = [(max(0.0, a), min(video_dur_s, b)) for a, b in blocks if min(video_dur_s, b) - max(0.0, a) >= 0.35]
    return blocks, applied_drops


# ---------- 字幕 ----------
def build_subtitles(asr_path, keep_mapped, text_fix, skip_keywords, highlights):
    data = json.loads(Path(asr_path).read_text(encoding="utf-8"))

    def locate_interval(t):
        for idx, (s, e, dst) in enumerate(keep_mapped):
            if s - 1e-6 <= t <= e + 1e-6:
                return idx, s, e, dst
        return None

    def map_clamped(t, s, e, dst):
        tc = min(max(t, s), e)
        return dst + (tc - s) / VIDEO_SPEED

    out = []
    for seg in data:
        # 按命中的 keep 区间分组，防止单条转写跨过被剪掉的重复段时字幕错位或丢失
        groups = []
        for w in seg.get("words", []):
            if not (w.get("word") or "").strip():
                continue
            mid = (float(w["start"]) + float(w["end"])) / 2.0
            loc = locate_interval(mid)
            if loc is None:
                continue
            idx, s, e, dst = loc
            if not groups or groups[-1][0] != idx:
                groups.append((idx, s, e, dst, [w]))
            else:
                groups[-1][4].append(w)

        for _, s, e, dst, words in groups:
            full = "".join(w["word"].strip() for w in words)
            for a, b in text_fix.items():
                full = full.replace(a, b)
            if any(kw in full for kw in skip_keywords):
                continue
            s_ok = map_clamped(float(words[0]["start"]), s, e, dst)
            e_ok = map_clamped(float(words[-1]["end"]), s, e, dst)
            if e_ok <= s_ok:
                continue
            total = len(full)
            n_lines = max(1, math.ceil(total / MAX_CHARS_PER_LINE))
            base, extra = divmod(total, n_lines)
            cursor = 0
            for i in range(n_lines):
                n = base + (1 if i < extra else 0)
                if n <= 0:
                    continue
                line = full[cursor:cursor + n]
                ls = s_ok + (e_ok - s_ok) * (cursor / total)
                le = s_ok + (e_ok - s_ok) * ((cursor + n) / total)
                cursor += n
                if le > ls:
                    out.append((ls, le, line, highlights))
    out.sort(key=lambda x: x[0])
    clean = []
    for s, e, t, hl in out:
        if clean and s < clean[-1][1]:
            s = clean[-1][1]
            if e <= s:
                continue
        clean.append((s, e, t, hl))
    return clean


# ---------- 主流程 ----------
def build(args):
    ffmpeg = Path(args.ffmpeg) if args.ffmpeg else env.find_ffmpeg()
    draft_root = Path(args.draft_root) if args.draft_root else env.find_draft_root()
    workdir = Path(args.workdir).resolve() if args.workdir else Path.cwd()
    video = Path(args.video).resolve()
    name = args.name or (video.stem + "_标准成品")
    if not video.exists():
        raise RuntimeError("原片不存在: %s" % video)
    if not ffmpeg or not ffmpeg.exists():
        raise RuntimeError("找不到 ffmpeg，请设置 JIANYING_FFMPEG 或 --ffmpeg")
    if not draft_root:
        raise RuntimeError("找不到剪映草稿根目录，请设置 JIANYING_DRAFT_ROOT 或 --draft-root")

    edits = json.loads(Path(args.edits).read_text(encoding="utf-8")) if args.edits else {}
    highlights = edits.get("highlights", DEFAULT_HIGHLIGHTS)
    skip_keywords = edits.get("skip_keywords", DEFAULT_SKIP_KEYWORDS)
    text_fix = edits.get("text_fix", DEFAULT_TEXT_FIX)
    title_text = resolve_title(args.title, edits)

    asr_path = args.asr or (workdir / "asr_words.json")
    if not Path(asr_path).exists():
        raise RuntimeError("找不到词级转写 %s；请先运行 transcribe.py" % asr_path)

    video_dur_s = probe_duration(ffmpeg, video) / 1e6
    keep, applied_drops = resolve_keep(
        edits, workdir, video_dur_s, asr_path=asr_path, keep_repeats=args.keep_repeats
    )
    if not keep:
        raise RuntimeError("没有可用的保留区间，检查 edits.keep / edits.drop 或静音分析")

    keep_mapped, dst = [], 0.0
    for s, e in keep:
        keep_mapped.append((s, e, dst))
        dst += (e - s) / VIDEO_SPEED
    total_us = int(dst * 1_000_000)

    content = json.loads((ASSETS / "templates/draft_content_template.json").read_text(encoding="utf-8"))
    meta = json.loads((ASSETS / "templates/draft_meta_info.json").read_text(encoding="utf-8"))
    now = int(time.time())
    content.update({"id": str(uuid.uuid4()).upper(), "name": name,
                    "canvas_config": {"width": WIDTH, "height": HEIGHT, "ratio": "original"},
                    "fps": FPS, "duration": total_us, "create_time": now, "update_time": now})
    content["materials"]["speeds"] = []

    video_track = make_track("video", "原片")
    voice_track = make_track("audio", "原片人声")
    bar_track = make_track("video", "顶部黑幕")
    title_track = make_track("text", "主标题")
    preset_track = make_track("text", "人物标签_预设文本1")
    sub_track = make_track("text", "口播字幕")
    bgm_track = make_track("audio", "背景音乐")
    content["tracks"] = [video_track, voice_track, bar_track, title_track,
                         preset_track, sub_track, bgm_track]

    # 1. 原片画面（静音）+ 音画分离人声轨（带降噪）
    vm = video_material(video, video.name, WIDTH, HEIGHT, probe_duration(ffmpeg, video))
    content["materials"]["videos"].append(vm)
    osm = original_sound_material(vm["id"], video, probe_duration(ffmpeg, video))
    content["materials"]["audios"].append(osm)
    for s, e, d in keep_mapped:
        src_dur = int((e - s) * 1_000_000)
        tl_dur = int((e - s) / VIDEO_SPEED * 1_000_000)
        d_us = int(d * 1_000_000)
        seg = base_segment(vm["id"], d_us, tl_dur, new_speed(content, VIDEO_SPEED))
        seg["source_timerange"] = {"start": int(s * 1_000_000), "duration": src_dur}
        seg["speed"] = VIDEO_SPEED
        seg["volume"] = 0.0
        seg.update({"clip": clip(), "uniform_scale": {"on": True, "value": 1.0},
                    "hdr_settings": {"intensity": 1.0, "mode": 1, "nits": 1000}})
        video_track["segments"].append(seg)

        denoise_id = denoise_material(content)
        scm_id = uid()
        content["materials"]["sound_channel_mappings"].append({
            "audio_channel_mapping": 0, "id": scm_id, "is_config_open": False, "type": "none"})
        vs_id = uid()
        content["materials"]["vocal_separations"].append({
            "choice": 0, "enter_from": "", "final_algorithm": "", "id": vs_id,
            "production_path": "", "removed_sounds": [], "time_range": None,
            "type": "vocal_separation"})
        vseg = base_segment(osm["id"], d_us, tl_dur, new_speed(content, VIDEO_SPEED))
        vseg["source_timerange"] = {"start": int(s * 1_000_000), "duration": src_dur}
        vseg["speed"] = VIDEO_SPEED
        vseg["volume"] = db_to_volume(VOICE_DB)
        vseg["intensifies_audio"] = True
        vseg["extra_material_refs"].extend([denoise_id, scm_id, vs_id])
        vseg["clip"] = None
        vseg["hdr_settings"] = None
        voice_track["segments"].append(vseg)

    # 2. 顶部黑幕
    bar_path = ASSETS / "top_bar_v16.png"
    bm = video_material(bar_path, "顶部黑幕", 1080, 400, total_us)
    content["materials"]["videos"].append(bm)
    bseg = base_segment(bm["id"], 0, total_us, new_speed(content))
    bseg.update({"clip": clip(x=0.0, y=0.65), "uniform_scale": {"on": True, "value": 1.0},
                 "hdr_settings": None})
    bar_track["segments"].append(bseg)

    # 3. 主标题（第一行标黄，第二行标白；文案由 Agent 通读全文现写）
    border = {"color": BLACK, "width": 0.09}
    tstyles = make_title_styles(title_text, border)
    tm = text_material(title_text, size=TITLE_SIZE, align=1, max_width=0.95, styles=tstyles)
    content["materials"]["texts"].append(tm)
    tseg = base_segment(tm["id"], 0, total_us, new_speed(content))
    tseg.update({"clip": clip(x=0.0, y=0.625), "uniform_scale": {"on": True, "value": 1.0}})
    title_track["segments"].append(tseg)

    # 4. 人物标签：预设文本1 原始文字模板
    preset_raw = (ASSETS / "preset5_inner_draft.json").read_text(encoding="utf-8")
    cache_root_posix = env.find_cache_root().as_posix()
    preset_raw = preset_raw.replace("{{JIANYING_CACHE_ROOT}}", cache_root_posix)
    preset_inner = json.loads(preset_raw)
    pm = preset_inner["materials"]
    for key in ["texts", "text_templates", "effects", "material_animations", "flowers"]:
        content["materials"].setdefault(key, []).extend(json.loads(json.dumps(pm.get(key, []))))
    for tt in content["materials"].get("text_templates", []):
        for rk in ["text_info_resources", "non_text_info_resources"]:
            for r in tt.get(rk, []):
                ai = r.get("attach_info")
                if isinstance(ai, dict) and "duration" in ai:
                    ai["duration"] = total_us  # 只延长资源存在时长；动画保持 0.5s
    preset_segment = json.loads(json.dumps(preset_inner["tracks"][1]["segments"][0]))
    preset_segment["id"] = uid()
    preset_segment["target_timerange"] = {"start": 0, "duration": total_us}
    preset_segment["source_timerange"] = None
    preset_track["segments"].append(preset_segment)

    # 5. 字幕
    subs = build_subtitles(asr_path, keep_mapped, text_fix, skip_keywords, highlights)
    for s, e, text, hl in subs:
        sm = text_material(text, size=SUBTITLE_SIZE, align=1, max_width=0.9,
                           styles=highlight_styles(text, hl, SUBTITLE_SIZE,
                                                   {"color": BLACK, "width": 0.085}))
        content["materials"]["texts"].append(sm)
        s_us = int(s * 1_000_000)
        d_us = int((e - s) * 1_000_000)
        sseg = base_segment(sm["id"], s_us, d_us, new_speed(content))
        sseg["target_timerange"] = {"start": s_us, "duration": d_us}
        sseg["source_timerange"] = None
        sseg.update({"clip": clip(x=0.0, y=-0.62), "uniform_scale": {"on": True, "value": 1.0}})
        sub_track["segments"].append(sseg)

    # 6. BGM：单段截取铺满，不变速，无淡入淡出（若未配置本地 BGM 则优雅跳过）
    bgm_found = env.find_bgm()
    bgm_path = Path(bgm_found) if bgm_found else None
    if bgm_path and bgm_path.is_file():
        bgm_dur = probe_duration(ffmpeg, bgm_path)
        am = audio_material(bgm_path, bgm_dur, bgm_path.stem, music_id=BGM_MUSIC_ID)
        content["materials"]["audios"].append(am)
        aseg = base_segment(am["id"], 0, total_us, new_speed(content))
        aseg["source_timerange"] = {"start": 0, "duration": total_us}
        aseg["speed"] = 1.0
        aseg["volume"] = db_to_volume(BGM_DB)
        aseg["clip"] = None
        aseg["hdr_settings"] = None
        bgm_track["segments"].append(aseg)

    # ---- 写草稿目录 ----
    folder = draft_root / name
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    for d in [".backup", "Resources", "Timelines", "adjust_mask", "common_attachment",
              "deepagent", "matting", "qr_upload", "smart_crop", "subdraft"]:
        (folder / d).mkdir(exist_ok=True)
    for p in [bar_path, bgm_path]:
        if p and p.is_file():
            shutil.copy2(p, folder / "Resources" / p.name)

    meta.update({"draft_id": str(uuid.uuid4()).upper(), "draft_name": name,
                 "draft_new_version": content["new_version"], "draft_root_path": str(draft_root),
                 "draft_fold_path": str(folder), "tm_duration": total_us,
                 "draft_cover": "draft_cover.jpg"})
    (folder / "draft_content.json").write_text(json.dumps(content, ensure_ascii=False, indent=4), encoding="utf-8")
    (folder / "draft_meta_info.json").write_text(json.dumps(meta, ensure_ascii=False, indent=4), encoding="utf-8")
    (folder / "draft_settings").write_text(
        f"[General]\r\ndraft_create_time={now}\r\ndraft_last_edit_time={now}\r\n"
        "cloud_last_modify_platform=windows\r\n", encoding="utf-8")

    ref_files = ASSETS / "reference_draft_files"
    if ref_files.exists():
        for p in ref_files.iterdir():
            if p.is_file():
                shutil.copy2(p, folder / p.name)

    subprocess.run([str(ffmpeg), "-y", "-ss", "20", "-i", str(video), "-frames:v", "1",
                    "-vf", "scale=540:-1", "-q:v", "3", str(folder / "draft_cover.jpg")],
                   capture_output=True)

    result = {"draft": str(folder), "title": title_text, "duration_s": round(dst, 2),
              "keep": keep, "dropped_repeats": applied_drops,
              "tracks": {t["name"]: len(t["segments"]) for t in content["tracks"]},
              "subtitle_count": len(sub_track["segments"])}
    print(json.dumps(result, ensure_ascii=False, indent=2))

    # 自检
    allids = {it["id"] for v in content["materials"].values() if isinstance(v, list)
              for it in v if isinstance(it, dict) and "id" in it}
    bad_refs = []
    for t in content["tracks"]:
        for s in t["segments"]:
            for r in s.get("extra_material_refs", []):
                if r not in allids:
                    bad_refs.append(r)
    if bad_refs:
        print("自检警告：缺失引用 %d 个" % len(bad_refs), file=sys.stderr)
        return 2
    return 0


def main():
    ap = argparse.ArgumentParser(description="从原片一键生成口播标准包装剪映草稿")
    ap.add_argument("video", help="原片路径")
    ap.add_argument("--name", help="草稿名（默认: <原片名>_标准成品）")
    ap.add_argument("--title", help="主标题文案（两行用 \\n 分隔，必填；或在 edits.json 的 title 字段中提供）")
    ap.add_argument("--edits", help="人工/Agent 校对配置 JSON（title/keep/drop/text_fix/highlights/skip_keywords）")
    ap.add_argument("--keep-repeats", action="store_true", help="跳过 repeat_candidates.json 自动去重（仅在未提供 keep 时生效）")
    ap.add_argument("--asr", help="词级转写 asr_words.json 路径（默认 <workdir>/asr_words.json）")
    ap.add_argument("--workdir", help="工作目录（放 asr_words.json/silence_segments.json，默认当前目录）")
    ap.add_argument("--ffmpeg", help="ffmpeg.exe 路径（默认自动探测）")
    ap.add_argument("--draft-root", help="剪映草稿根目录（默认自动探测）")
    args = ap.parse_args()
    return build(args)


if __name__ == "__main__":
    sys.exit(main())
