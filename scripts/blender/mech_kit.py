"""機械零件共用：在 build_bay 的 Build 上加「距離場鑄件」「旋轉體」「薄板」「左右共用網格」與匯出"""
import bpy, math, os, json, numpy as np
from build_bay import wear, Build as Bay, MATS, PARTS, OUT, origin
from sdf_kit import *

MATS.update({
    'forged': ((.30, .31, .33), .5, 1), 'dark_steel': ((.045, .05, .055), .45, .9), 'cast_iron': ((.09, .10, .11), .8, .7), 'hot_iron': ((.14, .10, .075), .85, .6),
    'plastic_grey': ((.045, .05, .06), .6, 0), 'copper': ((.48, .17, .035), .35, 1), 'ceramic': ((.85, .80, .70), .25, 0),
    # 下面這些名字以 keep_ 開頭：App 保留 GLB 自己的顏色（materialMatch.ts 的 KEEP）
    'keep_disc': ((.40, .405, .41), .36, .55), 'keep_hat': ((.20, .20, .20), .6, .5), 'keep_caliper': ((.25, .255, .26), .5, .75), 'keep_lining': ((.07, .055, .045), .95, .05), 'keep_fluid': ((.80, .77, .66), .55, 0), 'keep_zinc': ((.44, .43, .38), .36, .95),
    'keep_stainless': ((.50, .50, .49), .34, 1), 'keep_heat': ((.27, .21, .16), .38, 1), 'keep_blackcoat': ((.018, .019, .021), .38, .25), 'keep_label': ((.62, .62, .60), .5, 0), 'keep_orange': ((.60, .13, .01), .45, 0),
})

