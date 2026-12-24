"""
鑄件 / 鍛件 / 沖壓件用的「距離場」建模小工具。

為什麼不用方塊拼：真的鑄件沒有銳利的內角，兩塊肉相接的地方都是圓角。距離場可以直接算出這種圓角：

    兩個形狀各算「離表面多遠」─► 平滑取小（U）─► 接縫自動長出圓角 ─► marching cubes 變網格 ─► 減面
        d1, d2                     k = 圓角大小

每個形狀是 F(函式, 下界, 上界)，輸入 (n, 3) 整車座標，輸出距離（裡面是負的）。單位：公尺。
"""
import numpy as np
from build_bay import sdf as sdf2

class F:
    def __init__(s, f, lo, hi): s.f, s.lo, s.hi = f, np.asarray(lo, float), np.asarray(hi, float)
    def __call__(s, P): return s.f(P)
    def __sub__(s, o): return cut(s, o, .0015)
    def __add__(s, o): return U(.006, s, o)

A = lambda v: np.asarray(v, float)
AX = {'x': 0, 'y': 1, 'z': 2}
def basis(axis):
    """axis：'x' / 'y' / 'z' 或方向向量 → 三個互相垂直的單位向量（第一個是軸）"""
    a = np.eye(3)[AX[axis]] if isinstance(axis, str) else A(axis) / np.linalg.norm(axis)
    b = np.cross(a, [0, 1, 0] if abs(a[1]) < .9 else [1, 0, 0]); b /= np.linalg.norm(b); return a, b, np.cross(a, b)

def sph(c, r): c = A(c); return F(lambda P: np.linalg.norm(P - c, axis=1) - r, c - r, c + r)
def cap(a, b, r, r2=None):
    """膠囊；r2 = 另一端半徑"""
    a, b = A(a), A(b); r2 = r if r2 is None else r2; e = b - a; q = e @ e; m = max(r, r2)
    def f(P): t = np.clip((P - a) @ e / q, 0, 1); return np.linalg.norm(P - a - t[:, None] * e, axis=1) - (r + (r2 - r) * t)
    return F(f, np.minimum(a, b) - m, np.maximum(a, b) + m)
def cyl(c, axis, r, h, rd=.002, r2=None):
    """圓柱（c = 中心，h = 全長，rd = 邊緣圓角，r2 = 軸正端半徑）"""
    c = A(c); a, _, _ = basis(axis); r2 = r if r2 is None else r2; m = np.hypot(max(r, r2), h / 2)
    def f(P):
        q = P - c; t = q @ a; R = np.linalg.norm(q - t[:, None] * a, axis=1); rr = r + (r2 - r) * np.clip(t / h + .5, 0, 1)
        dx, dy = R - rr + rd, np.abs(t) - h / 2 + rd; return np.minimum(np.maximum(dx, dy), 0) + np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) - rd
    ext = np.abs(a) * h / 2 + np.sqrt(np.maximum(1 - a * a, 0)) * max(r, r2); return F(f, c - ext, c + ext)
def box(c, s, rd=.004, rot=None):
    """圓角方塊（s = 全長）；rot = 3×3 旋轉矩陣（列 = 自己的 x, y, z 軸方向）"""
    c, h = A(c), A(s) / 2; R = np.eye(3) if rot is None else A(rot)
    def f(P): q = np.abs((P - c) @ R.T) - h + rd; return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - rd
    ext = np.abs(R.T) @ h; return F(f, c - ext, c + ext)
def ry(d): t = np.radians(d); return np.array([[np.cos(t), 0, -np.sin(t)], [0, 1, 0], [np.sin(t), 0, np.cos(t)]])
def rz(d): t = np.radians(d); return np.array([[np.cos(t), np.sin(t), 0], [-np.sin(t), np.cos(t), 0], [0, 0, 1]])
def rx(d): t = np.radians(d); return np.array([[1, 0, 0], [0, np.cos(t), np.sin(t)], [0, -np.sin(t), np.cos(t)]])
def tor(c, axis, R, r, flat=1.):
    """圓環；flat > 1 = 沿軸方向拉長"""
    c = A(c); a, _, _ = basis(axis)
    def f(P): q = P - c; t = q @ a; return np.hypot(np.linalg.norm(q - t[:, None] * a, axis=1) - R, t / flat) - r
    ext = np.abs(a) * r * flat + np.sqrt(np.maximum(1 - a * a, 0)) * (R + r); return F(f, c - ext - .001, c + ext + .001)
