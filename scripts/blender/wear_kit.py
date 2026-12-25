"""
貼圖試做（T1）：展 UV + Cycles 烘焙 → public/textures/wear/<零件 id>.<high|mid>.webp

一張圖塞三種資料（不是顏色，顏色仍由 App 的 M.* 材質決定）：

    R  自己擋自己的暗影（AO）     G  邊角磨亮的程度      B  灰塵 / 使用痕跡

                  ┌ 凸邊 → G 亮
          ┌───────┐
          │       └──────┐
          │   ▓ ← 凹角   │    → R 暗、B 亮（灰塵積在這裡）
          └──────────────┘

拆解模擬器的規則：**只烘零件自己擋自己的影子**。鄰居拆掉後影子不能留著，所以烘的時候場景裡只有這個零件；
零件之間的暗影交給 App 的即時 AO。

由 build_bay.py 與 mech_kit.py 的 export() 呼叫；low 不展 UV、不用貼圖。
"""
import bpy, os, math, numpy as np
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUT = os.environ.get('WEAR_OUT', os.path.join(ROOT, 'public', 'textures', 'wear'))
SIZE = {'high': 1024, 'mid': 512}
#            AO 距離、磨邊寬度（公尺）、痕跡種類
PARTS = {'eng.head.engine_cover': (.045, .0022, 'dust'), 'eng.head.valve_cover': (.050, .0022, 'dust'),
         'brk.f_rotor_r': (.030, .0014, 'disc'), 'brk.r_rotor_r': (.030, .0014, 'disc')}

def shader(kind, ao_d, edge_d):
    m = bpy.data.materials.new('wear_bake'); m.use_nodes = True; N, L = m.node_tree.nodes, m.node_tree.links; N.clear()
    def n(t, ins=None, **k):
        q = N.new('ShaderNode' + t)
        for a, v in k.items(): setattr(q, a, v)
        for a, v in (ins or {}).items():
            if hasattr(v, 'links'): L.new(v, q.inputs[a])
            else: q.inputs[a].default_value = v
        return q
    def f(op, a, b=0., c=0., clamp=False): return n('Math', {0: a, 1: b, 2: c}, operation=op, use_clamp=clamp).outputs[0]
    def ramp(x, a, b): return n('MapRange', {'Value': x, 'From Min': a, 'From Max': b}, interpolation_type='SMOOTHSTEP').outputs[0]
    pos = n('NewGeometry'); P = pos.outputs['Position']; noise = lambda s, d=3.: n('TexNoise', {'Vector': P, 'Scale': s, 'Detail': d}).outputs[0]
    ao = n('AmbientOcclusion', {'Distance': ao_d}, samples=16).outputs['AO']
    # 凸邊：把邊角「磨圓」後的法線和原本的差多少（Bevel 節點）；凹角也會差，所以再乘上「旁邊沒有東西擋」
    # （不要用反向 AO 找凸邊：薄壁零件的整片側面都會被當成邊）
    bend = f('SUBTRACT', 1., n('VectorMath', {0: n('Bevel', {'Radius': edge_d}, samples=8).outputs[0], 1: pos.outputs['Normal']}, operation='DOT_PRODUCT').outputs['Value'])
    free = ramp(n('AmbientOcclusion', {'Distance': edge_d * 2}, samples=8).outputs['AO'], .80, .97)
    edge = f('MULTIPLY', f('MULTIPLY', ramp(bend, .015, .12), free), ramp(noise(70.), .34, .58))
    x = n('SeparateXYZ', {0: P}).outputs
    if kind == 'dust':
        up = n('SeparateXYZ', {0: pos.outputs['Normal']}).outputs[2]
        cav = f('SUBTRACT', 1., ramp(ao, .35, .95)); film = f('MULTIPLY', ramp(noise(9., 4.), .30, .80), .30)
        mark = f('MULTIPLY', f('ADD', f('MULTIPLY', cav, .75), film, clamp=True), ramp(up, -.1, .6))
    else:   # 碟盤：來令片磨出的同心細紋（車軸 = Blender 的 Y）；磨擦面以外是薄薄的浮鏽
        r = f('SQRT', f('ADD', f('MULTIPLY', x[0], x[0]), f('MULTIPLY', x[2], x[2])))
        v = n('CombineXYZ', {0: f('MULTIPLY', r, 1000.)}).outputs[0]
        ring = f('ADD', f('MULTIPLY', n('TexNoise', {'Vector': v, 'Scale': .9, 'Detail': 2.}).outputs[0], .65), f('MULTIPLY', n('TexNoise', {'Vector': v, 'Scale': .16, 'Detail': 1.}).outputs[0], .35))
        mark = ramp(ring, .34, .66)
    rgb = n('CombineColor', {0: ao, 1: edge, 2: mark}).outputs[0]
    L.new(n('Emission', {0: rgb}).outputs[0], n('OutputMaterial').inputs[0]); return m

