"""
F32 420i 雙門轎跑的車身 → public/models/body_f32.<high|mid|low>.glb

    python scripts/blender/build_body_f32.py [high mid low]
    npm run models:pack

曲面、切割、收邊、烘光全部沿用 build_body.py，這裡只寫 F32 不一樣的地方：
    body_f32.py           曲面的線（官方新聞照描的）
    body_curves_f32.json  車燈、水箱罩、進氣口、門縫、尾燈…的輪廓
    本檔                  Sport Line 前保桿飾框、LED 頭燈、車側導流孔、尾燈、後保桿飾條

不放商標與字樣：徽章位置是素面圓座、車牌是空白板、葉子板小飾牌沒有字。
"""
import os
os.environ['CAR'] = 'f32'
import build_body as BB
from build_body import *
from body_surface import X0, XA, XW, WSB
import body_surface as BS

def out_(**k): [setattr(BB, n, v) for n, v in k.items()]
sym0 = lambda P: np.vstack([P, (P * [-1, 1])[::-1]])                 # 前中心對稱的封閉輪廓
def half0(n): P = uy(n); P = P[P[:, 0] > .004]; return P
# ── 頭燈：上緣貼著引擎蓋縫，中間那條黑邊也算在燈裡 ──
lo_, ho_ = uy('hl_low'), uy('hl_out'); _u = np.linspace(UA(2.20, .42), UA(1.80, .83), 200); _y = RING.knots(_u)[:, 8, 1]
UN, UH_ = UA(2.037, .628), UA(1.961, .711)                             # 引擎蓋前縫、側縫碰到燈的位置
top = np.linspace(uy('link')[1, 0] + .012, UN, 14); link = uy('link'); yt = np.interp(top, [top[0], (top[0] + UN) / 2, UN], [link[1, 1] + .002, .672, np.interp(UN, _u, _y)])
mid = np.linspace(UN, UH_, 8)[1:]; HLT = np.vstack([np.stack([top, yt], 1), np.stack([mid, np.interp(mid, _u, _y) + .003], 1), ho_[1:]])      # 內 → 外
HL = np.vstack([HLT, lo_])
KID, KIN, LINK = dense(uy('kidney'), 3, True), smooth(dense(uy('kid_in'), 3, True), .008, 3), link
# ── 前保桿的黑色區：中央開口＋兩側飾框（BLK）、下巴的黑色下唇（LIPB） ──
BLK, LIPB = dense(sym0(half0('blk')), 5, True), sym0(np.vstack([half0('lipb')[:-1], [half0('lipb')[-1, 0], .05], [.02, .05]]))
FRC, FRS = dense(sym0(half0('cen')), 5, True), dense(uy('sint'), 5, True)
FS = uy('fseam'); TRK = uy('trunk')[2:]; TRK = np.vstack([[UA(-2.155, .589), .976], TRK]); TRK[-1, 0] = L
TLO, TLI, RB = sm(uy('tl_out'), .014), sm(uy('tl_in'), .008), uy('rbseam')
_b = np.linspace(-.3, L + .3, 900); _by = RING.knots(np.where(_b < 0, -_b, np.where(_b > L, 2 * L - _b, _b)))[:, 0, 1] + .006
ybot = lambda u: np.interp(u, _b, _by)
paint_low = lambda u, y: y - ybot(u)
ext_ = lambda A: np.vstack([A[:1] * [1, 0] + [0, .02], A, A[-1:] * [1, 0] + [0, .02]])
ARF, ARR = p3('archF')[:, :2], p3('archR')[:, :2]
FBR = np.vstack([[-1, -1], [-1, 3], [UN - .03, 3], [UN - .03, .672], [FS[0, 0] - .10, .665], FS, [FS[-1, 0], -1]])
RBB = np.vstack([[RB[0, 0], -1], RB, [RB[-1, 0] + .03, .800], [TRK[2, 0], .800], TRK[2:], [L + 1, TRK[-1, 1]], [L + 1, -1]])
TKB = np.vstack([[TRK[0, 0], 3], TRK, [L + 1, TRK[-1, 1]], [L + 1, 3]])
# ── 折線 ──
_v = np.linspace(U(1.36), U(-1.93), 44); WAIST = np.stack([_v, RING.knots(_v)[:, 6, 1]], 1)
SKIRT = np.array([[U(x), y] for x, y in p3('sill')[:, :2]]) - [0, .004]
LEDGE = np.vstack([uy('ledge')[:-1], [L + .1, uy('ledge')[-1, 1]]]); STRIP = uy('strip'); RLOW = uy('rlow'); VAL = np.vstack([uy('valan')[:-1], [L + .1, uy('valan')[-1, 1]]])
DUCK = np.vstack([uy('tline')[:-1], [L + .1, uy('tline')[-1, 1]]]); TFOLD = np.vstack([uy('tfold')[:-1], [L + .1, uy('tfold')[-1, 1]]]); TREC = np.vstack([uy('trec')[:-1], [L + .1, uy('trec')[-1, 1]]]); TRECL = np.vstack([uy('trecl')[:-1], [L + .1, uy('trecl')[-1, 1]]])
RSTEP = np.vstack([RLOW, [STRIP[4, 0] + .03, STRIP[4, 1] + .012], [L + .1, STRIP[0, 1] + .008]])          # 後保桿下段往內縮的界線
CREASE = [(RSTEP, True, (0, 1, -1))] + [(P, False, (0, 1, -1)) for P in (WAIST, LEDGE, TREC, TRECL, TFOLD, DUCK, VAL)] + [(SKIRT, False, (0, 1, -1, 3, -3, 6, -6))]
BRO = sm(uy('br_out'), .006)
def ring_disp(u, y, x):
    d = np.zeros_like(u); fl = lambda e: .0045 * (1 - ss(0, .040, np.abs(e))); d += fl(arch(x, y, ARF)) * (np.abs(x - 1.5) < .46) + fl(arch(x, y, ARR)) * (np.abs(x + 1.31) < .46)
    fr = u < U(1.6)
    if fr.any():
        a, b = u[fr], y[fr]; q = .006 * bump_(sdf(KID, a, b), -.003, .014)                                  # 水箱罩外圍微微鼓起
        e = sdf(BLK, a, b); q += .007 * bump_(e, -.030, .034)           # 飾框四周的車漆微微鼓起
        q -= .012 * np.exp(-((b - .515) / .050) ** 2) * ss(.62, .95, a)                                      # 頭燈下方一道淺凹
        d[fr] += q
    m = (x < 1.14) & (x > -.95); ys = np.interp(x, SKX[:, 0], SKX[:, 1]); d += np.where(m, .012 * (1 - np.exp(-np.maximum(ys - y, 0) / .014)), 0)
    sd = (u > U(1.40)) & (u < U(-1.95))
    if sd.any():
        a, b = u[sd], y[sd]; wy = np.interp(a, WAIST[:, 0], WAIST[:, 1]); f = ss(U(1.36), U(1.0), a) * ss(U(-1.93), U(-1.75), a)
        d[sd] += f * (.0045 * np.exp(-np.abs(b - wy) / .020) - .007 * np.exp(-((b - wy + .055) / .035) ** 2))  # 腰線：上面朝天、下面收進去
        d[sd] -= .010 * np.exp(-((b - .375) / .055) ** 2) * ss(U(1.05), U(.75), a) * ss(U(-.95), U(-.60), a)    # 門板下段的凹
    c = p3('handF').mean(0); r = np.hypot((x - c[0] - .004) / .092, (y - c[1]) / .058); d -= np.where(np.abs(x - c[0]) < .2, .014 * ss(1.0, .10, r), 0)
    rr = u > U(-1.65)
    if rr.any():
        a, b = u[rr], y[rr]; P = np.vstack([RSTEP, [L + .1, .05], [RSTEP[0, 0], .05]]); s = sdf(P, a, b); q = -np.where(s > 0, .012 * (1 - np.exp(-np.maximum(s, 0) / .010)), 0)
        V = np.vstack([VAL, [L + .1, .05], [VAL[0, 0], .05]]); s = sdf(V, a, b); q -= np.where(s > 0, .008 * (1 - np.exp(-np.maximum(s, 0) / .006)), 0)
        q += ridge(LEDGE, a, b, .0075, .020, LEDGE[0, 0] - .02, LEDGE[0, 0] + .16)
        T = np.vstack([TREC, TRECL[::-1]]); dt = pdist(np.vstack([[TREC[0, 0] - .01, TREC[0, 1]], TREC]), a, b); s = sdf(np.vstack([[TREC[0, 0] - .01, TREC[0, 1]], TREC, TFOLD[::-1]]), a, b)
        q -= ss(TREC[0, 0] - .005, TREC[0, 0] + .055, a) * np.where(s > 0, .024 * (1 - np.exp(-dt / .007)) * ss(0, .085, pdist(np.vstack([TFOLD[::-1], [TREC[0, 0] - .01, TREC[0, 1]]]), a, b)), 0)
        q += ridge(TFOLD, a, b, .005, .014, TFOLD[0, 0] - .05, TFOLD[0, 0] + .1) + ridge(DUCK, a, b, .0045, .012, DUCK[0, 0] - .02, DUCK[0, 0] + .10)
        d[rr] += q
    return d
