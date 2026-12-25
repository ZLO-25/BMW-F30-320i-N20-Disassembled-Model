"""
車身外觀（Blender 建模）→ public/models/body.<high|mid|low>.glb

用法同 build_bay.py：
    python scripts/blender/build_body.py [high mid low]
    npm run models:pack

流程：
    body_surface.py 的平滑曲面 ─► 加上折線／凹陷（disp）─► 用描線（body_curves.json）切出
    車門縫、輪拱、燈、水箱罩、車窗 ─► 邊緣往內折（鈑金厚度）─► 減面 ─► 分零件匯出

body_curves.json：從 ZL 實車照片描的線，投影到曲面後的 3D 座標（p）與展開座標（uy：沿車身周長、高度）。
照片本身不在 repo 裡（含車牌）。不放商標：徽章位置只留素面圓座，車牌是空白板。
"""
import sys, os, json, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_bay import Build as Bay, MATS, ALPHA, OUT, sdf, ss, origin, smooth
from body_surface import *
from body_surface import CAR, X0
from body_light import light
from interior import interior, Mech
import bpy, bmesh

MATS.update({
    'paint_body': ((.80, .80, .78), .3, 0), 'gloss_black': ((.006, .006, .007), .12, 0), 'glass_tint': ((.012, .014, .016), .04, 0),
    'trim_satin': ((.55, .56, .57), .28, 1), 'lamp_lens': ((.10, .11, .12), .03, 0), 'glass_ws': ((.012, .014, .016), .03, 0), 'lamp_bezel': ((.030, .029, .028), .42, .25), 'lamp_lid': ((.50, .51, .53), .30, .85), 'lamp_mirror': ((.62, .63, .65), .16, 1),
    'lamp_ring': ((.42, .44, .47), .2, 0), 'lamp_glass': ((.02, .025, .035), .02, .2), 'lamp_amber': ((.24, .055, .008), .25, 0),
    'tail_red': ((.17, .003, .006), .06, 0), 'tail_glow': ((.62, .010, .012), .15, 0), 'tail_dark': ((.045, .002, .004), .1, 0), 'tail_clear': ((.55, .5, .5), .1, .4),
    'reflector_red': ((.42, .008, .012), .15, 0), 'plate_blank': ((.86, .87, .88), .4, 0), 'badge_seat': ((.10, .10, .11), .25, .6),
})
ALPHA.update({'glass_tint': .84, 'glass_ws': .62})      # App 用 M.tintGlass / M.clearGlass，這裡只給 Blender 預覽
EMIT = {'lamp_ring': ((.8, .9, 1.), .04), 'tail_glow': ((1., .01, .01), .12)}
ALPHA.update({'lamp_lens': .16})
CV = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'body_curves.json' if CAR == 'f30' else f'body_curves_{CAR}.json')))
uy = lambda n: np.array(CV[n]['uy']); p3 = lambda n: np.array(CV[n]['p']); L = PL.L
UA = lambda x, z: float(PL.inv(x, z)[0, 0])

# ───────────────────────── numpy 網格 ─────────────────────────
class Me:
    def __init__(s, V, N, F, A=None): s.V, s.N, s.F, s.A = V, N, F, A or {}
    def cp(s): return Me(s.V.copy(), s.N.copy(), s.F.copy(), {k: v.copy() for k, v in s.A.items()})
def nrm(v): return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)
def grid(P, **A):
    nu, nv = P.shape[:2]; du = np.gradient(P, axis=0); dv = np.gradient(P, axis=1); N = nrm(np.cross(dv, du)).reshape(-1, 3)
    i = np.arange(nu * nv).reshape(nu, nv); a, b, c, d = i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel()
    return Me(P.reshape(-1, 3), N, np.vstack([np.stack([a, c, b], 1), np.stack([a, d, c], 1)]), {k: v.ravel() for k, v in A.items()})
def compact(m):
    u, inv = np.unique(m.F, return_inverse=True); return Me(m.V[u], m.N[u], inv.reshape(-1, 3), {k: v[u] for k, v in m.A.items()})
def clip(m, f, both=False):
    """保留 f > 0；切口正好在 f = 0。both=True：兩邊都留，只在線上補一排頂點（折線才會銳利）"""
    f = np.where(np.abs(f) < 1e-7, 1e-7, f); s = f > 0; k = s[m.F].sum(1); out = [m.F[(k == 3) | (both & (k == 0))]]; E = {}; nv = []; n0 = len(m.V)
    cut = m.F[(k == 1) | (k == 2)]
    if len(cut):
        sg = s[cut]; odd = np.where(sg.sum(1) == 1, sg.argmax(1), (~sg).argmax(1)); r = np.arange(len(cut)); a, b, c = cut[r, odd], cut[r, (odd + 1) % 3], cut[r, (odd + 2) % 3]
        def ep(p, q):
            lo, hi = np.minimum(p, q), np.maximum(p, q); return lo * n0 + hi
        e1, e2 = ep(a, b), ep(a, c); ue, inv = np.unique(np.r_[e1, e2], return_inverse=True); lo, hi = ue // n0, ue % n0; t = (f[lo] / (f[lo] - f[hi]))[:, None]
        i1, i2 = n0 + inv[:len(cut)], n0 + inv[len(cut):]; one = s[a]
        V = np.vstack([m.V, m.V[lo] * (1 - t) + m.V[hi] * t]); N = np.vstack([m.N, nrm(m.N[lo] * (1 - t) + m.N[hi] * t)]); A = {q: np.r_[v, v[lo] * (1 - t[:, 0]) + v[hi] * t[:, 0]] for q, v in m.A.items()}
        tip, base = one | both, ~one | both
        out += [np.stack([a, i1, i2], 1)[tip], np.stack([i1, b, c], 1)[base], np.stack([i1, c, i2], 1)[base]]; m = Me(V, N, m.F, A)
    return compact(Me(m.V, m.N, np.vstack(out), m.A))
def refine(m, fn, size, times=6):
    """線（fn = 到線的距離）經過的地方，把邊切到 size 以下，縫比格子窄時才切得乾淨。共用邊同時切，不留裂縫"""
    for _ in range(times):
        n = len(m.V); dist = np.abs(fn(m.A['u'], m.A['y'], m.V[:, 0])); e = np.stack([m.F[:, [0, 1]], m.F[:, [1, 2]], m.F[:, [2, 0]]], 1); lo, hi = e.min(2), e.max(2); key = lo * n + hi; uq, inv = np.unique(key, return_inverse=True); inv = inv.reshape(-1, 3)
        a, b = uq // n, uq % n; ln = np.linalg.norm(m.V[a] - m.V[b], axis=1); sp = (ln > size) & (np.minimum(dist[a], dist[b]) < .6 * ln + .001); idx = np.full(len(uq), -1); idx[sp] = n + np.arange(sp.sum()); a, b = a[sp], b[sp]
        if not sp.any(): break
        V = np.vstack([m.V, (m.V[a] + m.V[b]) / 2]); N = np.vstack([m.N, nrm(m.N[a] + m.N[b])]); A = {k: np.r_[v, (v[a] + v[b]) / 2] for k, v in m.A.items()}
        M = idx[inv]; c = (M >= 0).sum(1); F = [m.F[c == 0]]; f, q = m.F[c == 3], M[c == 3]; F += [np.stack([f[:, 0], q[:, 0], q[:, 2]], 1), np.stack([q[:, 0], f[:, 1], q[:, 1]], 1), np.stack([q[:, 2], q[:, 1], f[:, 2]], 1), q]
        for k in range(3):   # 第 k 邊 = (k, k+1)
            i, j, l = k, (k + 1) % 3, (k + 2) % 3; s1 = (c == 1) & (M[:, k] >= 0); f, q = m.F[s1], M[s1]; F += [np.stack([f[:, i], q[:, k], f[:, l]], 1), np.stack([q[:, k], f[:, j], f[:, l]], 1)]
            s2 = (c == 2) & (M[:, k] < 0); f, q = m.F[s2], M[s2]; F += [np.stack([f[:, l], q[:, l], q[:, j]], 1), np.stack([q[:, l], f[:, i], f[:, j]], 1), np.stack([q[:, l], f[:, j], q[:, j]], 1)]
        m = Me(V, N, np.vstack(F), A)
    return m
def tidy(m, l, passes=5):
    """收掉切割留下的碎邊（短於 l）：邊緣頂點優先，中心線與焊接線不動，也不讓三角形翻面"""
    for _ in range(passes):
        E = np.unique(np.sort(np.vstack([m.F[:, [0, 1]], m.F[:, [1, 2]], m.F[:, [2, 0]]]), 1), axis=0); ln = np.linalg.norm(m.V[E[:, 0]] - m.V[E[:, 1]], axis=1); k = ln < l; E, ln = E[k], ln[k]
        if not len(E): break
        n = len(m.V); b = border(m); rank = np.zeros(n, int); rank[np.unique(b)] = 1; fix = np.abs(m.V[:, 2]) < 1e-5
        if 'weld' in m.A: fix |= m.A['weld'] > .5
        if 'crease' in m.A: fix |= m.A['crease'] > .99
        rank[fix] += 2; bk = set((np.sort(b, 1) @ [n, 1]).tolist()); used = np.zeros(n, bool); mp = np.arange(n); V = m.V.copy()
        nb = [[] for _ in range(n)]
        for t, f in enumerate(m.F.tolist()):
            for v in f: nb[v].append(t)
        fv = m.V[m.F]; fn = np.cross(fv[:, 1] - fv[:, 0], fv[:, 2] - fv[:, 0])
        for (i, j) in E[np.argsort(ln)].tolist():
            if used[i] or used[j] or min(rank[i], rank[j]) >= 2 or (rank[i] and rank[j] and i * n + j not in bk): continue
            if rank[i] < rank[j]: i, j = j, i          # i 留下、j 併過去
            p = (m.V[i] + m.V[j]) / 2 if rank[i] == rank[j] else m.V[i]; ok = True
            for t in set(nb[i] + nb[j]):
                f = m.F[t]
                if i in f and j in f: continue
                q = [p if v in (i, j) else V[v] for v in f]; c = np.cross(q[1] - q[0], q[2] - q[0])
                if c @ fn[t] <= .2 * (fn[t] @ fn[t]) ** .5 * (c @ c) ** .5 or used[list(f)].any(): ok = False; break
            if ok: V[i] = p; mp[j] = i; used[[i, j]] = True
        F = mp[m.F]; F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 2] != F[:, 0])]; m = compact(Me(V, m.N, F, m.A))
    return m
def join(ms):
    V, N, F, k = [], [], [], 0
    for m in ms: V.append(m.V); N.append(m.N); F.append(m.F + k); k += len(m.V)
    return Me(np.vstack(V), np.vstack(N), np.vstack(F), {'pf': np.concatenate([m.A.get('pf', np.zeros(len(m.V))) for m in ms])})
def off(m, d): m = m.cp(); m.V = m.V + m.N * (d[:, None] if np.ndim(d) else d); return m
def renorm(m):
    a, b, c = (m.V[m.F[:, i]] for i in range(3)); fn = np.cross(b - a, c - a); N = np.zeros_like(m.V)
    for i in range(3): np.add.at(N, m.F[:, i], fn)
    m.N = nrm(N); return m
def border(m):
    e = np.vstack([m.F[:, [0, 1]], m.F[:, [1, 2]], m.F[:, [2, 0]]]); k = np.sort(e, 1); _, i, c = np.unique(k[:, 0] * len(m.V) + k[:, 1], return_index=True, return_counts=True); return e[i[c == 1]]
def join_a(ms):
    m = join(ms); m.A = {k: np.concatenate([q.A[k] for q in ms]) for k in ms[0].A}; return m
