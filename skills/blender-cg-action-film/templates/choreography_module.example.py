"""
Template for Stage 2 BRAND-NEW Choreography Module (`choreography.py`).

CRITICAL RULE:
  Every new project MUST author original poses, timing beats, camera arcs, and kinetic chains
  tailored to the new character rig & user reference. NEVER copy fixed Pursuer acts or timings!

Compatible directly with `scripts/audit_continuity.py` for zero-cost pre-render seam verification.
"""
import math

DURATION = 12.0
BOUNDARIES = [2.5, 5.5, 8.5]   # List every act/phase transition timestamp to verify <0.008m seam continuity
HARD_CUTS = []                  # List intentional hard-cut timestamps (exempt from seam threshold)


def _clamp01(x):
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else float(x))


def _smootherstep(a, b, x):
    t = _clamp01((x - a) / max(1e-6, b - a))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _vlerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


# Define BRAND-NEW pose dictionaries here using bone names from `work/rig_report.json`
POSE_IDLE = {
    # "Root": (0.0, 0.0, 0.0),
    # "Spine": (0.0, 0.0, 0.0),
}

POSE_ANTICIPATION = {}
POSE_STRIKE = {}
POSE_FOLLOW_THROUGH = {}


def eval_state(t: float) -> dict:
    """
    Evaluate continuous animation state at time `t` (seconds).
    Returns dict consumed by both `audit_continuity.py` and the Blender scene baker.
    """
    t = max(0.0, min(DURATION, float(t)))

    # Example C2-continuous walk-in -> orbit -> finish (REPLACE ENTIRELY with new choreography!)
    if t < 2.5:
        u = _smootherstep(0.0, 2.5, t)
        cam_pos = _vlerp((0.0, 1.55, -5.0), (0.0, 1.50, -3.2), u)
        cam_look = _vlerp((0.0, 1.35, 3.0), (0.0, 1.35, 2.0), u)
        actor_pos = _vlerp((0.0, 0.0, 3.0), (0.0, 0.0, 2.0), u)
        actor_yaw = 0.0
        fov = 52.0 - 4.0 * u
    elif t < 5.5:
        u = _smootherstep(2.5, 5.5, t)
        cam_pos = _vlerp((0.0, 1.50, -3.2), (-1.4, 1.32, -2.1), u)
        cam_look = _vlerp((0.0, 1.35, 2.0), (0.0, 1.40, 0.5), u)
        actor_pos = _vlerp((0.0, 0.0, 2.0), (0.0, 0.0, 0.5), u)
        actor_yaw = 0.35 * math.sin(u * math.pi)
        fov = 48.0 + 10.0 * math.sin(u * math.pi)
    elif t < 8.5:
        u = _smootherstep(5.5, 8.5, t)
        cam_pos = _vlerp((-1.4, 1.32, -2.1), (0.8, 1.48, -2.8), u)
        cam_look = _vlerp((0.0, 1.40, 0.5), (0.0, 1.35, 0.2), u)
        actor_pos = _vlerp((0.0, 0.0, 0.5), (0.0, 0.0, 0.2), u)
        actor_yaw = -0.25 * u
        fov = 48.0
    else:
        u = _smootherstep(8.5, 12.0, t)
        cam_pos = _vlerp((0.8, 1.48, -2.8), (0.0, 1.52, -3.6), u)
        cam_look = _vlerp((0.0, 1.35, 0.2), (0.0, 1.25, 0.2), u)
        actor_pos = (0.0, 0.0, 0.2)
        actor_yaw = -0.25 * (1.0 - u)
        fov = 48.0 + 4.0 * u

    return {
        "cam_pos": cam_pos,
        "cam_look": cam_look,
        "fov": fov,
        "actor_pos": actor_pos,
        "actor_yaw": actor_yaw,
        "pose": POSE_IDLE,
        "fpv_sword_pos": (0.38, -0.34, -0.68),
        "fpv_shield_pos": (-0.42, -0.32, -0.64),
    }
