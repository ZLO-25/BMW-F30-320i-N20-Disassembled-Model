"""
車漆的光（Blender Cycles 烘焙）→ 寫進車身 GLB 的頂點顏色

網頁的環境光只看「表面朝哪個方向」，不知道旁邊有什麼東西擋住；白車的明暗幾乎全靠這個，
所以沒有這一步，門板下緣、後視鏡下方、輪拱邊、保桿凹槽都一樣白，看起來像塑膠模型。

    頂點顏色 = 這一點真正收到的光（有車身、輪胎、地面遮擋與反彈）
               ÷ 同一個方向在空曠處收到的光（= 網頁環境光算出來的值）

由 build_body.py 匯出前呼叫；光源是 public/env/warehouse.exr（和網頁同一張）。換了光之後車身要重跑。
"""
import bpy, math, os
import numpy as np
from scipy.spatial import cKDTree

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
GAIN = 1.5                        # 存檔時除以這個數（顏色只能存 0–1；地面反彈會讓下緣比空曠處還亮）；src/scene/procedural/registry.ts 的 LIGHT_GAIN 要一樣
LIFT = .007                       # 從表面往外 7 mm 取樣：不然貼著縫的頂點會是黑的，黑色沿著長三角形拖到鈑金中間
FLOOR = .20                       # 地面反射率，和 bake_ground_shadow.py 一樣

def world(sc, turn=0.):
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; n = w.node_tree.nodes
    e = n.new('ShaderNodeTexEnvironment'); e.image = bpy.data.images.load(os.path.join(ROOT, 'public', 'env', 'warehouse.exr')); w.node_tree.links.new(e.outputs[0], n['Background'].inputs[0])
    mp = n.new('ShaderNodeMapping'); tc = n.new('ShaderNodeTexCoord'); mp.inputs['Rotation'].default_value = (0, 0, math.pi - turn)      # three.js 與 Blender 差半圈
    w.node_tree.links.new(tc.outputs['Generated'], mp.inputs[0]); w.node_tree.links.new(mp.outputs[0], e.inputs[0])
def diffuse(name, c):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (c, c, c, 1); b.inputs['Roughness'].default_value = 1; b.inputs['Specular IOR Level'].default_value = 0; return m
def bake(sc, obs, spp):
    sc.render.engine = 'CYCLES'; sc.cycles.samples = spp; sc.cycles.max_bounces = 3; sc.cycles.diffuse_bounces = 3; sc.cycles.use_denoising = False
    k = sc.render.bake; k.target = 'VERTEX_COLORS'; k.use_pass_direct = k.use_pass_indirect = True; k.use_pass_color = False; k.margin = 0
    bpy.ops.object.select_all(action='DESELECT'); out = []
    for o in obs:
        a = o.data.color_attributes.new('Light', 'FLOAT_COLOR', 'POINT'); o.data.color_attributes.active_color = a; o.data.color_attributes.render_color_index = 0; o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]; bpy.ops.object.bake(type='DIFFUSE')
    for o in obs:
        a = np.empty(len(o.data.vertices) * 4, 'f'); o.data.color_attributes['Light'].data.foreach_get('color', a); out.append(a.reshape(-1, 4)[:, :3].mean(1))
    return out
def normals(me):
    """每個頂點的法線（用面角的自訂法線平均）"""
    n = np.empty(len(me.loops) * 3, 'f'); me.corner_normals.foreach_get('vector', n); v = np.empty(len(me.loops), 'i'); me.loops.foreach_get('vertex_index', v); N = np.zeros((len(me.vertices), 3))
    for k in range(3): np.add.at(N[:, k], v, n.reshape(-1, 3)[:, k])
    return N / (np.linalg.norm(N, axis=1)[:, None] + 1e-9)

SAMPLES = None                    # 高、中、低三種模型共用同一組取樣點，只算一次

