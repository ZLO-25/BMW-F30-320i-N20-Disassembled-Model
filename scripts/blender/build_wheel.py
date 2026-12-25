"""
輪圈與輪胎（Blender 建模）→ public/models/wheel.<high|mid|low>.glb

    python scripts/blender/build_wheel.py [high mid low]      （多需要一個套件：pip install shapely）
    npm run models:pack

節點：wheel_front（225/45 R18）、wheel_rear（255/40 R18）。輪面朝 +Z，左側輪在資料裡轉 180°。

尺寸從哪來（ZL 實車側面照，用官方軸距 2,810 mm 當比例尺，1 px ≈ 1.67 mm）：
    輪圈外緣 r ≈ 246 mm、輻條伸到 r ≈ 243 mm、螺絲孔圓 r ≈ 60 mm、中心蓋 r ≈ 33 mm
    後輪胎側面的字讀得出 255/40 ZR 18；前輪那一段沒拍到，用 225/45 R18（michelin_f30_320i_sizes 的成對尺寸）
深度方向（輪轂凹多深、桶身形狀、胎紋）照片量不到，是照外觀擬的。不放任何廠牌字樣，中心蓋是素面。

    正面（一組雙輻）                      剖面（z 往右 = 車外）
        ╱╲   ╱╲   ← 輻條兩根，到輪圈          胎面 ┌──╥──╥──┐
        ││   ││     幾乎平行                  胎側 ╰╮        ╭╯
        │╰─╮╭╯│   ← 靠近輪轂時往內收              輪圈 ╰─┐ 輻條 ╱ ← 外緣最凸
         ╲ ││ ╱      中間留一條細縫                     └────╱   ← 輪轂往內凹 3.5 cm
           ◉ ○    ← 中心蓋、五個螺絲孔
"""
import sys, os, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_bay import MATS, OUT, PARTS, ss
from build_body import Body, Me, nrm, grid
from shapely.geometry import Point, Polygon, MultiPolygon
from shapely.ops import unary_union
from shapely import contains_xy
from mathutils.geometry import delaunay_2d_cdt

MATS.update({
    'wheel_black': ((.0125, .0125, .0135), .30, 0), 'wheel_barrel': ((.010, .010, .011), .42, 0), 'wheel_cap': ((.02, .02, .022), .18, 0), 'wheel_trim': ((.60, .61, .62), .22, 1),
    'wheel_bolt': ((.07, .07, .075), .38, 1), 'tyre_rubber': ((.0165, .0165, .0170), .78, 0), 'tyre_tread': ((.0135, .0135, .0138), .92, 0), 'tyre_mark': ((.030, .030, .031), .72, 0),
})
R0 = .3300                      # 輪胎自由半徑（225/45 R18 = 329.9 mm、255/40 R18 = 330.6 mm，取同一個值）
FLANGE = .2461                  # 18 吋輪圈外緣（胎唇座 228.6 + 緣高 17.5 mm）
DROP = .0185                    # 零件原點（y 0.345）到輪心的落差：讓輪胎剛好貼地
SMOOTH = False      # True：正面的法線由高度函式算（F32），不看三角形
RINGS, BEVEL = ([.0008, .0022], [.0018], []), ([0, .0008, .0022], [.0016, .00045, 0])      # 正面邊緣的倒角
LUG, MAT_F, MAT_W, MAT_B = .5, 'wheel_black', 'wheel_black', 'wheel_barrel'      # 螺絲孔在兩組輻條中間（.5）或正對輻條（0）；正面與側壁的材質。F32 在 build_wheel_f32.py 覆寫
FACE = .1165                    # 輪圈外緣平面離零件原點的距離（車外方向）

def rot(P, a):
    c, s = math.cos(a), math.sin(a); return np.stack([P[..., 0] * c - P[..., 1] * s, P[..., 0] * s + P[..., 1] * c], -1)
