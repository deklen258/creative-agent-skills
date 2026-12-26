import glob
import json
import os
import re
import shutil
import subprocess
import sys


def _ver_key(path):
    nums = [int(x) for x in re.findall(r"\d+", path)]
    return tuple(nums) if nums else (0,)


def find_blender():
    env_p = os.environ.get("CG_BLENDER")
    if env_p and os.path.exists(env_p):
        return env_p
    candidates = sorted(
        glob.glob(r"C:\Program Files\Blender Foundation\Blender *\blender.exe"),
        key=_ver_key,
        reverse=True,
    )
    for c in candidates:
        if os.path.exists(c):
            return c
    return shutil.which("blender")


def find_ffmpeg():
    env_p = os.environ.get("CG_FFMPEG") or os.environ.get("JIANYING_FFMPEG")
    if env_p and os.path.exists(env_p):
        return env_p
    jy = sorted(
        glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\JianyingPro\Apps\*\ffmpeg.exe")),
        key=_ver_key,
        reverse=True,
    )
    for c in jy:
        if os.path.exists(c):
            return c
    return shutil.which("ffmpeg")


def check_python_libs():
    out = {}
    for mod in ("numpy", "scipy", "PIL"):
        try:
            __import__(mod)
            out[mod] = True
        except Exception:
            out[mod] = False
    return out


def probe_blender_optix(blender_exe):
    if not blender_exe:
        return {"ok": False, "version": None, "optix_devices": []}
    code = (
        "import bpy, json; "
        "prefs = bpy.context.preferences.addons['cycles'].preferences; "
        "prefs.compute_device_type = 'OPTIX'; prefs.get_devices(); "
        "devs = [d.name for d in prefs.devices if d.type == 'OPTIX']; "
        "print('CG_ENV_JSON:' + json.dumps({'version': bpy.app.version_string, 'optix_devices': devs}))"
    )
    p = subprocess.run([blender_exe, "-b", "--python-expr", code], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    for line in p.stdout.splitlines():
        if line.startswith("CG_ENV_JSON:"):
            info = json.loads(line.split("CG_ENV_JSON:", 1)[1])
            info["ok"] = True
            return info
    return {"ok": p.returncode == 0, "version": None, "optix_devices": []}


def probe_ffmpeg_nvenc(ffmpeg_exe):
    if not ffmpeg_exe:
        return {"ok": False, "h264_nvenc": False}
    p = subprocess.run([ffmpeg_exe, "-hide_banner", "-encoders"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    return {"ok": p.returncode == 0, "h264_nvenc": ("h264_nvenc" in p.stdout)}


def main():
    blender_exe = find_blender()
    ffmpeg_exe = find_ffmpeg()
    py_libs = check_python_libs()
    bl_info = probe_blender_optix(blender_exe)
    ff_info = probe_ffmpeg_nvenc(ffmpeg_exe)

    report = {
        "blender": {"path": blender_exe, **bl_info},
        "ffmpeg": {"path": ffmpeg_exe, **ff_info},
        "python_libs": py_libs,
        "ready": bool(blender_exe and bl_info["ok"] and ffmpeg_exe and all(py_libs.values())),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(0 if report["ready"] else 1)


if __name__ == "__main__":
    main()