def flange(m, depth=.012, r=.0012, mask=None, wall=None):
    """開口邊緣往內折：小圓角 + 直立面。中心線（z = 0）不折。wall：直立面另外收集（板件縫用深色，才看得出縫）"""
    e = border(m); z = np.abs(m.V[:, 2]) < 3e-4; m.V[z, 2] = 0; e = e[~(z[e[:, 0]] & z[e[:, 1]])]
    if 'weld' in m.A: w_ = m.A['weld'] > .5; m.A['pf'] = w_ * 1.; e = e[~(w_[e[:, 0]] & w_[e[:, 1]])]   # 相鄰曲面直接接上的邊
    if mask is not None: e = e[mask(m.V[e].mean(1))]
    if not len(e): return m
    u = np.unique(e); mp = np.full(len(m.V), -1); mp[u] = np.arange(len(u)); t = nrm(m.V[e[:, 1]] - m.V[e[:, 0]]); lat = np.cross(t, m.N[e[:, 0]]); S = np.zeros((len(u), 3)); np.add.at(S, mp[e[:, 0]], lat); np.add.at(S, mp[e[:, 1]], lat)
    S = nrm(S); S[z[u], 2] = 0; V, N = m.V[u], m.N[u]; r = min(r, depth / 2); R = [(V + S * r * .3 - N * r * .3, nrm(N + S * .5)), (V + S * r * .55 - N * r, nrm(N * .25 + S)), (V + S * r * .55 - N * depth, S)]
    n0 = len(m.V); a, b = mp[e[:, 0]], mp[e[:, 1]]; F = [m.F]; pa, pb = e[:, 0], e[:, 1]
    W = []
    for i in range(3):
        qa, qb = n0 + i * len(u) + a, n0 + i * len(u) + b; (W if i == 2 and wall is not None else F).extend([np.stack([pb, pa, qa], 1), np.stack([pb, qa, qb], 1)]); pa, pb = qa, qb
    V, N = np.vstack([m.V] + [x[0] for x in R]), np.vstack([m.N] + [x[1] for x in R])
    pf = np.r_[m.A.get('pf', np.zeros(n0)), np.ones(3 * len(u))]; pf[u] = 1                                      # 減面時保護接縫
    if wall is not None: wall.append(compact(Me(V, N, np.vstack(W), {'pf': pf})))
    return Me(V, N, np.vstack(F), {'pf': pf})
def mirror(m): return Me(m.V * [1, 1, -1], m.N * [1, 1, -1], m.F[:, ::-1], {k: v.copy() for k, v in m.A.items()})
def tube(P, r, n=8, closed=False, flat=1.0, up=None):
    P = np.asarray(P, float); T = nrm(np.roll(P, -1, 0) - np.roll(P, 1, 0)) if closed else nrm(np.gradient(P, axis=0)); up = np.array([0, 1, 0.]) if up is None else np.asarray(up, float)
    B = nrm(np.cross(T, np.broadcast_to(up, T.shape))); C = np.cross(B, T); a = np.linspace(0, 2 * np.pi, n, endpoint=False); r = np.broadcast_to(r, len(P))[:, None, None]
    D = B[:, None] * np.cos(a)[None, :, None] * flat + C[:, None] * np.sin(a)[None, :, None]; V = P[:, None] + D * r; k = len(P); F = []
    for i in range(k if closed else k - 1):
        j = (i + 1) % k
        for q in range(n): w = (q + 1) % n; F += [(i * n + q, j * n + w, j * n + q), (i * n + q, i * n + w, j * n + w)]
    if not closed: F += [(0, q + 1, q) for q in range(1, n - 1)] + [((k - 1) * n, (k - 1) * n + q, (k - 1) * n + q + 1) for q in range(1, n - 1)]
    return Me(V.reshape(-1, 3), nrm(D).reshape(-1, 3), np.array(F))
def loft(R, cap=True):
    """R (k, n, 3)：閉合截面"""
    R = np.asarray(R, float); k, n = R.shape[:2]; F = []
    for i in range(k - 1):
        for q in range(n): w = (q + 1) % n; F += [(i * n + q, (i + 1) * n + q, (i + 1) * n + w), (i * n + q, (i + 1) * n + w, i * n + w)]
    if cap: F += [(0, q, q + 1) for q in range(1, n - 1)] + [((k - 1) * n, (k - 1) * n + q + 1, (k - 1) * n + q) for q in range(1, n - 1)]
    m = Me(R.reshape(-1, 3), None, np.array(F)); return outward(renorm(m))
def outward(m):
    c = m.V.mean(0); a = m.V[m.F]; vol = np.einsum('ij,ij->i', a[:, 0] - c, np.cross(a[:, 1] - c, a[:, 2] - c)).sum()
    if vol < 0: m.F = m.F[:, ::-1]; m.N = -m.N
    return m
def pdist(P, u, y):
    P = np.asarray(P, float); d = np.full(u.shape, 9.)
    for a, b in zip(P[:-1], P[1:]):
        e = b - a; q = e @ e
        if q < 1e-14: continue
        t = np.clip(((u - a[0]) * e[0] + (y - a[1]) * e[1]) / q, 0, 1); d = np.minimum(d, np.hypot(u - a[0] - t * e[0], y - a[1] - t * e[1]))
    return d
def pside(P, u, y):
    """到折線的距離，左右兩側正負相反"""
    P = np.asarray(P, float); d = np.full(u.shape, 9.); s = np.ones(u.shape)
    for a, b in zip(P[:-1], P[1:]):
        e = b - a; q = e @ e
        if q < 1e-14: continue
        t = np.clip(((u - a[0]) * e[0] + (y - a[1]) * e[1]) / q, 0, 1); h = np.hypot(u - a[0] - t * e[0], y - a[1] - t * e[1]); k = h < d; d = np.where(k, h, d); s = np.where(k, np.sign((u - a[0]) * e[1] - (y - a[1]) * e[0]) + 1e-9, s)
    return d * np.sign(s)
def dense(P, n=6, closed=False):
    P = np.asarray(P, float); q = np.vstack([P, P[:1]]) if closed else P; s = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]; k = np.r_[True, np.diff(s) > 1e-6]; q, s = q[k], s[k]
    if closed: q[-1] = q[0]
    return (CubicSpline(s, q, bc_type='periodic') if closed else PchipInterpolator(s, q))(np.linspace(0, s[-1], n * len(q)))[:-1 if closed else None]

# ───────────────────────── 描線 → 區域 ─────────────────────────
sm = lambda P, r=.012: smooth(P, r, 5)
arch = lambda x, y, A: sdf(np.vstack([[A[0, 0] + .004, -.3], [A[0, 0] + .003, .1], dense(A, 6), [A[-1, 0] - .003, .1], [A[-1, 0] - .003, -.3]]), x, y)
def ridge(P, u, y, a, w, u0, u1): return a * np.exp(-pdist(P, u, y) / w) * ss(u0, u1, u)
def creased(m, size, band):
    """折線上和兩側各補一排頂點：折角的圓角就是 band 那麼寬，不會被格子糊掉"""
    m.A['crease'] = np.zeros(len(m.V))
    for P, curved, rows in CREASE:
        near = lambda u, y: pdist(P, u, y)
        if curved: m = refine(m, lambda u, y, x: near(u, y), size)
        for o in np.array(rows) * band:
            line = lambda m: np.where(near(m.A['u'], m.A['y']) < .03, pside(P, m.A['u'], m.A['y']) - o, 1.)
            m = clip(m, line(m), both=True); m.A['crease'] = np.where((np.abs(line(m)) < 1e-5) & (near(m.A['u'], m.A['y']) < abs(o) + .001), 1., m.A['crease'] * (m.A['crease'] > .99))
    return m