def light(B, n=60000, spp=160):
    """在烤漆表面均勻撒 n 個點算光，再用附近的點平均出每個頂點的值。
    （直接算頂點會出現黑白條紋：頂點都擠在板縫和圓角，那裡的明暗會沿著長三角形拖到鈑金中間）"""
    global SAMPLES
    paint = [o for m in B.items.values() for o in m.get('paint_body', [])]
    if SAMPLES is None: SAMPLES = sample(B, paint, n, spp)
    P, N, R = SAMPLES; T = cKDTree(P); q = []
    for o in paint:
        me = o.data; v = np.empty(len(me.vertices) * 3, 'f'); me.vertices.foreach_get('co', v); v = v.reshape(-1, 3); nv = normals(me); d, i = T.query(v, k=24)
        w = np.exp(-(d / .022) ** 2) * np.clip((nv[:, None] * N[i]).sum(2), .02, 1) ** 4 + 1e-12; r = (R[i] * w).sum(1) / w.sum(1); q.append(r); r = np.clip(r / GAIN, .01, 1.)
        a = me.color_attributes.new('Light', 'FLOAT_COLOR', 'POINT'); me.color_attributes.active_color = a; a.data.foreach_set('color', np.stack([r, r, r, np.ones_like(r)], 1).astype('f').ravel()); me.update()
    q = np.concatenate(q); print('LIGHT', len(q), 'verts', np.percentile(q, [1, 10, 50, 90, 99]).round(2))

def sample(B, paint, n, spp):
    sc = B.sc; world(sc); keep = [o for m in B.items.values() for q in m.values() for o in q]
    # 空曠處：一顆球，每個方向收到多少光
    for o in keep: o.hide_render = True
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5, radius=1, location=(0, 0, 50)); s = bpy.context.object; bpy.ops.object.shade_smooth(); s.data.materials.append(diffuse('ball', .5))
    e = bake(sc, [s], 1024)[0]; T = cKDTree(np.array([v.normal[:] for v in s.data.vertices])); bpy.data.objects.remove(s)
    for o in keep: o.hide_render = False
    # 地面、輪胎、底盤
    tmp = []; bpy.ops.mesh.primitive_plane_add(size=60); tmp.append(bpy.context.object); tmp[0].data.materials.append(diffuse('floor', FLOOR)); dk = diffuse('under', .03)
    for x, z in ((1.5, .77), (1.5, -.77), (-1.31, .79), (-1.31, -.79)): bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=.330, depth=.215, location=(x, -z, .330), rotation=(math.pi / 2, 0, 0)); tmp.append(bpy.context.object)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(.1, 0, .21)); tmp.append(bpy.context.object); tmp[-1].scale = (3.9, 1.25, .08)
    for o in tmp[1:]: o.data.materials.append(dk)
    # 依面積均勻撒點
    A, U = [], []
    for o in paint:
        me = o.data; me.calc_loop_triangles(); v = np.empty(len(me.vertices) * 3, 'f'); me.vertices.foreach_get('co', v); v = v.reshape(-1, 3); t = np.empty(len(me.loop_triangles) * 3, 'i'); me.loop_triangles.foreach_get('vertices', t); t = t.reshape(-1, 3); A.append(v[t]); U.append(normals(me)[t])
    A, U = np.vstack(A), np.vstack(U); ar = np.linalg.norm(np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0]), axis=1); g = np.random.default_rng(3); k = g.choice(len(ar), n, p=ar / ar.sum()); b = g.dirichlet([1, 1, 1], n)[..., None]
    P = (A[k] * b).sum(1); N = (U[k] * b).sum(1); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-9
    # 每個點放一片 1 mm 的小三角形，從表面往外抬一點，不會擋光
    t = np.cross(N, np.where(np.abs(N[:, 2:]) > .9, [[1., 0, 0]], [[0, 0, 1.]])); t /= np.linalg.norm(t, axis=1)[:, None]; b = np.cross(N, t); c = P + N * LIFT; V = np.stack([c + t * .001, c - t * .0005 + b * .0009, c - t * .0005 - b * .0009], 1).reshape(-1, 3)
    me = bpy.data.meshes.new('pts'); me.from_pydata(V, [], np.arange(3 * n).reshape(-1, 3).tolist()); me.materials.append(diffuse('pts', .8)); one = bpy.data.objects.new('pts', me); sc.collection.objects.link(one); tmp.append(one)
    one.visible_diffuse = one.visible_glossy = one.visible_shadow = one.visible_transmission = False
    L = bake(sc, [one], spp)[0].reshape(-1, 3).mean(1); g, i = T.query(N, k=4); w = 1 / (g + 1e-4)
    for o in tmp: bpy.data.objects.remove(o)
    return P, N, np.clip(L / ((e[i] * w).sum(1) / w.sum(1)), 0, 2.5)
