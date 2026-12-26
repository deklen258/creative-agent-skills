"""
Reusable Cinema Finishing Pass, NVENC Mastering Encoder & 16-Frame Decoded QA Sheet Builder (`master_and_qa.py`).

Usage:
  python master_and_qa.py --frames-dir ./raw_frames --master-dir ./master_frames --fps 30 \
      --out-mp4 ./final.mp4 --out-qa ./decoded_qa.jpg \
      [--audio ./audio.wav] [--title-en "TITLE"] [--title-zh "副标题"] [--title-start 12.5]
"""
import argparse
import os
import subprocess
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont

from env_check import find_ffmpeg, probe_ffmpeg_nvenc


def clamp01(v):
    return max(0.0, min(1.0, v))


def smoothstep(a, b, x):
    t = clamp01((x - a) / max(1e-6, b - a))
    return t * t * (3.0 - 2.0 * t)


def finishing_pass(raw_dir, master_dir, fps, fade_in, fade_out, bar_h, title_en, title_zh, title_start):
    os.makedirs(master_dir, exist_ok=True)
    pngs = sorted([f for f in os.listdir(raw_dir) if f.lower().endswith(".png")])
    if not pngs:
        raise RuntimeError(f"No PNG frames found in {raw_dir}")
    total = len(pngs)
    dur = total / float(fps)

    try:
        font_en = ImageFont.truetype(r"C:\Windows\Fonts\georgia.ttf", 40)
    except Exception:
        font_en = ImageFont.load_default()
    try:
        font_zh = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 22)
    except Exception:
        font_zh = ImageFont.load_default()

    for idx, fname in enumerate(pngs, 1):
        im = Image.open(os.path.join(raw_dir, fname)).convert("RGBA")
        W, H = im.size
        t = (idx - 1) / float(fps)
        fade = (smoothstep(0.0, fade_in, t) if fade_in > 0 else 1.0) * (
            1.0 - smoothstep(max(0.0, dur - fade_out), dur, t) if fade_out > 0 else 1.0
        )

        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dr = ImageDraw.Draw(ov)
        if bar_h > 0:
            dr.rectangle([0, 0, W, bar_h], fill=(4, 5, 8, 255))
            dr.rectangle([0, H - bar_h, W, H], fill=(4, 5, 8, 255))
            dr.line([(0, bar_h), (W, bar_h)], fill=(180, 148, 95, 42), width=1)
            dr.line([(0, H - bar_h - 1), (W, H - bar_h - 1)], fill=(180, 148, 95, 42), width=1)

        if title_en and title_start is not None and t >= title_start:
            tf = smoothstep(title_start, title_start + 0.52, t) * (1.0 - smoothstep(dur - 0.35, dur, t) * 0.45)
            grad_top = H - bar_h - 145
            for y in range(grad_top, H - bar_h):
                g_u = (y - grad_top) / float(max(1, (H - bar_h) - grad_top))
                dr.line([(0, y), (W, y)], fill=(4, 6, 12, int(g_u * tf * 175)))
            en_bb = dr.textbbox((0, 0), title_en, font=font_en)
            en_x = (W - (en_bb[2] - en_bb[0])) // 2
            a_en = int(clamp01(tf * 0.96) * 255)
            dr.text((en_x + 2, H - bar_h - 104 + 2), title_en, font=font_en, fill=(0, 0, 0, int(a_en * 0.78)))
            dr.text((en_x, H - bar_h - 104), title_en, font=font_en, fill=(238, 222, 188, a_en))
            if title_zh:
                zh_bb = dr.textbbox((0, 0), title_zh, font=font_zh)
                zh_x = (W - (zh_bb[2] - zh_bb[0])) // 2
                a_zh = int(clamp01(tf * 0.82) * 255)
                dr.text((zh_x + 1, H - bar_h - 48 + 1), title_zh, font=font_zh, fill=(0, 0, 0, int(a_zh * 0.75)))
                dr.text((zh_x, H - bar_h - 48), title_zh, font=font_zh, fill=(205, 182, 140, a_zh))

        comp = Image.alpha_composite(im, ov).convert("RGB")
        if fade < 0.999:
            comp = Image.blend(Image.new("RGB", (W, H), (0, 0, 0)), comp, clamp01(fade))
        comp.save(os.path.join(master_dir, f"frame_{idx:04d}.png"), compress_level=3)
    return total, dur


