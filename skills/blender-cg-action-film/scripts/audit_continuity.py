"""
Mathematical Continuity & Teleport Auditor (Stage 3 Gate — runs in <1 second BEFORE any long Cycles render!).

Expects a choreography Python module implementing:
  - eval_state(t: float) -> dict with optional keys:
      'cam_pos': (x, y, z)
      'cam_look': (x, y, z)
      'fov': float (degrees)
      'actor_pos': (x, y, z)
      'actor_yaw': float (radians)
      'fpv_sword_pos': (x, y, z)
      'fpv_shield_pos': (x, y, z)
  - Optional BOUNDARIES: list[float] (act/shot boundary timestamps in seconds)
  - Optional HARD_CUTS: list[float] (intentional jump-cut timestamps exempt from continuity threshold)
"""
import argparse
import importlib.util
import math
import sys


def vdist(a, b):
    if a is None or b is None:
        return 0.0
    return math.sqrt(sum((float(x) - float(y)) ** 2 for x, y in zip(a, b)))


def adist(a, b):
    if a is None or b is None:
        return 0.0
    d = (float(a) - float(b) + math.pi) % (2.0 * math.pi) - math.pi
    return abs(d)


def load_module(path):
    spec = importlib.util.spec_from_file_location("user_choreography", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def is_hard_cut(t, cuts, tol=0.025):
    return any(abs(t - c) <= tol for c in cuts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--choreography", required=True, help="Path to choreography.py")
    ap.add_argument("--duration", type=float, default=None, help="Duration in seconds (or reads mod.DURATION)")
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--seam-max", type=float, default=0.008, help="Max seam position jump at boundaries (meters)")
    ap.add_argument("--step-max", type=float, default=0.22, help="Max per-frame position step @60fps before warning (meters)")
    ap.add_argument("--fov-max", type=float, default=2.0, help="Max per-frame FOV jump (degrees)")
    args = ap.parse_args()

    mod = load_module(args.choreography)
    dur = args.duration if args.duration is not None else float(getattr(mod, "DURATION", 10.0))
    boundaries = list(getattr(mod, "BOUNDARIES", []))
    hard_cuts = list(getattr(mod, "HARD_CUTS", []))

    failures = []
    warnings = []

    # 1) Exact boundary seam test (t - 0.0005s vs t + 0.0005s)
    print(f"=== [Continuity Audit] Checking {len(boundaries)} Act/Shot Boundaries (seam_max={args.seam_max}m) ===")
    for tb in boundaries:
        if is_hard_cut(tb, hard_cuts, tol=0.005):
            print(f"  t={tb:6.3f}s | [INTENTIONAL HARD CUT - SKIPPED]")
            continue
        s0 = mod.eval_state(max(0.0, tb - 0.0005))
        s1 = mod.eval_state(min(dur, tb + 0.0005))
        d_cam = vdist(s0.get("cam_pos"), s1.get("cam_pos"))
        d_look = vdist(s0.get("cam_look"), s1.get("cam_look"))
        d_act = vdist(s0.get("actor_pos"), s1.get("actor_pos"))
        d_sw = vdist(s0.get("fpv_sword_pos"), s1.get("fpv_sword_pos"))
        d_sh = vdist(s0.get("fpv_shield_pos"), s1.get("fpv_shield_pos"))
        d_fov = abs(float(s1.get("fov", 50.0)) - float(s0.get("fov", 50.0)))
        d_yaw = math.degrees(adist(s0.get("actor_yaw"), s1.get("actor_yaw")))
        bad = (max(d_cam, d_look, d_act, d_sw, d_sh) > args.seam_max) or (d_fov > 0.5) or (d_yaw > 3.0)
        tag = "FAIL" if bad else "PASS"
        print(
            f"  t={tb:6.3f}s | {tag} | dCam={d_cam:.4f} dLook={d_look:.4f} dActor={d_act:.4f} "
            f"dSw={d_sw:.4f} dSh={d_sh:.4f} dFov={d_fov:.2f}deg dYaw={d_yaw:.2f}deg"
        )
        if bad:
            failures.append(f"Boundary seam jump at t={tb:.3f}s")

    # 2) Full frame-by-frame sweep at 60fps for hidden mid-act pops or velocity spikes
    n_frames = int(round(dur * args.fps))
    prev = mod.eval_state(0.0)
    max_step = {"cam": 0.0, "actor": 0.0, "look": 0.0, "fov": 0.0}
    for f in range(1, n_frames + 1):
        t = f / float(args.fps)
        cur = mod.eval_state(t)
        if not is_hard_cut(t, hard_cuts, tol=1.5 / args.fps):
            dc = vdist(prev.get("cam_pos"), cur.get("cam_pos"))
            da = vdist(prev.get("actor_pos"), cur.get("actor_pos"))
            dl = vdist(prev.get("cam_look"), cur.get("cam_look"))
            df = abs(float(cur.get("fov", 50.0)) - float(prev.get("fov", 50.0)))
            max_step["cam"] = max(max_step["cam"], dc)
            max_step["actor"] = max(max_step["actor"], da)
            max_step["look"] = max(max_step["look"], dl)
            max_step["fov"] = max(max_step["fov"], df)
            if dc > args.step_max:
                warnings.append(f"t={t:.3f}s (f={f}): camera step {dc:.3f}m > {args.step_max}m")
            if da > args.step_max * 1.4:
                warnings.append(f"t={t:.3f}s (f={f}): actor step {da:.3f}m > {args.step_max * 1.4:.3f}m")
            if df > args.fov_max:
                warnings.append(f"t={t:.3f}s (f={f}): FOV jump {df:.2f}deg > {args.fov_max}deg")
        prev = cur

    print(
        f"=== [60fps Sweep] {n_frames} frames | max dCam={max_step['cam']:.4f}m "
        f"max dActor={max_step['actor']:.4f}m max dLook={max_step['look']:.4f}m max dFov={max_step['fov']:.2f}deg ==="
    )
    for w in warnings[:15]:
        print("  WARN:", w)
    if failures:
        print(f"AUDIT FAILED ({len(failures)} boundary teleports). Fix curves before rendering!")
        sys.exit(2)
    print(f"AUDIT PASSED! ({len(warnings)} velocity warnings)")
    sys.exit(0)


if __name__ == "__main__":
    main()
