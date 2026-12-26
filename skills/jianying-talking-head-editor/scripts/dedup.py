# -*- coding: utf-8 -*-
"""口播重复/重录/起头卡壳自动检测。

读取 transcribe.py 产出的 asr_words.json（词级时间戳）与 silence_segments.json，
检测以下 3 类常见口播重复并输出 repeat_candidates.json：
  1) full_retake      整句/整段重录（连续或邻近多次重复说同一句，默认保留最后最完整的一遍）
  2) false_start      说一半重来/起头卡壳（前句是后句开头的前缀或高度重叠子串）
  3) intra_repeat     句内起头重复（单条转写片段内部先说了半句又从头重说）

说明：
  - 本脚本负责规则与字面相似度层面的自动去重；
  - 对于“换一种完全不同说法重讲同一意思”的语义重复，仍需 Agent 通读 asr_words.json
    并在 edits.json 中通过 keep 或 drop 补充裁剪。

用法:
    python dedup.py --workdir ./jianying_work [--video-dur 120.5]
"""
import argparse
import difflib
import json
import re
from pathlib import Path

PUNCT_RE = re.compile(r"[\s，。！？、；：,.!?;:\"'“”‘’（）()【】\[\]—\-…·]+")
CLAUSE_SPLIT_RE = re.compile(r"[，。！？；,.!?;]+")


def normalize_text(text):
    return PUNCT_RE.sub("", (text or "").lower())


def char_bigrams(s):
    if len(s) < 2:
        return {s} if s else set()
    return {s[i:i + 2] for i in range(len(s) - 1)}


def text_similarity(a, b):
    """综合字符序列相似度与二元组重叠度，适合中文口播 ASR（容忍少量错别字）。"""
    if not a or not b:
        return 0.0
    seq_ratio = difflib.SequenceMatcher(None, a, b).ratio()
    ba, bb = char_bigrams(a), char_bigrams(b)
    if not ba or not bb:
        return seq_ratio
    jaccard = len(ba & bb) / len(ba | bb)
    return max(seq_ratio, 0.5 * seq_ratio + 0.5 * jaccard)


def prefix_overlap_ratio(short_s, long_s):
    """判断 short_s 是否是 long_s 开头部分的残缺起头（允许 ASR 少量错字/漏字）。"""
    if not short_s or not long_s or len(short_s) > len(long_s):
        return 0.0
    # 对比 short_s 与 long_s 等长前缀（略放宽 2 字）
    head = long_s[: min(len(long_s), len(short_s) + 2)]
    ratio_head = difflib.SequenceMatcher(None, short_s, head).ratio()
    # 也检查 LCS 覆盖率（允许中间多说了一个“呃/那个”）
    matcher = difflib.SequenceMatcher(None, short_s, head)
    matched = sum(block.size for block in matcher.get_matching_blocks())
    cover = matched / len(short_s)
    return max(ratio_head, cover * 0.95)


def containment_ratio(short_s, long_s):
    """short_s 有多少比例顺序出现在 long_s 中。"""
    if not short_s or not long_s:
        return 0.0
    matcher = difflib.SequenceMatcher(None, short_s, long_s)
    matched = sum(block.size for block in matcher.get_matching_blocks())
    return matched / len(short_s)


def split_asr_to_utterances(asr_segments, pause_split_s=0.45):
    """把 Whisper 片段按词间停顿/句末标点拆成更细的话语单元，避免两遍重录粘在一条里。"""
    utterances = []
    for seg in asr_segments:
        words = [w for w in seg.get("words", []) if (w.get("word") or "").strip()]
        if not words:
            txt = (seg.get("text") or "").strip()
            if txt:
                utterances.append({
                    "start": round(float(seg["start"]), 3),
                    "end": round(float(seg["end"]), 3),
                    "text": txt,
                    "norm": normalize_text(txt),
                    "words": [],
                })
            continue

        cur = [words[0]]
        for w in words[1:]:
            prev = cur[-1]
            gap = float(w["start"]) - float(prev["end"])
            prev_txt = (prev.get("word") or "").strip()
            hit_end_punct = bool(re.search(r"[。！？!?]$", prev_txt))
            if gap >= pause_split_s or (hit_end_punct and len(cur) >= 3):
                _emit_utterance(utterances, cur)
                cur = [w]
            else:
                cur.append(w)
        if cur:
            _emit_utterance(utterances, cur)

    for idx, u in enumerate(utterances):
        u["idx"] = idx
    return utterances