SKX = p3('sill')[::-1, :2] - [0, .004]
# 尾管缺口（只有左側）：位置跟共用的排氣管一樣（build_chassis.py 的 T）
_a = np.linspace(0, np.pi, 24); TIP = np.vstack([[L - .476 + .049, .1], np.stack([L - .476 + .049 * np.cos(_a), .358 + .045 * np.sin(_a)], 1), [L - .476 - .049, .1]])
def NT(m): m = refine(m, lambda u, y, x: np.where(u > L - .7, sdf(TIP, u, y), 1), .008); return clip(m, np.where(m.A['u'] > L - .7, -sdf(TIP, m.A['u'], m.A['y']), 1.))
LINER = lambda B, Q: np.array([B.at(U(x), max(y, .22))[0][0, 2] for x, y in Q]) - .010      # 內襯外緣貼著葉子板內側
NOWALL = lambda c: (c[:, 0] < -2.06) & (c[:, 0] > -2.21) & (c[:, 1] > .968) & (np.abs(c[:, 2]) > .47)      # 行李廂蓋後角：直立面會從蓋子上面冒出來
out_(HL=HL, NOWALL=NOWALL, LINER=LINER, NOTCH=NT, GUTTER=(.775, .830), HLB=HL, KID=KID, LINK=LINK, CEN=BLK, SINT=LIPB, FS=FS, TRK=TRK, TLO=TLO, TLI=TLI, RB=RB, ybot=ybot, paint_low=paint_low, ARF=ARF, ARR=ARR, FBR=FBR, RBB=RBB, TKB=TKB, CREASE=CREASE, ring_disp=ring_disp,
     sliver=lambda u, y: np.full(np.shape(u), .01), HANDLES=('handF',), TKX=(-2.155, .589), FRAME='gloss_black', RWC=([-1.777, .562], [.30, .045], [-.03, -1.]), WSEND=[.765, .935, .715],
     DOORS=[('doorF', [[.722, .922]]), ('doorB', [[-.460, .985]])], SIDECUT=[[[-.460, .985], [-.462, .950]], [[.722, .922], [.775, .885]]],
     PILLARS=[('bp1', 'bp2', 0, -.0025), ('bp2', 'bp3', .0025, 0)], GLASSGAP=[('bp1', 'bp3')])