class Mech(Bay):
    """mirror=True 的零件只做右邊（+Z），左邊用同一份網格鏡射，不多佔檔案"""
    def __init__(s, d): super().__init__(d); s.shells = set(); s.k = s.lod(.7, .20, .055); s.hk = s.lod(1, 1.35, 2.2)
    # ── 鑄件 ──
    def cast(s, pid, mat, f, h=.0016, tris=4000):
        V, L, T = mesh(f, h * s.hk, max(60, int(tris * s.k)))
        me = bpy.data.meshes.new('c'); me.from_pydata(np.stack([V[:, 0], -V[:, 2], V[:, 1]], 1).tolist(), [], T.tolist()); me.shade_smooth()
        if len(me.polygons) == len(T): me.normals_split_custom_set(np.stack([L[..., 0], -L[..., 2], L[..., 1]], -1).reshape(-1, 3).tolist())
        s.add(pid, me, mat, normals=True)
    # ── 旋轉體：pts = [(半徑, 沿軸位置)]，c = 軸上的零點 ──
    def turn(s, pid, mat, c, axis, pts, n=None, a0=0., a1=360., ang=32, inv=False):
        n = n or s.lod(40, 20, 12); a, b, w = basis(axis); c = A(c); full = a1 - a0 >= 359.9; ts = np.radians(np.linspace(a0, a1, n, endpoint=not full)) ; m = len(ts); V, F, R = [], [], []
        for r, t in pts:
            if r < 1e-6: R.append([len(V)]); V.append(c + a * t)
            else: R.append(list(range(len(V), len(V) + m))); V += [c + a * t + r * (np.cos(q) * b + np.sin(q) * w) for q in ts]
        for P, Q in zip(R, R[1:]):
            for i in range(m if full else m - 1):
                j = (i + 1) % m; f = list(dict.fromkeys([P[i % len(P)], Q[i % len(Q)], Q[j % len(Q)], P[j % len(P)]]))
                if len(f) > 2: F.append(f)
        if inv != (len(pts) == 2 and pts[1][1] >= pts[0][1]): F = [f[::-1] for f in F]      # 只有兩點（圓片、單層圓筒）：面朝軸的正向 / 朝外
        V = np.array(V); me = bpy.data.meshes.new('t'); me.from_pydata(np.stack([V[:, 0], -V[:, 2], V[:, 1]], 1).tolist(), [], F)
        if len(pts) > 2 and full and not inv:      # 面朝外
            import bmesh; q = bmesh.new(); q.from_mesh(me); bmesh.ops.recalc_face_normals(q, faces=q.faces[:]); q.to_mesh(me); q.free()
        return s.add(pid, me, mat, ang)
    def rod(s, pid, mat, a, b, r, bev=.001, n=None):
        a, b = A(a), A(b); L = np.linalg.norm(b - a); return s.turn(pid, mat, a, b - a, [(0, 0), (r - bev, 0), (r, bev), (r, L - bev), (r - bev, L), (0, L)], n)
    def hexbolt(s, pid, at, axis, af=.015, h=.008, mat='keep_zinc', stem=0., washer=True):
        """六角法蘭螺栓：at = 座面，axis = 頭朝外的方向"""
        if s.d == 'low': return
        r = af / math.sqrt(3)
        if washer: s.turn(pid, mat, at, axis, [(0, 0), (r * 1.45, 0), (r * 1.4, .0016), (r * .9, .0028)], s.lod(20, 10, 6))
        s.turn(pid, mat, at, axis, [(r, .001), (r, h - .001), (r * .86, h), (0, h)], 6, ang=20)
        if stem: a, _, _ = basis(axis); s.rod(pid, mat, A(at) - a * stem, at, af * .33, n=s.lod(12, 8, 6))
    def hose(s, pid, mat, pts, r, **k): return s.tube(pid, mat, [tuple(p) for p in pts], r, **k)
    def clamp(s, pid, at, axis, r, w=.009, mat='steel'):
        if s.d == 'low': return
        s.turn(pid, mat, at, axis, [(r, -w / 2), (r + .0012, -w / 2), (r + .0012, w / 2), (r, w / 2)], s.lod(28, 16, 10)); a, b, _ = basis(axis); s.cast(pid, mat, box(A(at) + b * (r + .004), (.010, .007, .012), .001, np.stack([basis(axis)[2], b, a])), .0012, 160)
    def sheet(s, pid, mat, fn, nu, nv, t=.0015, ang=40):
        """參數曲面 fn(u, v)（0..1 陣列 → (…, 3)），兩面加厚"""
        nu, nv = max(2, int(nu * s.lod(1, .55, .3))), max(2, int(nv * s.lod(1, .55, .3))); u, v = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv), indexing='ij'); P = fn(u, v).reshape(-1, 3); i = np.arange(nu * nv).reshape(nu, nv)
        q = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4); me = bpy.data.meshes.new('s'); me.from_pydata(np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1).tolist(), [], q.tolist()); o = s.add(pid, me, mat, ang); k = o.modifiers.new('s', 'SOLIDIFY'); k.thickness = t; k.offset = 0; return o
    def spring(s, pid, mat, c0, c1, R, wire, turns, flat=1.1):
        """圈狀彈簧：c0、c1 = 兩端圓心；R = 半徑或 (下, 中, 上)；兩端併圈"""
        c0, c1 = A(c0), A(c1); a, b, w = basis(c1 - c0); H = np.linalg.norm(c1 - c0) - 2 * wire; n = int(turns * s.lod(22, 14, 8)); t = np.linspace(0, 1, n + 1); q = t * turns; e = flat / turns
        h = np.interp(t, [0, e, 1 - e, 1], [0, wire * 1.1, H - wire * 1.1, H]) + wire; r = np.full(n + 1, R) if np.isscalar(R) else np.interp(t, np.linspace(0, 1, len(R)), R)
        C = c0 + h[:, None] * a + r[:, None] * (np.cos(q * 2 * np.pi)[:, None] * b + np.sin(q * 2 * np.pi)[:, None] * w); m = s.lod(9, 6, 4); T = np.gradient(C, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]; N = np.cos(q * 2 * np.pi)[:, None] * b + np.sin(q * 2 * np.pi)[:, None] * w; N -= (N * T).sum(1)[:, None] * T; N /= np.linalg.norm(N, axis=1)[:, None]; B = np.cross(T, N)
        g = np.linspace(0, 2 * np.pi, m, endpoint=False); V = (C[:, None] + wire * (np.cos(g)[None, :, None] * N[:, None] + np.sin(g)[None, :, None] * B[:, None])).reshape(-1, 3); F = [(i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j) for i in range(n) for j in range(m)] + [tuple(range(m))[::-1], tuple(range(n * m, n * m + m))]
        me = bpy.data.meshes.new('sp'); me.from_pydata(np.stack([V[:, 0], -V[:, 2], V[:, 1]], 1).tolist(), [], F); s.add(pid, me, mat, 60)
    # ── 匯出 ──
    def export(s, path, tag='MECH'):
        """節點名稱 = 零件 id。右邊零件（結尾 _r）自動多一個鏡射的 _l；網格共用"""
        from mathutils import Matrix
        dg = bpy.context.evaluated_depsgraph_get(); stat = {}
        ems = {}
        for full, mats in s.items.items():      # 'eng.acc.alternator#spin_alternator'：零件底下另外一個會動的節點
            pid, _, sub = full.partition('#'); o0 = origin(pid); left = pid[:-2] + '_l' if not sub and pid.endswith('_r') and pid[:-2] + '_l' in PARTS else None
            if left: assert np.abs(origin(left) - o0 * [1, 1, -1]).max() < 1e-6, f'{pid} 左右原點不對稱'
            e = bpy.data.objects.new(sub or pid, None); s.sc.collection.objects.link(e); el = None; ems[full] = e
            if sub: e.parent = ems[pid]
            if left: el = bpy.data.objects.new(left, None); s.sc.collection.objects.link(el)
            for mn, obs in mats.items():
                for o in obs:
                    if o.modifiers: dg.update(); me = bpy.data.meshes.new_from_object(o.evaluated_get(dg)); me.materials.clear(); me.materials.append(s.mat(mn)); o.modifiers.clear(); o.data = me
                bpy.ops.object.select_all(action='DESELECT')
                for o in obs: o.select_set(True)
                bpy.context.view_layer.objects.active = obs[0]
                if len(obs) > 1: bpy.ops.object.join()
                o = bpy.context.view_layer.objects.active; o.name = f'{sub or pid}-{mn}'; o.data.transform(Matrix.Translation((-o0[0], o0[2], -o0[1]))); o.parent = e
                if pid in s.shells: o['shell'] = True
                if left: l = bpy.data.objects.new(f'{left}-{mn}', o.data); s.sc.collection.objects.link(l); l.parent = el; l.scale = (1, -1, 1)
                stat[pid] = stat.get(pid, 0) + sum(len(p.vertices) - 2 for p in o.data.polygons)
        wear(s)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        bpy.ops.export_scene.gltf(filepath=path, export_yup=True, export_extras=True, export_texcoords=True, export_vertex_color='NONE', export_apply=False, export_animations=False)
        print(f'{tag} {s.d}: {sum(stat.values())} tris, {os.path.getsize(path) // 1024} KB', json.dumps(stat), flush=True)