def curve(pts, n=10):
    """Catmull-Rom 加密"""
    P = A(pts)
    if len(P) < 3: return P
    Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]]); C = []
    for i in range(1, len(Q) - 2):
        for t in np.linspace(0, 1, n, endpoint=False):
            a, b, c, e = Q[i - 1:i + 3]; C.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - e) * t * t + (3 * b - a - 3 * c + e) * t ** 3))
    return np.vstack([C, P[-1:]])
def pipe(pts, r, n=8, sec=None):
    """沿曲線的管 / 樑。r：半徑或每個控制點的半徑。sec=(寬向, 寬, 高, 圓角)：改成方形截面，寬向 = 截面寬度朝向"""
    P = A(pts); R = np.broadcast_to(np.asarray(r, float), len(P)); C = curve(np.c_[P, R], n) if len(P) > 2 else np.c_[P, R]; Q, R = C[:, :3], C[:, 3]
    m = R.max() if sec is None else np.hypot(np.max(sec[1]), np.max(sec[2])) / 2
    if sec is not None:
        up = A(sec[0]); W, H = (np.interp(np.linspace(0, 1, len(Q)), np.linspace(0, 1, np.size(v)), np.ravel(v)) if np.size(v) > 1 else np.full(len(Q), float(np.ravel(v)[0])) for v in sec[1:3]); T = np.gradient(Q, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]
        B = up - (T @ up)[:, None] * T; B /= np.linalg.norm(B, axis=1)[:, None]; N = np.cross(T, B)
    def f(X):
        best = np.full(len(X), 1e9); k = np.zeros(len(X), int); tt = np.zeros(len(X)); X0, X1 = X.min(0), X.max(0); g = [gap(np.minimum(Q[i], Q[i + 1]), np.maximum(Q[i], Q[i + 1]), X0, X1) - (R[i:i + 2].max() if sec is None else 0) for i in range(len(Q) - 1)]
        for i in np.argsort(g, kind='stable'):
            if g[i] > best.max(): break
            e = Q[i + 1] - Q[i]; t = np.clip((X - Q[i]) @ e / (e @ e), 0, 1); d = np.linalg.norm(X - Q[i] - t[:, None] * e, axis=1)
            if sec is None: d = d - (R[i] + (R[i + 1] - R[i]) * t)
            w = d < best; best = np.where(w, d, best); k[w] = i; tt[w] = t[w]
        if sec is None: return best
        t = tt[:, None]; c = Q[k] * (1 - t) + Q[k + 1] * t; b = B[k] * (1 - t) + B[k + 1] * t; n_ = N[k] * (1 - t) + N[k + 1] * t; tg = np.cross(b, n_); q = X - c; rd = sec[3]
        w, h = W[k] * (1 - tt) + W[k + 1] * tt, H[k] * (1 - tt) + H[k + 1] * tt
        end = ((k == 0) & (tt <= 0)) | ((k == len(Q) - 2) & (tt >= 1))      # 只有兩端才封口；中間轉彎處不能算進去，不然會長出一圈圈的皺摺
        u = np.stack([np.abs((q * b).sum(1)) - w / 2 + rd, np.abs((q * n_).sum(1)) - h / 2 + rd, np.where(end, np.abs((q * tg).sum(1)) + rd - .001, -9.)], 1)
        return np.linalg.norm(np.maximum(u, 0), axis=1) + np.minimum(u.max(1), 0) - rd
    return F(f, Q.min(0) - m, Q.max(0) + m)
def plate(poly, axis, y0, y1, rd=.002):
    """平板：poly 是另外兩軸的輪廓。axis='y' → (x, z)；'x' → (z, y)；'z' → (x, y)"""
    P2 = A(poly); i = AX[axis]; u, v = {1: (0, 2), 0: (2, 1), 2: (0, 1)}[i]; mid, h = (y0 + y1) / 2, abs(y1 - y0) / 2
    def f(P): dx, dy = -sdf2(P2, P[:, u], P[:, v]) + rd, np.abs(P[:, i] - mid) - h + rd; return np.minimum(np.maximum(dx, dy), 0) + np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) - rd
    lo, hi = np.zeros(3), np.zeros(3); lo[i], hi[i] = min(y0, y1), max(y0, y1); lo[[u, v]], hi[[u, v]] = P2.min(0), P2.max(0); return F(f, lo, hi)

def gap(lo, hi, P0, P1):
    """兩個外框之間的最短距離。整批點都離某個形狀很遠時，那個形狀不用算（速度差 5–10 倍）"""
    return np.linalg.norm(np.maximum(np.maximum(lo - P1, P0 - hi), 0))
