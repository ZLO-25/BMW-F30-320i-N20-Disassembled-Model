"""
F32 420i Sport Line 的輪圈（雙輻式 397 樣式，18 吋）→ public/models/wheel_f32.<high|mid|low>.glb

    python scripts/blender/build_wheel_f32.py [high mid low]，再跑 npm run models:pack

輪胎、桶身、螺絲沿用 build_wheel.py；這裡只換輻條外形。從官方側面近照量（18 吋輪圈外緣當比例尺，1 px ≈ 0.35 mm）：

        ╲  ┃▒┃  ╱     兩根輻條往外張開，中間的窗（▒）外寬內窄
         ╲ ┃▒┃ ╱      螺絲孔正對每一組輻條的中線
      ────╲ ◉ ╱────   正面車亮、側壁與桶身是灰色烤漆
尺寸：四輪都是 225/45 R18、8J（bmw_tw_f32_spec_2014），輪距前 1,545 / 後 1,594 mm（bmw_press_420i_2013）。
"""
import build_wheel as W
from build_wheel import *
MATS.update({'wheel_silver': ((.66, .665, .675), .30, .80), 'wheel_grey': ((.21, .215, .225), .42, .45)})
W.LUG, W.MAT_F, W.MAT_W, W.MAT_B = 0., 'wheel_silver', 'wheel_grey', 'wheel_grey'
W.Rk = np.array([.045, .075, .095, .110, .145, .190, .2435]); _out, _in = np.array([.0330, .0345, .0358, .0375, .0433, .0508, .0602]), np.array([.001, .0025, .004, .004, .008, .0150, .0245])      # 輻條外緣、內緣（內緣由 SLIT 決定，這裡只要比它窄）
W.OFF, W.WID = (_out + _in) / 2, _out - _in
SLIT = np.array([[.0045, .0935], [.0078, .104], [.0110, .140], [.0162, .185], [.0212, .2235]])
def face_outline():
    s = unary_union([Point(0, 0).buffer(.0800, 64), *[p for k in range(5) for p in legs(k)]]).buffer(.013, 16).buffer(-.013, 16).intersection(Point(0, 0).buffer(.2435, 128))
    slit = [Polygon(rot(np.vstack([SLIT, (SLIT * [-1, 1])[::-1]]), k * 2 * math.pi / 5)).buffer(-.0035, 8).buffer(.0035, 8) for k in range(5)]
    return s.difference(unary_union(slit + [Point(*rot(np.array([0, .0585]), k * 2 * math.pi / 5)).buffer(.0155, 20) for k in range(5)])), None
def face_z(x, y, L):
    r = np.hypot(x, y); z = np.interp(r, [0, .045, .070, .100, .140, .190, .2435], [-.0400, -.0400, -.0370, -.0270, -.0165, -.0080, -.0025])
    a = np.arctan2(x, y); k = np.round(a / (2 * math.pi / 5)); u = np.abs(r * np.sin(a - k * 2 * math.pi / 5)); o, w = np.interp(r, W.Rk, W.OFF), np.interp(r, W.Rk, W.WID)
    z -= .010 * ss(-.001, .010, u - o - w / 2) * ss(.050, .066, r) * (1 - ss(.10, .13, r))                 # 兩組輻條之間、輪轂邊緣往下收
    return z
W.SMOOTH = True
W.RINGS, W.BEVEL = ([.0008, .0026, .0045, .0068], [.0012, .0055], []), (np.linspace(0, .0066, 80), .0056 * (1 - np.linspace(0, 1, 80)) ** 2.4)
W.face_outline, W.face_z = face_outline, face_z
if __name__ == '__main__':
    out = os.environ.get('BODY_OUT', OUT)
    for n in ('wheel_front', 'wheel_rear'): PARTS[n] = {'position': {'x': 0, 'y': 0, 'z': 0}, 'parent': None}
    for d in ([a for a in sys.argv[1:] if a in ('high', 'mid', 'low')] or ['high', 'mid', 'low']):
        B = Body(d)
        # 零件原點在 z ±0.77 / ±0.79；FACE 讓輪胎中心剛好落在 F32 的輪距上
        for n, z, turn in (('wheel_front', 1.545 / 2 - .77, 0), ('wheel_rear', 1.594 / 2 - .79, 0)): W.FACE = z + .1125 - .0025; W.rim(B, n, .203, turn); W.tyre(B, n, .225)
        B.flush(); B.export(os.path.join(out, f'wheel_f32.{d}.glb'))