def nrm_mesh(V, F, ang=None):
    """面積加權的平滑法線"""
    f = V[F]; n = np.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0]); N = np.zeros_like(V)
    for k in range(3): np.add.at(N, F[:, k], n)
    return nrm(N)
def lathe(prof, n, a=None):
    """(r, z) 截面繞 z 軸轉一圈；同一點寫兩次 = 銳邊"""
    p = np.array(prof, float); a = np.linspace(0, 2 * np.pi, n + 1) if a is None else a; out = []
    cut = [0] + [i + 1 for i in range(len(p) - 1) if np.allclose(p[i], p[i + 1])] + [len(p)]
    for i, j in zip(cut, cut[1:]):
        q = p[i:j]
        if len(q) < 2: continue
        P = np.stack([np.cos(a)[:, None] * q[:, 0], np.sin(a)[:, None] * q[:, 0], np.broadcast_to(q[:, 1], (len(a), len(q)))], -1)
        m = grid(P); d = np.gradient(q, axis=0); nr, nz = d[:, 1], -d[:, 0]; N = np.stack([np.cos(a)[:, None] * nr, np.sin(a)[:, None] * nr, np.broadcast_to(nz, (len(a), len(q)))], -1); m.N = nrm(N.reshape(-1, 3)); out.append(m)
    return out

# ───────────────────────── 輪圈正面：2D 外形 + 高度 ─────────────────────────
Rk = np.array([.050, .066, .080, .100, .120, .145, .200, .2435])
OFF = np.array([.0098, .0105, .0118, .0150, .0215, .0252, .0276, .0294])      # 輻條中心線離這組中線的距離
WID = np.array([.0150, .0150, .0154, .0185, .0225, .0252, .0278, .0300])      # 輻條寬
def legs(k, grow=0.):
    r = np.linspace(.045, .2435, 46); o, w = np.interp(r, Rk, OFF), np.interp(r, Rk, WID) / 2 + grow; ps = []
    for s in (1, -1): ps.append(Polygon(rot(np.r_[np.stack([s * o - w, r], 1), np.stack([s * o + w, r], 1)[::-1]], k * 2 * math.pi / 5)).buffer(0))
    return ps
def face_outline():
    L = [p for k in range(5) for p in legs(k)]
    hub = Point(0, 0).buffer(.0985, 64)
    # 兩組輻條之間的窗：靠輪轂那一側是往內凹的圓弧
    s = unary_union([hub, *L]).buffer(.010, 16).buffer(-.010, 16)
    rim = Point(0, 0).buffer(.2435, 128); s = s.intersection(rim)
    slit = [Polygon(rot(np.array([[-.0034, .100], [.0034, .100], [.0050, .108], [.0118, .128], [.0135, .150], [.0145, .2255], [-.0145, .2255], [-.0135, .150], [-.0118, .128], [-.0050, .108]]), k * 2 * math.pi / 5)).buffer(-.002, 8).buffer(.002, 8) for k in range(5)]
    s = s.difference(unary_union(slit)); lug = [Point(*rot(np.array([0, .060]), (k + .5) * 2 * math.pi / 5)).buffer(.0172, 20) for k in range(5)]
    return s.difference(unary_union(lug)), unary_union(L)
def face_z(x, y, L):
    """正面的高度（0 = 輪圈外緣平面）：輪轂凹、輻條往外升、螺絲孔之間的底再低一點"""
    r = np.hypot(x, y); z = np.interp(r, [0, .050, .070, .090, .112, .135, .200, .2435], [-.0375, -.0375, -.0370, -.0320, -.0205, -.0135, -.0060, -.0030])
    a = np.arctan2(x, y); k = np.round(a / (2 * math.pi / 5)); b = a - k * 2 * math.pi / 5; u = r * np.sin(b)      # 離這組中線的側向距離
    o, w = np.interp(r, Rk, OFF), np.interp(r, Rk, WID); d = np.abs(u) - o - w / 2                                     # > 0：在輻條外側（螺絲孔那一塊）
    web = ss(0, .011, d) * ss(.052, .066, r); z = z * (1 - web) + web * np.interp(r, [.05, .070, .100], [-.0375, -.0415, -.0500])
    z -= .0075 * ss(.0015, .0045, -(np.abs(u) - (o - w / 2))) * ss(.052, .058, r) * (r < .103)                           # 兩根輻條之間的細槽
    t = np.clip((np.abs(u) - o) / (w / 2 + 1e-9), -1, 1); z += np.where(web < .5, .0016 * t * ss(.09, .13, r), 0)      # 輻條面微微外高內低
    return z
