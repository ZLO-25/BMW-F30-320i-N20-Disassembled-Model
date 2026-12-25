"""
引擎室零件（Blender 建模）→ public/models/bay.<high|mid|low>.glb

用法（不用安裝 Blender 程式，pip 的 bpy 就可以）：
    pip install bpy numpy          # Python 3.13，bpy 5.x
    python scripts/blender/build_bay.py [high mid low]
    npm run models:pack            # 壓縮（meshopt，約剩 1/4）；重跑 build 之後一定要再壓一次

座標：程式裡全部用「整車座標」寫（x 車頭、y 上、z 右側，公尺），匯出時才減掉零件自己的原點
（原點 = data/parts/*.json 裡 position 沿 parent 加總），所以搬動零件只要改 JSON，再重跑這支。

外形依據：ZL 實車引擎室俯視照（sources.json: zl_owner_photos_2026）。先用避震塔、水箱上支架、
擋風玻璃下緣反推拍照位置，再把照片上的輪廓投影到對應高度的平面。誤差約 2–4 公分；
引擎飾蓋另外照比例縮小，讓它落在模擬器的引擎上（引擎本身的位置沒有動）。
不放商標：徽章座與長條只留形狀。
"""
import bpy, bmesh, json, math, sys, os, glob
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUT = os.path.join(ROOT, 'public', 'models')

# ───────────────────────── 原點：從資料讀 ─────────────────────────
PARTS = {}
for f in glob.glob(os.path.join(ROOT, 'data', 'parts', '*.json')):
    for p in json.load(open(f, encoding='utf-8')):
        PARTS[p['id']] = p
def origin(pid):
    o = np.zeros(3)
    while pid:
        p = PARTS[pid]; o += [p['position'][k] for k in 'xyz']; pid = p['parent']
    return o

# ───────────────────────── 2D 工具（x, z 平面） ─────────────────────────
def smooth(P, r=.02, n=6):
    """多邊形角落倒圓"""
    P = np.asarray(P, float); out = []; N = len(P)
    for i in range(N):
        a, b, c = P[i - 1], P[i], P[(i + 1) % N]
        la, lc = np.linalg.norm(a - b), np.linalg.norm(c - b); t = min(r, la * .45, lc * .45)
        p, q = b + (a - b) / la * t, b + (c - b) / lc * t
        out += [(1 - s) ** 2 * p + 2 * s * (1 - s) * b + s * s * q for s in np.linspace(0, 1, n + 1)]
    return np.array(out)
def sdf(P, X, Z):
    """到多邊形邊界的距離，內部為正"""
    P = np.asarray(P, float); d = np.full(X.shape, 1e9); ins = np.zeros(X.shape, bool)
    for i in range(len(P)):
        a, b = P[i - 1], P[i]; e = b - a; L = e @ e
        if L < 1e-14: continue
        t = np.clip(((X - a[0]) * e[0] + (Z - a[1]) * e[1]) / L, 0, 1)
        d = np.minimum(d, np.hypot(X - a[0] - t * e[0], Z - a[1] - t * e[1]))
        with np.errstate(all='ignore'):
            ins ^= ((a[1] > Z) != (b[1] > Z)) & (X < (b[0] - a[0]) * (Z - a[1]) / (b[1] - a[1]) + a[0])
    return np.where(ins, d, -d)
def seg(a, b, X, Z):
    a = np.array(a, float); e = np.array(b, float) - a
    t = np.clip(((X - a[0]) * e[0] + (Z - a[1]) * e[1]) / (e @ e), 0, 1)
    return np.hypot(X - a[0] - t * e[0], Z - a[1] - t * e[1]), t
def poly(P, X, Z):
    """到折線的距離"""
    return np.min([seg(P[i], P[i + 1], X, Z)[0] for i in range(len(P) - 1)], axis=0)
def rnd(d, r):
    u = np.clip(d / r, 0, 1); return np.sqrt(np.clip(1 - (1 - u) ** 2, 0, 1))
def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def bump(d, w):
    return np.exp(-(d / w) ** 2)

# ───────────────────────── 材質（名字對應 materialMatch.ts 的 M.* 預設） ─────────────────────────
MATS = {
    'plastic_black': ((.011, .011, .013), .6, 0), 'gloss_plastic': ((.008, .008, .009), .3, 0), 'rubber': ((.006, .006, .007), .9, 0),
    'steel': ((.4, .43, .46), .32, 1), 'cast_alu': ((.45, .46, .48), .5, 1), 'machined': ((.6, .62, .65), .3, 1),
    'dark': ((.004, .004, .004), .9, 0), 'paint_inner': ((.5, .5, .48), .5, 0), 'filter': ((.8, .72, .43), .95, 0),
    'red_cap': ((.34, .008, .010), .42, 0), 'label_yellow': ((.85, .55, .01), .5, 0),
    'tank_shell': ((.80, .72, .52), .42, 0), 'coolant_fluid': ((.03, .38, .46), .15, 0),
}
ALPHA = {'tank_shell': .8}

# ───────────────────────── 對齊新車身（B2） ─────────────────────────
# B1 的零件是照舊車殼（引擎蓋比較高、擋風玻璃下緣比較後面）寫的座標。B2 的車身由照片重算後，引擎蓋中央低 6–8 公分、
# 兩側低 13 公分，玻璃下緣中央往前 24 公分。這裡把零件整批對過去：
#     舊引擎蓋 ───────►  往下壓（y 0.62 以上照比例）
#     舊玻璃下緣 ─────►  往前移（離水箱越遠移越多）
#     舊葉子板內緣 ───►  往中間收
WARP = {'body.inner_structure', 'body.radiator_support', 'body.bay_seal', 'body.cowl_panel', 'elec.engine_harness', 'eng.intake.airbox', 'eng.cooling.expansion_tank'}
def warp(V):
    """V：(n, 3) 整車座標 → 對齊新車身後的座標"""
    import body_surface as S
    x, y, z = V.T; a = np.abs(z)
    glass = np.interp(a, *np.array(S.WSB)[:, [2, 0]].T) if S.CAR != 'f30' else np.interp(a, [0, .15, .30, .44, .56, .68, .72], [1.045, 1.04, 1.0, .93, .86, .775, .772])
    nx = x + np.maximum(glass - .805, 0) * np.clip((1.70 - x) / .90, 0, 1)
    edge = np.interp(nx, S.hb[::-1, 0], S.hb[::-1, 2]) - .012
    old = np.interp(x, [.8, 1.7, 1.9, 2.0, 2.1], [.862, .858, .845, .80, .74])
    k = np.minimum(edge / old, 1); nz = z * (1 - (1 - k) * ss(.30, .72, a))
    ceil0 = np.interp(x, [.8, .95, 1.1, 1.3, 1.5, 1.7, 1.9, 2.0, 2.1], [1.091, 1.065, 1.044, 1.021, .996, .967, .928, .898, .860]) - .050 * np.minimum(a / .85, 1) ** 3
    ceil1 = S.HOOD(np.clip(nx, .87, 2.12), np.minimum(np.abs(nz), np.interp(np.clip(nx, .87, 2.12), S.hb[::-1, 0], S.hb[::-1, 2]) - .004))
    r = np.minimum((ceil1 - .024 - .62) / (ceil0 - .010 - .62), 1)
    return np.stack([nx, np.where(y > .62, .62 + (y - .62) * r, y), nz], 1)

def wear(B):
    """匯出前：試做貼圖的零件展 UV + 烘焙（wear_kit.py），其他零件不帶 UV（省檔案）"""
    import wear_kit
    for me in bpy.data.meshes:
        while me.uv_layers: me.uv_layers.remove(me.uv_layers[0])
    for pid in B.items:
        if pid in wear_kit.PARTS: wear_kit.bake(pid, [o for o in bpy.data.objects if o.type == 'MESH' and o.parent and o.parent.name == pid], B.d)

