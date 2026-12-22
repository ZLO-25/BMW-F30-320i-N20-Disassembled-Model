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

def smooth(me, l, n=3):
    """和法線相近的鄰點平均，去掉取樣雜訊"""
    e = np.empty(len(me.edges) * 2, 'i'); me.edges.foreach_get('vertices', e); e = e.reshape(-1, 2); N = normals(me); e = e[(N[e[:, 0]] * N[e[:, 1]]).sum(1) > .94]
    for _ in range(n):
        s = l * 2; c = np.full(len(l), 2.)
        for a, b in ((0, 1), (1, 0)): np.add.at(s, e[:, a], l[e[:, b]]); np.add.at(c, e[:, a], 1)
        l = s / c
    return l

def light(B, spp=192):
    sc = B.sc; world(sc); keep = [o for m in B.items.values() for q in m.values() for o in q]; paint = [o for m in B.items.values() for o in m.get('paint_body', [])]
    # 空曠處：一顆球，每個方向收到多少光
    for o in keep: o.hide_render = True
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5, radius=1, location=(0, 0, 50)); s = bpy.context.object; bpy.ops.object.shade_smooth(); s.data.materials.append(diffuse('ball', .5))
    e = bake(sc, [s], 1024)[0]; d = np.array([v.normal[:] for v in s.data.vertices]); T = cKDTree(d); bpy.data.objects.remove(s)
    for o in keep: o.hide_render = False
    # 地面、輪胎、底盤
    tmp = []; bpy.ops.mesh.primitive_plane_add(size=60); tmp.append(bpy.context.object); tmp[0].data.materials.append(diffuse('floor', FLOOR)); dk = diffuse('under', .03)
    for x, z in ((1.5, .77), (1.5, -.77), (-1.31, .79), (-1.31, -.79)): bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=.330, depth=.215, location=(x, -z, .330), rotation=(math.pi / 2, 0, 0)); tmp.append(bpy.context.object)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(.1, 0, .21)); tmp.append(bpy.context.object); tmp[-1].scale = (3.9, 1.25, .08)
    for o in tmp[1:]: o.data.materials.append(dk)
    # 合成一個物件一次烤完：分開烤的話每個物件都要重建一次場景
    V, N, F, k = [], [], [], 0
    for o in paint:
        n = len(o.data.vertices); v = np.empty(n * 3, 'f'); o.data.vertices.foreach_get('co', v); o.data.calc_loop_triangles(); t = np.empty(len(o.data.loop_triangles) * 3, 'i'); o.data.loop_triangles.foreach_get('vertices', t)
        V.append(v.reshape(-1, 3)); N.append(normals(o.data)); F.append(t.reshape(-1, 3) + k); k += n
    me = bpy.data.meshes.new('all'); me.from_pydata(np.vstack(V) + np.vstack(N) * LIFT, [], np.vstack(F).tolist()); me.normals_split_custom_set_from_vertices(np.vstack(N).tolist()); me.materials.append(paint[0].data.materials[0])
    one = bpy.data.objects.new('all', me); sc.collection.objects.link(one); one.visible_diffuse = one.visible_glossy = one.visible_shadow = one.visible_transmission = False; L = bake(sc, [one], spp)[0]; L = np.split(L, np.cumsum([len(v) for v in V])[:-1]); tmp.append(one); q = []
    for o in paint: o.data.color_attributes.new('Light', 'FLOAT_COLOR', 'POINT'); o.data.color_attributes.active_color = o.data.color_attributes['Light']
    for o, l in zip(paint, L):
        l = smooth(o.data, l)
        g, i = T.query(normals(o.data), k=4); w = 1 / (g + 1e-4); r = l / ((e[i] * w).sum(1) / w.sum(1)); q.append(r); r = np.clip(r / GAIN, .01, 1.)
        o.data.color_attributes['Light'].data.foreach_set('color', np.stack([r, r, r, np.ones_like(r)], 1).astype('f').ravel()); o.data.update()
    for o in tmp: bpy.data.objects.remove(o)
    q = np.concatenate(q); print('LIGHT', len(q), 'verts', np.percentile(q, [1, 10, 50, 90, 99]).round(2))