def encode_mp4(ffmpeg, master_dir, fps, out_mp4, audio_wav=None):
    has_nvenc = probe_ffmpeg_nvenc(ffmpeg).get("h264_nvenc", False)
    cmd = [ffmpeg, "-y", "-v", "error", "-framerate", str(fps), "-i", os.path.join(master_dir, "frame_%04d.png")]
    if audio_wav and os.path.exists(audio_wav):
        cmd += ["-i", audio_wav]
    if has_nvenc:
        cmd += ["-c:v", "h264_nvenc", "-preset", "p7", "-tune", "hq", "-rc", "vbr", "-cq", "14", "-b:v", "22M", "-maxrate", "32M", "-bufsize", "44M"]
    else:
        cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", "15"]
    cmd += ["-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    if audio_wav and os.path.exists(audio_wav):
        cmd += ["-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-shortest"]
    cmd.append(out_mp4)
    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)), exist_ok=True)
    subprocess.run(cmd, check=True)


def build_decoded_qa_sheet(ffmpeg, mp4_path, dur, out_qa, n_tiles=16):
    cols = 2
    rows = (n_tiles + cols - 1) // cols
    tiles = []
    for i in range(n_tiles):
        ts = (i + 0.5) / float(n_tiles) * max(0.2, dur - 0.08)
        r = subprocess.run(
            [ffmpeg, "-v", "error", "-ss", f"{ts:.3f}", "-i", mp4_path, "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
            capture_output=True,
        )
        if r.returncode != 0 or len(r.stdout) < 1000:
            raise RuntimeError(f"Decoded QA frame extraction failed at t={ts:.2f}s")
        im = Image.open(BytesIO(r.stdout)).convert("RGB").resize((960, 540), Image.Resampling.LANCZOS)
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, 220, 28], fill=(8, 10, 16))
        dr.text((10, 7), f"{i + 1:02d}  t = {ts:5.2f}s", fill=(255, 224, 148))
        tiles.append(im)

    sheet = Image.new("RGB", (960 * cols, 540 * rows), (6, 8, 12))
    for i, im in enumerate(tiles):
        sheet.paste(im, ((i % cols) * 960, (i // cols) * 540))
    os.makedirs(os.path.dirname(os.path.abspath(out_qa)), exist_ok=True)
    sheet.save(out_qa, quality=92)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames-dir", required=True)
    ap.add_argument("--master-dir", required=True)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--out-mp4", required=True)
    ap.add_argument("--out-qa", required=True)
    ap.add_argument("--audio", default=None)
    ap.add_argument("--fade-in", type=float, default=0.28)
    ap.add_argument("--fade-out", type=float, default=0.35)
    ap.add_argument("--bar-height", type=int, default=92)
    ap.add_argument("--title-en", default="")
    ap.add_argument("--title-zh", default="")
    ap.add_argument("--title-start", type=float, default=None)
    ap.add_argument("--qa-tiles", type=int, default=16)
    args = ap.parse_args()

    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("FFmpeg not found.")

    total, dur = finishing_pass(
        args.frames_dir, args.master_dir, args.fps,
        args.fade_in, args.fade_out, args.bar_height,
        args.title_en, args.title_zh, args.title_start,
    )
    encode_mp4(ffmpeg, args.master_dir, args.fps, args.out_mp4, args.audio)
    build_decoded_qa_sheet(ffmpeg, args.out_mp4, dur, args.out_qa, args.qa_tiles)
    sz_mb = os.path.getsize(args.out_mp4) / 1048576.0
    print(f"[Master & QA] Encoded {total} frames ({dur:.2f}s @ {args.fps}fps) -> {args.out_mp4} ({sz_mb:.2f} MB) | QA -> {args.out_qa}", flush=True)


if __name__ == "__main__":
    main()