class Build:
    def __init__(self, detail):
        self.d = detail; self.items = {}
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.sc = bpy.context.scene; self.m = {}
    def lod(self, hi, mid, lo): return {'high': hi, 'mid': mid, 'low': lo}[self.d]
    def mat(self, n):
        if n not in self.m:
            c, r, me = MATS[n]; m = bpy.data.materials.new(n); m.use_nodes = True
            b = m.node_tree.nodes['Principled BSDF']
            b.inputs['Base Color'].default_value = (*c, 1); b.inputs['Roughness'].default_value = r; b.inputs['Metallic'].default_value = me
            if n in ALPHA: b.inputs['Alpha'].default_value = ALPHA[n]; m.surface_render_method = 'BLENDED'
            self.m[n] = m
        return self.m[n]
    def add(self, pid, me, mat, angle=35, normals=False):
        """把 mesh（Blender 座標 x, −z, y）登記到零件"""
        o = bpy.data.objects.new('t', me); self.sc.collection.objects.link(o)
        me.materials.clear(); me.materials.append(self.mat(mat))
        if not normals:
            me.shade_smooth(); me.set_sharp_from_angle(angle=math.radians(angle))
        self.items.setdefault(pid, {}).setdefault(mat, []).append(o); return o
    def bm(self, fn):
        b = bmesh.new(); fn(b); me = bpy.data.meshes.new('m'); b.to_mesh(me); b.free(); return me

    # ── 高度場：外形輪廓 + 高度函式（塑膠射出件、沖壓鈑金都適合這樣做） ──
    def field(self, pid, mat, P, fn, tris, h=.0016, skirt=.02, r=.006, wall=.004, under=True):
        P = np.asarray(P, float); (x0, z0), (x1, z1) = P.min(0) - 2 * h, P.max(0) + 2 * h
        X, Z = np.meshgrid(np.arange(x0, x1, h), np.arange(z0, z1, h), indexing='ij')
        d = sdf(P, X, Z); gx, gz = np.gradient(d, h)
        out = d < 0; X2 = np.where(out, X - d * gx, X); Z2 = np.where(out, Z - d * gz, Z); D = np.maximum(d, 0)   # 邊界頂點吸到輪廓線上，邊緣才平順
        Y = fn(X2, Z2, D) - r * (1 - rnd(D - wall, r)) - skirt * (1 - np.clip(D / wall, 0, 1))
        inn = d > 0; cell = (inn[:-1, :-1] | inn[1:, :-1] | inn[1:, 1:] | inn[:-1, 1:])
        idx = np.arange(X.size).reshape(X.shape)
        q = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1)[cell]
        used = np.unique(q); mp = -np.ones(X.size, int); mp[used] = np.arange(len(used))
        V = np.stack([X2.ravel(), -Z2.ravel(), Y.ravel()], 1)[used]
        me = bpy.data.meshes.new('f'); me.from_pydata(V.tolist(), [], mp[q].tolist()); me.shade_smooth()
        hi = bpy.data.objects.new('hi', me); self.sc.collection.objects.link(hi)
        t = self.lod(*tris) if isinstance(tris, tuple) else int(tris * self.lod(1, .3, .09))
        lo = hi.copy(); lo.data = me.copy(); self.sc.collection.objects.link(lo)
        bpy.context.view_layer.objects.active = lo; bpy.ops.object.select_all(action='DESELECT'); lo.select_set(True)
        k = lo.modifiers.new('d', 'DECIMATE'); k.ratio = min(1, t / (len(me.polygons) * 2)); bpy.ops.object.modifier_apply(modifier='d')
        b = bmesh.new(); b.from_mesh(lo.data)   # 清掉減面留下的細長碎三角形：著色器的凹凸會在上面算出白點
        bmesh.ops.dissolve_degenerate(b, dist=h * .6, edges=b.edges[:]); bmesh.ops.triangulate(b, faces=b.faces[:]); b.to_mesh(lo.data); b.free()
        k = lo.modifiers.new('n', 'DATA_TRANSFER'); k.object = hi; k.use_loop_data = True; k.data_types_loops = {'CUSTOM_NORMAL'}
        k.loop_mapping = 'POLYINTERP_NEAREST'; bpy.ops.object.modifier_apply(modifier='n')
        data = lo.data; bpy.data.objects.remove(lo); bpy.data.objects.remove(hi)
        if under:   # 內側：拆下來翻面看不會破洞
            u = data.copy(); b = bmesh.new(); b.from_mesh(u)
            bmesh.ops.reverse_faces(b, faces=b.faces[:])
            for v in b.verts: v.co.z -= .004
            b.to_mesh(u); b.free()
            ob = self.add(pid, u, mat, 60)
            k = ob.modifiers.new('d', 'DECIMATE'); k.ratio = .18
        self.add(pid, data, mat, normals=True)

    def contour(self, pid, mat, P, fn, rings, lines, step, skirt=.02, r=.006, wall=.004, dome=()):
        """和 field 一樣是高度圖，但網格沿著折線排：rings = [(距離函式, [等距值…])]、lines = [折線…]。
        折線上一定有整排頂點，法線直接由高度函式算，所以邊緣不會像「先鋪方格再減面」那樣起皺。"""
        from mathutils.geometry import delaunay_2d_cdt
        from skimage.measure import approximate_polygon, find_contours
        P = np.asarray(P, float); h = .0006; tol = self.lod(.00010, .00022, .0007); far = self.lod(.010, .016, .05)
        full = lambda X, Z, D: fn(X, Z, D) - r * (1 - rnd(D - wall, r)) - skirt * (1 - np.clip(D / wall, 0, 1))
        (x0, z0), (x1, z1) = P.min(0) - .004, P.max(0) + .004
        X, Z = np.meshgrid(np.arange(x0, x1, h), np.arange(z0, z1, h), indexing='ij'); d0 = sdf(P, X, Z)
        V, E = [], []
        def put(q, closed):
            q = np.asarray(q, float); a = approximate_polygon(q, tol)                  # 直的地方點少、轉彎處點多
            seq = [a[0]]
            for u, v in zip(a[:-1], a[1:]):
                n = max(1, math.ceil(np.linalg.norm(v - u) / far)); seq += [u + (v - u) * k / n for k in range(1, n + 1)]
            if closed: seq = seq[:-1]
            k = len(V); V.extend(seq); E.extend((k + i, k + i + 1) for i in range(len(seq) - 1))
            if closed: E.append((k + len(seq) - 1, k))
        rim = self.lod([.003, wall - .0002, wall + r * .05, wall + r * .18, wall + r * .42, wall + r * .72, wall + r * 1.02], [wall - .0002, wall + r * .10, wall + r * .45, wall + r * 1.02], [wall, wall + r * .7])
        for f, lv in [(lambda X, Z: d0, [.00005] + rim)] + rings:
            F = f(X, Z)
            for c in lv:
                for q in find_contours(F, c):
                    q = np.array([x0, z0]) + q * h; put(q, bool(np.allclose(q[0], q[-1])))
        for c in dome:                                                                 # 緩坡上的等高線：碰到折線附近就斷開，不然交叉處會起皺
            for q in find_contours(d0, c):
                q = np.array([x0, z0]) + q * h; g1 = rings[0][0](q[:, :1], q[:, 1:])[:, 0]; ok = (g1 < min(rings[0][1]) - .003) | (g1 > max(rings[0][1]) + .003)
                for s in np.split(np.arange(len(q)), np.flatnonzero(np.diff(ok.astype(int))) + 1):
                    if ok[s[0]] and len(s) > 8: put(q[s], False)
        for q in lines: put(q, False)
        K = np.array(V); g = step; gx, gz = np.meshgrid(np.arange(x0, x1, g), np.arange(z0, z1, g * .866), indexing='ij')
        G = np.stack([(gx + (np.arange(gx.shape[1]) % 2) * g / 2).ravel(), gz.ravel()], 1); from scipy.spatial import cKDTree
        G = G[(cKDTree(K).query(G)[0] > g * .5) & (sdf(P, G[:, :1], G[:, 1:])[:, 0] > wall + r)]
        v, _, t, *_ = delaunay_2d_cdt([Vector(p) for p in np.concatenate([K, G]).tolist()], E, [], 0, 1e-5)
        v = np.array([tuple(p) for p in v]); t = np.array(t); m = v[t].mean(1); t = t[sdf(P, m[:, :1], m[:, 1:])[:, 0] > 0]
        used = np.unique(t); mp = -np.ones(len(v), int); mp[used] = np.arange(len(used)); v = v[used]; t = mp[t]
        def Y(q): return full(q[:, :1], q[:, 1:], np.maximum(sdf(P, q[:, :1], q[:, 1:]), 0))[:, 0]
        e = .0003; dn = lambda k: (Y(v + e * np.eye(2)[k]) - Y(v - e * np.eye(2)[k])) / (2 * e)
        N = np.stack([-dn(0), dn(1), np.ones(len(v))], 1); N /= np.linalg.norm(N, axis=1, keepdims=True)
        co = np.stack([v[:, 0], -v[:, 1], Y(v)], 1); a, b, c = (co[t[:, k]] for k in range(3))
        flip = np.cross(b - a, c - a)[:, 2] < 0; t[flip] = t[flip][:, ::-1]
        me = bpy.data.meshes.new('c'); me.from_pydata(co.tolist(), [], t.tolist()); me.shade_smooth(); me.normals_split_custom_set_from_vertices(N.tolist())
        u = me.copy(); b = bmesh.new(); b.from_mesh(u); bmesh.ops.reverse_faces(b, faces=b.faces[:])   # 內側：拆下來翻面看不會破洞
        for w in b.verts: w.co.z -= .004
        b.to_mesh(u); b.free(); k = self.add(pid, u, mat, 60).modifiers.new('d', 'DECIMATE'); k.ratio = .18
        self.add(pid, me, mat, normals=True); print('contour', pid, self.d, len(t))

    # ── 基本件 ──
    def tf(self, me, at, rot=(0, 0, 0)):
        """rot：繞整車 x, y, z 軸的角度（度）"""
        from mathutils import Euler, Matrix
        # 整車 (x, y, z) → Blender (x, −z, y)；繞 y → 繞 Blender z，繞 z → 繞 Blender −y
        R = Matrix.Rotation(math.radians(rot[1]), 4, 'Z') @ Matrix.Rotation(-math.radians(rot[2]), 4, 'Y') @ Matrix.Rotation(math.radians(rot[0]), 4, 'X')
        me.transform(Matrix.Translation((at[0], -at[2], at[1])) @ R); return me
    def cyl(self, pid, mat, at, r, h, r2=None, bev=.002, rot=(0, 0, 0), n=None):
        n = n or self.lod(40, 20, 10); r2 = r if r2 is None else r2; b = min(bev, h * .4) if self.d != 'low' else 0
        pts = [(0, -h / 2), (r - b, -h / 2), (r, -h / 2 + b), (r2, h / 2 - b), (r2 - b, h / 2), (0, h / 2)]
        return self.lathe(pid, mat, at, pts, rot, n)
    def lathe(self, pid, mat, at, pts, rot=(0, 0, 0), n=None):
        n = n or self.lod(40, 20, 10); V = []; F = []; ring = []
        for (r, y) in pts:
            if r < 1e-6: ring.append([len(V)]); V.append((0, 0, y))
            else: ring.append(list(range(len(V), len(V) + n))); V += [(r * math.cos(a), r * math.sin(a), y) for a in np.linspace(0, 2 * math.pi, n, endpoint=False)]
        for A, B in zip(ring, ring[1:]):
            for i in range(n):
                j = (i + 1) % n
                f = [A[i % len(A)], A[j % len(A)], B[j % len(B)], B[i % len(B)]]; f = list(dict.fromkeys(f))
                if len(f) > 2: F.append(f)
        me = bpy.data.meshes.new('l'); me.from_pydata(V, [], F); return self.add(pid, self.tf(me, at, rot), mat)
    def box(self, pid, mat, at, size, bev=.003, rot=(0, 0, 0), taper=1.0):
        def f(b):
            bmesh.ops.create_cube(b, size=1)
            for v in b.verts:
                k = taper if v.co.z > 0 else 1; v.co = Vector((v.co.x * size[0] * k, v.co.y * size[2] * k, v.co.z * size[1]))
            s = self.lod(3 if min(size) > .02 else 1, 1, 0)
            if s and bev: bmesh.ops.bevel(b, geom=b.edges[:], offset=min(bev, min(size) * .45), segments=s, profile=.5, affect='EDGES')
        return self.add(pid, self.tf(self.bm(f), at, rot), mat, 50)
    def prism(self, pid, mat, P, y0, y1, bev=.004):
        P = np.asarray(P, float)
        def f(b):
            v = [b.verts.new((x, -z, y0)) for x, z in P]; face = b.faces.new(v); face.normal_update()
            r = bmesh.ops.extrude_face_region(b, geom=[face]); top = [e for e in r['geom'] if isinstance(e, bmesh.types.BMVert)]
            bmesh.ops.translate(b, verts=top, vec=(0, 0, y1 - y0)); bmesh.ops.recalc_face_normals(b, faces=b.faces[:])
            if self.d != 'low' and bev:
                ed = [e for e in b.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-6]
                bmesh.ops.bevel(b, geom=ed, offset=bev, segments=self.lod(3, 1, 1), profile=.5, affect='EDGES')
        return self.add(pid, self.bm(f), mat, 40)
    def tube(self, pid, mat, pts, r, ribbed=0, n=None, flat=1.0):
        """沿點列的管子；ribbed > 0 = 波紋管（節距，公尺）；flat < 1 = 壓扁的截面"""
        P = np.array(pts, float); n = n or self.lod(10 if ribbed else 14, 8, 5)
        # Catmull-Rom 加密
        Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]]); C = []
        for i in range(1, len(Q) - 2):
            for t in np.linspace(0, 1, 24, endpoint=False):
                a, b, c, e = Q[i - 1:i + 3]; C.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - e) * t * t + (3 * b - a - 3 * c + e) * t ** 3))
        C.append(P[-1]); C = np.array(C); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
        step = ribbed / 2 if ribbed and self.d == 'high' else self.lod(.012, .025, .06)
        k = max(3, int(L[-1] / step)); s = np.linspace(0, L[-1], k + 1); C = np.stack([np.interp(s, L, C[:, i]) for i in range(3)], 1)
        T = np.gradient(C, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]
        N = np.cross(T, [0, 1, 0]); bad = np.linalg.norm(N, axis=1) < .15; N[bad] = np.cross(T[bad], [1, 0, 0])
        N /= np.linalg.norm(N, axis=1)[:, None]
        for i in range(1, len(N)):   # 避免截面翻轉
            if N[i] @ N[i - 1] < 0: N[i] = -N[i]
        B = np.cross(N, T); rr = np.full(k + 1, r)
        if ribbed and self.d == 'high': rr = r * (.94 + .06 * (-1.) ** np.arange(k + 1))
        V = []; F = []; A = np.linspace(0, 2 * math.pi, n, endpoint=False)
        for i in range(k + 1): V += [tuple(C[i] + rr[i] * (math.cos(a) * N[i] + flat * math.sin(a) * B[i])) for a in A]
        for i in range(k):
            for j in range(n): F.append((i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j))
        F += [tuple(range(n))[::-1], tuple(range(k * n, k * n + n))]
        def f(b):
            v = [b.verts.new((x, -z, y)) for x, y, z in V]
            for q in F: b.faces.new([v[i] for i in q])
            bmesh.ops.recalc_face_normals(b, faces=b.faces[:])
        return self.add(pid, self.bm(f), mat, 60)
    def bolt(self, pid, at, af=.013, mat='steel', rot=(0, 0, 0)):
        r = af / math.sqrt(3)
        if self.d == 'low': return
        self.cyl(pid, mat, at, r * 1.45, .003, bev=.0008, rot=rot, n=self.lod(24, 12, 8))
        up = Vector((0, .006, 0)) if rot == (0, 0, 0) else Vector((.006, 0, 0))
        self.cyl(pid, mat, (at[0] + up.x, at[1] + up.y, at[2]), r, .009, bev=.0012, rot=rot, n=6)

    # ── 匯出 ──
    def export(self, path):
        bpy.ops.object.select_all(action='DESELECT'); stat = {}
        for pid, mats in self.items.items():
            o0 = origin(pid); e = bpy.data.objects.new(pid, None); self.sc.collection.objects.link(e)
            for mn, obs in mats.items():
                dg = bpy.context.evaluated_depsgraph_get(); b = []
                for o in obs:
                    if o.modifiers: me = bpy.data.meshes.new_from_object(o.evaluated_get(dg)); me.materials.clear(); me.materials.append(self.mat(mn)); o.modifiers.clear(); o.data = me
                bpy.ops.object.select_all(action='DESELECT')
                for o in obs: o.select_set(True)
                bpy.context.view_layer.objects.active = obs[0]
                if len(obs) > 1: bpy.ops.object.join()
                o = bpy.context.view_layer.objects.active; o.name = f'{pid}-{mn}'
                from mathutils import Matrix
                if pid in WARP:
                    V = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get('co', V); V = V.reshape(-1, 3)
                    V = warp(np.stack([V[:, 0], V[:, 2], -V[:, 1]], 1)); o.data.vertices.foreach_set('co', np.stack([V[:, 0], -V[:, 2], V[:, 1]], 1).ravel()); o.data.update()
                o.data.transform(Matrix.Translation((-o0[0], o0[2], -o0[1]))); o.parent = e
                if pid == 'eng.head.engine_cover' or pid.startswith('body.') and pid.count('.') == 1 and pid.split('.')[1] in ('shell', 'hood', 'front_bumper', 'rear_bumper', 'trunk_lid'): o['shell'] = True      # 播放引擎動畫時自動半透明
                stat[pid] = stat.get(pid, 0) + sum(len(p.vertices) - 2 for p in o.data.polygons)
        wear(self)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        bpy.ops.export_scene.gltf(filepath=path, export_yup=True, export_extras=True, export_texcoords=True, export_vertex_color='ACTIVE', export_apply=False, export_animations=False)
        print(f'BAY {self.d}: {sum(stat.values())} tris, {os.path.getsize(path) // 1024} KB', json.dumps(stat))