def rim_face(B):
    S, _ = face_outline(); h = B.lod(.0050, .0080, .014); e = B.lod(*RINGS)
    def ringpts(c):
        n = max(8, int(c.length / h)); return np.array([c.interpolate(t, normalized=True).coords[0] for t in np.linspace(0, 1, n, endpoint=False)])
    V, E, D = [], [], []
    def addring(P, d): i = len(V); V.extend(P.tolist()); D.extend([d] * len(P)); E.extend([(i + j, i + (j + 1) % len(P)) for j in range(len(P))])
    outer = []
    geo = S if S.geom_type == 'Polygon' else max(S.geoms, key=lambda g: g.area)
    for c in [geo.exterior, *geo.interiors]: P = ringpts(c.simplify(1e-4)); outer.append(P); addring(P, 0.)
    base = Polygon(outer[0], outer[1:])
    for d in e:
        q = base.buffer(-d, join_style=2)
        for g in (q.geoms if isinstance(q, MultiPolygon) else [q]):
            for c in [g.exterior, *g.interiors]: addring(ringpts(c), d)
    g = B.lod(.0085, .013, .024); xx, yy = np.meshgrid(np.arange(-.25, .25, g), np.arange(-.25, .25, g * .866)); xx[1::2] += g / 2; inner = base.buffer(-(e[-1] if e else 0) - g * .45); k = contains_xy(inner, xx, yy); V.extend(np.stack([xx[k], yy[k]], 1).tolist()); D.extend([.01] * int(k.sum()))
    v, _, f, ov, _, _ = delaunay_2d_cdt([tuple(p) for p in V], E, [], 0, 1e-6); P = np.array([tuple(p) for p in v]); F = np.array([t for t in f if len(t) == 3]); c = P[F].mean(1); F = F[contains_xy(base, c[:, 0], c[:, 1])]
    dd = np.array([min(D[i] for i in o) if o else .01 for o in ov]); z = face_z(P[:, 0], P[:, 1], None)
    z -= np.interp(dd, *BEVEL) if B.d != 'low' else 0
    M = np.stack([P[:, 0], P[:, 1], z], 1); f3 = M[F]; fl = np.cross(f3[:, 1] - f3[:, 0], f3[:, 2] - f3[:, 0])[:, 2] < 0; F[fl] = F[fl][:, ::-1]
    top = Me(M, nrm_mesh(M, F) if not SMOOTH else analytic(base, P, z), F); walls = []
    for P in outer:                                                                  # 往內的側壁（帶一點拔模角）
        Q = np.vstack([P, P[:1]]); t = nrm(np.gradient(Q, axis=0)); t[0] = t[-1] = nrm(t[0] + t[-1]); n = np.stack([t[:, 1], -t[:, 0]], 1); s = 1 if contains_xy(base, *(Q[0] - n[0] * 1e-4)) else -1; n = n * s
        zt = face_z(Q[:, 0], Q[:, 1], None) - (BEVEL[1][0] if B.d != 'low' else 0); r = np.hypot(*Q.T); dep = np.interp(r, [.05, .10, .20, .2435], [.020, .030, .034, .030]); lv = B.lod([0, .35, 1], [0, 1], [0, 1])
        G = np.stack([np.c_[Q + n * .10 * dep[:, None] * k, zt - dep * k] for k in lv], 1); w = grid(G); w.N = nrm(np.repeat(np.c_[n, np.full(len(n), .10)], len(lv), 0)); walls.append(w)
    return top, walls