def smin(a, b, k): h = np.maximum(k - np.abs(a - b), 0) / k; return np.minimum(a, b) - h * h * k * .25
def U(k, *fs):
    """平滑聯集：k = 接縫圓角"""
    fs = [f for f in fs if f is not None]
    def g(P):
        P0, P1 = P.min(0), P.max(0); g_ = [gap(f.lo, f.hi, P0, P1) for f in fs]; o = np.argsort(g_, kind='stable'); d = fs[o[0]](P); m = d.max()
        for i in o[1:]:
            if g_[i] > m + k: continue
            d = smin(d, fs[i](P), k) if k > 0 else np.minimum(d, fs[i](P)); m = d.max()
        return d
    return F(g, np.min([f.lo for f in fs], 0) - k * .3, np.max([f.hi for f in fs], 0) + k * .3)
def cut(a, b, k=.0015):
    def g(P): d = a(P); return d if gap(b.lo, b.hi, P.min(0), P.max(0)) > k - d.min() else -smin(-d, b(P), k)
    return F(g, a.lo, a.hi)
def cuts(a, *bs, k=.0015):
    for b in bs: a = cut(a, b, k)
    return a
def isect(a, b, k=.0015): return F(lambda P: -smin(-a(P), -b(P), k), np.maximum(a.lo, b.lo), np.minimum(a.hi, b.hi))
def shell(a, t): return F(lambda P: np.maximum(a(P), -a(P) - t), a.lo, a.hi)
def rep(fn, items): return [fn(*i) if isinstance(i, tuple) else fn(i) for i in items]

def mesh(f, h, tris):
    """→ (V, N, F)。先用粗格找表面附近的區塊，只有那些區塊才細算。tris = 目標面數"""
    from skimage.measure import marching_cubes
    import fast_simplification as fs
    K = 8; lo = f.lo - 2.5 * h; n = np.ceil((f.hi + 2.5 * h - lo) / h / K).astype(int) * K + 1; m = (n - 1) // K
    G = np.stack(np.meshgrid(*[np.arange(k) for k in m], indexing='ij'), -1).reshape(-1, 3); c = f(lo + (G + .5) * K * h); D = np.empty(n, np.float32)
    big = np.kron(c.reshape(m), np.ones((K, K, K), np.float32)); D[...] = 1.; D[:-1, :-1, :-1] = big
    for ax in range(3):
        s = [slice(None)] * 3; s[ax] = -1; q = s.copy(); q[ax] = -2; D[tuple(s)] = D[tuple(q)]
    near = G[np.abs(c) < K * h * .5 * 1.733 * 1.25 + h]; o = np.stack(np.meshgrid(*[np.arange(K + 1)] * 3, indexing='ij'), -1).reshape(-1, 3)
    q = near // 3; near = near[np.lexsort((q[:, 2], q[:, 1], q[:, 0]))]; q = near // 3; st = np.r_[0, np.where((np.diff(q, axis=0) != 0).any(1))[0] + 1, len(near)]      # 一批 = 3×3×3 個相鄰區塊
    for i0, i1 in zip(st[:-1], st[1:]):
        I = (near[i0:i1, None] * K + o[None]).reshape(-1, 3); D[I[:, 0], I[:, 1], I[:, 2]] = f(lo + I * h)
    D[[0, -1]] = np.maximum(D[[0, -1]], h * .01); D[:, [0, -1]] = np.maximum(D[:, [0, -1]], h * .01); D[:, :, [0, -1]] = np.maximum(D[:, :, [0, -1]], h * .01)
    V, T, _, _ = marching_cubes(D, 0., spacing=(h, h, h)); V = (V + lo).astype(np.float32); T = T.astype(np.int32)
    if tris < len(T): V, T = fs.simplify(V, T, target_reduction=1 - tris / len(T), agg=4)
    V = V.astype(float); T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 2] != T[:, 0])]
    e = h * .6; N = np.stack([f(V + d) - f(V - d) for d in np.eye(3) * e], 1); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-12
    a = V[T]; g = np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]); flip = (g * N[T].sum(1)).sum(1).sum() < 0
    if flip: T = T[:, ::-1]; g = -g
    g /= np.linalg.norm(g, axis=1)[:, None] + 1e-12; L = N[T]                                   # 每個角一個法線
    bad = (L * g[:, None]).sum(2) < .72; L = np.where(bad[..., None], g[:, None], L)              # 銳邊：改用面的法線，不要糊過去
    return V, L, T