# ═════════════════════════ 零件 ═════════════════════════
def engine_cover(B):
    pid = 'eng.head.engine_cover'
    ph = [[1.138, .408], [1.009, .3], [.943, .178], [.918, -.015], [.948, -.202], [1.035, -.291], [1.351, -.266], [1.406, -.145], [1.484, -.092], [1.602, -.063], [1.619, .204], [1.511, .25], [1.504, .346], [1.357, .378]]
    # 照片投影 → 模擬器引擎的位置：後緣讓出擋風玻璃下緣（B2），加油蓋缺口落在氣門室蓋右前角
    M = lambda x, z: (1.095 + (min(x, 1.504) - .918) * .53 + max(x - 1.504, 0) * .85, z * .87)
    P0 = smooth([M(*p) for p in ph], .022)
    ph1 = [[1.10, .318], [.995, .215], [.95, -.02], [.975, -.17], [1.045, -.262], [1.318, -.245], [1.366, -.118], [1.45, -.066], [1.565, -.040], [1.578, .172], [1.52, .196], [1.33, .262]]
    P1 = smooth([M(*p) for p in ph1], .02)
    slats = [(M(1.215 + .043 * k, -.115 - .006 * k), M(1.19 + .043 * k, -.215)) for k in range(4)]
    strip = (M(.985, .034), M(1.375, .034)); badge = M(1.475, .034)
    def fn(X, Z, D):
        d1 = sdf(P1, X, Z)
        y = .872 + .012 * ss(0, .06, D) + .010 * (1 - ((X - 1.30) / .20) ** 2 - ((Z - .04) / .32) ** 2) * ss(0, .06, D)
        y = y + .010 * ss(0, .005, d1) - .0022 * bump(d1 + .003, .0018)            # 上層平台與分模溝
        for a, b in slats:                                                         # 後左方四道導風刻紋
            d, t = seg(a, b, X, Z); q = np.sin(math.pi * np.clip(t * .92 + .04, 0, 1)); w = .012 * q + 1e-5; q = B.lod(.008, .008, 0) * ss(.12, .60, q)      # 兩端收淺，不會像被剪斷
            y = y - q * np.where(X > a[0] + (b[0] - a[0]) * t, np.clip(1 - d / w, 0, 1), np.clip(1 - d / (w * .25), 0, 1))
        d, t = seg(*strip, X, Z); y = y + .0012 * ss(.021, .018, d)                # 中央長條底座
        return y - .0025 * ss(.036, .033, np.hypot(X - badge[0], Z - badge[1]))
    lines = []
    for a, b in slats:                                                             # 刻紋：谷底、緩坡外緣、陡坡外緣各一條線
        a, b = np.array(a), np.array(b); u = np.linspace(-.02, 1.02, 40)[:, None]; tt = np.clip(u, 0, 1); w = .012 * np.sin(math.pi * np.clip(tt * .92 + .04, 0, 1)); n = np.array([(b - a)[1], -(b - a)[0]]) / np.linalg.norm(b - a)
        n = n if n[0] > 0 else -n; lines += [a + (b - a) * u + n * w * k for k in B.lod((-.30, -.22, -.03, .08, .90, 1.10), (-.29, -.02, .08, 1.04), ())]
    B.contour(pid, 'plastic_black', P0, fn, [
        (lambda X, Z: sdf(P1, X, Z), B.lod([-.022, -.017, -.0125, -.0088, -.0058, -.0044, -.0036, -.0024, -.0014, .0002, .0014, .0025, .0036, .0050, .0085], [-.022, -.015, -.0095, -.0052, -.0030, -.0006, .0014, .0036, .0052], [0, .005])),
        (lambda X, Z: seg(*strip, X, Z)[0], B.lod([.0178, .0195, .0212], [.0180, .0210], [])),
        (lambda X, Z: np.hypot(X - badge[0], Z - badge[1]), B.lod([.0328, .0345, .0362], [.0330, .0360], []))], lines, B.lod(.012, .020, .06), skirt=.062, r=.009, wall=.006,
        dome=B.lod((.021, .027, .033, .039, .045, .051, .057, .063, .070), (.024, .034, .044, .054, .064), (.045,)))
    top = lambda x, z: float(fn(np.array([[x]]), np.array([[z]]), np.array([[.2]]))[0, 0])
    if B.d != 'low':
        for k in (-2.6, -1.5, 1.5, 2.6):
            xs = np.linspace(strip[0][0], strip[1][0], 12); w = lambda x: 1 - .3 * ((x - xs[0]) / (xs[-1] - xs[0]) - .5) ** 2 * 4
            B.tube(pid, 'machined', [(x, top(x, .029 + k * .0062 * w(x)) + .0002, .029 + k * .0062 * w(x)) for x in xs], .0008, n=6)
    y = top(*badge)
    B.lathe(pid, 'gloss_plastic', (badge[0], y, badge[1]), [(0, .0035), (.02, .003), (.028, .0015), (.0285, -.002)][::-1])
    B.lathe(pid, 'machined', (badge[0], y, badge[1]), [(.0285, -.002), (.0318, -.001), (.0318, .002), (.0300, .0034), (.0282, .002)])

