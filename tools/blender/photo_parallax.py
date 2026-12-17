"""写真の2.5Dのカメラの動き（試作、2026-12-17）。

写真を細かい板にして、奥行き図（近い=白）の分だけ手前に押し出し、カメラを少しだけ動かして撮る。
色は写真の画素をそのまま出す（放射のみ・照明なし・色変換は Standard）。実物の形や色は変えず、見る角度だけが動く。

使い方:
  /Applications/Blender.app/Contents/MacOS/Blender -b -P tools/blender/photo_parallax.py -- \
      --photo 写真.jpg --depth 奥行き.png --out 出力フォルダ/ --seconds 8 --width 930 --height 768 --move orbit
  出力は 出力フォルダ/0001.png …（ffmpeg で動画にする）
"""
import argparse
import math
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--photo", required=True)
ap.add_argument("--depth", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--seconds", type=float, default=8.0)
ap.add_argument("--fps", type=int, default=24)
ap.add_argument("--width", type=int, default=930)
ap.add_argument("--height", type=int, default=768)
ap.add_argument("--strength", type=float, default=0.22, help="奥行きの押し出し量（板の幅=2 に対する割合）")
ap.add_argument("--move", default="orbit", choices=["orbit", "dolly", "rise", "push"])
ap.add_argument("--overscan", type=float, default=1.08, help="端が見えないよう寄せる倍率（動きを強くしたら上げる）")
ap.add_argument("--amount", type=float, default=1.0, help="カメラの動きの大きさ（1=標準）")
a = ap.parse_args(argv)

# ---- 場面を空にする ----
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = a.width
scene.render.resolution_y = a.height
scene.render.fps = a.fps
scene.frame_start = 1
scene.frame_end = max(2, round(a.seconds * a.fps))
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = a.out.rstrip("/") + "/"
scene.view_settings.view_transform = "Standard"   # 写真の色を変えない
scene.view_settings.look = "None"
scene.render.film_transparent = False
scene.world = bpy.data.worlds.new("w")
scene.world.color = (0, 0, 0)

photo = bpy.data.images.load(a.photo)
depth = bpy.data.images.load(a.depth)
depth.colorspace_settings.name = "Non-Color"
pw, ph = photo.size
aspect = pw / ph

# ---- 板（横幅2、縦は写真の比率）を細かく分ける ----
bpy.ops.mesh.primitive_grid_add(x_subdivisions=480, y_subdivisions=max(2, round(480 / aspect)), size=2)
plane = bpy.context.active_object
plane.scale = (1.0, 1.0 / aspect, 1.0)
bpy.ops.object.transform_apply(scale=True)

tex = bpy.data.textures.new("depth", type="IMAGE")
tex.image = depth
tex.extension = "EXTEND"
mod = plane.modifiers.new("disp", "DISPLACE")
mod.texture = tex
mod.texture_coords = "UV"
mod.strength = a.strength
mod.mid_level = 0.0
# 奥行き図の細かいぎざぎざで板が裂けないよう、少しならす
sm = plane.modifiers.new("smooth", "SMOOTH")
sm.factor = 0.5
sm.iterations = 4

# ---- 材質: 写真の画素をそのまま光らせる（照明の影響なし） ----
mat = bpy.data.materials.new("photo")
mat.use_nodes = True
nt = mat.node_tree
for n in list(nt.nodes):
    nt.nodes.remove(n)
out = nt.nodes.new("ShaderNodeOutputMaterial")
emi = nt.nodes.new("ShaderNodeEmission")
img = nt.nodes.new("ShaderNodeTexImage")
img.image = photo
img.extension = "EXTEND"
nt.links.new(img.outputs["Color"], emi.inputs["Color"])
emi.inputs["Strength"].default_value = 1.0
nt.links.new(emi.outputs["Emission"], out.inputs["Surface"])
plane.data.materials.append(mat)

# ---- カメラ: 写真が画面にちょうど収まる距離から、少しだけ動かす ----
cam_data = bpy.data.cameras.new("cam")
cam_data.lens = 50
cam_data.sensor_fit = "VERTICAL"
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
frame_aspect = a.width / a.height
# 写真の高さ（2/aspect）を画面の高さに合わせる。端が見えないよう、少し（8%）寄せて撮る
half_h = (1.0 / aspect) / a.overscan
if frame_aspect > aspect:   # 画面のほうが横長なら、幅で合わせる
    half_h = (1.0 / frame_aspect) / a.overscan
fov_v = 2 * math.atan(cam_data.sensor_height / 2 / cam_data.lens)
dist = half_h / math.tan(fov_v / 2) + a.strength   # 押し出した分だけ下げる

# カメラは既定で -Z を向き、上は +Y。注視点（写真の中ほどの奥行き）へ向けた角度を、位置から計算して入れる
# （TRACK_TO の拘束は、写真が横倒し・最後に反転したので使わない）
cz = a.strength * 0.5

def aim(loc):
    x, y, z = loc
    d = z - cz
    return (-math.atan2(y, d), math.atan2(x, d), 0.0)

k = a.amount
f0, f1 = scene.frame_start, scene.frame_end
if a.move == "orbit":      # 左から右へ、わずかに回り込む
    keys = [((-0.07 * k, 0.0, dist), f0), ((0.07 * k, 0.0, dist), f1)]
elif a.move == "dolly":    # まっすぐ少し寄る
    keys = [((0.0, 0.0, dist), f0), ((0.0, 0.0, dist * (1 - 0.06 * k)), f1)]
elif a.move == "push":     # 横へ流れながら寄る（向きは固定。画面全体が動き、手前ほど大きくずれる）
    keys = [((-0.08 * k, 0.0, dist), f0), ((0.08 * k, 0.0, dist * (1 - 0.10 * k)), f1)]
else:                      # 下から上へ、わずかに上がる
    keys = [((0.0, -0.05 * k, dist), f0), ((0.0, 0.05 * k, dist), f1)]
for loc, fr in keys:
    cam.location = loc
    cam.rotation_euler = (0.0, 0.0, 0.0) if a.move == "push" else aim(loc)
    cam.keyframe_insert("location", frame=fr)
    cam.keyframe_insert("rotation_euler", frame=fr)
# 動きは、ゆっくり始まりゆっくり終わる
def _fcurves(action):
    if getattr(action, "fcurves", None):
        return list(action.fcurves)
    out = []
    for layer in action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                out.extend(bag.fcurves)
    return out

for fc in _fcurves(cam.animation_data.action):
    for kp in fc.keyframe_points:
        kp.interpolation = "SINE"
        kp.easing = "EASE_IN_OUT"

bpy.ops.render.render(animation=True)
print("done", f1 - f0 + 1, "frames")
