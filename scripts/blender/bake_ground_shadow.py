"""
地面陰影（Blender Cycles 烘焙）→ public/env/ground_shadow.webp（CAR=f32 → ground_shadow_f32.webp）

    倉庫實景 HDR 當光源 ＋ 完整的車（車身 GLB、輪胎）→ 從正上方拍地面（車子對鏡頭隱形，只留下影子）
    → 有車 ÷ 沒車 = 地面被擋掉多少光 → 存成一張灰階圖

用法：[CAR=f32] python scripts/blender/bake_ground_shadow.py      （先跑 build_body.py；讀的是壓縮前或壓縮後的 GLB 都可以）
地面範圍：X ±SX、Z ±SZ（公尺），和 src/scene/Stage.tsx 的 GROUND_SHADOW 一致。
"""
import bpy, math, os, sys
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SUF = '_f32' if os.environ.get('CAR', 'f30') == 'f32' else ''
BODY = os.environ.get('BODY', os.path.join(ROOT, 'public', 'models', f'body{SUF}.mid.glb'))
ZF, ZR = (.7725, .797) if SUF else (.77, .79)      # 半個輪距
SX, SZ, W = 3.6, 2.2, 720
ORIGIN = {'body.hood': (1.45, 1.0, 0), 'body.front_bumper': (2.1, .45, 0), 'body.rear_bumper': (-2.2, .45, 0), 'body.trunk_lid': (-1.86, 1.12, 0)}   # = data/parts/car.json

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=BODY)
car = [o for o in sc.objects if o.type == 'MESH']
for o in sc.objects:
    if o.type == 'EMPTY' and o.name in ORIGIN: x, y, z = ORIGIN[o.name]; o.location = (x, -z, y)
for x, z in ((1.5, ZF), (1.5, -ZF), (-1.31, ZR), (-1.31, -ZR)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=.330, depth=.215, location=(x, -z, .330), rotation=(math.pi / 2, 0, 0)); car.append(bpy.context.object)
# 底盤與傳動系統：簡化成一塊離地 17 公分的板子
bpy.ops.mesh.primitive_cube_add(size=1, location=(.1, 0, .21)); bpy.context.object.scale = (3.9, 1.25, .08); car.append(bpy.context.object)
bpy.ops.mesh.primitive_plane_add(size=60); floor = bpy.context.object
m = bpy.data.materials.new('floor'); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value = (.3, .3, .3, 1); b.inputs['Roughness'].default_value = 1; b.inputs['Specular IOR Level'].default_value = 0; floor.data.materials.append(m)
for o in car: o.visible_camera = False
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; n = w.node_tree.nodes
e = n.new('ShaderNodeTexEnvironment'); e.image = bpy.data.images.load(os.path.join(ROOT, 'public', 'env', 'warehouse.exr')); w.node_tree.links.new(e.outputs[0], n['Background'].inputs[0])
# three.js 和 Blender 讀全景圖差半圈；TURN 要和 Stage.tsx 的 ENV_TURN 一樣，影子方向才會和反射裡的燈管一致
TURN = float(os.environ.get('TURN', 0))
mp = n.new('ShaderNodeMapping'); tc = n.new('ShaderNodeTexCoord'); mp.inputs['Rotation'].default_value = (0, 0, math.pi - TURN)
w.node_tree.links.new(tc.outputs['Generated'], mp.inputs[0]); w.node_tree.links.new(mp.outputs[0], e.inputs[0])
cam = bpy.data.cameras.new('c'); cam.type = 'ORTHO'; cam.ortho_scale = 2 * SX; co = bpy.data.objects.new('c', cam); co.location = (0, 0, 10); sc.collection.objects.link(co); sc.camera = co
sc.render.engine = 'CYCLES'; sc.cycles.samples = int(os.environ.get('SPP', 160)); sc.cycles.use_denoising = True; sc.cycles.max_bounces = 4
sc.render.resolution_x = W; sc.render.resolution_y = round(W * SZ / SX); sc.view_settings.view_transform = 'Raw'; sc.render.image_settings.file_format = 'OPEN_EXR'
def shot(tag):
    sc.render.filepath = f'/tmp/_ground_{tag}.exr'; bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(sc.render.filepath); a = np.empty(len(im.pixels), 'f'); im.pixels.foreach_get(a); os.remove(sc.render.filepath)
    return a.reshape(im.size[1], im.size[0], 4)[::-1, :, :3].mean(2)
A = shot('car')
for o in car: o.hide_render = True
sc.cycles.samples = 32; C = shot('empty')
r = np.clip(A / np.median(C), 0, 1)
# 邊緣淡出到 1，貼圖外圍看不到接縫
h, k = r.shape; X = np.abs(np.linspace(-1, 1, k)); Z = np.abs(np.linspace(-1, 1, h))[:, None]
f = np.clip((1 - np.maximum(X, Z)) / .18, 0, 1); f = f * f * (3 - 2 * f); r = 1 - (1 - r) * f
from PIL import Image
out = os.path.join(ROOT, 'public', 'env', f'ground_shadow{SUF}.webp')
Image.fromarray((r * 255).round().astype('uint8')).save(out, quality=88); print('GROUND', r.shape, 'min', r.min().round(3), 'edge', (1 - f).max(), os.path.getsize(out) // 1024, 'KB')