def inside(m, P, a=0.): return clip(m, sdf(P, m.A['u'], m.A['y']) - a)
def outside(m, P, a=0.): return clip(m, -sdf(P, m.A['u'], m.A['y']) - a)
def lamps(B):
    m0 = B.ring(0, U(1.6), h=B.lod(.0045, .007, .014)); pid = 'body.shell'; m0.A['d'] = sdf(HL, m0.A['u'], m0.A['y']); hl = clip(m0, m0.A['d'] - .0005); uu, yy = hl.A['u'], hl.A['y']
    # 燈殼：上緣一道黑邊（引擎蓋與燈之間），其餘透明
    T = dense(HLT, 5); band = np.interp(uu, [HLT[0, 0], .60, UN, UH_, HLT[-1, 0]], [.004, .008, .007, .004, .003]) - pdist(T, uu, yy); hl.A['b'] = band
    B.put(pid, 'gloss_black', off(clip(hl, band), -.003), (1500, 600, 200)); lens = clip(hl, -band); B.put(pid, 'lamp_lens', off(lens, -.0015), (3500, 1200, 400))
    d = hl.A['d']; dep = .055 * (1 - np.exp(-d / .010)) * ss(.0, .03, d) + .004; bk = hl.cp(); bk.V = bk.V - bk.N * dep[:, None]; B.put(pid, 'lamp_bezel', renorm(bk), (6000, 1800, 400))
    rim = clip(m0, m0.A['d'] + .0012); rim = clip(rim, .0045 - rim.A['d']); B.put(pid, 'gloss_black', off(rim, -.0022), (2600, 900, 300))
    # 上緣眉板（銀灰、鑲亮邊），外寬內窄
    br = lens.cp(); w = .010 + .020 * ss(.62, 1.0, br.A['u']) * ss(HLT[-1, 0] + .02, HLT[-1, 0] - .12, br.A['u']); br.A['w'] = w + br.A['b']; lid = clip(br, br.A['w']); B.put(pid, 'lamp_lid', off(lid, -.0065), (1500, 500, 150)); B.put(pid, 'lamp_mirror', off(clip(br, .0018 - np.abs(br.A['w'])), -.0085), (900, 300, 80))
    # 下緣亮條
    lowl = dense(lo_[2:-1], 6); B.band(pid, 'lamp_mirror', lowl, [(s * k, z) for s in (1,) for k, z in ((.0072, -.012), (.0082, -.0045), (.0112, -.0045), (.0122, -.012))] if sdf(HL, *(lowl[40] + inn_(lowl, 40) * .005)[:, None])[0] > 0 else [(-k, z) for k, z in ((.0072, -.012), (.0082, -.0045), (.0112, -.0045), (.0122, -.012))], B.at, B.lod(.010, .02, .06), closed=False)
    # LED 雙光圈：上緣被眉板切平、下緣切平的圓環
    for (u0, y0), r in zip(uy('halo'), (.0545, .0500)):
        (P,), (N,) = B.at(u0, y0); ax = nrm(np.array([1., .0, .30])); up_ = np.array([0, 1., 0]); sx = nrm(np.cross(up_, ax)); c = P - N * .036
        a = np.linspace(0, 2 * np.pi, B.lod(56, 30, 14), endpoint=False); ys = np.sin(a); ys = np.where(ys < -.74, -.74 + (ys + .74) * .15, ys); ys = np.where(ys > .80, .80 + (ys - .80) * .3, ys); O = lambda q, dz: c + ax * dz + sx * (np.cos(a) * q)[:, None] + up_ * (ys * q)[:, None]
        B.put(pid, 'lamp_ring', tube(O(r, .012), .0042, B.lod(10, 7, 4), closed=True, up=ax)); B.put(pid, 'lamp_mirror', loft(np.stack([O(r * .95, .010), O(r * .86, -.008), O(r * .80, -.014)]), cap=False)); B.put(pid, 'lamp_bezel', loft([O(r * 1.16, .002), O(r * 1.06, .012), O(r * 1.06, -.02)], cap=False))
        # 圈內：上半反光杯（直肋）、中間一道橫梁、下半透鏡
        H = lambda t, v, z: c + ax * z + sx * t * r + up_ * v * r
        g = np.stack([np.stack([H(t, v, -.014 - .012 * np.cos(t * 1.4)) for v in np.linspace(.12, .74 * (1 - .35 * t * t), 4)]) for t in np.linspace(-.80, .80, B.lod(25, 13, 6))]); w = grid(g); w.N = nrm(np.broadcast_to(ax, w.V.shape) + up_ * -.3); B.put(pid, 'lamp_mirror', w)
        g = np.stack([np.stack([H(t, v, -.012) for v in np.linspace(-.72 * (1 - .3 * t * t), -.10, 3)]) for t in np.linspace(-.80, .80, B.lod(17, 9, 5))]); w = grid(g); w.N = nrm(np.broadcast_to(ax, w.V.shape) + 0.); B.put(pid, 'lamp_glass', w)
        if B.d != 'low':
            for t in np.linspace(-.66, .66, 9): v = .72 * (1 - .35 * t * t); B.put(pid, 'lamp_bezel', tube([H(t, .14, -.010), H(t, v, -.010)], .0011, 4))
            for t in (-.35, 0, .35): B.put(pid, 'lamp_mirror', tube([H(t, -.62, -.009), H(t, -.12, -.009)], .0014, 4))
        B.put(pid, 'lamp_mirror', loft([np.stack([H(s, v, z) for v, z in ((-.10, -.014), (-.10, .002), (.05, .004), (.05, -.014))]) for s in (-.86, .86)]))
    # 外側四道橫向導光片、內端兩道亮片
    for k in range(4 if B.d != 'low' else 2):
        yy_ = .672 - .019 * k; us_ = np.linspace(uy('halo')[0, 0] + .066, HLT[-1, 0] + .02, 14); ins = sdf(HL, us_, np.full(14, yy_)) > .012; us_ = us_[ins]
        if len(us_) > 2: P, N = B.at(us_, np.full(len(us_), yy_)); B.put(pid, 'lamp_mirror', tube(P - N * .010, .0048, B.lod(8, 6, 4), flat=.5))
    for dy in (.0, -.022): P, N = B.at(np.linspace(HLT[0, 0] + .012, uy('halo')[1, 0] - .070, 5), np.linspace(.622, .628, 5) + dy); B.put(pid, 'lamp_mirror', tube(P - N * .008, .0045, B.lod(8, 6, 4), flat=.5))
    # ── 尾燈：上段琥珀方向燈，下面兩道往外往上收的燈條（L 形），內側燈白色倒車燈 ──
    m1 = B.ring(U(-1.7), L, h=B.lod(.0045, .007, .014), disp=False); u0, u1 = TLO[:, 0].min(), TLO[:, 0].max()
    for P, pid, inn in ((TLO, 'body.shell', 0), (TLI, 'body.trunk_lid', 1)):
        t = clip(m1, sdf(P, m1.A['u'], m1.A['y']) - .0005); d = sdf(P, t.A['u'], t.A['y']); t.A['d'] = d; lens = off(t, .008 * np.sqrt(np.clip(1 - (1 - np.clip(d / .016, 0, 1)) ** 2, 0, 1)) - .002); lens.A = t.A; lens = renorm(lens); y, uu = lens.A['y'], lens.A['u']
        if inn: z = np.minimum(np.abs(y - (.823 - .010 * ss(u1, L - .33, uu))), np.abs(y - (.786 - .004 * ss(u1, L - .33, uu)))); g = np.minimum(.0085 - z, d - .010)
        else:
            k = ss(u0 + .20, u0 + .06, uu); z = np.minimum(np.abs(y - (.823 + .030 * k)), np.abs(y - (.784 + .046 * k))); z = np.where(uu < u0 + .050, 9, z); g = np.minimum(np.where(uu > u0 + .05, .0095, .0) - z, d - .010)
        lens.A['g'] = g; am = -np.ones(len(y))
        if not inn: am = np.minimum(np.minimum(y - .862, u1 - .060 - uu), np.minimum(uu - (u0 + .115 + .9 * np.maximum(.885 - y, 0)), np.minimum(d - .010, 5.10 - uu)))
        lens.A['a'] = am; glow = clip(lens, g); rest = clip(lens, -g); B.put(pid, 'tail_glow', glow, (2400, 900, 260)); B.put(pid, 'tail_amber', clip(rest, rest.A['a']), (900, 400, 100)) if not inn else None; rest = clip(rest, -rest.A['a']); dk = np.abs(rest.A['y'] - .803) - .008; rest.A['k'] = np.maximum(-dk, np.maximum(.768 - rest.A['y'], .004 - rest.A['d'])); B.put(pid, 'tail_dark', clip(rest, rest.A['k']), (1400, 500, 140)); B.put(pid, 'tail_red', clip(rest, -rest.A['k']), (3600, 1300, 400))
        if inn: v = np.array([[u1 + .10, .846], [u1 + .235, .843], [u1 + .235, .829], [u1 + .12, .828]]); B.put(pid, 'tail_clear', off(clip(lens, sdf(v, uu, y)), .0008), (400, 200, 60))
    m1 = B.ring(U(-1.7), L, h=B.lod(.0045, .007, .014)); B.put('body.rear_bumper', 'reflector_red', off(inside(m1, sm(uy('refl'), .004), .001), .0015), (900, 400, 120))