def analytic(base, P, z, h=2e-4):
    import shapely
    edge = base.boundary
    def Z(q):
        pt = shapely.points(q); d = shapely.distance(edge, pt); d = np.where(shapely.contains_xy(base, q[:, 0], q[:, 1]), d, 0); return face_z(q[:, 0], q[:, 1], None) - np.interp(d, *BEVEL)
    gx, gy = ((Z(P + o) - Z(P - o)) / (2 * h) for o in (np.array([h, 0]), np.array([0, h]))); return nrm(np.stack([-gx, -gy, np.ones(len(P))], 1))
def rim(B, pid, width, turn):
    """turn：輪圈停在哪個角度（照 ZL 側面照，前後輪不同才自然）"""
    f = FACE; n = B.lod(120, 64, 32); put = lambda m, mt: B.put(pid, mt, sh(m), None, False)
    c_, s_ = math.cos(math.radians(turn)), math.sin(math.radians(turn)); Rz = np.array([[c_, s_, 0], [-s_, c_, 0], [0, 0, 1]])
    def sh(m): m.V = m.V @ Rz + [0, -DROP, f]; m.N = m.N @ Rz; return m
    top, walls = rim_face(B); put(top, MAT_F)
    for w in walls: put(w, MAT_W)
    # 外緣 + 往內的斜唇（照片裡輻條之間看得到的兩圈亮線就是這兩道轉折）
    lip = [(.2440, -.0110), (.2461, -.0085), (.2463, -.0030), (.2452, -.0006), (.2436, 0), (.2412, -.0004), (.2394, -.0020), (.2378, -.0058), (.2366, -.0085), (.2335, -.0135), (.2272, -.0205), (.2235, -.0245), (.2205, -.0290)]
    lip = B.lod(lip, lip[::2], lip[1::4] + [lip[-1]]); [put(m, MAT_F) for m in lathe(lip[::-1], n)]
    b = width; bar = [(.2205, -.0290), (.2140, -.0400), (.2095, -.0560), (.2070, -.0800), (.2050, -.1100), (.2050, -b + .045), (.2120, -b + .025), (.2205, -b + .012), (.2300, -b + .004), (.2461, -b)]
    [put(m, MAT_B) for m in lathe(B.lod(bar, bar[::2] + [bar[-1]], [bar[0], bar[4], bar[-1]])[::-1], n)]
    # 桶身外側（拆下來從背面看）
    [put(m, 'wheel_barrel') for m in lathe([(.2461, -b - .002), (.2286, -b + .006), (.2100, -b + .040), (.2110, -.050), (.2286, -.022), (.2440, -.0110)], B.lod(72, 36, 24))]
    # 輪轂背面的安裝盤
    [put(m, 'wheel_barrel') for m in lathe([(.036, -.072), (.080, -.072), (.080, -.072), (.0975, -.060), (.0985, -.052)], B.lod(48, 28, 16))]
    # 螺絲孔裡的螺絲、孔底；中心蓋（素面）
    for k in range(5):
        c = rot(np.array([0, .060]), (k + LUG) * 2 * math.pi / 5); at = np.array([*c, 0])
        def mv(m, dz=0): m.V = m.V + at + [0, 0, dz]; return m
        for m in lathe([(0, -.0620), (.0172, -.0620)][::-1], B.lod(20, 12, 8)): put(mv(m), 'wheel_barrel')
        for m in lathe([(.0148, -.0615), (.0148, -.0585), (.0148, -.0585), (.0108, -.0565)][::-1][::-1], B.lod(20, 12, 8)): put(mv(m), 'wheel_bolt')
        if B.d != 'low':
            for m in lathe([(.0096, -.0580), (.0096, -.0465), (.0096, -.0465), (.0088, -.0455), (.0088, -.0455), (0, -.0455)], 6): put(mv(m), 'wheel_bolt')
    for m in lathe([(.0350, -.0385), (.0345, -.0345), (.0338, -.0338)], B.lod(48, 28, 14)): put(m, MAT_W)
    for m in lathe([(.0338, -.0338), (.0331, -.0332), (.0325, -.0335)], B.lod(48, 28, 14)): put(m, 'wheel_trim')
    for m in lathe([(.0325, -.0336), (.0220, -.0322), (.0110, -.0315), (0, -.0313)], B.lod(48, 28, 14)): put(m, 'wheel_cap')
    # 氣嘴
    if B.d == 'high':
        a = math.radians(-58); p0, p1 = np.array([.2110 * math.cos(a), .2110 * math.sin(a), -.046]), np.array([.196 * math.cos(a), .196 * math.sin(a), -.030])
        from build_body import tube
        put(tube([p0, (p0 + p1) / 2, p1], .0032, 8), 'wheel_trim')

