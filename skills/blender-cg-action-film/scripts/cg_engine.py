"""
Reusable Blender 5.x Cycles OptiX Film Core (`cg_engine.py`).

Contains ONLY general-purpose, project-agnostic cinema primitives:
  - Smooth math & damped spring helpers
  - Blender 5.x Cycles OptiX setup (3-substep curved motion blur, 158deg shutter, border crop, persistent data)
  - Blender 5.x AgX + Glare (Fog Glow + Streaks) compositor builder
  - Blender 5.0+ Slotted Actions CONSTANT interpolation helper
  - 4K PBR shader enhancement (ray-traced Cavity AO, micro-scratch bump, wet-metal/cloth sheen)
  - 240Hz Spring-Damper cloth/cape/hair bone chain solver (`SpringChainSolver`)
  - 240Hz non-overlapping swept sword-trail & air-refraction VFX generator (`build_trail_segment`)
  - Thin air-compression refraction shockwave lens (`build_shockwave_lens`)
  - 4x-substep ballistic floor-bouncing spark emitter (`bake_spark_burst`)
  - Auto-resume frame range renderer (`render_frame_range`)

Choreography & poses are NEVER stored here — every film defines its own `choreography.py`!
"""
import math
import os
import random
import time
import bpy
from mathutils import Vector, Euler, Matrix


# =============================================================================
# 1. MATH, EASING & DAMPED SPRING PRIMITIVES
# =============================================================================

def clamp01(x):
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else float(x))


def lerp(a, b, t):
    return a + (b - a) * t


def vlerp(a, b, t):
    return tuple(lerp(x, y, t) for x, y in zip(a, b))


def smoothstep(a, b, x):
    t = clamp01((x - a) / max(1e-6, b - a))
    return t * t * (3.0 - 2.0 * t)


def smootherstep(a, b, x):
    t = clamp01((x - a) / max(1e-6, b - a))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def cubic_bezier(p0, p1, p2, p3, u):
    u = clamp01(u)
    m = 1.0 - u
    return tuple(
        (m ** 3) * a + 3.0 * (m ** 2) * u * b + 3.0 * m * (u ** 2) * c + (u ** 3) * d
        for a, b, c, d in zip(p0, p1, p2, p3)
    )


def eval_damped_spring(dt, wn=28.0, zeta=0.35):
    """Underdamped impact impulse response (for sword recoil, knee slam, camera hit-stop thud)."""
    if dt <= 0.0:
        return 0.0
    wd = wn * math.sqrt(max(1e-4, 1.0 - zeta * zeta))
    return math.exp(-zeta * wn * dt) * math.sin(wd * dt)


def y_up_to_blender(x, y, z):
    """Map standard Y-up right-handed coords (x, y, z) -> Blender Z-up Vector((x, -z, y))."""
    return Vector((x, -z, y))


def fov_deg_to_lens(fov_deg, sensor_width=36.0):
    """Convert horizontal/vertical FOV (deg) to Blender animatable focal length (`cam.data.lens`)."""
    rad = math.radians(max(5.0, min(140.0, fov_deg)))
    return (sensor_width * 0.5) / math.tan(rad * 0.5)


def set_action_constant(anim_data):
    """Force CONSTANT interpolation on Blender 5.0+ Slotted Actions (and legacy Actions) for 1-frame surgical cuts."""
    if not anim_data or not anim_data.action:
        return
    act = anim_data.action
    fcurves = []
    if hasattr(act, "layers") and len(act.layers) > 0:
        for layer in act.layers:
            for strip in layer.strips:
                for cb in getattr(strip, "channelbags", []):
                    fcurves.extend(cb.fcurves)
    elif hasattr(act, "fcurves"):
        fcurves.extend(act.fcurves)
    for fc in fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"


# =============================================================================
# 2. BLENDER 5.x CYCLES OPTIX + COMPOSITOR SETUP
# =============================================================================