def inn_(P, i): t = P[i] - P[i - 1]; return np.array([-t[1], t[0]]) / np.hypot(*t)

def front(B):
    pid = 'body.front_bumper'; m = B.ring(0, U(1.75), h=B.lod(.0035, .006, .014)); put = lambda mt, q, t=None: B.put(pid, mt, q, t)
    def wall(P, dep):      # 開口的側壁：整圈往同一個方向（平均法線的反向）推進去，不會從車漆穿出來
        k = P[:, 0] > 0; q = np.roll(P, -int(np.argmin(k)), 0)[np.roll(k, -int(np.argmin(k)))] if not k.all() else np.vstack([P, P[:1]])      # 跨過車子中心線的開口只做右半，另一半由鏡射補
        V, N = B.at(np.maximum(q[:, 0], 0), q[:, 1], True); D = nrm(N.mean(0) * [1, 0, 1]); w = grid(np.stack([V - N * .003, V - D * dep], 1)); w2 = w.cp(); w2.F = w2.F[:, ::-1]; w2.N = -w2.N; return w, w2
    # 黑色區＝飾框（亮黑，微微凸出）＋中央開口、兩側開口（往內凹）
    q = inside(m, BLK, -.0008); f = outside(outside(q, FRC), FRS); a, b = f.A['u'], f.A['y']; e = np.minimum(sdf(BLK, a, b), np.minimum(-sdf(FRC, a, b), -sdf(FRS, a, b))); f = off(f, .008 * np.sqrt(np.clip(1 - (1 - np.clip(e / .012, 0, 1)) ** 2, 0, 1)) - .003); put('gloss_black', renorm(f), (5200, 1900, 500)); [put('gloss_black', k) for P, c in ((FRC, 0), (FRS, 0)) for k in wall(P, .050)]
    for P, dp in ((FRC, .055), (FRS, .045)):
        k = inside(m, P); d = sdf(P, k.A['u'], k.A['y']); k = off(k, -(dp * (1 - np.exp(-np.maximum(d, 0) / .011)) + .001)); put('plastic_black', renorm(k), (1800, 700, 180))
    def rib(P, y0, y1, u0, u1, dep, r, mt='plastic_black', n=18):
        us = np.linspace(u0, u1, n); ys = np.linspace(y0, y1, n); k = sdf(P, us, ys) > .005; us, ys = us[k], ys[k]
        if len(us) > 2: V, N = B.at(us, ys, True); V = V.copy(); V[:, 1] = ys; put(mt, tube(V - N * dep, r, B.lod(6, 5, 3)))
    if B.d != 'low':
        for yy in np.arange(.262, .325, .0085): rib(FRC, yy, yy, 0, .37, .044, .0016)                  # 中央：散熱片
        for uu in (.13, .30): rib(FRC, .245, .33, uu, uu, .040, .0028)
        rib(FRC, .245, .335, .43, .415, .030, .006)
        for yy in (.292, .322, .355): rib(FRS, yy, yy, .45, 1.0, .036, .0022)                                      # 側邊：三道橫線
        for uu in np.arange(.565, .66, .0105): rib(FRS, .272, .345, uu, uu, .034, .0014, 'plastic_black', 9)
    # 霧燈
    (P,), (N,) = B.at(*uy('fog')[0]); ax = nrm(np.array([1, 0, .35])); s = nrm(np.cross([0, 1, 0], ax)); a = np.linspace(0, 2 * np.pi, B.lod(44, 24, 12), endpoint=False); C = lambda r, z: P - N * .022 + ax * z + s * (np.cos(a) * r)[:, None] + np.array([0, 1, 0]) * (np.sin(a) * r)[:, None]
    put('plastic_black', loft([C(.054, -.03), C(.053, -.002), C(.047, .003), C(.0385, -.006)], cap=False)); put('lamp_mirror', loft([C(.0385, -.008), C(.030, -.022), C(.001, -.026)])); put('lamp_lens', loft([C(.0385, -.005), C(.030, -.001), C(.012, .001)])); put('lamp_mirror', loft([np.stack([P - N * .022 + ax * z + s * t + np.array([0, 1, 0]) * v for v, z in ((-.004, -.012), (-.004, -.004), (.004, -.004), (.004, -.012))]) for t in (-.034, .034)]))
    # 下唇、下巴底板
    k = inside(m, LIPB, -.001); put('plastic_black', off(k, -.006), (900, 400, 120))
    b = np.linspace(0, U(1.87), 40); V, N = B.at(b, ybot(b) + .010, True); V = V.copy(); N = nrm(N * [1, 0, 1]); V[:, 1] = ybot(b) + .004; w = grid(np.stack([V - N * .008 + [0, .002, 0], V - N * .10 + [0, .010, 0], np.stack([np.full(40, 1.92), V[:, 1] + .02, np.minimum(V[:, 2] * .8, .62)], 1)], 1)); put('plastic_black', w); w = w.cp(); w.F = w.F[:, ::-1]; w.N = -w.N; put('plastic_black', w)
    # 水箱罩：亮面外框（外側寬成翼形，和頭燈相連）＋ 亮黑直柵
    fm = inside(outside(m, KIN), KID); d1, d2 = sdf(KID, fm.A['u'], fm.A['y']), -sdf(KIN, fm.A['u'], fm.A['y']); t = d1 / (d1 + d2 + 1e-6); fm = off(fm, .013 * np.sqrt(np.clip(1 - (2 * np.clip(t, 0, 1) - 1) ** 2, 0, 1)) - .004); put('trim_satin', renorm(fm), B.lod(None, (2600, 900, 420), (500, 500, 420))); [put('gloss_black', k) for k in wall(KIN, .058)]
    bk = inside(m, KIN, -.004); D = nrm(bk.N.mean(0) * [1, 0, 1]); bk.V = bk.V - D * .050; put('dark', bk, (900, 300, 80)); lo, hi = KIN.min(0), KIN.max(0)
    for c in lo[0] + .030 + np.arange(9) * (hi[0] - lo[0] - .045) / 8.4:
        yy = np.linspace(lo[1], hi[1], 41); uc = c + .010 * (hi[1] - yy) / (hi[1] - lo[1]); yk = yy[sdf(KIN, uc, yy) > .002]
        if len(yk) < 5: continue
        yk = yk[yk < yk[-1] - .012]      # 頂端留一點，直柵往後伸才不會從車漆穿出來
        yk = yk[0] + (yk[-1] - yk[0]) * np.array([0, .70, 1.] if B.d == 'low' else [0, .45, .64, .72, .80, 1.]); r_ = (yk - yk[0]) / (yk[-1] - yk[0]); dp = np.interp(r_, [0, .64, .80, 1], [.020, .010, .022, .034]); bk = np.interp(r_, [.7, 1], [.036, .010]); ww = np.interp(r_, [0, .64, .80, 1], [.0032, .0036, .0062, .0070])      # 上面三分之一折進去、變寬（照片）
        V, N = B.at(c + .010 * (hi[1] - yk) / (hi[1] - lo[1]), yk); V = V.copy(); V[:, 1] = yk; N = nrm(N * [1, 0, 1]); S_ = np.cross(N, [0, 1, 0]); put('gloss_black', loft(np.stack([V - N * (dp + z * bk)[:, None] + S_ * (w * ww)[:, None] for z, w in ((.04, -1), (0, -.5), (0, .5), (.04, 1), (1, 1), (1, -1))], 1)))
    if B.d == 'high':
        for yy in np.arange(lo[1] + .016, hi[1] - .012, .011):
            us = np.linspace(lo[0], hi[0], 24); us = us[sdf(KIN, us, np.full(24, yy)) > .004]
            if len(us) > 3: V, N = B.at(us, np.full(len(us), yy)); V[:, 1] = yy; put('plastic_black', tube((V - D * .046)[1:-1], .0014, 4))
    put('gloss_black', flange(off(outside(inside(m, LINK, -.001), HL), -.004), .02), (900, 300, 90))
    (P,), (N,) = B.at(0., .690); disc(B, pid, P, N, .0405); plate(B, pid, np.array([2.292, .409, 0]), np.array([1, .05, 0])); pdc(B, pid, uy('pdcf'))
    # 頭燈清洗蓋：細縫
    line(B, pid, sm(uy('wash'), .010), .0008)
