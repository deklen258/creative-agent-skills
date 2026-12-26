# -*- coding: utf-8 -*-
"""从原片提取 16k 单声道 WAV → 词级转写 asr_words.json（含静音分析）。

用法: python transcribe.py <原片路径> [--workdir 工作目录] [--skip-asr]
  --skip-asr 只做 WAV 提取 + 静音分析，不跑模型（适合只想先拿剪辑点）。
env.py 自动定位 ffmpeg / faster-whisper 库 / 本地模型；可被环境变量覆盖。
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import env  # noqa: E402
import dedup  # noqa: E402

# 必须在 import numpy 之前把 ASR 依赖目录插入 sys.path，
# 否则会加载到一个空的 numpy 命名空间包（frombuffer 不存在）。
_ASR_OK, _ASR_MSG = env.ensure_asr_importable()


def extract_wav(ffmpeg, video, wav):
    if wav.exists():
        return
    subprocess.run([str(ffmpeg), "-y", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000",
                    "-c:a", "pcm_s16le", str(wav)], capture_output=True, check=True)


def analyze_silence(wav, out_path, threshold=-42.0, min_dur=0.8, win_ms=20):
    import numpy as np
    import wave
    with wave.open(str(wav), "rb") as w:
        sr = w.getframerate()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    win = int(win_ms / 1000.0 * sr)
    frames = data[: len(data) // win * win].reshape(-1, win)
    rms = np.sqrt((frames ** 2).mean(axis=1))
    db = 20 * np.log10(rms + 1e-8)
    silent = db < threshold
    segs, start = [], None
    for i, s in enumerate(silent):
        if s and start is None:
            start = i
        elif not s and start is not None:
            dur = (i - start) * win_ms / 1000.0
            if dur >= min_dur:
                segs.append([round(start * win_ms / 1000.0, 3), round(i * win_ms / 1000.0, 3), round(dur, 3)])
            start = None
    if start is not None:
        dur = (len(silent) - start) * win_ms / 1000.0
        if dur >= min_dur:
            segs.append([round(start * win_ms / 1000.0, 3), round(len(silent) * win_ms / 1000.0, 3), round(dur, 3)])
    out_path.write_text(json.dumps(segs, ensure_ascii=False, indent=2), encoding="utf-8")
    return segs


def transcribe(wav, out_path):
    ok, msg = env.ensure_asr_importable()
    if not ok:
        raise RuntimeError(msg)
    model_dir = env.find_asr_model()
    if not model_dir:
        raise RuntimeError("找不到 faster-whisper small 模型。设置 JIANYING_ASR_MODEL 指向模型快照目录"
                           "（含 model.bin），或先下载 Systran/faster-whisper-small。")
    import numpy as np
    import wave
    from faster_whisper import WhisperModel
    with wave.open(str(wav), "rb") as w:
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    audio = data.astype(np.float32) / 32768.0
    print("loading model: %s" % model_dir, flush=True)
    model = WhisperModel(str(model_dir), device="cpu", compute_type="int8", local_files_only=True)
    segments, _ = model.transcribe(audio, language="zh", word_timestamps=True, vad_filter=False,
                                   beam_size=5, condition_on_previous_text=False)
    out = []
    for seg in segments:
        words = [{"start": round(w.start, 3), "end": round(w.end, 3), "word": w.word,
                  "prob": round(w.probability, 3)} for w in (seg.words or [])]
        out.append({"start": round(seg.start, 3), "end": round(seg.end, 3),
                    "text": seg.text, "words": words})
        print("[%.2f-%.2f] %s" % (seg.start, seg.end, seg.text), flush=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def main():
    if not _ASR_OK:
        raise RuntimeError(_ASR_MSG)
    ap = argparse.ArgumentParser(description="原片 → WAV → 静音分析 + 词级转写")
    ap.add_argument("video")
    ap.add_argument("--workdir", default=".")
    ap.add_argument("--ffmpeg")
    ap.add_argument("--skip-asr", action="store_true")
    args = ap.parse_args()

    ffmpeg = Path(args.ffmpeg) if args.ffmpeg else env.find_ffmpeg()
    if not ffmpeg or not ffmpeg.exists():
        raise RuntimeError("找不到 ffmpeg，设置 JIANYING_FFMPEG 或 --ffmpeg")
    wd = Path(args.workdir).resolve()
    wd.mkdir(parents=True, exist_ok=True)
    video = Path(args.video).resolve()
    if not video.exists():
        raise RuntimeError("原片不存在: %s" % video)

    wav = wd / "voice_16k.wav"
    print("extract wav -> %s" % wav, flush=True)
    extract_wav(ffmpeg, video, wav)

    sil = analyze_silence(wav, wd / "silence_segments.json")
    print(">0.8s 静音段 %d 个:" % len(sil))
    for a, b, d in sil:
        print("  %.2f - %.2f (%.2fs)" % (a, b, d))

    if args.skip_asr:
        print("skip-asr：未生成 asr_words.json / repeat_candidates.json")
        return
    out = transcribe(wav, wd / "asr_words.json")
    print("saved %s (%d 句)" % (wd / "asr_words.json", len(out)))

    # 自动检测口播重复/重录/起头卡壳，产出 repeat_candidates.json
    import wave
    with wave.open(str(wav), "rb") as w:
        wav_dur = w.getnframes() / float(w.getframerate())
    dup_res, dup_path = dedup.analyze_workdir(wd, video_dur_s=wav_dur)
    print("检测到疑似重复/重录段 %d 处 -> %s" % (dup_res["drop_count"], dup_path))
    for d in dup_res["drops"]:
        ref = d.get("kept_ref")
        ref_str = (" -> 保留 [%.2f-%.2f] %s" % (ref["start"], ref["end"], ref["text"])) if ref else ""
        print("  [%.2f-%.2f] (%s, sim=%.2f) 剪掉: %s%s" % (
            d["start"], d["end"], d["reason"], d["similarity"], d["text"], ref_str))


if __name__ == "__main__":
    main()