def filler_cap(B):
    pid = 'eng.head.oil_filler_cap'; x, z = 1.440, .272; y = .842
    B.lathe(pid, 'plastic_black', (x, y, z), [(.030, -.02), (.041, -.014), (.041, .006), (.037, .011), (.033, .011), (.031, .008), (0, .008)])
    B.box(pid, 'plastic_black', (x, y + .013, z), (.016, .018, .062), .004, rot=(0, 8, 0), taper=.86)
    for a in np.arange(0, 360, B.lod(12, 24, 60)):
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        if B.d != 'low': B.box(pid, 'plastic_black', (x + .041 * c, y - .004, z + .041 * s), (.0035, .017, .0045), .001, rot=(0, -a, 0))

AIR_LID = [[1.735, .335], [1.700, .30], [1.688, .02], [1.755, -.075], [1.772, -.352], [1.835, -.385], [1.945, -.31], [1.932, -.135], [1.955, -.108], [2.058, -.088], [2.058, -.036], [1.955, .026], [1.932, .052], [1.95, .30], [1.90, .335]]
def airbox(B):
    pid = 'eng.intake.airbox'; P = smooth(AIR_LID, .02)
    T = [[1.735, .305], [1.76, .285], [1.868, .180], [1.885, .046], [1.93, .012], [2.036, -.040], [2.036, -.084], [1.93, -.122], [1.882, -.140], [1.868, -.285], [1.79, -.345]]
    ribs = [((1.735, .245), (1.728, .01)), ((1.757, .235), (1.752, -.015)), ((1.779, .222), (1.777, -.04))]
    arc = [(1.823, .19), (1.808, .02), (1.812, -.12), (1.832, -.255)]
    def base(X): return .893 - .045 * ss(1.80, 2.06, X)
    def fn(X, Z, D):
        y = base(X) + .004 * ss(0, .05, D); inside = sdf(np.array(T + [[1.735, -.345], [1.70, .0]]), X, Z)
        y = y - .010 * ss(.006, -.05, inside) - .0024 * bump(poly(T, X, Z), .0020)      # 中央 T 形面，外側順勢往下
        for a, b in ribs:
            d, t = seg(a, b, X, Z); y = y + .0028 * ss(.0045, .0022, d)
        d = poly(arc, X, Z); y = y + .0022 * bump(d - .0085, .0016)                     # 長條框線
        return y - .004 * ss(.017, .015, np.hypot(X - 2.022, Z + .062))                 # 前端固定點凹座
    B.field(pid, 'plastic_black', P, fn, 17000, h=.0014, skirt=.034, r=.010, wall=.006, under=False)
    lip = smooth([[1.745, .345], [1.690, .308], [1.680, .02], [1.748, -.084], [1.764, -.36], [1.838, -.396], [1.956, -.317], [1.944, -.11], [1.944, .03], [1.962, .309], [1.905, .347]], .02)
    B.prism(pid, 'plastic_black', lip, .836, .846, .002)
    c = lip.mean(0); tub = c + (lip - c) * .975
    B.prism(pid, 'plastic_black', tub, .772, .838, .012)
    B.prism(pid, 'plastic_black', smooth([[1.93, .02], [2.048, -.042], [2.048, -.082], [1.93, -.105]], .008), .818, .832, .003)
    B.lathe(pid, 'rubber', (2.022, base(2.022) - .003, -.062), [(.0165, -.004), (.0165, .004), (.013, .006), (.010, .002), (.007, .002), (.0065, .010), (0, .0115)])
    # 金屬卡扣
    for z in (.262, .098, -.20, -.292):
        x = 1.957 if z > 0 else 1.950
        B.box(pid, 'steel', (x, .838, z), (.004, .034, .017), .0015)
        if B.d != 'low': B.box(pid, 'steel', (x + .003, .853, z), (.008, .005, .017), .0015); B.box(pid, 'plastic_black', (x + .001, .84, z - .012), (.006, .03, .002), .0005); B.box(pid, 'plastic_black', (x + .001, .84, z + .012), (.006, .03, .002), .0005)
    if B.d == 'high':   # 下殼前緣的直肋
        for z in np.arange(.07, .30, .0125): B.box(pid, 'plastic_black', (1.950, .802, z), (.008, .05, .0028), .0008)
    # 兩側固定耳：蜂巢狀肋 + 橡膠座
    for (x, z, s) in ((1.80, .362, 1), (1.795, -.405, -1)):
        B.lathe(pid, 'plastic_black', (x, .858, z), [(.024, -.022), (.026, .016), (.0235, .016), (.0215, -.010), (0, -.010)])
        B.lathe(pid, 'rubber', (x, .853, z), [(.015, -.004), (.015, .004), (.010, .006), (.006, .003), (.005, .009), (0, .009)])
        if B.d != 'low':
            for k in (-.018, 0, .018): B.box(pid, 'plastic_black', (x + k, .852, z - s * .026), (.0025, .026, .045), .0006)
    # 出口：右後方往後接進氣管
    B.cyl(pid, 'plastic_black', (1.690, .805, .262), .037, .055, rot=(0, 0, 90))