def tyre(B, pid, sec):
    """sec：輪胎斷面寬。前後輪的外側面在同一平面，比較寬的部分往車內長"""
    hw = sec / 2; zc = FACE + .0025 - hw; n = B.lod(120, 64, 36); sh = lambda m: Me(m.V + [0, -DROP, 0], m.N, m.F)
    crown = lambda t: R0 - .0034 * t ** 2                    # 胎面微微中間高
    side = [(.2400, -.0130), (.2475, -.0105), (.2520, -.0062), (.2560, -.0012), (.2595, .0016), (.2640, .0024), (.2685, .0014), (.2715, .0004), (.2750, .0004), (.2830, .0016), (.2838, .0016), (.2842, .0006)]; band = [(.2842, .0006), (.2960, -.0002), (.3078, -.0026), (.3084, -.0030), (.3090, -.0018)]
    ins = [side[0], side[3], side[5], (.2838, .0016), band[-1]]
    if B.d != 'high': side = side[::2] + [side[-1]] if B.d == 'mid' else [side[0], side[4], side[-1]]; band = [band[0], band[2], band[-1]] if B.d == 'mid' else [band[0], band[-1]]
    shoulder = [(.3090, -.0018), (.3150, -.0050), (.3205, -.0098), (.3246, -.0160), (.3268, -.0225), (.3282, -.0300)]
    if B.d == 'low': shoulder = [shoulder[0], shoulder[2], shoulder[-1]]
    edge = hw - .0300; gz = [.62 * edge, .20 * edge]; gw = .0052
    for q, mt in ((side, 'tyre_rubber'), (band, 'tyre_tread')): [B.put(pid, mt, sh(m), None, False) for m in lathe([(r, zc + hw + z) for r, z in q], n)]
    [B.put(pid, 'tyre_rubber', sh(m), None, False) for m in lathe([(r, zc - hw - z) for r, z in ins[::-1]], B.lod(60, 36, 24))]
    # 中間胎面：四條縱溝
    zs = []
    for c in (gz[0], gz[1], -gz[1], -gz[0]): zs += [c + gw / 2, c - gw / 2]
    pts = [(crown(1) , edge)]
    if B.d != 'low':
        for a_, b_ in zip(zs[::2], zs[1::2]): ra, rb = crown(a_ / hw), crown(b_ / hw); pts += [(ra, a_), (ra, a_), (ra - .0065, a_ - .0007), (ra - .0065, a_ - .0007), (rb - .0065, b_ + .0007), (rb - .0065, b_ + .0007), (rb, b_), (rb, b_)]
    pts += [(crown(1), -edge)]
    [B.put(pid, 'tyre_tread', sh(m), None, False) for m in lathe([(r, zc + z) for r, z in pts], n)]
    # 胎肩：每 4.5° 一道斜的橫溝（照片量的間距）
    # 車內側的胎肩平常看不到，只做光滑面
    for s in ((1, -1) if B.d == 'low' else (-1,)): [B.put(pid, 'tyre_tread', sh(m), None, False) for m in lathe([(r, zc + s * (hw + z)) for r, z in shoulder][::s], B.lod(60, 36, n))]
    if B.d != 'low':
        N = 80; st = 2 * math.pi / N; t = np.array([0, .045, .075, .925, .955]) if B.d == 'high' else np.array([0, .1, .9]); g = np.array([1, 1, 0, 0, 1.]) if B.d == 'high' else np.array([1, 0, 0.]); T = (np.arange(N)[:, None] + t).ravel(); G = np.tile(g, N); T = np.r_[T, N] * st; G = np.r_[G, G[0]]
        S = np.array(shoulder); S = S if B.d == 'high' else S[[0, 2, 4, 5]]; dep = .0052 * ss(.311, .3155, S[:, 0]); sl = (S[:, 1] - S[0, 1]) * 1.1
        for s in (1,):
            A = T[:, None] + sl[None] * s; r = S[None, :, 0] - G[:, None] * dep; z = zc + s * (hw + S[:, 1] - .0); P = np.stack([r * np.cos(A), r * np.sin(A), np.broadcast_to(z, r.shape)], -1); m = grid(P)
            f = m.V[m.F]; k = (np.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0]) * (m.V[m.F].mean(1) * [1, 1, 0])).sum(1).sum() < 0
            if k: m.F = m.F[:, ::-1]
            # 平面法線：溝壁才會利落
            v = m.V[m.F].reshape(-1, 3); fn = nrm(np.cross(v[1::3] - v[::3], v[2::3] - v[::3])); m = Me(v, np.repeat(fn, 3, 0), np.arange(len(v)).reshape(-1, 3)); B.put(pid, 'tyre_tread', sh(m), None, False)
    # 胎側的規格字（尺寸，不是廠牌）
    if B.d == 'high': mark(B, pid, '255/40 ZR 18' if sec > .24 else '225/45 R18', zc + hw, sh)

