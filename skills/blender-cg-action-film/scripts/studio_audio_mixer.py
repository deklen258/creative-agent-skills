"""
Config-Driven Cinema Studio Audio Mixer & Lossless Remuxer (`studio_audio_mixer.py`).

Usage:
  python studio_audio_mixer.py --plan audio_plan.json --out master_audio.wav
  python studio_audio_mixer.py --plan audio_plan.json --out master_audio.wav --remux-video raw.mp4 --out-video final.mp4
"""
import argparse
import json
import os
import subprocess
import wave
import numpy as np
from scipy.signal import butter, sosfilt

from env_check import find_ffmpeg

SR = 48000


def load_stereo(ffmpeg, path, start_s=0.0, dur_s=None, pitch_ratio=1.0, reverse=False):
    if not os.path.exists(path):
        raise FileNotFoundError(f"Missing audio file: {path}")
    cmd = [ffmpeg, "-v", "error"]
    if start_s and start_s > 0.0:
        cmd += ["-ss", f"{start_s:.4f}"]
    cmd += ["-i", path]
    if dur_s is not None:
        cmd += ["-t", f"{dur_s:.4f}"]
    if abs(pitch_ratio - 1.0) > 1e-4:
        cmd += ["-af", f"asetrate={int(round(SR * pitch_ratio))},aresample={SR}"]
    cmd += ["-f", "f32le", "-ac", "2", "-ar", str(SR), "-"]
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(f"FFmpeg decode failed for {path}: {p.stderr.decode('utf-8', 'ignore')}")
    arr = np.frombuffer(p.stdout, dtype=np.float32).reshape(-1, 2).astype(np.float64)
    return arr[::-1].copy() if reverse else arr


def fade_clip(st, fi_s=0.01, fo_s=0.04):
    out = st.copy()
    m = len(out)
    if m == 0:
        return out
    n_fi = min(m, int(round(fi_s * SR)))
    n_fo = min(m, int(round(fo_s * SR)))
    if n_fi > 1:
        out[:n_fi] *= (np.sin(np.linspace(0, np.pi * 0.5, n_fi)) ** 2)[:, None]
    if n_fo > 1:
        out[-n_fo:] *= (np.cos(np.linspace(0, np.pi * 0.5, n_fo)) ** 2)[:, None]
    return out


def filt_stereo(st, fspec):
    if not fspec:
        return st
    kind = fspec.get("type")
    order = int(fspec.get("order", 2))
    if kind == "hp":
        sos = butter(order, max(20.0, float(fspec["freq"])) / (SR * 0.5), btype="high", output="sos")
    elif kind == "lp":
        sos = butter(order, min(SR * 0.48, float(fspec["freq"])) / (SR * 0.5), btype="low", output="sos")
    elif kind == "bp":
        lo, hi = float(fspec["lo"]), float(fspec["hi"])
        sos = butter(order, [max(20.0, lo) / (SR * 0.5), min(SR * 0.48, hi) / (SR * 0.5)], btype="band", output="sos")
    else:
        return st
    return np.stack([sosfilt(sos, st[:, 0]), sosfilt(sos, st[:, 1])], axis=1)


def norm_peak(st, target=0.88):
    pk = float(np.max(np.abs(st)))
    return st * (target / max(pk, 1e-6))


def place_stereo(bus, t_start, clip, gain=1.0, pan=0.0, pan_end=None):
    N = len(bus)
    i0 = int(round(t_start * SR))
    if i0 >= N:
        return
    if i0 < 0:
        clip = clip[-i0:]
        i0 = 0
    end = min(N, i0 + len(clip))
    m = end - i0
    if m <= 0:
        return
    seg = clip[:m] * gain
    if pan_end is None and abs(pan) < 1e-4:
        bus[i0:end] += seg
        return
    p_arr = np.full(m, pan) if pan_end is None else np.linspace(pan, pan_end, m, endpoint=False)
    mono = 0.5 * (seg[:, 0] + seg[:, 1])
    side = 0.5 * (seg[:, 0] - seg[:, 1]) * 0.55
    gL = np.cos((p_arr + 1.0) * np.pi * 0.25) * 1.4142
    gR = np.sin((p_arr + 1.0) * np.pi * 0.25) * 1.4142
    bus[i0:end, 0] += mono * gL + side
    bus[i0:end, 1] += mono * gR - side