def oil_filter(B):
    h = 'eng.lube.oil_filter_housing'; f = 'eng.lube.oil_filter'; c = 'eng.lube.oil_cooler'; x, z = 1.475, -.18; q = .045   # q：濾芯座比原本高 4.5 公分，照片上蓋子和飾蓋前緣差不多高
    B.lathe(h, 'plastic_black', (x, .695 + q, z), [(0, -.065), (.026, -.063), (.036, -.05), (.0385, .045), (.044, .05), (.044, .062), (.038, .064), (0, .064)])
    B.box(h, 'plastic_black', (x + .034, .70 + q, z - .012), (.03, .085, .075), .010); B.box(h, 'plastic_black', (x - .035, .70 + q, z + .02), (.045, .022, .05), .006)
    for yy in (.717, .775): B.bolt(h, (x - .045, yy, z + .045), .010)
    # 濾芯座本體是塑膠（ST1111 p.84），鋁的是旁邊的冷卻器
    # 濾清器蓋（黑色塑膠，側面有直肋，頂部有六角）與裡面的濾芯
    B.lathe(f, 'plastic_black', (x, .775 + q, z), [(.040, -.022), (.0425, -.016), (.0425, .012), (.039, .019), (.030, .023), (.014, .024), (0, .0245)])
    for a in np.arange(0, 360, B.lod(11.25, 22.5, 90)):
        k, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        if B.d != 'low': B.box(f, 'plastic_black', (x + .0425 * k, .772 + q, z + .0425 * s), (.003, .026, .0035), .0008, rot=(0, -a, 0))
    B.cyl(f, 'plastic_black', (x, .802 + q, z), .012, .010, n=6); B.cyl(f, 'filter', (x, .70 + q, z), .032, .09); B.cyl(f, 'dark', (x, .70 + q, z), .012, .092)
    # 板式機油冷卻器：一疊薄鋁板，正面朝車頭
    cx, cz, cy = x + .072, z - .022, .708 + q; W = .125; Hh = .098
    n = B.lod(11, 6, 3)
    for i in range(n):
        t = i / (n - 1); r = .014
        O = smooth([(-Hh / 2, -W / 2), (Hh / 2, -W / 2), (Hh / 2, W / 2), (-Hh / 2, W / 2)], r, 5) * (1 if i % 2 else .975)
        def g(b, t=t, O=O):
            v = [b.verts.new((cx - .016 + t * .034, -(cz + q), cy + p)) for p, q in O]; fa = b.faces.new(v)
            e = bmesh.ops.extrude_face_region(b, geom=[fa]); vv = [k for k in e['geom'] if isinstance(k, bmesh.types.BMVert)]
            bmesh.ops.translate(b, verts=vv, vec=(.034 / n * .8, 0, 0)); bmesh.ops.recalc_face_normals(b, faces=b.faces[:])
        B.add(c, B.bm(g), 'machined' if i in (0, n - 1) else 'cast_alu', 40)
    for dy, dz in ((.028, -.04), (.028, .04), (-.028, .04)): B.lathe(c, 'machined', (cx + .021, cy + dy, cz + dz), [(.012, 0), (.011, .002), (.004, .003), (0, .003)], rot=(0, 0, -90))
    B.tube(c, 'steel', [(cx + .018, cy - .02, cz - .035), (cx + .04, cy - .024, cz - .04), (cx + .05, cy - .045, cz - .05), (cx + .04, cy - .075, cz - .065)], .0085)