def pdc(B, pid, pts):
    for n in pts:
        (P,), (N,) = B.at(*n, True); a = np.linspace(0, 2 * np.pi, B.lod(24, 14, 8), endpoint=False); s = nrm(np.cross([0, 1., 0], N)); t = np.cross(N, s); C = lambda r, z: P + N * z + s * (np.cos(a) * r)[:, None] + t * (np.sin(a) * r)[:, None]; B.put(pid, 'dark', loft([C(.0118, -.004), C(.0118, .0003), C(.001, .0003)])); B.put(pid, 'paint_body', loft([C(.0098, -.002), C(.0098, .0010), C(.0085, .0016), C(.001, .0016)]))
def line(B, pid, q, w):
    if B.d == 'low': return
    q = np.vstack([q, q[:1]]); P, N = B.at(q[:, 0], q[:, 1], True); T = nrm(np.gradient(P, axis=0)); S = np.cross(N, T) * w; k = grid(np.stack([P + S, P - S], 1) + N[:, None] * .0009); k.N = np.repeat(N, 2, 0); B.put(pid, 'dark', k)

def rear(B):
    pid = 'body.rear_bumper'; m = B.ring(U(-1.6), L, h=B.lod(.005, .009, .018))
    # 後保桿下緣上方的亮黑飾條（左右相連）
    S = np.vstack([STRIP[STRIP[:, 0] < L - .01], (STRIP[STRIP[:, 0] < L - .01] * [-1, 1] + [2 * L, 0])[::-1]]); S = np.vstack([STRIP[:6], STRIP[6:]]); q = inside(m, np.vstack([[L + .1, STRIP[0, 1]], STRIP, [L + .1, STRIP[-1, 1]]])); d = pdist(np.vstack([STRIP]), q.A['u'], q.A['y']); q = off(q, .006 * np.sqrt(np.clip(1 - (1 - np.clip(d / .010, 0, 1)) ** 2, 0, 1)) + .004); B.put(pid, 'gloss_black', renorm(q), (1800, 700, 200))
    b = np.linspace(TLO[:, 0].min(), L, 30); V, N = B.at(b, ybot(b) + .008, True); V = V.copy(); V[:, 1] = ybot(b) + .004; w = grid(np.stack([V - N * .006, V - N * .03 - [0, .004, 0], np.stack([np.full(30, -1.98), np.full(30, .30), V[:, 2] * .92], 1)], 1)); w2 = w.cp(); w2.F = w2.F[:, ::-1]; w2.N = -w2.N
    for q in (w, w2): B.put(pid, 'plastic_black', q, both=False); B.put(pid, 'plastic_black', mirror(clip(q, np.abs(q.V[:, 2] - .468) - .049)), both=False)
    pdc(B, pid, uy('pdc')); (P,), (N,) = B.at(L, .915); disc(B, 'body.trunk_lid', P, N, .0405); (P,), (N,) = B.at(L, .775); plate(B, 'body.trunk_lid', P + [.012, 0, 0], np.array([-1, -.02, 0]))
    V, N = B.at(np.linspace(TREC[0, 0] + .02, L, 6), np.linspace(TREC[0, 1], TREC[-1, 1], 6) - .004); V[-1, 2] = 0; B.put('body.trunk_lid', 'plastic_black', tube(np.vstack([V[:-1], (V * [1, 1, -1])[::-1]]) + [.010, 0, 0], .004, 6), both=False)

