# Blender 5.x + Cycles OptiX 电影级渲染踩坑与提速手册

本清单沉淀自 RTX 4060 Laptop + Blender 5.3.1 实测经验，新建项目必须全量遵守。

## 1. Blender 5.x API 破坏性变更避坑

1. **glTF 导入后骨架默认四元数陷阱**
   - `bpy.ops.import_scene.gltf()` 导入的 Armature 默认 `arm.rotation_mode = 'QUATERNION'`。
   - 若直接修改 `arm.rotation_euler`，画面不会有任何旋转！**导入后必须立刻执行 `arm.rotation_mode = 'XYZ'`**（同理检查 PoseBone 的 `rotation_mode`，肩关节建议 `'YXZ'` 防万向锁，其余 `'XYZ'`）。
2. **相机 FOV 不可直接 K 帧**
   - `cam_obj.data.angle` 在 Blender 5.x 不可插关键帧（会报 `TypeError: property "angle" not animatable`）。
   - **正确做法**：换算为焦距写入 `cam_obj.data.lens = (sensor_width * 0.5) / math.tan(fov_rad * 0.5)`，再执行 `cam_obj.data.keyframe_insert('lens', frame=f)`。
3. **运动模糊属性位置变更**
   - `motion_blur_position` 挂在 `scene.render` 上（如 `scene.render.motion_blur_position = 'CENTER'`），而非 `scene.cycles`。
   - **30fps 步进快门换算**：若时间线按 60fps 烘焙、30fps 渲染时 `step=2`，Blender 的 `motion_blur_shutter` 单位是「1 个场景帧（`1/60s`）」，因此 `shutter = 0.44 * step`（即 `0.88` 场景帧 = `0.0147s` = 30fps 下的 **`158°` 电影快门**），配合 `motion_steps = 3` 可获得丝滑曲面运动模糊。
4. **合成器（Compositor）5.x 节点树 API**
   - 不再使用旧版 `scene.node_tree`，需创建 `bpy.data.node_groups.new("CG_Comp", 'CompositorNodeTree')` 并赋给 `scene.compositing_node_group`，输出接 `NodeGroupOutput`。
   - `CompositorNodeGlare` 的枚举字符串为 **Title-Case**（`'Fog Glow'`、`'Streaks'`、`'High'`），旧版全大写会报错。
5. **Blender 5.0+ Slotted Actions（插槽动作）插值修改**
   - 修改硬切开关（如白屏切换、灯光瞬切）的 `CONSTANT` 插值时，需兼容遍历 `action.layers -> strip.channelbags -> fcurves`（详见 `cg_engine.set_action_constant()`）。

## 2. RTX OptiX 提速 5–10× 实战配方（122s/f → 12–15s/f）

| 优化项 | 踩坑前（慢） | 黄金配置（快且电影质感无损） | 提速收益 |
| :--- | :--- | :--- | :--- |
| **体积大气雾** | 异质 3D Noise 纹理驱动 Volume Density（`122s/f`） | 均匀 `Principled Volume`（`density ≈ 0.008`, `anisotropy ≈ 0.64`, `volume_bounces = 0`） | **5–8×** |
| **材质缝隙 AO** | `ShaderNodeAmbientOcclusion` 默认 `samples=16` | `samples = 4` + OptiX Denoiser | **1.4×** |
| **场景常驻显存** | 每帧重建 BVH 加速结构 | `scene.render.use_persistent_data = True` | **1.3×** |
| **宽银幕遮幅裁切** | 渲染上下 92px 最终要遮黑的区域 | `use_border=True`, `use_crop_to_border=False`, `border_min_y=92/1080`, `border_max_y=988/1080`（保留完整垂直 FOV） | **1.18×** |
| **透明与折射上限** | 默认 `transparent_max_bounces=8`（多层刀光变黑块） | `transparent_max_bounces = 32`, `transmission_bounces = 2`, `adaptive_threshold = 0.022` | 消除黑块 + 稳定降噪 |

## 3. 常见视觉穿帮预防清单

- **刀光条带天空出现黑块**：同一条长轨迹在来回挥剑时自交叠层过多；拆分成独立时间段的非重叠扫掠网格 + `transparent_max_bounces=32` + 尾部噪波透明消散。
- **空气冲击波像厚白色甜甜圈**：将环面 `minor_radius` 压薄至 `0.024–0.028`，主体用低折射率玻璃/折射（`IOR=1.045`），边缘仅留微弱菲涅尔高光。
- **局部发光伤口/特效溢色到盾牌或四肢**：材质坐标必须读取**未变形 Rest Position**（Object/Generated 空间）并用严格三维包围盒做 Smoothstep 硬裁切。
- **火星粒子穿入镜头变白屏噪点**：对第一人称视角近距爆发点设置前向速度偏置与相机安全球半径裁切（距镜头 `< 0.32m` 时衰减隐藏）。
