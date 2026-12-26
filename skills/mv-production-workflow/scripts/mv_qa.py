#!/usr/bin/env python3
"""Standard QA & Diagnostic CLI for mv-production-workflow.

Subcommands:
  fonts          Check font glyph coverage against lyric text (prevents tofu boxes).
  probe          Verify ffprobe specs (res, fps, frames, codec, audio) + SHA-256.
  eye-safe       Measure EYE_SAFE_QA (delta-luma) and optional pure-black outro on muxed MP4.
  camera         Measure CAMERA_SMOOTH_QA on saved camera .npz (auto-scaled by fps & resolution).
  contact-sheet  Render a labeled N-frame (default 16) blind-review contact sheet from an MP4.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path


def cmd_fonts(args):
    from fontTools.ttLib import TTFont

    text = Path(args.lyrics).read_text(encoding="utf-8", errors="ignore")
    # Strip LRC/KRC timestamp tags like [00:12.34] or <120,340,0>
    text = re.sub(r"\[[^\]]*\]", "", text)
    text = re.sub(r"<[^>]*>", "", text)
    chars = sorted({ch for ch in text if not ch.isspace()})

    tt = TTFont(args.font, fontNumber=args.ttc_index)
    cmap = tt.getBestCmap() or {}
    missing = [ch for ch in chars if ord(ch) not in cmap]

    print(f"FONT_QA: font={args.font} unique_chars={len(chars)} missing={len(missing)}")
    if missing:
        print("MISSING_GLYPHS:", "".join(missing))
        print("VERDICT: FAIL (missing glyphs — ask user before swapping font)")
        return 1
    print("VERDICT: PASS")
    return 0


def cmd_probe(args):
    mp4 = Path(args.video)
    if not mp4.exists():
        print(f"ERROR: file not found: {mp4}", file=sys.stderr)
        return 2

    cmd = [
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", "-count_frames", str(mp4)
    ]
    out = subprocess.check_output(cmd, text=True)
    info = json.loads(out)

    v_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    if not v_stream:
        print("VERDICT: FAIL (no video stream)")
        return 1

    w, h = int(v_stream["width"]), int(v_stream["height"])
    pix_fmt = v_stream.get("pix_fmt", "")
    codec = v_stream.get("codec_name", "")
    r_fps = v_stream.get("r_frame_rate", "0/1")
    num, den = map(float, r_fps.split("/"))
    fps = num / den if den else 0.0
    frames = int(v_stream.get("nb_read_frames") or v_stream.get("nb_frames") or 0)
    size_mb = mp4.stat().st_size / (1024 * 1024)

    sha = hashlib.sha256()
    with mp4.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            sha.update(chunk)
    sha256 = sha.hexdigest()

    a_desc = "none"
    if a_stream:
        a_desc = f"{a_stream.get('codec_name')} {a_stream.get('sample_rate')}Hz {a_stream.get('channels')}ch"

    print(f"PROBE: {w}x{h} @ {fps:.3f}fps | frames={frames} | video={codec}/{pix_fmt} | audio={a_desc} | size={size_mb:.2f}MB")
    print(f"SHA256: {sha256}")

    errors = []
    if pix_fmt != "yuv420p":
        errors.append(f"pix_fmt={pix_fmt} (expected yuv420p)")
    if args.expect_w and w != args.expect_w:
        errors.append(f"width={w} != {args.expect_w}")
    if args.expect_h and h != args.expect_h:
        errors.append(f"height={h} != {args.expect_h}")
    if args.expect_fps and abs(fps - args.expect_fps) > 0.05:
        errors.append(f"fps={fps:.3f} != {args.expect_fps}")
    if args.expect_frames and frames != args.expect_frames:
        errors.append(f"frames={frames} != {args.expect_frames}")
    if not args.allow_no_audio:
        if not a_stream or a_stream.get("codec_name") != "aac" or str(a_stream.get("sample_rate")) != "48000" or int(a_stream.get("channels", 0)) != 2:
            errors.append(f"audio={a_desc} (expected aac 48000Hz 2ch)")

    if errors:
        print("VERDICT: FAIL | " + "; ".join(errors))
        return 1
    print("VERDICT: PASS")
    return 0


def cmd_eye_safe(args):
    import cv2
    import numpy as np

    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        print(f"ERROR: cannot open {args.video}", file=sys.stderr)
        return 2

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    lumas = []
    outro_max_px = 0
    outro_start_f = int(round(args.outro_start * fps)) if args.outro_start is not None else None
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        lumas.append(float(gray.mean()))
        if outro_start_f is not None and idx >= outro_start_f:
            outro_max_px = max(outro_max_px, int(gray.max()))
        idx += 1
    cap.release()

    if len(lumas) < 2:
        print("VERDICT: FAIL (too few frames)")
        return 1

    diffs = np.abs(np.diff(np.array(lumas, dtype=np.float64)))
    max_dl = float(diffs.max())
    max_t = float(np.argmax(diffs) / fps)
    p99_dl = float(np.percentile(diffs, 99))
    j15 = int(np.sum(diffs > 15.0))
    j10 = int(np.sum(diffs > 10.0))

    print(f"EYE_SAFE_QA: frames={len(lumas)} fps={fps:.2f} | max_|dLuma|={max_dl:.2f} (t={max_t:.2f}s) | p99={p99_dl:.2f} | jumps>15={j15} | jumps>10={j10}")
    failed = (max_dl > args.max_dluma) or (j15 > 0) or (p99_dl > args.max_p99)
    if outro_start_f is not None:
        print(f"OUTRO_BLACK_QA: start_frame={outro_start_f} max_pixel={outro_max_px}")
        if outro_max_px > 0:
            failed = True

    print("VERDICT: " + ("FAIL" if failed else "PASS"))
    return 1 if failed else 0


def cmd_camera(args):
    import numpy as np

    data = np.load(args.npz)
    px = np.asarray(data["cam_px"], dtype=np.float64)
    py = np.asarray(data["cam_py"], dtype=np.float64)
    z = np.asarray(data["cam_z"], dtype=np.float64)
    rot = np.asarray(data["cam_rot"], dtype=np.float64)

    fps_scale = 30.0 / float(args.fps)
    res_scale = max(args.width / 1920.0, args.height / 1080.0)

    lim_pan = 16.0 * fps_scale * res_scale
    lim_z = 0.032 * fps_scale
    lim_rot = 0.35 * fps_scale

    dpx = float(np.max(np.abs(np.diff(px)))) if len(px) > 1 else 0.0
    dpy = float(np.max(np.abs(np.diff(py)))) if len(py) > 1 else 0.0
    dz = float(np.max(np.abs(np.diff(z)))) if len(z) > 1 else 0.0
    drot = float(np.max(np.abs(np.diff(rot)))) if len(rot) > 1 else 0.0

    print(
        f"CAMERA_SMOOTH_QA ({args.width}x{args.height} @ {args.fps}fps): "
        f"zoom=[{z.min():.3f},{z.max():.3f}] | "
        f"max_|dPanX|={dpx:.2f} max_|dPanY|={dpy:.2f} (lim<{lim_pan:.2f}) | "
        f"max_|dZoom|={dz:.4f} (lim<{lim_z:.4f}) | "
        f"max_|dRot|={drot:.3f} (lim<{lim_rot:.3f})"
    )
    ok = (dpx < lim_pan) and (dpy < lim_pan) and (dz < lim_z) and (drot < lim_rot)
    print("VERDICT: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def cmd_contact_sheet(args):
    import cv2
    import numpy as np

    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        print(f"ERROR: cannot open {args.video}", file=sys.stderr)
        return 2

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if args.times:
        times = [float(x) for x in args.times.split(",") if x.strip()]
    else:
        dur = max(0.1, (total - 1) / fps)
        times = [dur * (i + 0.5) / args.count for i in range(args.count)]

    cols = args.cols
    rows = (len(times) + cols - 1) // cols
    tw, th = args.tile_w, args.tile_h
    sheet = np.zeros((rows * th, cols * tw, 3), dtype=np.uint8)

    for idx, t in enumerate(times):
        f_idx = max(0, min(total - 1, int(round(t * fps))))
        cap.set(cv2.CAP_PROP_POS_FRAMES, f_idx)
        ok, frame = cap.read()
        if not ok:
            continue
        tile = cv2.resize(frame, (tw, th), interpolation=cv2.INTER_AREA)
        cv2.rectangle(tile, (4, 4), (170, 30), (0, 0, 0), -1)
        cv2.putText(tile, f"t={t:.2f}s f={f_idx}", (10, 23),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
        r, c = divmod(idx, cols)
        sheet[r * th:(r + 1) * th, c * tw:(c + 1) * tw] = tile

    cap.release()
    cv2.imwrite(args.output, sheet)
    print(f"CONTACT_SHEET: saved {args.output} ({len(times)} frames, {cols}x{rows})")
    return 0


def main():
    p = argparse.ArgumentParser(description="Standard QA CLI for mv-production-workflow")
    sub = p.add_subparsers(dest="cmd", required=True)

    pf = sub.add_parser("fonts", help="Check font glyph coverage against lyric file")
    pf.add_argument("--font", required=True)
    pf.add_argument("--lyrics", required=True)
    pf.add_argument("--ttc-index", type=int, default=0)
    pf.set_defaults(func=cmd_fonts)

    pp = sub.add_parser("probe", help="Verify ffprobe technical spec + SHA-256")
    pp.add_argument("video")
    pp.add_argument("--expect-w", type=int)
    pp.add_argument("--expect-h", type=int)
    pp.add_argument("--expect-fps", type=float)
    pp.add_argument("--expect-frames", type=int)
    pp.add_argument("--allow-no-audio", action="store_true")
    pp.set_defaults(func=cmd_probe)

    pe = sub.add_parser("eye-safe", help="Run EYE_SAFE_QA & optional pure-black outro check")
    pe.add_argument("video")
    pe.add_argument("--max-dluma", type=float, default=15.0)
    pe.add_argument("--max-p99", type=float, default=6.0)
    pe.add_argument("--outro-start", type=float, default=None, help="Outro start time in seconds")
    pe.set_defaults(func=cmd_eye_safe)

    pc = sub.add_parser("camera", help="Run FPS/res-scaled CAMERA_SMOOTH_QA on camera .npz")
    pc.add_argument("npz")
    pc.add_argument("--fps", type=float, default=30.0)
    pc.add_argument("--width", type=int, default=1920)
    pc.add_argument("--height", type=int, default=1080)
    pc.set_defaults(func=cmd_camera)

    ps = sub.add_parser("contact-sheet", help="Generate labeled blind-review contact sheet")
    ps.add_argument("video")
    ps.add_argument("--output", required=True)
    ps.add_argument("--count", type=int, default=16)
    ps.add_argument("--times", default=None, help="Comma-separated timestamps in seconds")
    ps.add_argument("--cols", type=int, default=4)
    ps.add_argument("--tile-w", type=int, default=480)
    ps.add_argument("--tile-h", type=int, default=270)
    ps.set_defaults(func=cmd_contact_sheet)

    args = p.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