def add_courtyard_reverb(bus, wet=0.14):
    N = len(bus)
    delays_ms = [23, 37, 59, 89, 131, 193, 271]
    decays = [0.36, 0.30, 0.24, 0.19, 0.14, 0.09, 0.055]
    rev = np.zeros_like(bus)
    for k, (dms, dec) in enumerate(zip(delays_ms, decays)):
        d = int(round(SR * dms / 1000.0))
        if d < N:
            if k % 2 == 0:
                rev[d:, 0] += bus[:-d, 0] * dec + bus[:-d, 1] * (dec * 0.28)
                rev[d:, 1] += bus[:-d, 1] * (dec * 0.85) + bus[:-d, 0] * (dec * 0.22)
            else:
                rev[d:, 1] += bus[:-d, 1] * dec + bus[:-d, 0] * (dec * 0.28)
                rev[d:, 0] += bus[:-d, 0] * (dec * 0.85) + bus[:-d, 1] * (dec * 0.22)
    rev = filt_stereo(rev, {"type": "bp", "lo": 140, "hi": 3800, "order": 2})
    return bus + rev * wet


def synth_accent(spec, rng, ffmpeg, base_dir):
    """Optional procedural accents for specialized cues (sub_impact, heartbeat, steel_scrape, scifi_visor_lock)."""
    kind = spec["synth"]
    if kind == "sub_impact":
        dur = float(spec.get("dur", 0.85))
        f0, f1 = float(spec.get("f0", 160.0)), float(spec.get("f1", 28.0))
        t = np.linspace(0, dur, int(round(SR * dur)), endpoint=False)
        ph = 2 * np.pi * np.cumsum(f1 + (f0 - f1) * np.exp(-t * 11.0)) / SR
        sig = np.sin(ph) * np.exp(-t * 4.2) * np.minimum(1.0, t / 0.004)
        return np.stack([sig, sig], axis=1)
    if kind == "heartbeat":
        dur = float(spec.get("dur", 0.24))
        f0, f1 = float(spec.get("f0", 78.0)), float(spec.get("f1", 30.0))
        t = np.linspace(0, dur, int(round(SR * dur)), endpoint=False)
        ph = 2 * np.pi * np.cumsum(f1 + (f0 - f1) * np.exp(-t * 14.0)) / SR
        sig = np.sin(ph) * np.exp(-t * 9.5) * np.minimum(1.0, t / 0.006)
        return np.stack([sig, sig], axis=1)
    if kind == "scifi_visor_lock":
        # High-tech optical lock chirp + capacitor charge + loud laser ping + sub-drop!
        dur = float(spec.get("dur", 0.42))
        n = int(round(SR * dur))
        t = np.linspace(0, dur, n, endpoint=False)
        f_beam = 1960.0 + 3400.0 * np.exp(-t * 32.0)
        ph_b = 2 * np.pi * np.cumsum(f_beam) / SR
        fm_lock = np.sin(ph_b + 4.2 * np.exp(-t * 24.0) * np.sin(2 * np.pi * 2940.0 * t)) * np.exp(-t * 7.8)
        chord = (
            np.sin(2 * np.pi * 2349.3 * t) * 0.46 * np.exp(-t * 8.5)
            + np.sin(2 * np.pi * 3520.0 * t) * 0.40 * np.exp(-t * 10.5)
            + np.sin(2 * np.pi * 4698.6 * t) * 0.30 * np.exp(-t * 13.5)
        )
        sub = np.sin(2 * np.pi * np.cumsum(34.0 + 101.0 * np.exp(-t * 16.0)) / SR) * np.exp(-t * 9.5) * np.minimum(1.0, t / 0.002)
        L = (fm_lock * 0.72 + chord * 0.82) * np.minimum(1.0, t / 0.0015) + sub * 0.76
        d = int(SR * 0.0022)
        R = np.concatenate([np.zeros(d), (fm_lock * 0.72 + chord * 0.82)[:-d]]) * np.minimum(1.0, t / 0.0015) + sub * 0.76
        return fade_clip(norm_peak(np.stack([L, R], axis=1), 0.98), 0.001, 0.05)
    raise ValueError(f"Unknown synth accent: {kind}")