def setup_cycles_optix(
    samples=40,
    width=1920,
    height=1080,
    fps=60,
    use_motion_blur=True,
    shutter=0.44,
    motion_steps=3,
    letterbox_px=92,
    agx_look="AgX - Medium High Contrast",
):
    """Configure verified high-speed RTX OptiX Cycles settings with curved 3D deformation motion blur."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == "OPTIX")

    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.022
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPTIX"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 2
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 32
    scene.cycles.sample_clamp_indirect = 10.0

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.render.use_persistent_data = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"

    # Motion blur lives on scene.render in Blender 5.x!
    scene.render.use_motion_blur = use_motion_blur
    scene.render.motion_blur_shutter = shutter
    scene.render.motion_blur_position = "CENTER"
    for obj in bpy.data.objects:
        if obj.type in ("MESH", "ARMATURE"):
            obj.cycles.motion_steps = motion_steps
            obj.cycles.use_deform_motion = True

    # Border-crop skip for cinema letterbox bars (~17% faster, preserves exact vertical FOV!)
    if letterbox_px and letterbox_px > 0:
        scene.render.use_border = True
        scene.render.use_crop_to_border = False
        scene.render.border_min_x = 0.0
        scene.render.border_max_x = 1.0
        scene.render.border_min_y = letterbox_px / float(height)
        scene.render.border_max_y = (height - letterbox_px) / float(height)
    else:
        scene.render.use_border = False

    # Color management: AgX filmic curve
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = agx_look
    except Exception:
        pass
    scene.view_settings.exposure = 0.0
    return scene


def setup_cinema_compositor(fog_threshold=1.35, fog_strength=0.16, streak_threshold=2.2, streak_strength=0.14):
    """Blender 5.x CompositorNodeTree with Fog Glow + Anamorphic Streaks (Title-Case enum sockets!)."""
    scene = bpy.context.scene
    scene.use_nodes = True
    tree = bpy.data.node_groups.new("CG_Cinema_Compositor", "CompositorNodeTree")
    scene.compositing_node_group = tree
    if hasattr(tree, "interface"):
        tree.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")

    rl = tree.nodes.new("CompositorNodeRLayers")
    gl_fog = tree.nodes.new("CompositorNodeGlare")
    gl_fog.inputs["Type"].default_value = "Fog Glow"
    gl_fog.inputs["Quality"].default_value = "High"
    gl_fog.inputs["Threshold"].default_value = fog_threshold
    gl_fog.inputs["Strength"].default_value = fog_strength
    gl_fog.inputs["Size"].default_value = 0.65

    gl_streaks = tree.nodes.new("CompositorNodeGlare")
    gl_streaks.inputs["Type"].default_value = "Streaks"
    gl_streaks.inputs["Quality"].default_value = "High"
    gl_streaks.inputs["Streaks"].default_value = 2
    gl_streaks.inputs["Threshold"].default_value = streak_threshold
    gl_streaks.inputs["Strength"].default_value = streak_strength
    gl_streaks.inputs["Fade"].default_value = 0.90

    out_n = tree.nodes.new("NodeGroupOutput")
    tree.links.new(rl.outputs["Image"], gl_fog.inputs["Image"])
    tree.links.new(gl_fog.outputs["Image"], gl_streaks.inputs["Image"])
    tree.links.new(gl_streaks.outputs["Image"], out_n.inputs["Image"])
    return {"tree": tree, "fog_glare": gl_fog, "streak_glare": gl_streaks}


def upgrade_pbr_material_cavity_and_sheen(mat, ao_samples=4, ao_dist=0.18, scratch_strength=0.06, cloth_sheen=0.35):
    """Add ray-traced Cavity AO, subtle micro-scratch bump, and non-metallic cloth sheen to any Principled BSDF."""
    if not mat or not mat.use_nodes:
        return
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return

    # 1) Cavity AO darkening into Base Color
    bc_in = bsdf.inputs["Base Color"]
    if bc_in.is_linked:
        orig_sock = bc_in.links[0].from_socket
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.samples = ao_samples
        ao.inputs["Distance"].default_value = ao_dist
        mix_ao = nt.nodes.new("ShaderNodeMix")
        mix_ao.data_type = "RGBA"
        mix_ao.blend_type = "MULTIPLY"
        mix_ao.inputs["Factor"].default_value = 0.55
        nt.links.new(orig_sock, mix_ao.inputs["A"])
        nt.links.new(ao.outputs["AO"], mix_ao.inputs["B"])
        nt.links.new(mix_ao.outputs["Result"], bc_in)

    # 2) Subtle Sheen on cloth/leather areas (where Metallic is low)
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = cloth_sheen
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.14
        bsdf.inputs["Coat Roughness"].default_value = 0.28

    # 3) Micro-scratch normal layer
    if scratch_strength > 0.0:
        tex_c = nt.nodes.new("ShaderNodeTexCoord")
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 42.0
        noise.inputs["Detail"].default_value = 6.0
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = scratch_strength
        bump.inputs["Distance"].default_value = 0.004
        nt.links.new(tex_c.outputs["Object"], noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        n_in = bsdf.inputs["Normal"]
        if n_in.is_linked:
            nt.links.new(n_in.links[0].from_socket, bump.inputs["Normal"])
        nt.links.new(bump.outputs["Normal"], n_in)


# =============================================================================
# 3. 240Hz SPRING-DAMPER SECONDARY PHYSICS SOLVER (CAPES / CLOTH / HAIR)
# =============================================================================

class SpringChainSolver:
    """240Hz spring-damper solver for multi-chain cloth/cape/hair bones driven by actor velocity, yaw spin, & wind."""

    def __init__(self, chains, stiffness=58.0, damping=7.6, substeps=4):
        """
        chains: list of bone-name lists, e.g. [['CapeL1', 'CapeL2'], ['CapeC1', 'CapeC2'], ['CapeR1', 'CapeR2']]
        """
        self.chains = chains
        self.k = stiffness
        self.c = damping
        self.substeps = substeps
        self.prev_pos = None
        self.prev_yaw = None
        self.state = {b: [0.0, 0.0, 0.0, 0.0, 0.0, 0.0] for ch in chains for b in ch}  # rx, ry, rz, vx, vy, vz

    def step(self, dt, t, world_pos, yaw, wind_vec=(0.0, 0.0, 0.0), freeze=False):
        pos = Vector(world_pos)
        if self.prev_pos is None or dt <= 0.0:
            vel = Vector((0.0, 0.0, 0.0))
            dyaw = 0.0
        else:
            vel = (pos - self.prev_pos) / dt
            d = (yaw - self.prev_yaw + math.pi) % (2.0 * math.pi) - math.pi
            dyaw = d / dt
        self.prev_pos = pos.copy()
        self.prev_yaw = yaw

        # Project world velocity + wind into actor local axes
        fwd = Vector((math.sin(yaw), math.cos(yaw), 0.0))
        right = Vector((math.cos(yaw), -math.sin(yaw), 0.0))
        rel = Vector(wind_vec) - vel
        v_fwd = rel.dot(fwd)
        v_lat = rel.dot(right)

        sub_dt = dt / float(self.substeps)
        out = {}
        for ci, ch in enumerate(self.chains):
            chain_phase = ci * 1.15
            for ti, bname in enumerate(ch):
                tier = 1.0 + 0.55 * ti
                st = self.state[bname]
                if freeze:
                    out[bname] = (st[0], st[1], st[2])
                    continue
                flutter = math.sin(t * (9.5 + ti * 2.4) + chain_phase) * (0.04 + 0.02 * min(6.0, rel.length))
                tgt_rx = max(-0.65, min(1.05, 0.08 + max(0.0, -v_fwd) * 0.14 * tier + abs(dyaw) * 0.06 * tier + flutter))
                tgt_rz = max(-0.75, min(0.75, (v_lat * 0.11 - dyaw * 0.12) * tier + math.cos(t * 7.2 + chain_phase) * 0.03))
                tgt_ry = max(-0.40, min(0.40, dyaw * 0.05 * tier))
                tgts = (tgt_rx, tgt_ry, tgt_rz)
                for _ in range(self.substeps):
                    for ax in range(3):
                        acc = self.k * (tgts[ax] - st[ax]) - self.c * st[ax + 3]
                        st[ax + 3] += acc * sub_dt
                        st[ax] += st[ax + 3] * sub_dt
                out[bname] = (st[0], st[1], st[2])
        return out


# =============================================================================
# 4. 240Hz NON-OVERLAPPING SWORD-TRAIL & AIR-REFRACTION VFX
# =============================================================================

def sample_bone_blade_240hz(scene, arm_obj, bone_name, guard_local, tip_local, f0, f1, substeps=4):
    """Evaluate exact deformed world-space blade guard & tip positions at 240Hz across [f0..f1]."""
    deps = bpy.context.evaluated_depsgraph_get()
    g_v = Vector(guard_local)
    t_v = Vector(tip_local)
    samples = []
    for f in range(f0, f1):
        for s in range(substeps):
            sf = f + s / float(substeps)
            scene.frame_set(int(math.floor(sf)), subframe=sf - math.floor(sf))
            deps.update()
            arm_eval = arm_obj.evaluated_get(deps)
            pb = arm_eval.pose.bones[bone_name]
            mw = arm_eval.matrix_world @ pb.matrix
            samples.append({"f": sf, "guard": mw @ g_v, "tip": mw @ t_v})
    return samples


def _make_trail_material(name, core_rgb=(1.0, 0.55, 0.16), edge_rgb=(0.95, 0.22, 0.04), peak_emission=14.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    em = nt.nodes.new("ShaderNodeEmission")

    uv = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uv.outputs["UV"], sep.inputs["Vector"])

    # Uniforms animated per-frame: uHead (0..1), uInt (0..1.5), uSpan (trail length in UV)
    u_head = nt.nodes.new("ShaderNodeValue"); u_head.name = "uHead"
    u_int = nt.nodes.new("ShaderNodeValue"); u_int.name = "uInt"
    u_span = nt.nodes.new("ShaderNodeValue"); u_span.name = "uSpan"; u_span.outputs[0].default_value = 0.28

    # Trail window: active where (uHead - uSpan) < UV.x < uHead
    sub = nt.nodes.new("ShaderNodeMath"); sub.operation = "SUBTRACT"
    nt.links.new(u_head.outputs[0], sub.inputs[0])
    nt.links.new(sep.outputs["X"], sub.inputs[1])

    div = nt.nodes.new("ShaderNodeMath"); div.operation = "DIVIDE"
    nt.links.new(sub.outputs[0], div.inputs[0])
    nt.links.new(u_span.outputs[0], div.inputs[1])

    # Clamp to [0..1] where 0 = leading blade edge, 1 = dissolving tail
    in_front = nt.nodes.new("ShaderNodeMath"); in_front.operation = "GREATER_THAN"; in_front.inputs[1].default_value = 0.0
    nt.links.new(sub.outputs[0], in_front.inputs[0])
    in_tail = nt.nodes.new("ShaderNodeMath"); in_tail.operation = "LESS_THAN"; in_tail.inputs[1].default_value = 1.0
    nt.links.new(div.outputs[0], in_tail.inputs[0])
    in_win = nt.nodes.new("ShaderNodeMath"); in_win.operation = "MULTIPLY"
    nt.links.new(in_front.outputs[0], in_win.inputs[0])
    nt.links.new(in_tail.outputs[0], in_win.inputs[1])

    # Feathered tail decay + edge width fade + wispy flame noise
    tail_fade = nt.nodes.new("ShaderNodeMath"); tail_fade.operation = "SUBTRACT"; tail_fade.inputs[0].default_value = 1.0
    nt.links.new(div.outputs[0], tail_fade.inputs[1])
    tail_pow = nt.nodes.new("ShaderNodeMath"); tail_pow.operation = "POWER"; tail_pow.inputs[1].default_value = 1.8
    nt.links.new(tail_fade.outputs[0], tail_pow.inputs[0])

    # Stronger toward blade tip (UV.y -> 1)
    edge_pow = nt.nodes.new("ShaderNodeMath"); edge_pow.operation = "POWER"; edge_pow.inputs[1].default_value = 1.35
    nt.links.new(sep.outputs["Y"], edge_pow.inputs[0])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 11.0
    noise.inputs["Detail"].default_value = 4.0
    nt.links.new(uv.outputs["UV"], noise.inputs["Vector"])

    # Combine alpha
    m1 = nt.nodes.new("ShaderNodeMath"); m1.operation = "MULTIPLY"
    nt.links.new(in_win.outputs[0], m1.inputs[0]); nt.links.new(tail_pow.outputs[0], m1.inputs[1])
    m2 = nt.nodes.new("ShaderNodeMath"); m2.operation = "MULTIPLY"
    nt.links.new(m1.outputs[0], m2.inputs[0]); nt.links.new(edge_pow.outputs[0], m2.inputs[1])
    m3 = nt.nodes.new("ShaderNodeMath"); m3.operation = "MULTIPLY"
    nt.links.new(m2.outputs[0], m3.inputs[0]); nt.links.new(noise.outputs["Fac"], m3.inputs[1])
    m4 = nt.nodes.new("ShaderNodeMath"); m4.operation = "MULTIPLY"; m4.use_clamp = True
    nt.links.new(m3.outputs[0], m4.inputs[0]); nt.links.new(u_int.outputs[0], m4.inputs[1])

    # Color ramp: hot core near leading blade -> deep ember tail
    mix_col = nt.nodes.new("ShaderNodeMix"); mix_col.data_type = "RGBA"
    mix_col.inputs["A"].default_value = (*core_rgb, 1.0)
    mix_col.inputs["B"].default_value = (*edge_rgb, 1.0)
    nt.links.new(div.outputs[0], mix_col.inputs["Factor"])

    em.inputs["Strength"].default_value = peak_emission
    nt.links.new(mix_col.outputs["Result"], em.inputs["Color"])
    nt.links.new(m4.outputs[0], mix_sh.inputs["Fac"])
    nt.links.new(trans.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(em.outputs["Emission"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat, u_head, u_int, u_span


def build_trail_segment(
    col,
    scene,
    arm_obj,
    bone_name,
    guard_local,
    tip_local,
    name,
    f0,
    f1,
    peak_int=0.95,
    span_u=0.28,
    core_rgb=(1.0, 0.58, 0.18),
    edge_rgb=(0.95, 0.20, 0.04),
    peak_emission=14.0,
):
    """Build ONE clean non-overlapping 240Hz swept sword-trail ribbon animated across [f0..f1]."""
    samples = sample_bone_blade_240hz(scene, arm_obj, bone_name, guard_local, tip_local, f0, f1, substeps=4)
    n = len(samples)
    verts = []
    faces = []
    uvs = []
    for i, s in enumerate(samples):
        verts.append(s["guard"])
        verts.append(s["tip"])
        if i > 0:
            a, b, c, d = (i - 1) * 2, (i - 1) * 2 + 1, i * 2 + 1, i * 2
            faces.append((a, b, c, d))
            u0 = (i - 1) / float(max(1, n - 1))
            u1 = i / float(max(1, n - 1))
            uvs.extend([(u0, 0.0), (u0, 1.0), (u1, 1.0), (u1, 0.0)])

    mesh = bpy.data.meshes.new(name + "_Mesh")
    mesh.from_pydata(verts, [], faces)
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for idx, uv_co in enumerate(uvs):
        uv_layer.data[idx].uv = uv_co
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    obj.visible_shadow = False
    obj.visible_diffuse = False
    col.objects.link(obj)

    mat, u_head, u_int, u_span = _make_trail_material(name + "_Mat", core_rgb, edge_rgb, peak_emission)
    u_span.outputs[0].default_value = span_u
    obj.data.materials.append(mat)

    # Keyframe head sweep & visibility cleanly
    f_end_tail = f1 + int(round((f1 - f0) * span_u)) + 2
    for f in range(max(1, f0 - 1), f_end_tail + 2):
        if f < f0 or f > f_end_tail:
            obj.hide_render = True
            obj.keyframe_insert("hide_render", frame=f)
            u_int.outputs[0].default_value = 0.0
            u_int.outputs[0].keyframe_insert("default_value", frame=f)
        else:
            obj.hide_render = False
            obj.keyframe_insert("hide_render", frame=f)
            u = (f - f0) / float(max(1, f1 - f0))
            u_head.outputs[0].default_value = u
            u_head.outputs[0].keyframe_insert("default_value", frame=f)
            fade = smoothstep(0.0, 0.12, u) * (1.0 - smoothstep(1.0, 1.0 + span_u, u))
            u_int.outputs[0].default_value = peak_int * fade
            u_int.outputs[0].keyframe_insert("default_value", frame=f)
    return obj


# =============================================================================
# 5. THIN AIR-COMPRESSION REFRACTION SHOCKWAVE LENS
# =============================================================================

def build_shockwave_lens(col, cam_obj, origin_world, impact_frame, dur_frames=20, max_scale=2.2, ior=1.045):
    """Build razor-thin translucent air-refraction shockwave ring facing camera (zero thick white donut)."""
    bpy.ops.mesh.primitive_torus_add(major_segments=48, minor_segments=12, major_radius=0.5, minor_radius=0.026)
    ring = bpy.context.active_object
    ring.name = f"VFX_Shockwave_{impact_frame}"
    for c in list(ring.users_collection):
        c.objects.unlink(ring)
    col.objects.link(ring)
    ring.visible_shadow = False
    ring.location = Vector(origin_world)

    mat = bpy.data.materials.new(ring.name + "_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix = nt.nodes.new("ShaderNodeMixShader")
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    refr = nt.nodes.new("ShaderNodeBsdfRefraction")
    refr.inputs["IOR"].default_value = ior
    refr.inputs["Roughness"].default_value = 0.03
    u_alpha = nt.nodes.new("ShaderNodeValue"); u_alpha.name = "uAlpha"
    nt.links.new(u_alpha.outputs[0], mix.inputs["Fac"])
    nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
    nt.links.new(refr.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    ring.data.materials.append(mat)

    con = ring.constraints.new("TRACK_TO")
    con.target = cam_obj
    con.track_axis = "TRACK_Z"
    con.up_axis = "UP_Y"

    for f in range(max(1, impact_frame - 1), impact_frame + dur_frames + 2):
        if f < impact_frame or f > impact_frame + dur_frames:
            ring.hide_render = True
            ring.keyframe_insert("hide_render", frame=f)
            u_alpha.outputs[0].default_value = 0.0
            u_alpha.outputs[0].keyframe_insert("default_value", frame=f)
        else:
            ring.hide_render = False
            ring.keyframe_insert("hide_render", frame=f)
            u = (f - impact_frame) / float(max(1, dur_frames))
            sc = 0.14 + max_scale * (1.0 - (1.0 - u) ** 2.4)
            ring.scale = (sc, sc, sc * 0.4)
            ring.keyframe_insert("scale", frame=f)
            u_alpha.outputs[0].default_value = 0.78 * ((1.0 - u) ** 1.45)
            u_alpha.outputs[0].keyframe_insert("default_value", frame=f)
    return ring


# =============================================================================
# 6. 4x-SUBSTEP BALLISTIC FLOOR-BOUNCING SPARK ENGINE
# =============================================================================

def _get_or_create_spark_meshes():
    m_hot = bpy.data.meshes.get("CG_SparkHot")
    m_org = bpy.data.meshes.get("CG_SparkOrg")
    if m_hot and m_org:
        return m_hot, m_org

    def make_one(name, rgb, strength):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.011)
        o = bpy.context.active_object
        me = o.data.copy()
        me.name = name
        bpy.data.objects.remove(o, do_unlink=True)
        mat = bpy.data.materials.new(name + "_Mat")
        mat.use_nodes = True
        nt = mat.node_tree; nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (*rgb, 1.0)
        em.inputs["Strength"].default_value = strength
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        me.materials.append(mat)
        return me

    return make_one("CG_SparkHot", (1.0, 0.90, 0.58), 58.0), make_one("CG_SparkOrg", (1.0, 0.42, 0.08), 36.0)


def bake_spark_burst(
    col,
    name_prefix,
    origin_world,
    t0,
    t1,
    count=120,
    spd_min=2.5,
    spd_max=9.5,
    fps=60,
    floor_z=0.02,
    life_range=(0.32, 0.80),
    dir_bias=(0.0, 0.0, 0.35),
    seed=42,
):
    """Bake 4x-substep gravity + air-drag + floor-bouncing velocity-stretched sparks in Blender world coords."""
    m_hot, m_org = _get_or_create_spark_meshes()
    rng = random.Random(seed)
    orig = Vector(origin_world)
    bias = Vector(dir_bias)
    parts = []
    for i in range(count):
        bt = rng.uniform(t0, t1)
        th = rng.uniform(0.0, math.tau)
        el = rng.uniform(-0.25, 1.15)
        d = Vector((math.cos(th) * math.cos(el), math.sin(th) * math.cos(el), math.sin(el))) + bias
        d.normalize()
        vel = d * rng.uniform(spd_min, spd_max)
        o = bpy.data.objects.new(f"{name_prefix}_{i}", m_hot if i % 3 == 0 else m_org)
        o.visible_shadow = False
        o.location = (0.0, 0.0, -50.0)
        o.scale = (0.001, 0.001, 0.001)
        col.objects.link(o)
        o.keyframe_insert("location", frame=1)
        o.keyframe_insert("scale", frame=1)
        parts.append({
            "obj": o, "birth": bt, "life": rng.uniform(*life_range), "alive": False, "prev_eul": None,
            "pos": orig.copy(), "vel": vel, "sc": rng.uniform(0.65, 1.40),
        })

    f_start = max(2, int(math.floor(t0 * fps)))
    f_end = int(math.ceil((t1 + life_range[1] + 0.08) * fps))
    sub_dt = (1.0 / fps) / 4.0

    for f in range(f_start, f_end + 1):
        tc = (f - 1) / float(fps)
        for p in parts:
            o = p["obj"]
            age = tc - p["birth"]
            if age < 0.0 or age > p["life"]:
                if p["alive"] or f == f_end:
                    o.location = (0.0, 0.0, -50.0)
                    o.scale = (0.001, 0.001, 0.001)
                    o.keyframe_insert("location", frame=f)
                    o.keyframe_insert("scale", frame=f)
                    p["alive"] = False
                continue
            if not p["alive"]:
                o.location = p["pos"]
                o.scale = (0.001, 0.001, 0.001)
                o.keyframe_insert("location", frame=f - 1)
                o.keyframe_insert("scale", frame=f - 1)
                p["alive"] = True
            for _ in range(4):
                p["vel"] += (Vector((0.0, 0.0, -9.8)) - p["vel"] * 1.4) * sub_dt
                p["pos"] += p["vel"] * sub_dt
                if p["pos"].z < floor_z:
                    p["pos"].z = floor_z + abs(p["pos"].z - floor_z) * 0.42
                    p["vel"].z = abs(p["vel"].z) * 0.46
                    p["vel"].x *= 0.82
                    p["vel"].y *= 0.82
            u = age / p["life"]
            sc = p["sc"] * ((1.0 - u) ** 0.72)
            spd = p["vel"].length
            o.location = p["pos"]
            if spd > 0.05:
                eul = p["vel"].normalized().to_track_quat("Z", "Y").to_euler("XYZ")
                if p["prev_eul"] is not None:
                    eul.make_compatible(p["prev_eul"])
                p["prev_eul"] = eul.copy()
                o.rotation_euler = eul
            o.scale = (sc, sc, sc * (1.0 + min(3.2, spd * 0.28)))
            o.keyframe_insert("location", frame=f)
            o.keyframe_insert("rotation_euler", frame=f)
            o.keyframe_insert("scale", frame=f)


# =============================================================================
# 7. AUTO-RESUME CYCLES RENDERER
# =============================================================================

def render_frame_range(blend_path, out_dir, start_f, end_f, step=2, samples=40, width=1920, height=1080, letterbox_px=92):
    """Open baked .blend and render sequential frame_0001.png.. with automatic per-frame resume."""
    bpy.ops.wm.open_mainfile(filepath=blend_path)
    scene = setup_cycles_optix(
        samples=samples,
        width=width,
        height=height,
        use_motion_blur=True,
        shutter=0.44 * step,
        motion_steps=3,
        letterbox_px=letterbox_px,
    )
    os.makedirs(out_dir, exist_ok=True)
    todo = list(range(start_f, end_f + 1, step))
    t_loop = time.time()
    rendered_now = 0
    for idx, fr in enumerate(todo):
        out_p = os.path.join(out_dir, f"frame_{idx + 1:04d}.png")
        if os.path.exists(out_p) and os.path.getsize(out_p) > 20000:
            continue
        tf = time.time()
        scene.frame_set(fr)
        scene.render.filepath = out_p
        bpy.ops.render.render(write_still=True)
        dt = time.time() - tf
        rendered_now += 1
        if rendered_now % 15 == 0 or idx == len(todo) - 1 or rendered_now == 1:
            avg = (time.time() - t_loop) / max(1, rendered_now)
            rem = sum(1 for j in range(idx + 1, len(todo)) if not (os.path.exists(os.path.join(out_dir, f"frame_{j + 1:04d}.png")) and os.path.getsize(os.path.join(out_dir, f"frame_{j + 1:04d}.png")) > 20000))
            print(f"  [Cycles CG] {idx + 1:3d}/{len(todo)} (f={fr:3d}, {dt:4.1f}s) | avg {avg:4.1f}s/f | ETA {(rem * avg)/60.0:4.1f} min", flush=True)