def tank(B):
    pid = 'eng.cooling.expansion_tank'; x, y, z = 1.675, .705, -.512; r = .082
    a = np.linspace(-math.pi / 2, math.pi / 2, B.lod(17, 9, 6)); prof = [(max(0, r * math.cos(t)), .078 * math.sin(t)) for t in a]
    B.lathe(pid, 'tank_shell', (x, y, z), prof[:-1] + [(.027, .079), (.027, .1), (0, .1)], n=B.lod(48, 24, 12))
    B.lathe(pid, 'coolant_fluid', (x, y, z), [(p * .95, min(q * .95, .008)) for p, q in prof if q < .012] + [(0, .008)], n=B.lod(48, 24, 12))
    B.lathe(pid, 'tank_shell', (x, y, z), [(r - .002, -.004), (r + .005, -.003), (r + .005, .003), (r - .002, .004)], n=B.lod(48, 24, 12))   # 上下殼焊接縫
    # 蓋子：六瓣握把 + 警告標籤
    cy = y + .112; N = B.lod(72, 36, 12); V = []
    def cap(b):
        rg = []
        for yy, k in ((-.018, 1), (.010, 1), (.017, .93), (.018, .6)):
            rg.append([b.verts.new((x + (R := k * (.042 + .0035 * math.tanh(3 * math.cos(6 * t)))) * math.cos(t), -z + R * math.sin(t), cy + yy)) for t in np.linspace(0, 2 * math.pi, N, endpoint=False)])
        for A, C in zip(rg, rg[1:]):
            for i in range(N): b.faces.new((A[i], A[(i + 1) % N], C[(i + 1) % N], C[i]))
        b.faces.new(rg[-1])
    B.add(pid, B.bm(cap), 'plastic_black', 40)
    B.box(pid, 'label_yellow', (x + .006, cy + .0185, z + .010), (.011, .001, .011), 0); B.box(pid, 'label_yellow', (x + .020, cy + .0185, z - .016), (.006, .001, .012), 0, rot=(0, 30, 0))
    # 溢流管接頭與回水管
    B.lathe(pid, 'plastic_black', (x + .03, y + .065, z + .045), [(.006, -.02), (.0075, .008), (.0075, .013), (0, .014)])
    B.tube(pid, 'plastic_black', [(x + .035, y + .04, z + .06), (x + .05, y + .05, z + .085)], .010)
    B.tube(pid, 'rubber', [(x + .046, y + .048, z + .08), (x + .06, y + .05, z + .10), (x + .07, y + .02, z + .112), (x + .072, y - .06, z + .115)], .0095)
    B.tube(pid, 'rubber', [(x - .01, y - .072, z + .01), (x, y - .12, z + .03), (x + .02, y - .2, z + .07)], .010)
    B.box(pid, 'plastic_black', (x + .055, y - .03, z - .05), (.03, .05, .02), .004)

# 膠條走向（照片投影，中段往後收 3 公分讓出引擎飾蓋）
SEAL = [(1.452, .845), (1.42, .770), (1.392, .615), (1.315, .505), (1.14, .372), (.975, .225), (.895, .07), (.885, -.02), (.915, -.10), (1.00, -.19), (1.13, -.305), (1.315, -.46), (1.392, -.55), (1.42, -.668), (1.452, -.845)]
def seal_y(z): return .958 - .030 * ss(.35, .80, abs(z))
def cowl(B):
    pid = 'body.cowl_panel'
    # 擋風玻璃下的飾板：往前下斜，兩側順著引擎蓋降低
    S = smooth([(.802, -.74), (.812, 0), (.802, .74), (.905, .75), (.898, .4), (.862, .06), (.862, -.06), (.898, -.4), (.905, -.75)], .01)
    def strip(X, Z, D):
        y = 1.046 - .40 * (X - .80) - .055 * (np.abs(Z) / .75) ** 2 + .006 * ss(0, .03, D)
        for z0 in (-.55, -.30, .30, .55): y = y + .007 * ss(.027, .022, np.hypot(X - .85, Z - z0))
        return y
    B.field(pid, 'plastic_black', S, strip, 4500, h=.002, skirt=.012, r=.004)
    yp = lambda X, Z: .985 - .060 * (np.abs(Z) / .75) ** 2 - .055 * ss(.9, 1.4, X)
    sl = np.array(SEAL)
    for s in (1, -1):
        edge = [(x - .010, z) for x, z in sl if z * s > .06 and abs(z) < .80]; edge = edge if s > 0 else edge[::-1]
        P = [(.88, .05 * s), (.895, .4 * s), (.90, .74 * s), (1.08, .79 * s), (1.27, .80 * s)] + edge
        def panel(X, Z, D, s=s):
            y = yp(X, Z) + .010 * ss(0, .05, D); Zs = Z * s
            y = y - .014 * ss(.95, .915, X)                                                    # 後緣進風槽的凹溝
            if s < 0: y = y + .012 * ss(0, .03, sdf(np.array([(1.0, .40), (1.0, .68), (1.16, .72), (1.17, .52)]), X, Zs))
            else:
                y = y + .009 * ss(0, .022, sdf(np.array([(1.10, .44), (1.10, .66), (1.27, .72), (1.27, .53)]), X, Zs))
            return y
        B.field(pid, 'plastic_black', smooth(P, .012), panel, 5000, h=.002, skirt=.03, r=.005)
        # 進風槽：一排小拱窗
        if B.d != 'low':
            for z in np.arange(.13, .72, B.lod(.0165, .033, 1)): B.box(pid, 'dark', (.9065, float(yp(.91, z)) + .0045, z * s), (.011, .010, .0115), .003, rot=(0, 0, -20))
            for z in (.18, .36, .52, .68): B.cyl(pid, 'steel', (.876, float(strip(np.array(.876), np.array(z), np.array(.02))) + .004, z * s), .005, .008, bev=.001, n=12)
        if s > 0:   # 右側：格柵 + 紅色跨接正極蓋（照片）
            top = lambda x, z: float(panel(np.array([[x]]), np.array([[z]]), np.array([[.06]]))[0, 0])
            for cx, cz, nx, nz in ((1.125, .47, 4, 6), (1.265, .655, 4, 4)):
                for i in range(nx):
                    for k in range(nz):
                        px, pz = cx + i * .018 - .02, cz + (k - nz / 2) * .021 + i * .004
                        if B.d != 'low': B.box(pid, 'dark', (px, top(px, pz) + .0002, pz), (.013, .002, .016), .001, rot=(0, 15, 0))
            y = top(1.205, .60)
            B.box(pid, 'red_cap', (1.205, y + .006, .595), (.062, .018, .088), .005, rot=(0, -14, 0), taper=.93); B.box(pid, 'red_cap', (1.226, y + .009, .552), (.05, .014, .03), .004, rot=(0, -40, 0))

    # 進風槽底板：擋住飾板之間的縫，不然會看到下面的煞車油壺與車殼
    def floor(b):
        a = [[b.verts.new((x, -z, float(yp(.915, z)) - dy)) for x, dy in ((.835, .012), (.905, .024), (.935, .024))] for z in np.linspace(-.74, .74, 25)]
        for p, q in zip(a, a[1:]):
            for i in range(2): b.faces.new((p[i], q[i], q[i + 1], p[i + 1]))
        bmesh.ops.solidify(b, geom=b.faces[:], thickness=.002); bmesh.ops.recalc_face_normals(b, faces=b.faces[:])
    B.add(pid, B.bm(floor), 'dark', 60)
    # 隔板前緣往下的直立面（膠條下方），擋住後面的座艙與濾網
    W = [p for p in SEAL if abs(p[1]) < .56]
    def wall(b):
        a = [[b.verts.new((x - .012, -z, yy)) for yy in (seal_y(z) - .004, .90, .56 if abs(z) > .30 else .875)] for x, z in W]
        for p, q in zip(a, a[1:]):
            for i in range(2): b.faces.new((p[i], p[i + 1], q[i + 1], q[i]))
        bmesh.ops.solidify(b, geom=b.faces[:], thickness=.003)
        bmesh.ops.recalc_face_normals(b, faces=b.faces[:])
    B.add(pid, B.bm(wall), 'plastic_black', 60)

