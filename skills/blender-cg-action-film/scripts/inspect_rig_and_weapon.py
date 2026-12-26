"""
Run inside Blender to inspect any GLB/GLTF/FBX character rig & measure exact weapon guard/tip local coordinates:
  blender -b --python inspect_rig_and_weapon.py -- --model <path> --out <rig_report.json> [--weapon-bone <name>]
"""
import argparse
import json
import os
import sys
import bpy
import numpy as np
from mathutils import Vector


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_model(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    else:
        raise ValueError(f"Unsupported model format: {ext} (use .glb/.gltf/.fbx)")


def measure_weapon_extents(arm_obj, meshes, bone_name):
    """Find vertices weighted predominantly to `bone_name` and measure exact guard/tip in bone-local space."""
    pb = arm_obj.pose.bones.get(bone_name)
    if pb is None:
        return None
    inv_bone = (arm_obj.matrix_world @ pb.matrix).inverted()
    pts = []
    for m_obj in meshes:
        vg = m_obj.vertex_groups.get(bone_name)
        if vg is None:
            continue
        vg_idx = vg.index
        mw = m_obj.matrix_world
        for v in m_obj.data.vertices:
            for g in v.groups:
                if g.group == vg_idx and g.weight >= 0.45:
                    p_loc = inv_bone @ (mw @ v.co)
                    pts.append((p_loc.x, p_loc.y, p_loc.z))
                    break
    if len(pts) < 8:
        return None
    arr = np.asarray(pts, dtype=np.float64)
    mean = arr.mean(axis=0)
    centered = arr - mean
    cov = np.cov(centered.T)
    eigvals, eigvecs = np.linalg.eigh(cov)
    axis = eigvecs[:, np.argmax(eigvals)]
    # Orient axis away from bone origin (guard -> tip)
    proj = centered @ axis
    p_min = arr[int(np.argmin(proj))]
    p_max = arr[int(np.argmax(proj))]
    if np.linalg.norm(p_min) > np.linalg.norm(p_max):
        p_min, p_max = p_max, p_min
    return {
        "bone": bone_name,
        "vertex_count": int(len(pts)),
        "guard_local": [round(float(v), 4) for v in p_min],
        "tip_local": [round(float(v), 4) for v in p_max],
        "blade_length_local": round(float(np.linalg.norm(p_max - p_min)), 4),
    }


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--weapon-bone", default="")
    args = ap.parse_args(argv)

    clear_scene()
    import_model(args.model)
    bpy.context.view_layer.update()

    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]

    # World bounding box across all meshes
    w_min = Vector((1e9, 1e9, 1e9))
    w_max = Vector((-1e9, -1e9, -1e9))
    total_tris = 0
    mesh_info = []
    for m in meshes:
        tris = sum(len(p.vertices) - 2 for p in m.data.polygons)
        total_tris += tris
        mesh_info.append({
            "name": m.name,
            "tris": int(tris),
            "materials": [mat.name for mat in m.data.materials if mat],
            "vertex_groups": len(m.vertex_groups),
        })
        for corner in m.bound_box:
            wc = m.matrix_world @ Vector(corner)
            w_min.x, w_min.y, w_min.z = min(w_min.x, wc.x), min(w_min.y, wc.y), min(w_min.z, wc.z)
            w_max.x, w_max.y, w_max.z = max(w_max.x, wc.x), max(w_max.y, wc.y), max(w_max.z, wc.z)

    arm_reports = []
    weapon_hints = ("sword", "blade", "weapon", "axe", "spear", "katana", "staff", "gun", "hammer", "halberd", "handr")
    for arm in arms:
        bones_data = []
        weapon_measurements = []
        for b in arm.data.bones:
            pb = arm.pose.bones.get(b.name)
            bones_data.append({
                "name": b.name,
                "parent": b.parent.name if b.parent else None,
                "head_local": [round(float(v), 4) for v in b.head_local],
                "tail_local": [round(float(v), 4) for v in b.tail_local],
                "length": round(float(b.length), 4),
                "pose_rot_mode": pb.rotation_mode if pb else None,
            })
            lname = b.name.lower()
            if (args.weapon_bone and b.name == args.weapon_bone) or any(h in lname for h in weapon_hints):
                wm = measure_weapon_extents(arm, meshes, b.name)
                if wm:
                    weapon_measurements.append(wm)
        arm_reports.append({
            "name": arm.name,
            "rotation_mode_on_import": arm.rotation_mode,
            "bone_count": len(arm.data.bones),
            "bones": bones_data,
            "weapon_candidates": weapon_measurements,
        })

    report = {
        "model": os.path.abspath(args.model),
        "total_meshes": len(meshes),
        "total_tris": int(total_tris),
        "world_bbox_min": [round(float(v), 4) for v in w_min] if meshes else None,
        "world_bbox_max": [round(float(v), 4) for v in w_max] if meshes else None,
        "world_height_z": round(float(w_max.z - w_min.z), 4) if meshes else 0.0,
        "meshes": mesh_info,
        "armatures": arm_reports,
        "blender_version": bpy.app.version_string,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(
        f"[Rig Inspector] {os.path.basename(args.model)} | tris={total_tris:,} | "
        f"height={report['world_height_z']:.3f}m | armatures={len(arms)} | saved -> {args.out}",
        flush=True,
    )
    for ar in arm_reports:
        print(f"  Armature '{ar['name']}': {ar['bone_count']} bones (import rot_mode={ar['rotation_mode_on_import']})", flush=True)
        for wm in ar["weapon_candidates"]:
            print(f"    Weapon '{wm['bone']}': guard={wm['guard_local']} tip={wm['tip_local']} len={wm['blade_length_local']:.3f}", flush=True)


if __name__ == "__main__":
    main()