def bake(pid, objs, detail):
    """objs：同一個零件的 mesh 物件（已減掉原點）。展一份共用的 UV；回傳後 objs 帶著 UV，貼圖已存檔"""
    if pid not in PARTS or detail not in SIZE: return
    ao_d, edge_d, kind = PARTS[pid]; S = SIZE[detail]; sc = bpy.context.scene; vl = bpy.context.view_layer
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        while o.data.uv_layers: o.data.uv_layers.remove(o.data.uv_layers[0])
        o.data.uv_layers.new(name='UVMap'); o.select_set(True)
    vl.objects.active = objs[0]; bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(70), island_margin=2.5 / S, area_weight=.6, correct_aspect=False)
    bpy.ops.uv.pack_islands(shape_method='CONCAVE', margin_method='FRACTION', margin=2.5 / S, rotate=True)
    bpy.ops.object.mode_set(mode='OBJECT')
    if os.environ.get('CAR', 'f30') != 'f30' and 'WEAR_OUT' not in os.environ: return   # 兩台車的這些零件一模一樣，UV 也一樣：共用 F30 烘的那一份
    # 合成一個暫時的物件來烘：各材質的 mesh 共用一張圖，分開烘的話邊緣會互相蓋掉
    bpy.ops.object.select_all(action='DESELECT'); tmp = []
    for o in objs:
        c = bpy.data.objects.new('wear', o.data.copy()); sc.collection.objects.link(c); c.select_set(True); tmp.append(c)
    vl.objects.active = tmp[0]
    if len(tmp) > 1: bpy.ops.object.join()
    t = vl.objects.active; k = len(t.data.vertices); co, no = np.empty(k * 3, 'f'), np.empty(k * 3, 'f')
    # 薄殼的內外兩層在側面剛好疊在一起，AO 的光線一出發就撞到另一層（變成黑斑）：烘的時候各自往外推 0.3 mm
    t.data.vertices.foreach_get('co', co); t.data.vertex_normals.foreach_get('vector', no); t.data.vertices.foreach_set('co', co + no * .0003); t.data.update()
    hid = [(o, o.hide_render) for o in sc.objects if o is not t]
    for o, _ in hid: o.hide_render = True
    m = shader(kind, ao_d, edge_d); t.data.materials.clear(); t.data.materials.append(m)
    for p in t.data.polygons: p.material_index = 0
    im = bpy.data.images.new('wear', S, S, alpha=False, float_buffer=False); im.colorspace_settings.name = 'Non-Color'
    q = m.node_tree.nodes.new('ShaderNodeTexImage'); q.image = im; m.node_tree.nodes.active = q
    sc.render.engine = 'CYCLES'; sc.cycles.samples = int(os.environ.get('SPP', 24)); sc.cycles.use_denoising = False
    sc.render.bake.margin = 6; sc.render.bake.use_selected_to_active = False
    bpy.ops.object.bake(type='EMIT')
    from PIL import Image
    a = np.empty(S * S * 4, 'f'); im.pixels.foreach_get(a); a = (a.reshape(S, S, 4)[::-1, :, :3].clip(0, 1) * 255 + .5).astype('u1')
    os.makedirs(OUT, exist_ok=True); fn = os.path.join(OUT, f'{pid.removesuffix("_r") if pid.startswith("brk.") else pid}.{detail}')
    Image.fromarray(a).save(fn + '.webp', quality=82, method=6)
    bpy.data.objects.remove(t); bpy.data.images.remove(im); bpy.data.materials.remove(m)
    for o, h in hid: o.hide_render = h
    print(f'WEAR {pid} {detail}: {S}px, {os.path.getsize(fn + ".webp") // 1024} KB, 用掉 {(a.sum(2) > 0).mean():.0%}', flush=True)