if CAR == 'f30':      # F30 的區域、折線、凹陷；F32 的寫在 build_body_f32.py
    hl = np.vstack([[UA(1.809, .813), .696], [UA(1.864, .776), .7096], [UA(1.903, .739), .7139], [UA(1.94, .702), .7152], [UA(1.985, .665), .7112], [UA(2.034, .610), .7003], uy('headlamp')[6:]])      # 上緣外段：葉子板尖角的高度由斜前照片反投影
    HLB = hl; _u = np.linspace(UA(2.19, .48), UA(1.80, .82), 160); _k = RING.knots(_u)
    # 頭燈：上緣貼著引擎蓋的縫走（兩者之間留 1.5 mm，加上引擎蓋自己的縫約 4 mm）
    _t = np.linspace(hl[0, 0], hl[8, 0], 60); _r = np.interp(_t, hl[8::-1, 0], hl[8::-1, 1]); _h = np.interp(_t, _u, _k[:, 8, 1], left=9, right=9); _d = _h - _r
    _d = np.where(_d > .016, _d, np.interp(_d, [.007, .016], [.0015, .016])); HL = np.vstack([np.stack([_t, _h - _d], 1), hl[9:]])      # 差距小的地方收到 1.5 mm，兩端慢慢張開成尖角
    def _hood(u): return np.interp(u, _u, _k[:, 8, 1], left=9, right=9)
    def sliver(u, y):
        """頭燈上緣和引擎蓋之間不到 2.5 mm 的葉子板尖角：拿掉，否則尖端會變成鋸齒"""
        top = np.interp(u, HL[59::-1, 0], HL[59::-1, 1], left=-9, right=-9); return np.where(y > top - .004, np.clip(_hood(u) - top - .0025, -.01, .01), .01)
    KID = dense(uy('kidney'), 3, True); LINK = uy('link')
    SH0 = uy('shoulder')[0, 0]; SHO = dense(np.vstack([[SH0 + .16, .605], uy('shoulder'), [UA(2.181, .165), .197]]), 4)      # 肩線起點往輪拱延伸，慢慢淡出
    REG1 = np.vstack([SHO, [SHO[-1, 0], .05], [SH0 + .30, .05], [SH0 + .30, .63]])
    BROW = dense((uy('brow') + 0)[:-1], 5); LIP = dense(uy('lip'), 6)
    REG2 = np.vstack([BROW[BROW[:, 1] > LIP[0, 1]], LIP, [UA(2.207, .39), .33], [UA(2.200, .44), .42]])
    SINT = sm(uy('sideintF'), .010)
    c0 = uy('centre'); CEN = np.vstack([[-c0[0, 0], c0[0, 1]], c0, [-c0[-1, 0], c0[-1, 1]]]); CEN = np.vstack([c0[1:], (c0[1:] * [-1, 1])[::-1]]); CEN = sm(CEN, .02)
    TRK = uy('trunk'); TLO = sm(uy('tl_out'), .010); TLI = sm(uy('tl_in'), .010); RB = uy('rbseam')
    FS = uy('fseam')
    def ybot(u):
        """塗裝下緣高度"""
        K = [(0, .160), (UA(2.255, .20), .172), (UA(2.232, .33), .200), (UA(2.205, .43), .222), (UA(2.19, .472), .212), (UA(2.183, .492), .192), (UA(2.10, .65), .186), (UA(1.991, .761), .176), (UA(1.85, .814), .174), (U(1.6), .185), (U(1.099), .191), (U(.418), .2015), (U(-.244), .2115), (U(-.917), .223), (U(-1.3), .23), (U(-1.727), .224), (U(-1.90), .272), (UA(-2.07, .79), .318), (UA(-2.12, .735), .334), (UA(-2.150, .70), .345), (UA(-2.165, .70), .36)]
        return np.interp(u, *np.array(K).T)
    DIF = uy('diff'); DU0 = DIF[0, 0]
    def paint_low(u, y):
        """>0 = 下緣以上（後保桿中段的下緣是擴散器）"""
        d = y - ybot(u); P = np.vstack([[DU0 - .040, .30], [DU0 - .012, .40], DIF, [L + .3, DIF[-1, 1]], [L + .3, -1], [DU0 - .045, -1]]); return np.minimum(d, -sdf(P, u, y))
    ARF, ARR = p3('archF')[:, :2], p3('archR')[:, :2]
    FBR = np.vstack([[-1, -1], [-1, 3], [UA(1.955, .69), 3], [UA(1.949, .695), .72], [UA(1.88, .77), .69], FS, [FS[-1, 0], -1]])
    RBB = np.vstack([[RB[0, 0], -1], RB, [UA(-2.045, .735), .815], [TRK[3, 0], .815], TRK[3:], [L + 1, TRK[-1, 1]], [L + 1, -1]])
    TKB = np.vstack([[TRK[0, 0], 3], TRK, [L + 1, TRK[-1, 1]], [L + 1, 3]])

    # 鈑金折線（展開座標）。前保桿：肩線、霧燈開口上緣、下巴飛翼、開口內側；車側：腰線、側裙；車尾：保桿平台、下凹邊、車牌凹槽上緣、行李廂下緣、鴨尾
    REDGE = np.vstack([LIP[-1:], [UA(2.207, .39), .33], [UA(2.200, .44), .42], BROW[:1]])
    _v = np.linspace(U(1.30), U(-1.72), 40); WAIST = np.stack([_v, RING.knots(_v)[:, 6, 1]], 1)
    SKIRT = np.array([[U(x), y] for x, y in p3('skirt')[:, :2]]); LEDGE = np.vstack([uy('ledge')[:-1], [L + .1, .659]]); RLOW = np.vstack([uy('rlow')[:-1], [L - .22, .559]])
    TREC = np.array([[uy('trec')[0, 0] - .02, uy('trec')[0, 1]], [L + .1, uy('trec')[1, 1]]]); TFOLD = np.array([[5.30, .724], [5.55, .720], [L + .1, .719]]); DUCK = np.vstack([uy('tline')[:-1], [L + .1, 1.043]])
    CREASE = [(P, True, (0, 1, -1)) for P in (SHO, BROW, LIP, REDGE, RLOW)] + [(P, False, (0, 1, -1)) for P in (WAIST, LEDGE, TREC, TFOLD, DUCK)] + [(SKIRT, False, (0, 1, -1, 3, -3, 6, -6))]      # (線, 彎的要不要先切細, 補頂點的位置 × band)
    def ring_disp(u, y, x):
        """鈑金折線與凹陷，沿法線（外為正）"""
        k = lambda d, a, w: a * (1 - np.exp(-np.maximum(d, 0) / w))
        fr = u < U(1.55); d = np.zeros_like(u)
        if fr.any():
            a, b = u[fr], y[fr]; f1 = ss(SH0 + .15, SH0 - .08, a)
            s1 = sdf(REG1, a, b); q = -k(s1, .026, .036) * f1
            q += .009 * np.exp(-np.abs(s1) / np.where(s1 > 0, .030, .018)) * f1 * ss(.17, .32, a)      # 肩線往外推：上面成一道朝天的斜面，下面收進去
            ins = sdf(REG2, a, b) > 0; q -= np.where(ins, k(pdist(LIP, a, b), .026, .024) * k(pdist(BROW, a, b), 1, .007) * k(sdf(REG2, a, b), 1, .012), 0)
            q += .004 * bump_(sdf(KID, a, b), -.004, .012) - .006 * np.exp(-np.abs(sdf(CEN, a, b)) / .012)
            d[fr] = q
        fl = lambda e: .0045 * (1 - ss(0, .040, np.abs(e))); d += fl(arch(x, y, ARF)) * (np.abs(x - 1.5) < .45) + fl(arch(x, y, ARR)) * (np.abs(x + 1.31) < .45)
        SK = p3('skirt')[:, :2]; m = (x < 1.14) & (x > -.95); ys = np.interp(x, SK[::-1, 0], SK[::-1, 1]); d += np.where(m, .013 * (1 - np.exp(-np.maximum(ys - y, 0) / .014)), 0)
        sd = (u > U(1.33)) & (u < U(-1.75))
        if sd.any(): d[sd] += ridge(WAIST, u[sd], y[sd], .0036, .022, U(1.30), U(.95)) * ss(U(-1.72), U(-1.30), u[sd])
        for h in HANDLES:
            c = p3(h).mean(0); r = np.hypot((x - c[0] - .012) / .066, (y - c[1] - .002) / .043); d -= np.where((np.abs(x - c[0]) < .2), .021 * ss(1.0, .42, r), 0)
        rr = u > U(-1.65)
        if rr.any():
            a, b = u[rr], y[rr]; RL = uy('rlow'); P = np.vstack([[RL[1, 0] - .03, .1], [RL[0, 0], RL[0, 1]], RL[1:], [L + .3, RL[-1, 1]], [L + .3, .1]]); q = -k(sdf(P, a, b), .020, .012) * ss(UA(-2.360, .20), UA(-2.345, .47), a)
            T = uy('trec'); T0 = np.vstack([T[0], [L + .3, T[1, 1]], [L + .3, T[2, 1]], T[3:]]); dt = pdist(np.vstack([[T[0, 0] - .02, T[0, 1]], T[0], [L + .3, T[1, 1]]]), a, b); q -= np.where(sdf(T0, a, b) > 0, .024 * (1 - np.exp(-dt / .008)) * ss(0, .09, pdist(np.vstack([[L + .3, T[2, 1]], T[3:], T[0]]), a, b)), 0)
            q += ridge(LEDGE, a, b, .0065, .022, LEDGE[0, 0], LEDGE[0, 0] + .20) + ridge(TFOLD, a, b, .005, .016, 5.30, 5.46) + ridge(DUCK, a, b, .003, .014, 5.18, 5.30)
            d[rr] += q
        return d
def displace(m, h=.0025):
    """推出折線與凹陷。法線由位移函數的斜率直接算（不靠三角形平均），折線兩側的反光才乾淨"""
    u, y, x = m.A['u'], m.A['y'], m.V[:, 0]; N = m.N; T = nrm(np.cross(N, [0, 1., 0])); S = np.cross(T, N); S *= np.sign(S[:, 1:2] + 1e-12); c = S[:, 1]
    du = (ring_disp(u + h, y, x + T[:, 0] * h) - ring_disp(u - h, y, x - T[:, 0] * h)) / (2 * h); dy = (ring_disp(u, y + h, x) - ring_disp(u, y - h, x)) / (2 * h)
    m = off(m, ring_disp(u, y, x)); m.N = nrm(N - T * du[:, None] - S * (dy * c)[:, None]); return m
def bump_(d, c, w): return np.exp(-((d - c) / w) ** 2)

def cround(V, r=.075):
    """後窗下方兩個圓角：角落外為負"""
    c, a, b = (np.array(v) for v in RWC); a, b = nrm(a), nrm(b); p = V[:, [0, 2]] - c; p[:, 1] = np.abs(V[:, 2]) - c[1]; M = np.linalg.inv(np.stack([a, b], 1)); q = p @ M.T
    return np.where((q[:, 0] < r) & (q[:, 1] < r), r - np.hypot(r - q[:, 0], r - q[:, 1]), .2)
def blend(m, s):
    """後葉子板（x < −1.15）：上下兩張曲面共用邊的法線取平均，看不出接線"""
    from scipy.spatial import cKDTree
    a = np.where((m.A['weld'] > .5) & (np.abs(m.V[:, 0]) < 1.97))[0]; b = np.where(s.A['weld'] > .5)[0]; ta, tb = cKDTree(m.V[a]), cKDTree(s.V[b]); na, nb = m.N[a].copy(), s.N[b].copy(); w = lambda x: ss(-1.12, -1.38, x)[:, None]
    m.N[a] = nrm(na + w(m.V[a, 0]) * nb[tb.query(m.V[a])[1]]); s.N[b] = nrm(nb + w(s.V[b, 0]) * na[ta.query(s.V[b])[1]])
# ───────────────────────── 組裝 ─────────────────────────
def tess(me, h):
    """長邊對切到 h 以下。平的鈑金減面後幾乎沒有頂點，光影（存在頂點上）會糊成一片，所以要補回來"""
    b = bmesh.new(); b.from_mesh(me)
    for _ in range(7):
        e = [e for e in b.edges if (l := e.calc_length()) > h and max(2 * f.calc_area() / l for f in e.link_faces) > h * .3]      # 細長條（縫邊的圓角）不用切
        if not e: break
        bmesh.ops.subdivide_edges(b, edges=e, cuts=1); bmesh.ops.triangulate(b, faces=[f for f in b.faces if len(f.verts) > 3], quad_method='SHORT_EDGE', ngon_method='BEAUTY')
    b.to_mesh(me); b.free()