def seal(B):
    pid = 'body.bay_seal'; n = B.lod(16, 10, 6)
    B.tube(pid, 'rubber', [(x, seal_y(z), z) for x, z in SEAL], .021, n=n, flat=.85)
    B.tube(pid, 'rubber', [(x + .020, seal_y(z) - .014, z) for x, z in SEAL if abs(z) < .8], .010, n=n)
    for s in (1, -1):
        B.box(pid, 'rubber', (1.437, seal_y(.80) - .012, .81 * s), (.05, .02, .09), .006, rot=(0, 0, 0))
        if B.d != 'low':
            for x, z in ((1.02, .27), (1.23, .44)): B.box(pid, 'plastic_black', (x + .012, seal_y(z) + .002, z * s * (.86 if s < 0 else 1)), (.012, .032, .03), .003, rot=(0, 40 * s, 0))

def support(B):
    """水箱上支架：黑色烤漆鈑金橫樑 + 導風板 + 兩側引擎蓋鎖 + 前緣膠條"""
    pid = 'body.radiator_support'
    front = [(2.098, 0), (2.092, .2), (2.066, .36), (2.030, .48), (1.985, .575)]; rear = [(1.880, .575), (1.880, .43), (1.958, .405), (1.985, .36), (1.992, .2), (1.994, 0)]
    half = front + rear; P = half + [(x, -z) for x, z in half[::-1] if z > 0]
    P = smooth(P, .015, 4)
    def rail(X, Z, D):
        a = np.abs(Z); y = .800 + .006 * ss(0, .02, D) - .020 * ss(1.0, 0, (np.interp(a, [z for _, z in front], [x for x, _ in front]) - X) / .03)
        y = y + .012 * ss(.045, .036, np.hypot(X - 2.045, Z - .020)) - .006 * ss(.030, .027, np.hypot(X - 2.045, Z - .020))
        for z0, z1 in ((.10, .27), (-.10, -.27)): y = y - .004 * ss(.010, .007, seg((2.052, z0), (2.046, z1), X, Z)[0])
        for z0 in (.335, -.335): y = y - .010 * ss(.018, .004, np.abs(X - 2.022) + np.abs(Z - z0) * 1.6)
        for z0 in (.255, -.255): y = y + .005 * ss(.020, .015, seg((1.992, z0), (2.012, z0), X, Z)[0])
        return y + .008 * ss(.40, .43, a)
    B.field(pid, 'gloss_plastic', P, rail, (16000, 3300, 1000), h=.0016, skirt=.045, r=.006)
    y0 = .8
    B.lathe(pid, 'plastic_black', (2.045, y0 + .008, .020), [(.024, 0), (.024, .006), (.020, .008), (.0165, .004), (.012, .004), (.0115, .013), (0, .014)])
    # 導風板（水箱上緣）
    B.box(pid, 'plastic_black', (1.962, .789, 0), (.066, .010, .80), .003)
    if B.d != 'low':
        for z in (.30, .08, -.13, -.30): B.box(pid, 'plastic_black', (1.965, .797, z), (.016, .008, .024), .002)
        for z in (.27, -.27): B.box(pid, 'plastic_black', (1.94, .796, z), (.012, .012, .085), .003)
    for s in (1, -1):
        cx, cz = 1.948, .475 * s; y = .822
        B.box(pid, 'gloss_plastic', (cx, y, cz), (.150, .008, .118), .003)                                  # 鎖座板
        for a, b, w, l in ((-.073, 0, .006, .118), (.073, 0, .006, .118), (0, .057, .15, .006), (0, -.057, .15, .006)): B.box(pid, 'gloss_plastic', (cx + a, y + .008, cz + b), (w, .018, l), .002)
        B.box(pid, 'dark', (cx + .012, y + .0045, cz), (.085, .002, .034), 0)
        for a, b in ((-.055, .04), (-.055, -.04), (-.015, .038), (-.015, -.038), (.058, .03), (.058, -.03)): B.bolt(pid, (cx + a, y + .006, cz + b), .010)
        if B.d != 'low':
            B.tube(pid, 'steel', [(cx - .02, y + .01, cz - .008), (cx + .005, y + .022, cz - .008), (cx + .03, y + .010, cz - .006)], .004)
            B.box(pid, 'steel', (cx + .015, y + .012, cz + .006), (.05, .014, .004), .001, rot=(0, 12, 0)); B.tube(pid, 'steel', [(cx + .03, y + .008, cz + .012), (cx + .058, y + .010, cz + .012)], .005, ribbed=.003)
        B.box(pid, 'plastic_black', (1.985, .796, .665 * s), (.11, .008, .15), .003, rot=(0, 22 * s, 0))      # 頭燈上方護板
        if B.d != 'low':
            for k in range(4): B.box(pid, 'plastic_black', (1.985, .803, (.61 + k * .034) * s), (.10, .005, .005), .001, rot=(0, 22 * s, 0))
        B.cyl(pid, 'plastic_black', (2.006, .811, .395 * s), .020, .006)
    F = [(1.86, .800), (1.93, .745), (1.995, .64), (2.05, .50), (2.092, .30), (2.108, .12), (2.110, 0)]
    fy = lambda x: np.interp(x, [1.86, 1.95, 2.05, 2.11], [.875, .852, .822, .806])
    F = F + [(x, -z) for x, z in F[-2::-1]]
    B.tube(pid, 'rubber', [(x, float(fy(x)), z) for x, z in F], .012, n=B.lod(12, 8, 5))                       # 前緣膠條
    # 引擎蓋拉索（連接左右兩個鎖）
    B.tube(pid, 'rubber', [(1.90, .835, .43), (1.80, .84, .425), (1.66, .885, .36), (1.60, .875, .25), (1.615, .845, .10), (1.63, .825, -.05), (1.655, .82, -.20), (1.70, .835, -.36), (1.80, .84, -.432), (1.90, .835, -.44)], .0042, n=B.lod(8, 6, 4))