def mark(B, pid, txt, z0, sh):
    import bpy
    for a0 in (-math.pi / 2, math.pi / 2):
        cu = bpy.data.curves.new('t', 'FONT'); cu.body = txt; cu.size = .019; cu.align_x = 'CENTER'; cu.resolution_u = 1; o = bpy.data.objects.new('t', cu); B.sc.collection.objects.link(o)
        me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); me.calc_loop_triangles(); V = np.array([v.co[:2] for v in me.vertices]); F = np.array([t.vertices[:] for t in me.loop_triangles]); bpy.data.objects.remove(o)
        r = .2895 + V[:, 1]; a = -V[:, 0] / .296; z = z0 + np.interp(r, [.2842, .2960, .3078], [.0006, -.0002, -.0026]) + .0005
        th = a + math.pi / 2; P = np.stack([r * np.cos(th), r * np.sin(th), z], 1)
        c, s = math.cos(a0 - math.pi / 2), math.sin(a0 - math.pi / 2); P = np.stack([P[:, 0] * c - P[:, 1] * s, P[:, 0] * s + P[:, 1] * c, P[:, 2]], 1)
        B.put(pid, 'tyre_mark', sh(Me(P, np.tile([0., 0, 1], (len(P), 1)), F)), None, False)

if __name__ == '__main__':
    out = os.environ.get('BODY_OUT', OUT)
    for n in ('wheel_front', 'wheel_rear'): PARTS[n] = {'position': {'x': 0, 'y': 0, 'z': 0}, 'parent': None}
    for d in ([a for a in sys.argv[1:] if a in ('high', 'mid', 'low')] or ['high', 'mid', 'low']):
        B = Body(d)
        # 寬度：斷面寬 = 輪胎規格；輪圈寬 8J / 8.5J 是這個胎寬的常見搭配，ZL 實車的 J 值與 ET 還沒查到（示意）
        rim(B, 'wheel_front', .215, 24); tyre(B, 'wheel_front', .225)
        rim(B, 'wheel_rear', .228, 55); tyre(B, 'wheel_rear', .255)
        B.flush(); B.export(os.path.join(out, f'wheel.{d}.glb'))