def _emit_utterance(out, words):
    text = "".join((w.get("word") or "").strip() for w in words).strip()
    norm = normalize_text(text)
    if not norm:
        return
    out.append({
        "start": round(float(words[0]["start"]), 3),
        "end": round(float(words[-1]["end"]), 3),
        "text": text,
        "norm": norm,
        "words": words,
    })


def detect_intra_utterance_repeat(u):
    """检测单个话语单元内部的起头重说（如“这个方法其实，这个方法其实很简单”）。"""
    words = u.get("words") or []
    if len(words) < 4 or len(u["norm"]) < 7:
        return None

    # 为每个非标点字符映射对应的 word 索引
    char_to_word = []
    chars = []
    for wi, w in enumerate(words):
        n = normalize_text(w.get("word", ""))
        for ch in n:
            chars.append(ch)
            char_to_word.append(wi)
    norm = "".join(chars)
    nlen = len(norm)
    if nlen < 7:
        return None

    # 查找从开头 0..k 的子串是否在后续位置 pos 重现（k >= 3）
    max_prefix = min(14, nlen // 2)
    best = None
    for k in range(max_prefix, 2, -1):
        prefix = norm[:k]
        # 从 k 开始往后找相似起头（最多允许中间隔 4 个废字/口误）
        search_end = min(nlen - k + 1, k + 6)
        for pos in range(k, search_end):
            cand = norm[pos:pos + k]
            sim = difflib.SequenceMatcher(None, prefix, cand).ratio()
            # 短前缀（3字）要求完全一致；>=4字允许少量错字
            threshold = 1.0 if k == 3 else 0.78
            if sim >= threshold:
                wi_restart = char_to_word[pos]
                wi_prev = max(0, wi_restart - 1)
                cut_start = float(words[0]["start"])
                cut_end = float(words[wi_restart]["start"])
                # 若两个词无缝衔接，稍微往前留 0.02s 缓冲，避免切到重说首字
                if cut_end > cut_start + 0.15:
                    dropped_text = "".join(
                        (w.get("word") or "").strip() for w in words[:wi_restart]
                    )
                    kept_text = "".join(
                        (w.get("word") or "").strip() for w in words[wi_restart:]
                    )
                    # 防止把叠词（如“非常重要非常重要”没有后续）误判，要求后半段不少于前半段
                    if len(normalize_text(kept_text)) >= len(normalize_text(dropped_text)):
                        best = {
                            "start": round(cut_start, 3),
                            "end": round(max(float(words[wi_prev]["end"]), cut_end - 0.02), 3),
                            "text": dropped_text,
                            "reason": "intra_repeat",
                            "similarity": round(sim, 3),
                            "kept_ref": {
                                "idx": u["idx"],
                                "start": round(cut_end, 3),
                                "end": u["end"],
                                "text": kept_text,
                            },
                        }
                        break
        if best:
            break
    return best


def detect_repeats(asr_segments, lookahead=5, max_gap_s=45.0):
    """检测所有重复/重录/起头卡壳区间。"""
    utterances = split_asr_to_utterances(asr_segments)
    drops = []
    dropped_indices = set()

    n = len(utterances)
    for i in range(n):
        u = utterances[i]
        a = u["norm"]
        if len(a) < 3:
            continue

        matched_drop = None
        # 在向后 lookahead 句且时间距离 <= max_gap_s 的范围内寻找更晚的重录版本
        for j in range(i + 1, min(n, i + 1 + lookahead)):
            v = utterances[j]
            if v["start"] - u["end"] > max_gap_s:
                break
            b = v["norm"]
            if len(b) < 3:
                continue

            # 1) 说一半重来 / 前缀重录（前句明显更短，且高度匹配后句开头）
            if len(a) < len(b) and (j - i) <= 3:
                p_sim = prefix_overlap_ratio(a, b)
                c_sim = containment_ratio(a, b)
                min_p = 0.85 if len(a) == 3 else 0.68
                is_much_shorter = len(b) >= len(a) * 1.5
                if (is_much_shorter and p_sim >= min_p) or (
                    len(a) >= 5 and is_much_shorter and c_sim >= 0.78
                ):
                    matched_drop = {
                        "idx": u["idx"],
                        "start": u["start"],
                        "end": u["end"],
                        "text": u["text"],
                        "reason": "false_start",
                        "similarity": round(max(p_sim, c_sim), 3),
                        "kept_ref": {
                            "idx": v["idx"],
                            "start": v["start"],
                            "end": v["end"],
                            "text": v["text"],
                        },
                    }
                    break

            # 2) 整句/高相似重录：保留更晚的一遍（若更晚一遍明显更短且残缺则跳过，避免反剪）
            sim = text_similarity(a, b)
            if len(a) >= 4 and len(b) >= 4 and sim >= 0.58:
                if len(b) >= len(a) * 0.72:
                    matched_drop = {
                        "idx": u["idx"],
                        "start": u["start"],
                        "end": u["end"],
                        "text": u["text"],
                        "reason": "full_retake",
                        "similarity": round(sim, 3),
                        "kept_ref": {
                            "idx": v["idx"],
                            "start": v["start"],
                            "end": v["end"],
                            "text": v["text"],
                        },
                    }
                    break

            # 3) 兜底前缀重录（长度接近但前句仍是后句开头）
            if len(a) < len(b) and (j - i) <= 3:
                p_sim = prefix_overlap_ratio(a, b)
                min_p = 0.85 if len(a) == 3 else 0.68
                if p_sim >= min_p:
                    matched_drop = {
                        "idx": u["idx"],
                        "start": u["start"],
                        "end": u["end"],
                        "text": u["text"],
                        "reason": "false_start",
                        "similarity": round(p_sim, 3),
                        "kept_ref": {
                            "idx": v["idx"],
                            "start": v["start"],
                            "end": v["end"],
                            "text": v["text"],
                        },
                    }
                    break

        if matched_drop:
            dropped_indices.add(i)
            drops.append(matched_drop)
            continue

        # 3) 若整句未判为重录，检查句内起头重复
        intra = detect_intra_utterance_repeat(u)
        if intra:
            drops.append(intra)

    # 扩展清理：若连续两句都被标记重录，中间夹着极短停顿/语气词（<=2字，如“呃”“重来”“再来一遍”）也一并清理
    filler_words = {"呃", "嗯", "啊", "哦", "哎", "那个", "重来", "再来", "再来一遍", "重录", "不好意思"}
    for i in range(1, n - 1):
        if i in dropped_indices:
            continue
        u = utterances[i]
        if (i - 1 in dropped_indices or i + 1 in dropped_indices) and (
            u["norm"] in filler_words or (len(u["norm"]) <= 2 and (i - 1 in dropped_indices and i + 1 in dropped_indices))
        ):
            dropped_indices.add(i)
            drops.append({
                "idx": u["idx"],
                "start": u["start"],
                "end": u["end"],
                "text": u["text"],
                "reason": "retake_filler",
                "similarity": 1.0,
                "kept_ref": None,
            })

    drops.sort(key=lambda x: (x["start"], x["end"]))

    # 细调裁剪边界：
    # 1) 吞掉重录段之后紧邻的重启停顿（避免两个重录段之间残留 0.4~0.8s 无声碎块），
    #    同时为相邻的保留句留出 0.05s 呼吸缓冲，不切到首尾音节
    kept_utts = [u for idx, u in enumerate(utterances) if idx not in dropped_indices]
    for d in drops:
        if d["reason"] != "intra_repeat":
            # 若后面还有话语，把本重录段之后的空白过渡一并吸收（留 0.05s 给保留句开头）
            d_idx = d.get("idx")
            if d_idx is not None and d_idx + 1 < len(utterances):
                nxt = utterances[d_idx + 1]
                gap_after = nxt["start"] - d["end"]
                if 0 < gap_after <= 2.0:
                    if (d_idx + 1) in dropped_indices:
                        d["end"] = round(nxt["start"], 3)
                    else:
                        d["end"] = round(max(d["end"], nxt["start"] - 0.05), 3)

        # 确保不侵占紧邻其后的保留句
        for ku in kept_utts:
            if ku["start"] >= d["end"] - 1e-6:
                gap = ku["start"] - d["end"]
                if gap < 0.05:
                    d["end"] = round(max(d["start"], ku["start"] - min(0.04, gap * 0.5)), 3)
                break
        # 确保不侵占紧邻其前的保留句，并吸收前句末尾到本重录段之间 <=0.8s 的多余停顿（留 0.08s 尾音）
        for ku in reversed(kept_utts):
            if ku["end"] <= d["start"] + 1e-6:
                gap = d["start"] - ku["end"]
                if gap < 0.05:
                    d["start"] = round(min(d["end"], ku["end"] + min(0.04, gap * 0.5)), 3)
                elif gap <= 0.8:
                    d["start"] = round(ku["end"] + 0.08, 3)
                break

    # 精简输出（utterances 去掉冗长的逐词数组，方便 Agent 快速通读全文）
    compact_utts = [
        {"idx": u["idx"], "start": u["start"], "end": u["end"], "text": u["text"]}
        for u in utterances
    ]
    return compact_utts, drops


def merge_intervals(intervals, gap_tol=0.05):
    if not intervals:
        return []
    ivs = sorted((float(a), float(b)) for a, b in intervals if float(b) > float(a))
    if not ivs:
        return []
    merged = [list(ivs[0])]
    for a, b in ivs[1:]:
        if a <= merged[-1][1] + gap_tol:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [(round(a, 3), round(b, 3)) for a, b in merged]


def subtract_intervals(base_intervals, drop_intervals, min_len=0.35):
    """从保留区间中扣掉所有 drop 区间，过滤掉过短残片。"""
    if not base_intervals:
        return []
    drops = merge_intervals(drop_intervals, gap_tol=0.02)
    cur = [(float(a), float(b)) for a, b in base_intervals if float(b) > float(a)]
    for da, db in drops:
        nxt = []
        for a, b in cur:
            if db <= a or da >= b:
                nxt.append((a, b))
            else:
                if da > a:
                    nxt.append((a, da))
                if db < b:
                    nxt.append((db, b))
        cur = nxt
    return [(round(a, 3), round(b, 3)) for a, b in cur if (b - a) >= min_len]


def blocks_from_silence(silence_segments, total_dur_s=None, min_block=0.35):
    """从 silence_segments.json 反推非静音区间，包含末段。"""
    sil = sorted((float(a), float(b)) for a, b, *_ in silence_segments)
    blocks = []
    cursor = 0.0
    for a, b in sil:
        if a - cursor >= min_block:
            blocks.append((round(cursor, 3), round(a, 3)))
        cursor = max(cursor, b)
    if total_dur_s is not None and total_dur_s - cursor >= min_block:
        blocks.append((round(cursor, 3), round(total_dur_s, 3)))
    return blocks


def analyze_workdir(workdir, video_dur_s=None, out_name="repeat_candidates.json"):
    wd = Path(workdir).resolve()
    asr_path = wd / "asr_words.json"
    if not asr_path.exists():
        raise RuntimeError("找不到 %s，请先运行 transcribe.py" % asr_path)
    asr = json.loads(asr_path.read_text(encoding="utf-8"))
    utterances, drops = detect_repeats(asr)

    sil_path = wd / "silence_segments.json"
    suggested_keep = []
    if sil_path.exists():
        sil = json.loads(sil_path.read_text(encoding="utf-8"))
        # 若未给视频时长，优先取最末话语或最末静音作为近似上限
        est_dur = video_dur_s
        if est_dur is None:
            cand_ends = [u["end"] for u in utterances] + [float(x[1]) for x in sil]
            est_dur = max(cand_ends) + 0.1 if cand_ends else 0.0
        speech_blocks = blocks_from_silence(sil, total_dur_s=est_dur)
        drop_ivs = [(d["start"], d["end"]) for d in drops]
        suggested_keep = subtract_intervals(speech_blocks, drop_ivs, min_len=0.35)

    result = {
        "utterance_count": len(utterances),
        "drop_count": len(drops),
        "utterances": utterances,
        "drops": drops,
        "suggested_keep": [[a, b] for a, b in suggested_keep],
    }
    out_path = wd / out_name
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result, out_path


def main():
    ap = argparse.ArgumentParser(description="口播重复/重录片段自动检测")
    ap.add_argument("--workdir", default=".", help="含 asr_words.json 的工作目录")
    ap.add_argument("--video-dur", type=float, help="原片总时长（秒，可选）")
    args = ap.parse_args()

    res, out_path = analyze_workdir(args.workdir, video_dur_s=args.video_dur)
    print("检测到疑似重复/重录段 %d 处（共 %d 句），已写入 %s:" % (
        res["drop_count"], res["utterance_count"], out_path))
    for d in res["drops"]:
        ref = d.get("kept_ref")
        ref_str = (" -> 保留 [%.2f-%.2f] %s" % (ref["start"], ref["end"], ref["text"])) if ref else ""
        print("  [%.2f-%.2f] (%s, sim=%.2f) 剪掉: %s%s" % (
            d["start"], d["end"], d["reason"], d["similarity"], d["text"], ref_str))


if __name__ == "__main__":
    main()