def structure(B):
    """避震塔、輪艙內板、上縱樑：和車身同色的鈑金"""
    pid = 'body.inner_structure'
    hood8 = lambda X: np.interp(X, [1.0, 1.2, 1.4, 1.6, 1.8, 1.9, 2.0], [1.014, .994, .973, .954, .926, .905, .873])
    for s in (1, -1):
        c = (1.475, .628)
        # 內緣走向（右側平順；左側在副水箱旁邊往外凹，照片上水箱就嵌在這個缺口）
        W = [(1.04, .60), (1.20, .505), (1.36, .474), (1.60, .474), (1.80, .480), (1.965, .480)] if s > 0 else \
            [(1.04, .60), (1.20, .505), (1.36, .474), (1.555, .478), (1.590, .608), (1.768, .608), (1.795, .500), (1.965, .480)]
        T = smooth([(1.04, .815)] + W + [(1.965, .60), (1.93, .74), (1.86, .815)], .02)
        hole = np.array([(1.665, .725), (1.74, .60), (1.80, .535), (1.865, .535), (1.875, .66), (1.84, .725)] if s > 0 else
                        [(1.665, .735), (1.705, .655), (1.80, .650), (1.825, .550), (1.875, .550), (1.885, .66), (1.85, .735)])
        def sheet(X, Z, D):
            rail = hood8(X) - .040 - .012 * ss(.80, .815, Z); cross = np.interp(X, [1.84, 1.90, 1.97], [.862, .846, .822])
            r = np.hypot((X - c[0]) / np.where(X > c[0], 1.35, 1), Z - c[1]); tower = .932 - .70 * np.maximum(r - .118, 0) - 1.1 * np.maximum(.52 - Z, 0)
            k = ss(.705, .735, Z); y = np.maximum(tower, .74) * (1 - k) + np.maximum(rail, tower - .02) * k
            m = ss(1.835, 1.875, X); y = y * (1 - m) + np.where(Z > .72, np.minimum(rail, cross + .02), cross) * m
            y = y + .004 * ss(.123, .117, r) * (r > .05) + .0035 * bump(r - .165, .008)                      # 上座座圈、鈑金縫膠
            y = y + .003 * ss(.014, .008, np.abs(Z - .765)) * ss(1.15, 1.2, X)                               # 縱樑壓筋
            return y - .10 * ss(-.004, .012, sdf(hole, X, Z))                                                # 輪艙前方凹下去的開口
        self_fn = lambda X, Z, D: sheet(X, Z, D)
        P = [(x, z * s) for x, z in T]
        B.field(pid, 'paint_inner', P, lambda X, Z, D: self_fn(X, Z * s, D), 7000, h=.003, skirt=.035, r=.006, wall=.007)
        B.prism(pid, 'dark', [(x, z * s) for x, z in smooth(hole + (hole.mean(0) - hole) * .06, .012)], .775, .779, 0)
        g = lambda x, z: float(sheet(np.array([[x]]), np.array([[z]]), None)[0, 0])
        # 內板：從塔緣往下的直立鈑金
        W = np.array(W)
        def wall(b):
            t = np.linspace(0, len(W) - 1, 26); xs = np.interp(t, range(len(W)), W[:, 0]); zs = np.interp(t, range(len(W)), W[:, 1]) - .002; a = []
            for x, z in zip(xs, zs): a.append([b.verts.new((x, -(z - .002) * s, yy)) for yy in (g(x, z + .012) - .010, .66, .50)])
            for p, q in zip(a, a[1:]):
                for i in range(2): b.faces.new((p[i], q[i], q[i + 1], p[i + 1]) if s > 0 else (p[i + 1], q[i + 1], q[i], p[i]))
        B.add(pid, B.bm(wall), 'paint_inner', 60)
        B.box(pid, 'dark', (1.50, .485, .440 * s), (.92, .10, .075), .010)                              # 前縱樑
        for a in (100, 215, 335):                                                                             # 避震器上座三顆螺絲
            x, z = c[0] + .104 * math.cos(math.radians(a)), c[1] + .104 * math.sin(math.radians(a)); B.bolt(pid, (x, g(x, z) + .001, z * s), .015)
        B.lathe(pid, 'plastic_black', (1.49, .943, .652 * s), [(.092, -.008), (.092, 0), (.086, .004), (.066, .005), (.062, .011), (.04, .013), (0, .013)])   # 上座防塵蓋
        if B.d != 'low':
            for x, z in ((1.72, .765), (1.90, .765), (1.92, .56)): B.cyl(pid, 'dark', (x, g(x, z) + .0002, z * s), .011, .0012, bev=0)
        # 葉子板內緣的黑色飾條 + 卡扣
        xs = np.linspace(.93, 1.92, 12); zz = np.interp(xs, [.93, 1.6, 1.8, 1.92], [.838, .838, .832, .80])
        E = [(x, z - .024) for x, z in zip(xs, zz)] + [(x, z + .014) for x, z in zip(xs[::-1], zz[::-1])]
        B.field(pid, 'plastic_black', [(x, z * s) for x, z in E], lambda X, Z, D: np.interp(X, [.9, 1.0, 1.2, 1.4, 1.6, 1.8, 1.9, 2.0], [1.0, .985, .965, .945, .925, .897, .875, .845]) - .010 * ss(.012, 0, D), 1500, h=.003, skirt=.02, r=.004)
        if B.d != 'low':
            for x in (1.0, 1.25, 1.52, 1.80): B.cyl(pid, 'gloss_plastic', (x, float(np.interp(x, [1.0, 1.2, 1.4, 1.6, 1.8], [.985, .965, .945, .925, .897])) + .002, (.834 if x < 1.7 else .826) * s), .008, .005, bev=.002, n=16)

def harness(B):
    pid = 'elec.engine_harness'
    # 右避震塔前方繞過的主線束
    B.tube(pid, 'rubber', [(1.36, .905, .47), (1.45, .925, .485), (1.60, .915, .52), (1.68, .905, .60), (1.70, .905, .69), (1.80, .89, .725), (1.87, .83, .70), (1.88, .77, .66)], .0125)
    B.tube(pid, 'rubber', [(1.50, .945, -.505), (1.565, .930, -.55), (1.625, .938, -.632), (1.69, .925, -.71), (1.80, .885, -.725), (1.855, .83, -.70), (1.862, .77, -.665)], .0075)
    # 飾蓋前緣與濾清器周圍的波紋管線束
    B.tube(pid, 'plastic_black', [(1.40, .79, .10), (1.475, .80, .06), (1.50, .80, -.02), (1.52, .78, -.075), (1.56, .72, -.09), (1.58, .64, -.12)], .011, ribbed=.005)
    B.tube(pid, 'plastic_black', [(1.42, .785, .13), (1.50, .785, .08), (1.525, .775, .0), (1.54, .74, -.05), (1.55, .66, -.07)], .009, ribbed=.0045)
    B.tube(pid, 'plastic_black', [(1.10, .83, -.27), (1.20, .845, -.29), (1.32, .84, -.27), (1.44, .80, -.245), (1.53, .76, -.255), (1.59, .70, -.235), (1.58, .66, -.18)], .0075, ribbed=.004)
    B.tube(pid, 'plastic_black', [(1.10, .83, -.235), (1.165, .85, -.285), (1.26, .85, -.355), (1.36, .81, -.415), (1.42, .70, -.425), (1.44, .56, -.40)], .014, ribbed=.006)
    if B.d != 'low':
        B.box(pid, 'plastic_black', (1.60, .915, .52), (.012, .030, .032), .003, rot=(0, 40, 0))
        B.box(pid, 'plastic_black', (1.585, .655, -.17), (.024, .02, .03), .004); B.box(pid, 'plastic_black', (1.55, .65, -.07), (.022, .03, .022), .004)

def wipers(B):
    """雨刷：刷片貼著擋風玻璃下緣，位置是照片反推的（左 = 駕駛側較長）"""
    from body_surface import WS, WSB, CAR
    dy = 0 if CAR == 'f30' else WSB[0][1] - .975      # 玻璃下緣的高度差
    pid = 'body.wipers'
    def on(z, y):   # 玻璃上高度 y 的點
        xs = np.linspace(.70, 1.06, 90); ys = WS(xs, np.full(90, abs(z))); return float(np.interp(-y, -ys, xs))
    for z0, z1, zp in ((-.52, .07, -.50), (.10, .56, .02)):
        zs = np.linspace(z0, z1, B.lod(14, 8, 4)); y = lambda z: 1.004 + dy + .012 * abs(z)
        P = [(on(z, y(z)) + .004, y(z) + .006, z) for z in zs]
        B.tube(pid, 'rubber', P, .0045, n=B.lod(8, 6, 4), flat=.8)
        B.tube(pid, 'plastic_black', [(a + .003, b + .008, c) for a, b, c in P[1:-1] if 1] if len(P) > 4 else P, .008, n=B.lod(10, 6, 4), flat=.55)
        m = (z0 + z1) / 2; q = (on(m, y(m)) + .010, y(m) + .022, m); a = (on(zp, .985 + dy) + .024, .978 + dy, zp)
        B.tube(pid, 'plastic_black', [a, (a[0] - .006, a[1] + .022, zp + (m - zp) * .2), ((a[0] * .4 + q[0] * .6), q[1] + .004, zp + (m - zp) * .6), q], .0085, n=B.lod(10, 6, 4), flat=.6)
        B.lathe(pid, 'plastic_black', a, [(.019, -.016), (.018, .012), (.013, .016), (0, .017)], n=B.lod(24, 14, 8))

ALL = [wipers, engine_cover, filler_cap, airbox, oil_filter, tank, cowl, seal, support, structure, harness]
if __name__ == '__main__':
    # 引擎蓋高度不同的車要各做一包：CAR=f32 python scripts/blender/build_bay.py → bay_f32.*.glb
    out, car = os.environ.get('BODY_OUT', OUT), os.environ.get('CAR', 'f30'); name = 'bay' if car == 'f30' else f'bay_{car}'
    for d in (sys.argv[1:] or ['high', 'mid', 'low']):
        B = Build(d)
        for f in ALL: f(B)
        B.export(os.path.join(out, f'{name}.{d}.glb'))