def extras(B):
    """車側導流孔（前輪後方，亮黑外框、裡面是黑的通道）"""
    pid = 'body.shell'; m = B.ring(U(1.15), U(.85), h=B.lod(.0022, .004, .010)); I = sm(uy('br_in'), .004); q = outside(inside(m, BRO), I); a, b = q.A['u'], q.A['y']; e = np.minimum(sdf(BRO, a, b), -sdf(I, a, b)); q = off(q, .0055 * np.sqrt(np.clip(1 - (1 - np.clip(e / .005, 0, 1)) ** 2, 0, 1)) + .0008); B.put(pid, 'gloss_black', flange(renorm(q), .010), (2600, 900, 200)); B.put(pid, 'dark', off(inside(m, I, -.001), .0012), (500, 200, 60))

def details(B):
    # 後視鏡外形和 F30 同款，位置依 F32 照片平移
    P0 = B.put
    def put(pid, mat, m, *a, **k):
        if len(m.V) and .37 < m.V[:, 0].min() and m.V[:, 0].max() < .66 and m.V[:, 1].min() > .93 and m.V[:, 2].min() > .75: m = m.cp(); m.V = m.V + MIR
        P0(pid, mat, m, *a, **k)
    B.put = put; BB.details(B); B.put = P0
MIR = np.array([.035, -.052, -.030])

def underside(B):
    # 車內沿用 F30 的示意內裝：車頂低 5 公分、車窗往內收，所以整組降低、收窄一點
    A0, on = B.add, [0]
    def add(pid, me, mat, *a, **k):
        if mat.startswith('cabin_') and on[0]: V = np.empty(len(me.vertices) * 3, 'f'); me.vertices.foreach_get('co', V); V = V.reshape(-1, 3); V[:, 1] *= .93; V[:, 2] -= .045; me.vertices.foreach_set('co', V.ravel())
        return A0(pid, me, mat, *a, **k)
    I0 = BB.interior
    def inner(B, z): on[0] = 1; B.add = add; I0(B, lambda x, y: np.minimum(z(x, y), .80)); on[0] = 0; B.add = A0
    BB.interior = inner; BB.underside(B); BB.interior = I0
MATS.update({'tail_amber': ((.40, .030, .004), .12, 0), 'lamp_bezel': ((.21, .21, .215), .30, .7)})
BB.ALL = [panels, lamps, front, rear, extras, details, underside]
if __name__ == '__main__': main('body_f32')