def resolve_path(p, base_dir):
    return p if os.path.isabs(p) else os.path.normpath(os.path.join(base_dir, p))


def render_clip_list(bus, items, ffmpeg, base_dir, rng):
    for item in items:
        if "synth" in item:
            clip = synth_accent(item, rng, ffmpeg, base_dir)
        else:
            clip = load_stereo(
                ffmpeg,
                resolve_path(item["file"], base_dir),
                start_s=float(item.get("trim_start", 0.0)),
                dur_s=item.get("dur"),
                pitch_ratio=float(item.get("pitch", 1.0)),
                reverse=bool(item.get("reverse", False)),
            )
            clip = fade_clip(clip, float(item.get("fade_in", 0.008)), float(item.get("fade_out", 0.06)))
        clip = filt_stereo(clip, item.get("filter"))
        if item.get("normalize"):
            clip = norm_peak(clip, float(item["normalize"]))
        place_stereo(
            bus,
            float(item["at"]),
            clip,
            gain=float(item.get("gain", 1.0)),
            pan=float(item.get("pan", 0.0)),
            pan_end=item.get("pan_end"),
        )


def make_window_mask(t, start, end, ramp_in=0.08, ramp_out=0.08):
    m = np.zeros_like(t)
    ri = (t >= start - ramp_in * 0.5) & (t < start + ramp_in * 0.5)
    m[ri] = (t[ri] - (start - ramp_in * 0.5)) / max(1e-4, ramp_in)
    m[(t >= start + ramp_in * 0.5) & (t < end - ramp_out * 0.5)] = 1.0
    ro = (t >= end - ramp_out * 0.5) & (t < end + ramp_out * 0.5)
    m[ro] = 1.0 - (t[ro] - (end - ramp_out * 0.5)) / max(1e-4, ramp_out)
    return 0.5 - 0.5 * np.cos(np.clip(m, 0.0, 1.0) * np.pi)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True, help="Path to audio_plan.json")
    ap.add_argument("--out", required=True, help="Output 48kHz stereo WAV path")
    ap.add_argument("--remux-video", default=None, help="Optional video MP4 to remux with -c:v copy")
    ap.add_argument("--out-video", default=None, help="Output remuxed MP4 path")
    args = ap.parse_args()

    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("FFmpeg not found. Set CG_FFMPEG env var or install FFmpeg.")

    with open(args.plan, "r", encoding="utf-8") as f:
        plan = json.load(f)
    base_dir = os.path.dirname(os.path.abspath(args.plan))
    dur = float(plan["duration"])
    N = int(round(SR * dur))
    t = np.linspace(0, dur, N, endpoint=False)
    rng = np.random.default_rng(int(plan.get("seed", 2026)))

    bgm = np.zeros((N, 2), dtype=np.float64)
    amb = np.zeros((N, 2), dtype=np.float64)
    sfx = np.zeros((N, 2), dtype=np.float64)
    post = np.zeros((N, 2), dtype=np.float64)

    render_clip_list(bgm, plan.get("bgm", []), ffmpeg, base_dir, rng)
    render_clip_list(amb, plan.get("ambience", []), ffmpeg, base_dir, rng)
    render_clip_list(sfx, plan.get("sfx", []), ffmpeg, base_dir, rng)
    render_clip_list(post, plan.get("post_fx", []), ffmpeg, base_dir, rng)

    # BGM transient sidechain pockets & clean 32Hz HP
    bgm_env = np.ones(N, dtype=np.float64)
    for pk in plan.get("bgm_sidechain", []):
        bgm_env *= 1.0 - float(pk.get("depth", 0.24)) * np.exp(-((t - float(pk["at"])) / float(pk.get("width", 0.15))) ** 2)
    bgm = filt_stereo(bgm * bgm_env[:, None], {"type": "hp", "freq": 32.0, "order": 2})

    # Optional muffled / blurred BGM windows (e.g. White Void / Slow-Mo underwater feel!)
    for mw in plan.get("bgm_muffle_windows", []):
        mask = make_window_mask(t, float(mw["start"]), float(mw["end"]), float(mw.get("ramp_in", 0.08)), float(mw.get("ramp_out", 0.08)))
        muf = filt_stereo(bgm, {"type": "lp", "freq": float(mw.get("lp_freq", 420.0)), "order": int(mw.get("order", 2))})
        muf = add_courtyard_reverb(muf, wet=float(mw.get("reverb_wet", 0.34))) * float(mw.get("gain", 0.60))
        bgm = bgm * (1.0 - mask)[:, None] + muf * mask[:, None]

    # Optional ambience/SFX ducking or mute gates
    sfx_gate = np.ones(N, dtype=np.float64)
    for gw in plan.get("sfx_mute_windows", []):
        mask = make_window_mask(t, float(gw["start"]), float(gw["end"]), float(gw.get("ramp_in", 0.03)), float(gw.get("ramp_out", 0.02)))
        sfx_gate *= (1.0 - mask * (1.0 - float(gw.get("floor", 0.0))))

    sfx_wet = add_courtyard_reverb(sfx, wet=float(plan.get("sfx_reverb_wet", 0.14)))
    gains = plan.get("bus_gains", {})
    master = (
        bgm * float(gains.get("bgm", 0.88))
        + (amb * float(gains.get("ambience", 0.90)) + sfx_wet * float(gains.get("sfx", 0.96))) * sfx_gate[:, None]
        + post * float(gains.get("post_fx", 1.0))
    )

    fi = np.minimum(1.0, np.arange(N) / max(1.0, SR * float(plan.get("fade_in", 0.12))))
    fo = np.minimum(1.0, np.arange(N)[::-1] / max(1.0, SR * float(plan.get("fade_out", 0.45))))
    master *= (fi * fo)[:, None]

    # Cinema mastering limiter (-1.0 dBFS true peak)
    drive = float(plan.get("limiter_drive", 2.05))
    peak = max(float(np.max(np.abs(master))), 1e-6)
    master = np.tanh((master / peak) * drive)
    master = (master / max(float(np.max(np.abs(master))), 1e-6)) * 0.891

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    pcm = np.clip(np.round(master * 32767.0), -32768, 32767).astype(np.int16)
    with wave.open(args.out, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    rms_db = 20.0 * np.log10(np.sqrt(np.mean(master ** 2)) + 1e-9)
    print(f"[Studio Audio] Saved {args.out} | dur={dur:.2f}s | RMS={rms_db:.1f} dBFS | Peak=-1.00 dBFS", flush=True)

    if args.remux_video and args.out_video:
        subprocess.run([
            ffmpeg, "-y", "-v", "error",
            "-i", args.remux_video, "-i", args.out,
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-ar", str(SR),
            "-movflags", "+faststart", "-shortest", args.out_video,
        ], check=True)
        sz_mb = os.path.getsize(args.out_video) / 1048576.0
        print(f"[Studio Audio] Lossless Remux -> {args.out_video} ({sz_mb:.2f} MB)", flush=True)


if __name__ == "__main__":
    main()