HANDLES = ('handF', 'handR')
# 只有這台車才對的數字集中在這裡；F32 的在 build_body_f32.py 覆寫
DOORS = [('doorF', [[.764, .938], [.772, .925]]), ('doorB', [[-.222, .99]]), ('doorR', [[-1.262, 1.03]])]      # (描線, 往上接到車窗的延長點)
SIDECUT = [[[-.222, .99], [-.218, .965]], [[-1.262, 1.03], [-1.25, 1.00]], [[.774, .922], [.757, .948]], [[.707, .977], [.762, 1.017]]]      # B 柱、後門、葉子板接門角、A 柱根部
PILLARS = [('bp1', 'bp2', 0, -.0025), ('bp2', 'bp3', .0025, 0), ('bp4', 'bp5', 0, 0)]; GLASSGAP = [('bp1', 'bp3'), ('bp4', 'bp5')]
LINER = lambda B, Q: PL.pt(np.array([UA(v, .86) for v in Q[:, 0]]))[:, 1] - np.interp(Q[:, 1], [.2, .4, .6], [.075, .045, .030])      # 輪拱內襯外緣的 z
GUTTER = (.82, .872); NOTCH = lambda m: m; NOWALL = lambda c: np.zeros(len(c), bool)      # 導水槽外緣與高度；後保桿左側的尾管缺口
WSEND = [.735, .962, .785]; RWC = ([-1.752, .565], [.30, .032], [-.02, -1.]); TKX = (-2.134, .59); FRAME = 'trim_satin'; TOW = (.012, .010)
class Body(Bay):
    def __init__(self, d):
        super().__init__(d); self.h = self.lod(.0090, .015, .030); self.raw = {}
        self.k, self.hk, self.shells = self.lod(.8, .35, .09), self.lod(1, 1.3, 2.), set()      # mech_kit 的鑄件工具（車內用）
        self.gap = self.lod(.0030, .0030, .0034)
    cast, turn, rod, sheet = Mech.cast, Mech.turn, Mech.rod, Mech.sheet
    def put(self, pid, mat, m, tris=None, both=True):
        """both=True：m 是右半邊，自動加左半邊。tris=(high, mid, low) 目標面數；None = 不減面"""
        if not len(m.F): return
        f = m.V[m.F]; k = (np.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0]) * m.N[m.F].sum(1)).sum(1) < 0
        if k.any(): m.F = m.F.copy(); m.F[k] = m.F[k][:, ::-1]                 # 面的方向跟著法線
        self.raw.setdefault((pid, mat, tris), []).extend([m, mirror(m)] if both else [m])
    def flush(self):
        for (pid, mat, tris), ms in self.raw.items():
            m = join(ms); me = bpy.data.meshes.new('m'); me.from_pydata(np.stack([m.V[:, 0], -m.V[:, 2], m.V[:, 1]], 1).tolist(), [], m.F.tolist())
            me.normals_split_custom_set_from_vertices(np.stack([m.N[:, 0], -m.N[:, 2], m.N[:, 1]], 1).tolist())
            if tris == 'planar':      # 細長的縫壁：只合併同一平面上的三角形，形狀不變
                o = bpy.data.objects.new('w', me); self.sc.collection.objects.link(o); b = bmesh.new(); b.from_mesh(me); bmesh.ops.remove_doubles(b, verts=b.verts[:], dist=2e-5)
                bmesh.ops.dissolve_limit(b, angle_limit=self.lod(.035, .07, .14), verts=b.verts[:], edges=b.edges[:]); bmesh.ops.dissolve_degenerate(b, dist=2e-4, edges=b.edges[:]); bmesh.ops.triangulate(b, faces=b.faces[:]); me = bpy.data.meshes.new('w'); b.to_mesh(me); b.free(); me.shade_smooth(); me.set_sharp_from_angle(angle=.7); bpy.data.objects.remove(o); tris = None
            t = self.lod(*tris) if tris else 0
            if tris and t < len(m.F):
                hi = bpy.data.objects.new('hi', me); self.sc.collection.objects.link(hi); lo = bpy.data.objects.new('lo', me.copy()); self.sc.collection.objects.link(lo)
                at = lo.data.attributes.new('pf', 'FLOAT', 'POINT'); at.data.foreach_set('value', m.A['pf'].astype(np.float32))
                b = bmesh.new(); b.from_mesh(lo.data); bmesh.ops.remove_doubles(b, verts=b.verts[:], dist=2e-5); b.to_mesh(lo.data); b.free()
                bpy.ops.object.select_all(action='DESELECT'); bpy.context.view_layer.objects.active = lo; lo.select_set(True)
                k = lo.modifiers.new('d', 'DECIMATE'); n = len(lo.data.polygons)
                if self.d != 'low':
                    q = np.zeros(len(lo.data.vertices), np.float32); lo.data.attributes['pf'].data.foreach_get('value', q); vg = lo.vertex_groups.new(name='free'); vg.add(np.where(q < .5)[0].tolist(), 1., 'REPLACE'); vg.add(np.where(q >= .5)[0].tolist(), .12, 'REPLACE'); k.vertex_group = 'free'; k.vertex_group_factor = self.lod(3., 1., 1.)
                k.ratio = t / n; bpy.ops.object.modifier_apply(modifier='d')
                if mat == 'paint_body': tess(lo.data, self.lod(.042, .060, .110))
                b = bmesh.new(); b.from_mesh(lo.data); bmesh.ops.dissolve_degenerate(b, dist=2e-4, edges=b.edges[:]); bmesh.ops.triangulate(b, faces=b.faces[:]); b.to_mesh(lo.data); b.free(); lo.data.shade_smooth()
                k = lo.modifiers.new('n', 'DATA_TRANSFER'); k.object = hi; k.use_loop_data = True; k.data_types_loops = {'CUSTOM_NORMAL'}; k.loop_mapping = 'POLYINTERP_NEAREST'; bpy.ops.object.modifier_apply(modifier='n')
                me = lo.data; bpy.data.objects.remove(lo); bpy.data.objects.remove(hi)
            for x_ in ('pf',):
                if x_ in me.attributes: me.attributes.remove(me.attributes[x_])
            self.add(pid, me, mat, normals=True)
            if os.environ.get('VERB'): print(f'{pid:20s}{mat:22s}{len(m.F):8d} → {len(me.polygons)}')
        self.raw = {}
        for n, (c, k) in EMIT.items():
            if n in self.m: b = self.m[n].node_tree.nodes['Principled BSDF']; b.inputs['Emission Color'].default_value = (*c, 1); b.inputs['Emission Strength'].default_value = k
    def panel(self, pid, m, both=True, **k):
        w = []; self.put(pid, 'paint_body', flange(tidy(m, self.lod(.0070, .012, .024)), wall=w, **k), None, both)
        if not w: return
        # 縫的直立面不減面（細長條減面會拉出尖刺）。葉子板貼著引擎蓋的那一段是烤漆，不是黑的
        q = w[0]; c = q.V[q.F].mean(1); on = (pid == 'body.shell') & (c[:, 0] > .97) & (c[:, 0] < 1.93) & (np.abs(np.abs(c[:, 2]) - np.interp(c[:, 0], hb[::-1, 0], hb[::-1, 2])) < .025) & (c[:, 1] > np.interp(c[:, 0], hb[::-1, 0], hb[::-1, 1]) - .03)
        tip = (np.abs(c[:, 0] - 2.02) < .040) & (np.abs(np.abs(c[:, 2]) - .610) < .050) & (c[:, 1] > .690)      # 保桿尖角（引擎蓋與頭燈之間）太薄，直立面會穿出引擎蓋：不做
        tip = tip | NOWALL(c)
        for k, mt in ((~on & ~tip, 'dark'), (on, 'paint_body')):
            if k.any(): self.put(pid, mt, compact(Me(q.V, q.N, q.F[k], q.A)), 'planar' if CAR == 'f30' else None, both)

    # ── 曲面取樣 ──
    def ring(self, u0=0., u1=L, disp=True, h=None):
        if h: u = np.linspace(u0, u1, int((u1 - u0) / h) + 1)
        else:   # 格子沿車身長度方向拉長：折線幾乎都是前後走向，這樣反光才順；車頭車尾細節多，維持密一點
            q = np.linspace(u0, u1, 2000); den = 1 / (self.h * np.interp(q, [U(1.75), U(1.45), U(-1.55), U(-1.8)], [1.35, 3., 3., 1.6])); c = np.r_[0, np.cumsum((den[1:] + den[:-1]) / 2 * np.diff(q))]; u = np.interp(np.linspace(0, c[-1], int(c[-1]) + 2), c, q); h = self.h
        K = RING.knots(np.linspace(u0, u1, 60)); seg = np.linalg.norm(np.diff(K, axis=1), axis=2).max(0)[:8]
        P = RING.ev(u, [max(2, int(np.ceil(s / h))) for s in seg], 0, 8); lowr = P[:, :1] - np.array([0, .035, 0]); P = np.concatenate([lowr, lowr + [0, .017, 0], P], 1)
        nv = P.shape[1]; W_ = np.zeros(P.shape[:2]); W_[:, -1] = ((u > U(X0)) & (u < UE)) | (u > UA(*TKX)); UU = np.repeat(u[:, None], nv, 1); m = grid(P, u=UU, y=P[..., 1], weld=W_)
        if disp:
            if self.d != 'low': m = creased(m, self.lod(.006, .020, 0), self.lod(.0030, .0050, 0))
            m.N[np.abs(m.V[:, 2]) < 1e-5, 2] = 0; m.N = nrm(m.N); m = displace(m)
            c = (np.abs(m.V[:, 2]) < 1e-3); m.N[c, 2] = 0; m.N = nrm(m.N)
        return m
    def side(self, x0=X0, x1=-1.965, h=None):
        hu = h or self.h * 2.6; h = h or self.h; u = np.linspace(U(x0), UE, int((x0 - x1) / hu)); P = SIDE.ev(u, [int(.10 / h) + 1, int(.24 / h) + 1, int(.10 / h) + 1], 1, 4); W_ = np.zeros(P.shape[:2]); W_[:, 0] = 1; return grid(P, u=np.repeat(u[:, None], P.shape[1], 1), y=P[..., 1], weld=W_)
    def patch(self, name, inset=0., h=None, grow=0.):
        f, B = DOM[name]; hx = h or self.h * 2.8; h = h or self.h * .85; B = B[:, [0, 2]]; P = np.vstack([B, (B * [1, -1])[::-1]]); x = np.arange(B[:, 0].min() - 2 * hx, B[:, 0].max() + 2 * hx, hx); z = np.arange(0, B[:, 1].max() + 2 * h, h)[::-1]      # z 由外往內：格子的對角線剛好順著引擎蓋折線的方向，折線才不會鋸齒
        X, Z = np.meshgrid(x, z, indexing='ij'); Y = np.empty_like(X)
        for i in range(0, len(x), 40): Y[i:i + 40] = f(X[i:i + 40], Z[i:i + 40])
        m = grid(np.stack([X, Y, Z], -1)); m.N *= np.sign(m.N[:, 1:2]); a = m.V[m.F]; 
        if np.cross(a[0, 1] - a[0, 0], a[0, 2] - a[0, 0])[1] < 0: m.F = m.F[:, ::-1]
        m.N[np.abs(m.V[:, 2]) < 1e-6, 2] = 0; m.N = nrm(m.N); m.A['d'] = sdf(P, m.V[:, 0], m.V[:, 2]); return clip(m, m.A['d'] - inset)
    def at(self, u, y, disp=False):
        """展開座標 → 3D 點與法線（基準曲面）"""
        from scipy.spatial import cKDTree
        k = '_d' if disp else '_b'
        if not hasattr(self, k): q = self.ring(disp=disp, h=.0045); setattr(self, k, (q, cKDTree(np.stack([q.A['u'], q.A['y']], 1))))
        q, t = getattr(self, k); w, i = t.query(np.stack([np.atleast_1d(u), np.atleast_1d(y)], 1), k=3); w = 1 / (w + 1e-5); w = (w / w.sum(1, keepdims=True))[..., None]; return (q.V[i] * w).sum(1), nrm((q.N[i] * w).sum(1))

    def side_at(self, x, y):
        from scipy.spatial import cKDTree
        if not hasattr(self, '_s'): q = self.side(h=.0045); self._s = (q, cKDTree(q.V[:, :2]))
        q, t = self._s; w, i = t.query(np.stack([np.atleast_1d(x), np.atleast_1d(y)], 1), k=3); w = 1 / (w + 1e-5); w = (w / w.sum(1, keepdims=True))[..., None]; return (q.V[i] * w).sum(1), nrm((q.N[i] * w).sum(1))
    def band(self, pid, mat, P, prof, at, step, closed=True, both=True):
        """沿 2D 曲線掃出飾條；prof = [(往內距離, 沿法線高度)…]"""
        P = np.asarray(P, float); q = np.vstack([P, P[:1]]) if closed else P; s = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]; n = max(8, int(s[-1] / step)); t = np.linspace(0, s[-1], n + 1); C = np.stack([np.interp(t, s, q[:, i]) for i in (0, 1)], 1)
        T = np.gradient(C, axis=0)
        if closed: T[0] = T[-1] = C[1] - C[-2]
        T = nrm(T); I = np.stack([-T[:, 1], T[:, 0]], 1)
        if closed and (sdf(P, *(C[:-1] + I[:-1] * .002).T) > 0).mean() < .5: I = -I
        R = []
        for d, o in prof: V, N = at(*(C + I * d).T); R.append(V + N * o)
        V, N0 = at(*(C + I * prof[len(prof) // 2][0]).T); m = grid(np.stack(R, 1)); k = (m.N.reshape(len(C), -1, 3) * N0[:, None]).sum()
        if k < 0: m.N = -m.N
        if closed: a = (m.N[:len(prof)] + m.N[-len(prof):]) / 2; m.N[:len(prof)] = m.N[-len(prof):] = nrm(a)
        self.put(pid, mat, m, both=both)

def panels(B):
    g = B.gap; m = B.ring(); s = B.side(); blend(m, s)
    fine = B.lod(.0095, .018, .05)      # 開口邊緣的格子大小：弧線才圓
    def cut(m, fn): m = refine(m, fn, fine); return clip(m, fn(m.A['u'], m.A['y'], m.V[:, 0]))
    m = cut(m, lambda u, y, x: paint_low(u, y))
    m = cut(m, lambda u, y, x: np.where(np.abs(x - 1.5) < .6, -arch(x, y, ARF), 1)); m = cut(m, lambda u, y, x: np.where(np.abs(x + 1.31) < .6, -arch(x, y, ARR), 1))
    for P in (HL, LINK): m = cut(m, lambda u, y, x: np.where(u < U(1.6), -sdf(P, u, y) - .0015, 1))
    m = cut(m, lambda u, y, x: np.where(u < U(1.6), sliver(u, y), 1.))
    m = cut(m, lambda u, y, x: np.where(u < 1, -sdf(KID, u, y) - .001, 1)); m = cut(m, lambda u, y, x: np.where(u < 1, -sdf(CEN, u, y), 1)); m = cut(m, lambda u, y, x: np.where(u < U(1.7), -sdf(SINT, u, y), 1))
    for P in (TLO, TLI): m = cut(m, lambda u, y, x: np.where(u > U(-1.7), -sdf(P, u, y) - .0015, 1))
    dD = [np.vstack([top, dense(p3(n)[:, :2], 5)]) for n, top in DOORS]; sill = p3('sill')[:, :2]
    side = lambda x: (x < 1.3) & (x > -1.6)
    hi = B.d == 'high'                               # high 切出真的縫；mid / low 在表面畫細線
    seam = lambda m, fn: (lambda q: clip(q, fn(q.A['u'], q.A['y'], q.V[:, 0]) - g))(refine(m, fn, .0042)) if hi else m
    for P in dD + [sill]: m = seam(m, lambda u, y, x: np.where(side(x) & (np.hypot(*(np.stack([x, y]) - P.mean(0)[:, None])) < 1.4), pdist(P, x, y), 1))
    fseam = np.vstack([FS, FS[-1] + (FS[-1] - FS[0]) * .4]); m = seam(m, lambda u, y, x: np.where(np.abs(x - 1.75) < .25, pdist(fseam, u, y), 1))
    rs = np.vstack([RB[0] - (RB[1] - RB[0]) * .3, RB, TLO[np.argmin(np.hypot(*(TLO - RB[-1]).T))]]); tr = np.vstack([[TRK[0, 0], 1.2], TRK, [L + .1, TRK[-1, 1]]])
    m = seam(m, lambda u, y, x: np.where(u > U(-1.4), np.minimum(pdist(rs, u, y), pdist(tr, u, y)), 1))
    line = lambda m, fn: (lambda q: clip(q, fn(q.A['u'], q.A['y'], q.V[:, 0]) - .0010))(refine(m, fn, .0026)) if hi else m   # 拖車鉤蓋的細縫
    # 分零件
    fb = lambda u, y, x: np.where(u < U(1.4), sdf(FBR, u, y), -1.); rb = lambda u, y, x: np.where(u > U(-1.4), sdf(RBB, u, y), -1.); tk = lambda u, y, x: np.where(u > U(-1.7), sdf(TKB, u, y), -1.)
    def label(m):
        c = m.A['u'][m.F].mean(1), m.A['y'][m.F].mean(1), m.V[m.F, 0].mean(1); l = np.zeros(len(m.F), int); l[fb(*c) > 0] = 1; l[rb(*c) > 0] = 2; l[tk(*c) > 0] = 3; return l
    if not hi:
        for f in (fb, rb, tk): q = lambda k: f(k.A['u'], k.A['y'], k.V[:, 0]); m = join_a([clip(m, q(m)), clip(m, -q(m))])
        XY = lambda P: np.stack([[UA(a, .89) for a in P[:, 0]], P[:, 1]], 1)
        for P in [XY(P) for P in dD] + [XY(sill), FS, rs, tr[1:-1]]:
            P = P[P[:, 0] <= L]; q = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]; P = np.stack([np.interp(np.linspace(0, q[-1], int(q[-1] / B.lod(1, .03, .07)) + 2), q, P[:, i]) for i in (0, 1)], 1); V, N = B.at(P[:, 0], P[:, 1], True); T = nrm(np.gradient(V, axis=0)); S = np.cross(N, T) * B.lod(1, .0030, .0040); w = grid(np.stack([V + S, V - S], 1) + N[:, None] * .0018); 
            if (w.N * np.repeat(N, 2, 0)).sum() < 0: w.N = -w.N; w.F = w.F[:, ::-1]
            f0 = np.cross(w.V[w.F[0, 1]] - w.V[w.F[0, 0]], w.V[w.F[0, 2]] - w.V[w.F[0, 0]]); w.F = w.F if f0 @ N[0] > 0 else w.F[:, ::-1]; B.put('body.shell', 'dark', w)
    lb = label(m); pid = ['body.shell', 'body.front_bumper', 'body.rear_bumper', 'body.trunk_lid']
    for i in range(4):
        p = compact(Me(m.V, m.N, m.F[lb == i], m.A)); p.F = p.F
        if i == 1:   # 拖車鉤蓋：右前（照片）
            q = sm(uy('tow'), .012); l_ = lambda w: line(w, lambda u, y, x: np.where(u < 1.2, np.abs(sdf(q, u, y)), 1)); B.panel(pid[i], l_(p), both=False); q_ = p.cp(); B.panel(pid[i], mirror(q_), both=False); continue
        if i == 2:
            q = sm(uy('towr'), .010); l_ = lambda w: line(w, lambda u, y, x: np.where(u > L - 1.2, np.abs(sdf(q, u, y)), 1)); B.panel(pid[i], l_(p), both=False); q_ = NOTCH(p.cp()); B.panel(pid[i], mirror(q_), both=False); continue
        B.panel(pid[i], p)
    # 縫隙後面的黑底，避免看穿
    w = B.ring(h=B.lod(.012, .016, .03)); w = clip(w, paint_low(w.A['u'], w.A['y']) - .004); X = w.V[:, 0]; Y = w.A['y']; uu = w.A['u']; d = np.full(len(X), 9.)
    for P in dD + [sill]: d = np.minimum(d, np.where(side(X), pdist(P, X, Y), 9))
    if CAR != 'f30': d = np.minimum(d, np.where(uu > U(-1.4), pdist(rs, uu, Y), 9))      # 後保桿縫
    d = np.minimum(d, np.where(np.abs(X - 1.75) < .25, pdist(FS, uu, Y), 9)); ex = np.maximum(arch(X, Y, ARF), arch(X, Y, ARR)); w.A['d'] = np.minimum(.016 - d, -ex - .004); w = clip(w, w.A['d'])
    if hi: B.put('body.shell', 'dark', off(w, -.0105), (5000, 0, 0))
    # ── 車側上半 ──
    DLO = sm(p3('dlo')[:, :2], .02); X = s.V[:, 0]; s.A['d'] = sdf(DLO, X, s.A['y']); s.A['e'] = np.minimum(1, 1.)*np.ones(len(X))
    tp = clip(s, -s.A['d']); hs = p3('dlo')[:, :2]
    for P in SIDECUT:
         fn = lambda u, y, x: pdist(np.array(P), x, y); tp = refine(tp, fn, .0042) if hi else tp; tp = clip(tp, fn(0, tp.A['y'], tp.V[:, 0]) - g) if hi else tp
    if CAR != 'f30':     # A 柱根部的尖端往下沉，鑽進引擎蓋底下：尖角和直立面才不會穿出引擎蓋
        k = np.clip((tp.V[:, 0] - (X0 - .075)) / .060, 0, 1); k = k * k * (3 - 2 * k); tp.V[:, 1] -= .011 * k; tp.V[:, 2] -= .004 * k * np.sign(tp.V[:, 2])
    B.panel('body.shell', tp, depth=.010)
    def lining(m, d):      # 內襯：同一塊板往車內推，面朝裡。不然從車窗看進去會穿過車頂和 C 柱看到外面
        q = off(m, -d); q.N = -q.N; q.F = q.F[:, ::-1]; B.put('body.shell', 'cabin_light', q, (4000, 1400, 400))
    lining(tp if CAR == 'f30' else clip(tp, .90 - tp.V[:, 0]), .022)
    st = B.lod(.012, .025, .07); B.band('body.shell', FRAME, DLO, [(-.0005, -.004), (.0002, .0008), (.0022, .0022), (.0065, .0022), (.0085, .0008), (.0088, -.004)] if B.d != 'low' else [(0, .001), (.009, .001)], B.side_at, st)
    B.band('body.shell', 'gloss_black', DLO, [(.0088, -.002), (.0095, .0002), (.018, .0002), (.0205, -.0045)] if B.d != 'low' else [(.009, 0), (.021, -.004)], B.side_at, st)
    gl = clip(s, s.A['d'] - .018); X, Y = gl.V[:, 0], gl.A['y']
    bp = lambda n, y: np.interp(y, p3(n)[::-1, 1], p3(n)[::-1, 0]); ext = lambda n, y: bp(n, y) + (y - np.clip(y, *p3(n)[::-1, 1])) * (p3(n)[0, 0] - p3(n)[1, 0]) / (p3(n)[0, 1] - p3(n)[1, 1])
    pil = np.max([np.minimum(ext(a, Y) - X, X - ext(b, Y)) for a, b in GLASSGAP], 0)
    B.put('body.shell', 'glass_tint', off(clip(gl, -pil), -.004), (6000, 1600, 400)); 
    # B 柱、後三角窗分隔柱：亮黑飾板（直接排規則格子，反光才平順）
    nr = B.lod(28, 12, 5); ys = np.linspace(.955, 1.40, nr); nc = B.lod(9, 4, 2)
    for a, b, ga, gb in PILLARS:
        xa, xb = np.sort(np.stack([ext(a, ys) + (-ga if a == 'bp2' else 0), ext(b, ys) + (-gb if b == 'bp2' else 0)]), 0)
        XX = xa[:, None] + (xb - xa)[:, None] * np.linspace(0, 1, nc); YY = np.repeat(ys[:, None], nc, 1); V, N = B.side_at(XX.ravel(), YY.ravel()); q = grid(V.reshape(nr, nc, 3)); q.N = N
        f0 = np.cross(q.V[q.F[0, 1]] - q.V[q.F[0, 0]], q.V[q.F[0, 2]] - q.V[q.F[0, 0]]); q.F = q.F if f0 @ N[0] > 0 else q.F[:, ::-1]
        q = clip(q, sdf(DLO, q.V[:, 0], q.V[:, 1]) - .018); B.put('body.shell', 'gloss_black', flange(off(q, -.0015), .006))
    # ── 上方蓋板 ──
    t = B.patch('roof', .0045); B.panel('body.shell', t, depth=.010); lining(B.patch('roof', .0), .030)
    for n, i, tr_ in (('ws', .004, (4000, 1200, 300)), ('rw', .004, (3000, 900, 260))):
        t = B.patch(n, i)
        if n == 'rw':   # 後窗下角是圓的（照片）；角落補車漆
            q = DOM['rw'][1][:, [0, 2]]; q = np.vstack([q, (q * [1, -1])[::-1]]); q = q[(q[:, 0] > -1.70) | (np.abs(q[:, 1]) < .45)]; t.A['d'] = np.minimum(t.A['d'], np.hypot(0, 0) + cround(t.V)); B.put('body.shell', 'paint_body', clip(t, .001 - t.A['d']), (900, 400, 120)); t = clip(t, t.A['d'])
        t = off(t, -.002); a = clip(t, t.A['d'] - (.028 if n == 'ws' else .034)); b = clip(t, (.028 if n == 'ws' else .034) - t.A['d']); B.put('body.shell', 'glass_ws' if n == 'ws' else 'glass_tint', a, tr_); B.put('body.shell', 'gloss_black', b, (1800, 700, 260))
    e = e11(XA, XW, B.lod(90, 45, 20)); B.put('body.shell', 'rubber', tube(e - [0, .0035, 0], .0048, B.lod(8, 6, 4)))
    for E in (np.array(RFE), np.array(RRE)): P = dense(E, 4); P = np.vstack([(P[1:] * [1, 1, -1])[::-1], P]); B.put('body.shell', 'rubber', tube(P - [0, .0045, 0], .0045, B.lod(8, 6, 4)), both=False)
    B.panel('body.hood', B.patch('hood', g * 1.3)); P = hb - np.array([0, .0068, 0]); P[:, 2] -= .0015; w = ss(1.80, 1.86, P[:, 0]); P = P - np.stack([.010 * w, .010 * w, .008 * w], 1); B.put('body.hood', 'dark', tube(P, .0048 - .0012 * w, B.lod(8, 6, 4)))      # 縫底下的黑色膠條，縫才看得出來
    under = B.patch('hood', .010, h=B.lod(.02, .03, .05)); under = off(under, -.012); under.F = under.F[:, ::-1]; under.N = -under.N; B.put('body.hood', 'paint_inner', under, (4000, 1500, 500))
    k = B.patch('deck', .0); eu = PL.inv(k.V[:, 0], k.V[:, 2])[:, 0]; lip = eu > UA(*TKX); k = clip(k, np.where(lip, k.A['d'] + 1e-6, k.A['d'] - g * 1.2)); eu = PL.inv(k.V[:, 0], k.V[:, 2])[:, 0]; k.A['weld'] = ((k.A['d'] < 1e-4) & (eu > UA(*TKX))) * 1.; B.panel('body.trunk_lid', k, depth=.010)

def lamps(B):
    m0 = B.ring(0, U(1.6), h=B.lod(.0045, .007, .014)); pid = 'body.shell'; m0.A['d'] = sdf(HL, m0.A['u'], m0.A['y']); hl = clip(m0, m0.A['d'] - .0005)
    B.put(pid, 'lamp_lens', off(hl, -.0015), (3500, 1200, 400)); d = hl.A['d']; dep = .055 * (1 - np.exp(-d / .010)) * ss(.0, .03, d) + .004
    bk = hl.cp(); bk.V = bk.V - bk.N * dep[:, None]; B.put(pid, 'lamp_bezel', renorm(bk), (6000, 1800, 400))
    rim = clip(m0, m0.A['d'] + .0012); rim = clip(rim, .005 - rim.A['d']); rim = clip(rim, pdist(HL[:62], rim.A['u'], rim.A['y']) - .006); B.put(pid, 'gloss_black', off(rim, -.0022), (2600, 900, 300))
    # 下緣亮條、上緣眉板
    Q = uy('headlamp'); lowl = dense(Q[13:], 8)
    c_ = lowl[len(lowl) // 2] - lowl[len(lowl) // 2 - 1]; sgn = 1. if sdf(HL, *(lowl[len(lowl) // 2] + np.array([-c_[1], c_[0]]) / np.hypot(*c_) * .005)[:, None])[0] > 0 else -1.
    B.band(pid, 'lamp_mirror', lowl, [(.0082 * sgn, -.012), (.0092 * sgn, -.0045), (.0132 * sgn, -.0045), (.0142 * sgn, -.012)], B.at, B.lod(.010, .02, .06), closed=False)
    # 眉板：貼著燈殼上緣的銀灰色飾板，中段最寬、兩端收窄，下緣鑲一條亮邊（照片）
    up = np.vstack([HL[0:60:6], HL[59:62]]); br = hl.cp(); uu = br.A['u']; br.A['w'] = .008 + .021 * ss(HL[0, 0], HL[0, 0] - .16, uu) * ss(HL[61, 0], HL[61, 0] + .22, uu) - pdist(up, uu, br.A['y'])
    lid = clip(br, br.A['w']); B.put(pid, 'lamp_lid', off(lid, -.0045 - .006 * np.exp(-lid.A['w'] / .004)), (1500, 500, 150)); ln = clip(br, .0016 - np.abs(br.A['w'])); B.put(pid, 'lamp_mirror', off(ln, -.0085), (900, 300, 80))
    # 投射燈 ×2 + 光圈
    for px, r in ((( 2.0, .655, .69), .046), ((2.092, .628, .545), .038)):
        u0 = UA(px[0], px[2]); (P,), (N,) = B.at(u0, px[1] - .008); ax = nrm(np.array([1., .0, .28])); up_ = np.array([0, 1., 0]); sx = nrm(np.cross(up_, ax)); c = P - N * .036
        a = np.linspace(0, 2 * np.pi, B.lod(48, 28, 14), endpoint=False); ys = np.sin(a); ys = np.where(ys < -.72, -.72 + (ys + .72) * .12, ys)   # 底部切平的光圈
        O = lambda q, dz: c + ax * dz + sx * (np.cos(a) * q)[:, None] + up_ * (ys * q)[:, None]
        B.put(pid, 'lamp_ring', tube(O(r, .012), .0032, B.lod(10, 7, 4), closed=True, up=ax))
        cup = np.stack([O(r * .96, .010), O(r * .80, -.012), O(r * .72, -.016)]); F = loft(cup, cap=False); B.put(pid, 'lamp_mirror', F)
        f = np.linspace(0, np.pi / 2, 7); D = np.stack([c + ax * (-.014 + .022 * np.sin(t)) + sx * (np.cos(a) * r * .72 * np.cos(t))[:, None] + up_ * (np.sin(a) * r * .72 * np.cos(t))[:, None] for t in f[:-1]]); B.put(pid, 'lamp_glass', loft(D))
        # 光圈外面的鍍鉻框：上寬下窄，左右各一片往外的爪；殼壁一圈細肋（照片）
        wd = 1.17 + .05 * np.sin(a); O2 = lambda q, dz: c + ax * dz + sx * (np.cos(a) * r * q)[:, None] + up_ * (ys * r * q)[:, None]; B.put(pid, 'lamp_mirror', loft([O2(1.09, .006), O2(1.10, .0145), O2(wd, .0145), O2(wd + .02, .010), O2(wd + .02, -.004)], cap=False))
        if B.d != 'low':
            for t0 in (-.5, np.pi + .5):
                e = sx * np.cos(t0) + up_ * np.sin(t0); q = c + e * r * 1.18 + ax * .010; B.put(pid, 'lamp_mirror', tube([q, q + e * .008 + ax * .001, q + e * .013 - ax * .006], np.array([.0042, .0036, .0026]), 6))
        rim2 = np.stack([O(r * 1.16, .004), O(r * 1.06, .010), O(r * 1.06, -.02)]); B.put(pid, 'lamp_bezel', loft(rim2, cap=False))
    # 外側反光杯、方向燈（琥珀）、內端兩道亮片
    oc = hl.cp(); w = np.array([UA(1.875, .765), .672]); r = np.hypot((oc.A['u'] - w[0]) / .062, (oc.A['y'] - w[1]) / .034); oc.A['r'] = r; f = clip(oc, np.minimum(1 - r, oc.A['d'] - .012)); f = off(f, -(.016 + .02 * (1 - f.A['r'] ** 2))); f = renorm(f); B.put(pid, 'lamp_mirror', f, (900, 400, 100))
    if B.d != 'low':      # 外側反光杯的直肋
        for k in range(9): uu = w[0] + (-.040 + .010 * k); yy = np.linspace(w[1] - .020, w[1] + .020, 7); P, N = B.at(np.full(7, uu), yy); ins = (sdf(HL, np.full(7, uu), yy) > .014); P, N = P[ins], N[ins]; len(P) > 2 and B.put(pid, 'lamp_mirror', tube(P - N * .0215, .0016, 5))
    am = clip(oc, np.minimum(oc.A['d'] - .016, .017 - np.hypot(oc.A['u'] - UA(1.885, .757), (oc.A['y'] - .690) * 1.5))); B.put(pid, 'lamp_amber', off(am, -.020), (500, 200, 60))
    for dy in (.0, -.018):
        a = [UA(2.158, .40), .632 + dy]; b = [UA(2.132, .462), .634 + dy]; c = [UA(2.118, .490), .626 + dy * 1.5]; P, N = B.at(*np.array([a, b, c]).T); B.put(pid, 'lamp_mirror', tube(P - N * .007, .0028, B.lod(6, 5, 3)))
    # ── 尾燈 ──
    m1 = B.ring(U(-1.7), L, h=B.lod(.0045, .007, .014), disp=False)
    for P, pid, inn in ((TLO, 'body.shell', 0), (TLI, 'body.trunk_lid', 1)):
        m1.A['d'] = sdf(P, m1.A['u'], m1.A['y']); t = clip(m1, m1.A['d'] - .0005); d = t.A['d']; bul = lambda d: .006 * np.sqrt(np.clip(1 - (1 - np.clip(d / .014, 0, 1)) ** 2, 0, 1)) - .002
        lens = off(t, bul(t.A['d'])); lens.A = t.A; lens = renorm(lens); y = lens.A['y']; uu = lens.A['u']
        # 三道燈條（照片高度）：外側三道往外側往下彎成 L
        t0 = np.clip((uu - UA(-2.0, .76)) / (L - .33 - UA(-2.0, .76)), 0, 1); bars = [.905, .868, .826] if inn else [.922, .872, .826]; z = np.full(len(y), 9.)
        for q in bars: z = np.minimum(z, np.abs(y - (q - .012 * inn * ss(L - .62, L - .34, uu))))
        if not inn: z = np.minimum(z, np.where(y < .925, np.abs(uu - (UA(-1.985, .772) + .010)), 9))
        lens.A['b'] = np.minimum(.0075 - z, lens.A['d'] - .010); top = y - (.945 if not inn else .925 - .02 * ss(L - .62, L - .34, uu)); lens.A['t'] = np.minimum(top, lens.A['d'] - .004)
        rest = clip(clip(lens, -lens.A['b']), -clip(lens, -lens.A['b']).A['t']); B.put(pid, 'tail_red', rest, (3600, 1300, 400)); B.put(pid, 'tail_glow', clip(clip(lens, lens.A['b']), -clip(lens, lens.A['b']).A['t']), (2400, 900, 260)); B.put(pid, 'tail_dark', clip(lens, lens.A['t']), (900, 400, 120))
        if inn:
            v = np.array([[UA(-2.158, .535), .918], [UA(-2.175, .50), .918], [UA(-2.195, .405), .898], [UA(-2.195, .400), .882], [UA(-2.165, .52), .898]]); c = clip(lens, sdf(v, lens.A['u'], lens.A['y'])); B.put(pid, 'tail_clear', off(c, .0008), (400, 200, 60))
    # 後保桿反光片
    rf = sm(uy('refl'), .004); m1 = B.ring(U(-1.7), L, h=B.lod(.0045, .007, .014)); q = clip(m1, sdf(rf, m1.A['u'], m1.A['y']) - .001); B.put('body.rear_bumper', 'reflector_red', off(q, .0015), (900, 400, 120))

def hexmesh(B, pid, m, P, depth, cw=.034, ch=.021, w=.0016):
    """蜂巢網：m 上 sdf(P) 內側，沿法線往內 depth"""
    if B.d == 'low': return
    lo, hi = P.min(0) - cw, P.max(0) + cw; e = {}; dx, dy = cw / 2, ch / 2; key = lambda p: (round(p[0] / 1e-4), round(p[1] / 1e-4))
    for i, cx in enumerate(np.arange(max(lo[0], -dx * 1.5 * 40), hi[0], cw * .75)):
        for cy in np.arange(lo[1] + (i % 2) * dy, hi[1], ch):
            c = [(cx - dx, cy), (cx - dx / 2, cy + dy), (cx + dx / 2, cy + dy), (cx + dx, cy), (cx + dx / 2, cy - dy), (cx - dx / 2, cy - dy)]
            for a, b in zip(c, c[1:] + c[:1]): e[tuple(sorted((key(a), key(b))))] = (a, b)
    Vs, Ns, Us, Fs = [], [], [], []; k = 0
    for a, b in e.values():
        a, b = np.array(a), np.array(b); t = (b - a) / np.linalg.norm(b - a); n = np.array([-t[1], t[0]]) * w; ps = np.linspace(a, b, 3); ps = ps[(sdf(P, ps[:, 0], ps[:, 1]) > -.004)]
        if len(ps) < 2 or ps[:, 0].max() < -1e-6: continue
        q = np.array([ps[0] + n, ps[-1] + n, ps[-1] - n, ps[0] - n]); X, N = B.at(np.abs(q[:, 0]), q[:, 1], True); X = X.copy(); N = N.copy(); X[:, 1] = q[:, 1]
        cc = PL.pt(np.abs(q[:, 0])); oo = X[:, [0, 2]] - cc; X[:, 2] *= np.where(q[:, 0] < 0, -1, 1); N[:, 2] *= np.where(q[:, 0] < 0, -1, 1)
        f = X - N * depth; bk = f - N * .012; Vs += [f, bk]; s_ = nrm(np.cross(N, f[1] - f[0])); Ns += [nrm(N + s_ * np.array([.4, .4, -.4, -.4])[:, None])] * 2; Us += [q, q]; Fs += [(k, k + 1, k + 2), (k, k + 2, k + 3), (k, k + 5, k + 1), (k, k + 4, k + 5), (k + 2, k + 7, k + 3), (k + 2, k + 6, k + 7)]; k += 8
    U_ = np.vstack(Us); m = Me(np.vstack(Vs), np.vstack(Ns), np.array(Fs), {'d': sdf(P, U_[:, 0], U_[:, 1])}); fn = np.cross(m.V[m.F[:, 1]] - m.V[m.F[:, 0]], m.V[m.F[:, 2]] - m.V[m.F[:, 0]]); bad = (fn * m.N[m.F[:, 0]]).sum(1) < 0; m.F[bad] = m.F[bad][:, ::-1]
    m = clip(clip(m, m.A['d'] + .002), clip(m, m.A['d'] + .002).V[:, 2] + 1e-6); B.put(pid, 'gloss_black', m)

def front(B):
    pid = 'body.front_bumper'; h = B.lod(.0035, .006, .014); m = B.ring(0, U(1.75), h=h); R = lambda P, a=0.: clip(m, sdf(P, m.A['u'], m.A['y']) - a)
    fr = B.ring(0, U(1.75), h=B.lod(.0022, .005, .014))
    # 開口裡的深色底
    for P, dp in ((SINT, .050), (CEN, .060)):
        q = clip(m, np.where(m.A['u'] < U(1.75), sdf(P, m.A['u'], m.A['y']), -1)); d = sdf(P, q.A['u'], q.A['y']); q = off(q, -(dp * (1 - np.exp(-np.maximum(d, 0) / .006)) + .001)); B.put(pid, 'plastic_black', renorm(q), (1600, 600, 160))
    hexmesh(B, pid, fr, CEN, .030); hexmesh(B, pid, fr, SINT, .024, .030, .019)
    # 霧燈
    (P,), (N,) = B.at(UA(2.063, .690), .347, True); ax = nrm(np.array([1, 0, .35])); s = nrm(np.cross([0, 1, 0], ax)); a = np.linspace(0, 2 * np.pi, B.lod(40, 24, 12), endpoint=False); C = lambda r, z: P - N * .014 + ax * z + s * (np.cos(a) * r)[:, None] + np.array([0, 1, 0]) * (np.sin(a) * r)[:, None]
    B.put(pid, 'plastic_black', loft([C(.054, -.03), C(.053, -.002), C(.048, .002), C(.041, -.008)], cap=False)); B.put(pid, 'lamp_mirror', loft([C(.041, -.010), C(.030, -.024), C(.001, -.028)])); B.put(pid, 'lamp_lens', loft([C(.041, -.007), C(.030, -.004), C(.012, -.003)]))
    # 水箱罩：黑框 + 直柵（成對）+ 深色底
    d = sdf(KID, m.A['u'], m.A['y']); fm = clip(m, .013 - d); fm = clip(fm, sdf(KID, fm.A['u'], fm.A['y']) + .0035); d = sdf(KID, fm.A['u'], fm.A['y']); t = np.clip((d + .0035) / .0165, 0, 1); w = []; flange(off(fm, -.002), .050, wall=w); B.put(pid, 'gloss_black', w[0], 'planar'); fm.V = fm.V + fm.N * (.010 * np.sqrt(np.clip(1 - (2 * t - 1) ** 2, 0, 1)) - .002)[:, None]; B.put(pid, 'gloss_black', renorm(fm), (4000, 1400, 400))
    q = R(KID, .010); B.put(pid, 'dark', off(q, -.072), (500, 200, 60))
    lo, hi = KID.min(0), KID.max(0); us = lo[0] + .056 + np.arange(6) * .0465
    for c in us:
        for du in ((-.0055, .0055) if B.d != 'low' else (0,)):
            uu = np.full(41, c + du); yy = np.linspace(lo[1], hi[1], 41); ins = sdf(KID, uu, yy) > .005; yk = yy[ins]
            if len(yk) < 5: continue
            yk = yk[0] + (yk[-1] - yk[0]) * np.array([0, .69, 1.] if B.d == 'low' else [0, .5, .65, .69, .73, 1.])
            dp = np.interp((yk - yk[0]) / (yk[-1] - yk[0]), [0, .69, 1], [.026, .006, .026])      # 直柵的折角在上面三分之一處往前頂（照片）
            V, N = B.at(np.full(len(yk), c + du), yk); V = V.copy(); V[:, 1] = yk; N = nrm(N * [1, 0, 1]); S_ = np.cross(N, [0, 1, 0]); k = np.stack([V - N * (dp + z)[:, None] + S_ * w for z, w in ((.0012, -.0017), (0, -.0008), (0, .0008), (.0012, .0017), (.034, .0017), (.034, -.0017))], 1); B.put(pid, 'gloss_black', loft(k))
    if B.d == 'high':
        for yy in np.arange(lo[1] + .012, hi[1] - .008, .011):
            uu = np.linspace(lo[0], hi[0], 24); ins = sdf(KID, uu, np.full(24, yy)) > .006; uu = uu[ins]
            if len(uu) > 3: V, N = B.at(uu, np.full(len(uu), yy)); V[:, 1] = yy; B.put(pid, 'plastic_black', tube(V - N * .064, .0014, 4))
    # 水箱罩與頭燈之間的黑色接片
    B.put(pid, 'gloss_black', flange(off(R(LINK, -.001), -.004), .02), (900, 300, 90))
    # 徽章座（素面）、空白車牌
    (P,), (N,) = B.at(0., .703); disc(B, pid, P, N, .0405)
    plate(B, pid, np.array([2.279, .422, 0]), np.array([1, .05, 0]))
    # 下巴底板
    b = np.linspace(0, U(1.87), 40); V, N = B.at(b, ybot(b) + .010, True); V = V.copy(); N = nrm(N * [1, 0, 1]); V[:, 1] = ybot(b) + .010; P = np.stack([V - N * .016 + [0, .004, 0], V * [1, 1, 1] - N * .10 + [0, .016, 0], np.stack([np.full(40, 1.92), V[:, 1] + .02, np.minimum(V[:, 2] * .8, .62)], 1)], 1); w = grid(P); B.put(pid, 'plastic_black', w); w = w.cp(); w.F = w.F[:, ::-1]; w.N = -w.N; B.put(pid, 'plastic_black', w)

def disc(B, pid, P, N, r):
    N = nrm(N); s = nrm(np.cross([0, 1., 0], N)) if abs(N[1]) < .95 else np.array([0, 0, 1.]); t = np.cross(N, s); a = np.linspace(0, 2 * np.pi, B.lod(48, 28, 14), endpoint=False); C = lambda q, z: P + N * z + s * (np.cos(a) * q)[:, None] + t * (np.sin(a) * q)[:, None]
    B.put(pid, 'badge_seat', loft([C(r, -.004), C(r, .0025), C(r * .97, .004), C(r * .5, .0048), C(.002, .005)]), both=False); B.put(pid, 'trim_satin', tube(C(r * .97, .0035), .0014, B.lod(6, 5, 3), closed=True, up=N), both=False)
def plate(B, pid, c, n, w=.38, h=.16):
    n = nrm(n); s = np.array([0, 0, 1.]); t = nrm(np.cross(s, n)); t = t if t[1] > 0 else -t; q = smooth([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)], .012); C = lambda k, z: c + n * z + s * (q[:, 0] * k)[:, None] + t * (q[:, 1] * k)[:, None]
    B.put(pid, 'plate_blank', loft([C(1, -.001), C(1, .0012), C(.985, .0022), C(.97, .0008), C(.01, .0008)]), both=False)

def rear(B):
    pid = 'body.rear_bumper'; m = B.ring(U(-1.6), L, h=B.lod(.006, .010, .02)); yb = lambda u: np.interp(u, [DU0 - .05, DU0, L - .55, L], [.33, .345, .375, .385])
    q = clip(m, np.where(m.A['u'] > DU0 - .035, 1., -1.) * 1.); q = clip(q, q.A['y'] - yb(q.A['u'])); q = clip(q, np.interp(q.A['u'], DIF[:, 0], DIF[:, 1]) + .012 - q.A['y']); q = off(q, -.010); B.put(pid, 'plastic_black', q, (1600, 700, 220))
    b = np.linspace(DU0 - .035, L, 30); V, N = B.at(b, yb(b)); V[:, 1] = yb(b); P = np.stack([V - N * .010, V - N * .03 - [0, .006, 0], np.stack([np.full(30, -1.98), np.full(30, .33), V[:, 2] * .92], 1)], 1); w = grid(P); B.put(pid, 'plastic_black', w); w = w.cp(); w.F = w.F[:, ::-1]; w.N = -w.N; B.put(pid, 'plastic_black', w)
    for n in uy('pdc'):
        (P,), (N,) = B.at(*n, True); a = np.linspace(0, 2 * np.pi, B.lod(24, 14, 8), endpoint=False); s = nrm(np.cross([0, 1., 0], N)); t = np.cross(N, s); C = lambda r, z: P + N * z + s * (np.cos(a) * r)[:, None] + t * (np.sin(a) * r)[:, None]; B.put(pid, 'dark', loft([C(.0118, -.004), C(.0118, .0003), C(.001, .0003)])); B.put(pid, 'paint_body', loft([C(.0098, -.002), C(.0098, .0010), C(.0085, .0016), C(.001, .0016)]))
    (P,), (N,) = B.at(L, .980); disc(B, 'body.trunk_lid', P, N, .0405); (P,), (N,) = B.at(L, .832); plate(B, 'body.trunk_lid', P + [.016, 0, 0], np.array([-1, -.02, 0]))
    V = np.array([[-2.232, .918, 0], [-2.226, .918, .16], [-2.214, .918, .30]]); B.put('body.trunk_lid', 'plastic_black', tube(np.vstack([(V[1:] * [1, 1, -1])[::-1], V]) + [.012, -.006, 0], .004, 6), both=False)

def spoiler(B):
    """行李廂蓋後緣的亮黑小尾翼（ZL 實車加裝，照車尾照片）：兩端收到零，中段高約 3 公分"""
    deck = DOM['deck'][0]; tl = uy('tline'); u = np.linspace(5.168, L, B.lod(60, 30, 12)); E, _ = B.at(u, np.interp(u, tl[:, 0], tl[:, 1]), True); E[-1, 2] = 0
    E = np.vstack([E, (E[:-1] * [1, 1, -1])[::-1]]); s = np.abs(E[:, 2]) / np.abs(E[0, 2]); t = np.clip((1 - s) / .30, 0, 1) ** .7
    b = nrm(np.stack([-np.ones(len(s)), np.zeros(len(s)), .30 * E[:, 2] / .58], 1)); up = np.array([0, 1., 0])
    def on(d, h): P = E - b * np.broadcast_to(d, len(s))[:, None]; P[:, 1] = np.maximum(deck(P[:, 0], P[:, 2]), E[:, 1]); return P + up * np.broadcast_to(h, len(s))[:, None]
    H = .007 + .027 * t; sec = [on(.016 + .050 * t, -.005), on(.0145 + .043 * t, .0025), on(.014 + .026 * t, .004 + .009 * t), on(.012 + .010 * t, .005 + .019 * t), on(.010 - .006 * t, H), on(.010 - .009 * t, H - .003), on(.011 - .002 * t, H * .35), on(.012, -.005)]
    B.put('body.trunk_lid', 'gloss_black', loft(np.stack(sec, 1)), both=False)

def details(B):
    pid = 'body.shell'
    for n in HANDLES:   # 門把：前端尖、後端圓的長條，中間懸空；前門後段是鎖頭蓋（照片）
        P = p3(n); t = np.linspace(-1, 1, B.lod(40, 20, 9)); w = (P[0, 0] - P[-1, 0]) / 2 + .003; c = (P[0, 0] + P[-1, 0]) / 2; a = np.linspace(0, 2 * np.pi, B.lod(16, 10, 6), endpoint=False); sq = lambda v: np.sign(v) * np.abs(v) ** .75
        hh = PchipInterpolator([-1, -.9, -.6, -.2, .5, .85, .95, 1], [.004, .0095, .0145, .0178, .0185, .0175, .0135, .005]); out = PchipInterpolator([-1, -.85, -.5, 0, .5, .85, 1], [-.003, .003, .0115, .015, .0145, .009, -.002])
        def sec(t, g=0.):
            x = c - t * w; y = np.interp(x, P[::-1, 0], P[::-1, 1]) + .002; V, N = B.at(np.array([U(v) for v in x]), y); V = np.stack([x, y, V[:, 2]], 1); N = nrm(N * [1, 0, 1])
            return V[:, None] + N[:, None] * (out(t)[:, None] + ((.0072 + g) * sq(np.cos(a)))[None])[..., None] + np.array([0, 1, 0]) * ((hh(t) + g)[:, None] * sq(np.sin(a))[None])[..., None], N
        B.put(pid, 'paint_body', loft(sec(t)[0]))
        if B.d != 'low': B.put(pid, 'dark', loft(sec(np.array([.555, .562, .569]), .0003)[0], cap=False))
        if n == 'handF' and B.d != 'low':
            R, N = sec(np.array([.76, .77])); k = R[0].mean(0) + N[0] * .0074; s_ = nrm(np.cross([0, 1., 0], N[0])); C = lambda r, z: k + N[0] * z + s_ * (np.cos(a) * r)[:, None] + np.array([0, 1, 0]) * (np.sin(a) * r)[:, None]
            B.put(pid, 'dark', loft([C(.0098, -.003), C(.0098, .0004), C(.0070, .0004), C(.0066, -.0008), C(.001, -.0008)])); B.put(pid, 'trim_satin', loft([C(.0062, -.002), C(.0060, .0002), C(.001, .0002)]))
    # 後視鏡：截面沿 z 掃（側視外形照照片）
    S = smooth(np.array([[.640, 1.030], [.633, 1.062], [.604, 1.104], [.560, 1.131], [.494, 1.139], [.441, 1.136], [.402, 1.108], [.381, 1.065], [.388, 1.040], [.435, 1.006], [.520, .968], [.611, .964], [.638, .975]]), .010, 3); lo_, hi_ = S.min(0), S.max(0)
    st = np.array([   # z、下緣、上緣、後緣、前緣（從車身側到外側）
        [.8300, 1.000, 1.100, .420, .590], [.8330, .976, 1.120, .400, .622], [.8420, .966, 1.130, .388, .637], [.8650, .965, 1.136, .382, .640], [.9000, .968, 1.139, .381, .638], [.9350, .975, 1.137, .381, .632],
        [.9650, .984, 1.130, .383, .622], [.9880, .996, 1.115, .386, .606], [1.0010, 1.008, 1.098, .391, .588], [1.0085, 1.020, 1.082, .399, .568], [1.0125, 1.034, 1.068, .413, .540]])
    T = np.r_[0, np.cumsum(np.hypot(*np.diff(st[:, [0, 4]], axis=0).T) + .004)]; st = PchipInterpolator(T / T[-1], st)(np.linspace(0, 1, B.lod(34, 18, 9)))
    R = np.stack([np.concatenate([(S - lo_) / (hi_ - lo_) * [xf - xr, yt - yb_] + [xr, yb_], np.full((len(S), 1), z)], 1) for z, yb_, yt, xr, xf in st]); mr = loft(R)
    low = lambda V: V[:, 1] - (.982 + .34 * (.640 - V[:, 0]) + .22 * (V[:, 2] - .84))      # 車漆蓋和下半黑殼的分界：往外、往後都是上揚的
    cap = clip(mr, low(mr.V) - .001); B.put(pid, 'paint_body', flange(cap.cp(), .006), (3600, 1200, 320)); B.put(pid, 'gloss_black', off(clip(mr, -low(mr.V)), -.001), (1500, 500, 140))
    st = clip(cap, .0085 - low(cap.V)); st = clip(st, st.V[:, 2] - .895); st = clip(st, st.V[:, 0] - .47 - .6 * np.maximum(.96 - st.V[:, 2], 0)); B.put(pid, 'lamp_mirror', off(st, .0008), (900, 300, 80))
    gl = clip(mr, .405 - mr.V[:, 0]); B.put(pid, 'lamp_glass', off(gl, .0010), (500, 200, 60))      # 鏡面在殼的背面
    B.put(pid, 'gloss_black', tube([[.560, .950, .770], [.545, .972, .815], [.530, .990, .860]], np.array([.030, .024, .020]), B.lod(12, 8, 5), flat=1.5))
    # 三角窗飾板（鏡座）
    # 鯊魚鰭
    x = np.linspace(-.905, -1.095, B.lod(18, 10, 6)); h = np.interp(x, [-1.095, -1.080, -1.055, -1.0, -.93, -.905], [.004, .040, .062, .052, .018, .002]); w = np.interp(x, [-1.095, -1.05, -.97, -.905], [.020, .036, .030, .004]); base = ROOF(x, x * 0) - .003; a = np.linspace(0, np.pi, 11); R = np.stack([np.stack([np.full(11, p), b + hh * np.sin(a) ** .8, ww * np.sign(np.cos(a)) * np.abs(np.cos(a)) ** 2.4], 1) for p, b, hh, ww in zip(x, base, h, w)]); B.put(pid, 'paint_body', loft(R), both=False)
    # 側面飾條（素面，不放字樣）
    P = p3('emb'); u = np.array([UA(*q) for q in P[:, [0, 2]]]); V, N = B.at(np.linspace(*u, 6), np.linspace(*P[:, 1], 6)); a = np.linspace(0, 2 * np.pi, 4, endpoint=False) + np.pi / 4; R = V[:, None] + N[:, None] * (.0045 * np.cos(a))[None, :, None] + np.array([0, 1, 0]) * (.0065 * np.sin(a))[None, :, None]; B.put(pid, 'trim_satin', loft(R))
    # 輪拱內襯
    for A, cx, zi in ((ARF, 1.5, .50), (ARR, -1.31, .52)):
        P = dense(A, B.lod(4, 3, 2)); P = P[P[:, 1] > .24]; c = np.array([cx, .33]); Q = c + (P - c) * 1.012; z = LINER(B, Q)
        inn = np.stack([Q[:, 0], Q[:, 1], np.full(len(Q), zi)], 1); G = np.stack([np.stack([Q[:, 0], Q[:, 1], z], 1), inn], 1)
        disc = np.stack([inn, np.repeat([[cx, .27, zi]], len(Q), 0)], 1)      # 內側的封板：不然會從輪拱上緣看穿到對面
        for g_ in (G, disc): w = grid(g_); B.put(pid, 'dark', w); w = w.cp(); w.F = w.F[:, ::-1]; w.N = -w.N; B.put(pid, 'dark', w)

def underside(B):
    pid = 'body.shell'
    # 葉子板內側的導水槽、雨刷飾板兩端的封板：引擎蓋縫往下看不會看到地面
    for s in (1, -1): B.prism(pid, 'dark', [(.66, .56 * s), (1.03, .56 * s), (1.03, GUTTER[0] * s), (.66, (GUTTER[0] + .02) * s)][::s], GUTTER[1], GUTTER[1] + .004, 0)
    # 前擋玻璃下緣往下的封板：從引擎蓋後緣的縫往下看是黑的，不會看穿到地面
    e = dense(np.array(WSB)[:, [0, 2]], B.lod(4, 2, 1)); e = np.stack([e[:, 0], np.interp(e[:, 1], np.array(WSB)[:, 2], np.array(WSB)[:, 1]) - .006, e[:, 1]], 1); e = np.vstack([e, WSEND])
    w = grid(np.stack([e, e + [.055, -.09, 0]], 1)); B.put(pid, 'dark', w); w = w.cp(); w.F = w.F[:, ::-1]; w.N = -w.N; B.put(pid, 'dark', w)
    x = np.linspace(.99, 1.93, B.lod(24, 12, 6)); ye, ze = (np.interp(x, hb[::-1, 0], hb[::-1, k]) for k in (1, 2))
    w = grid(np.stack([np.stack([x, ye - .045, ze - .075], 1), np.stack([x, ye - .030, ze + .014], 1)], 1)); w.N = np.repeat([[0, 1., 0]], len(w.V), 0); B.put(pid, 'dark', w)
    # 油箱蓋：右後葉子板，細縫 + 按壓處的淺凹（位置示意）
    q = sm(np.array([[-.088, .070], [.072, .078], [.082, -.066], [-.074, -.078]]), .034); q = np.vstack([q, q[:1]]) + [-1.655, .845]; P, N = B.at(np.array([U(v) for v in q[:, 0]]), q[:, 1], True); T = nrm(np.gradient(P, axis=0)); S = np.cross(N, T) * B.lod(.0012, .0015, .0022); w = grid(np.stack([P + S, P - S], 1) + N[:, None] * .0009); w.N = np.repeat(N, 2, 0); B.put(pid, 'dark', w, both=False)
    side_z = lambda x, y: B.at(np.array([U(v) for v in np.ravel(x)]), np.ravel(y))[0][:, 2].reshape(np.shape(x)); interior(B, side_z)
    # 防火牆（引擎室與座艙的隔板）與左右底板；中央通道留空，傳動軸與排氣管從這裡過
    B.box(pid, 'plastic_black', (.60, .78, 0), (.02, .36, 1.38), .004)
    for s in (1, -1): B.box(pid, 'dark', (.08, .225, .585 * s), (1.90, .012, .52), 0)

ALL = [panels, lamps, front, rear, spoiler, details, underside]
def main(name='body'):
    out = os.environ.get('BODY_OUT', OUT)
    for d in ([a for a in sys.argv[1:] if a in ('high', 'mid', 'low')] or ['high', 'mid', 'low']):
        B = Body(d)
        for f in ALL: f(B)
        B.flush(); os.environ.get("NOLIGHT") or light(B); B.export(os.path.join(out, f'{name}.{d}.glb'))
if __name__ == '__main__': main()
