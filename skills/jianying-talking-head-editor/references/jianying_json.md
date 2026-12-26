# 剪映草稿 JSON 字段手册（11.8 逆向笔记）

供需要改脚本、加新功能、或排查草稿异常时参考。日常按 SKILL.md 跑脚本无需读本文件。

## 草稿目录必备文件

```
草稿目录/
  draft_content.json        # 主结构（时间线、素材、轨道）
  draft_meta_info.json      # 元信息（草稿名、路径、时长、封面）
  draft_settings            # INI 文本
  draft_cover.jpg           # 封面图（剪映草稿列表缩略图，缺失可能看不到草稿）
  attachment_pc_common.json / draft_agency_config.json / draft.extra /
  draft_biz_config.json / key_value.json / performance_opt_info.json /
  timeline_layout.json      # 附属文件，从已有草稿复制，保证可见性
  Resources/                # 素材副本（图片、音频）
  Timelines/ .backup/ subdraft/ ...  # 空目录占位
```

草稿被剪映打开后 `draft_content.json` 会加密（密文前缀非 `{`），属正常。

## 顶层结构

- `duration`：总时长（微秒）
- `fps`, `canvas_config:{width,height,ratio}`, `new_version`
- `materials`：各类素材数组（videos/audios/texts/text_templates/speeds/effects/
  material_animations/realtime_denoises/sound_channel_mappings/vocal_separations/...）
- `tracks[]`：轨道，每条 `{type:"video"|"text"|"audio", name, segments:[]}`

## 片段（segment）关键字段

- `material_id`：指向 `materials` 中的素材 id（**必须存在**，否则无画面/无声）
- `source_timerange:{start,duration}`：原片取用区间（微秒）—— 靠它裁剪，不转码
- `target_timerange:{start,duration}`：时间线位置与时长
- `speed`：倍速值；配合 `extra_material_refs` 里的 speed 素材（ `{type:"speed",speed:1.15}` ）
- `volume`：线性增益。`volume = 10^(dB/20)`；+12.5dB≈4.217，-10dB≈0.3162
- `clip:{transform:{x,y},scale,rotation,alpha,flip}`：**y 正值向上、负值向下**。
  顶部黑幕/标题用正 y（0.625~0.65），底部字幕用负 y（-0.62）
- `extra_material_refs`：附属素材 id 列表（speed/淡入淡出/降噪/声道/分离等）
- `intensifies_audio:true`：配合 realtime_denoise 开启音频增强/降噪

## 变速实现

- 源视频段：`source_timerange.duration` = 原时长，`target_timerange.duration` = 原时长/1.15，
  `speed=1.15`，speed material `{speed:1.15}`
- 字幕时间：按原片时间映射后 `(t - keep_start)/1.15`

## 文字（字幕/标题）

`materials.texts[]` 的 `content` 是 JSON 字符串：
```json
{
  "text": "AI时代",
  "styles": [
    {"range":[0,3],"size":15,"bold":true,"color":[1,1,1],
     "fill":{"alpha":1,"content":{"render_type":"solid","solid":{"alpha":1,"color":[1,1,1]}}},
     "strokes":[{"content":{"solid":{"alpha":1,"color":[0,0,0]}},"width":0.085}]}
  ]
}
```
- `styles[].range=[start,end]` 是字符区间；用多个 style 段实现局部标黄
- 黄=(1.0,0.86,0.0)，白=(1,1,1)，黑描边=[0,0,0]
- 文本片段 `source_timerange:null`，靠 target_timerange 定位

## 人物标签（预设文本1，务必用原始模板）

从剪映「我的预设5」的 `template-2.tmp` → `materials.drafts[0].draft` 里提取，
随 skill 存为 `assets/preset5_inner_draft.json`。搬这些素材类：
`texts / text_templates / effects / material_animations / flowers`，保留原始 id 与引用。
关键坑：文字模板内部 `text_info_resources[].attach_info.duration` 锁死在预设原时长（34.5s），
必须改成成片时长否则名片提前消失；但 `material_animations[].animations[].duration`（淡入动画 0.5s）
**不要改**，否则淡入被拖成整片长度。

## 音画分离 + 降噪（从 11.8 JS 逆向）

- 音画分离：视频段 `volume=0`；新建 audio 轨，音频素材 `type="video_original_sound"`、
  `music_id`=视频素材 id、`path`=视频文件路径；片段复制 volume/speed/timerange。
- 降噪素材 `materials.realtime_denoises[]`：
  ```json
  {"id":"...","type":"realtime_denoise","is_denoise":true,
   "denoise_mode":0,"denoise_rate":0.85,"path":"",
   "sami_name":"denoise_v2","sami_version":"1.0","sami_type":2}
  ```
  片段设 `intensifies_audio:true` 并把该素材 id 挂进 `extra_material_refs`。
  另需 `sound_channel_mappings`(type=none) 和 `vocal_separations`(choice=0) 各一。
- 剪映三功能区分：`audio_separation`=音画分离，`voice_separation`=人声/伴奏分离，
  `audio_denoise`=降噪。标准是音画分离+降噪，不做人声/伴奏分离。

## BGM（Void）

- 音频素材 `type="music"`，`music_id="7534918707950635018"`，name=Void
- 音源 213s > 成片：单段 `source_timerange={start:0,duration:成片长}`，speed=1.0
- volume=0.3162(-10dB)；**不加** audio_fades 素材、不挂 fade ref

## dB ↔ volume

`volume = 10 ** (dB / 20)`。反向：`dB = 20 * log10(volume)`。
常用：+12.5dB=4.2170，-10dB=0.3162，-11dB=0.2818，-12dB=0.2512。

## 校验清单（build_draft.py 自检）

1. 每个 segment 的 material_id 在 materials 中存在
2. 每个 extra_material_refs id 在 materials 中存在
3. 素材 path（视频/音频/图片）文件存在
4. 文本 styles 的 range 不超文本长度
5. 音画分离：视频段 volume=0、人声段带降噪 ref
