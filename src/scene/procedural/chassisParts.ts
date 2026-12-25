/**
 * P4：踏板、感知器、車底護板、濾網這些小零件的程式化產生器。
 * 底盤懸吊、煞車、轉向、傳動、排氣改用 Blender 做（scripts/blender/build_chassis.py → chassis.lod.glb），
 * 電瓶、DME、ABS、倍力器、轉向柱在 build_engine.py → engine.lod.glb。
 * 座標慣例同 engineParts：+X 車頭、+Y 上、+Z 副駕側。每個產生器的原點 = 資料裡 position 指的那一點。
 */
import * as THREE from 'three'
import { registerProcedural, M, mesh, rbox, cylX, cylY, cylZ, tube } from './registry'

const grp = (name = '', ...objs: THREE.Object3D[]) => { const g = new THREE.Group(); g.name = name; if (objs.length) g.add(...objs); return g }

// ───────────────────────── 踏板 ─────────────────────────
/**
 * 煞車踏板 v1（示意）：吊掛式踏板（樞軸在上方）、推桿穿過防火牆插進倍力器。
 * 原點 = 防火牆座艙側表面（同 clutch_master_v2）；零件 position = (0.6, 0.8, −0.38)，和倍力器同軸線。
 *
 *   側視（車頭在右）：
 *            支架 ╔●pivot╗▓防火牆▓
 *                 ║ │   ║══ 推桿 ══▶[倍力器]
 *                 ║ │臂 ║
 *                 ╚═│═══╝
 *                 ▄▄┘ 踏板墊
 *
 * 動畫：`pedal` group（原點在樞軸，繞 Z 轉，+θ = 踏板墊往車頭踩）、`pushrod` group（沿 X 平移）。
 */
registerProcedural('brake_pedal_v1', (d) => {
  const g = grp('')
  g.add(mesh(rbox(d, 0.012, 0.17, 0.08, 0.004), M.steel(), -0.006, 0.04, 0))        // 貼防火牆的底板
  for (const z of [-0.03, 0.03]) g.add(mesh(rbox(d, 0.13, 0.15, 0.006, 0.002), M.steel(), -0.075, 0.045, z))
  g.add(mesh(cylZ(d, 0.007, 0.08), M.darkSteel(), -0.11, 0.1, 0))                    // 樞軸銷
  g.add(mesh(rbox(d, 0.025, 0.03, 0.03, 0.004), M.blackPlastic(), -0.05, 0.12, 0.04)) // 煞車燈開關（示意）
  const pedal = grp('pedal'); pedal.position.set(-0.11, 0.1, 0)
  const tilt = -0.15, L = 0.5
  pedal.add(mesh(rbox(d, 0.016, L, 0.022, 0.004), M.darkSteel(), Math.sin(tilt) * L / 2, -Math.cos(tilt) * L / 2, 0, 0, 0, tilt))
  pedal.add(mesh(rbox(d, 0.014, 0.045, 0.1, 0.005), M.rubber(), Math.sin(tilt) * L - 0.002, -Math.cos(tilt) * L + 0.004, 0, 0, 0, tilt))
  g.add(pedal)
  // 推桿：叉頭掛在踏板臂（樞軸下方 0.1），直線穿過防火牆到倍力器後面（+0.03 = 插進倍力器）
  const x0 = -0.11 + Math.sin(tilt) * 0.1
  const pr = grp('pushrod'); pr.position.set(x0, 0, 0)
  pr.add(mesh(cylX(d, 0.004, 0.03 - x0 + 0.0), M.steel(), (0.03 - x0) / 2, 0, 0))
  pr.add(mesh(rbox(d, 0.02, 0.016, 0.03, 0.003), M.steel(), 0, 0, 0))               // 叉頭
  g.add(pr)
  return g
})

/**
 * 油門踏板 v1（示意）：地板鉸鏈式電子油門踏板模組。踏板只是個位置感知器，沒有拉線；
 * 感知器的電線經防火牆接到 DME（elec.dme，進氣歧管上，(1.11, 0.716, −0.272)），DME 再控制電子節氣門馬達。
 * 原點 = 踏板鉸鏈在地板上的那一點；零件 position = (0.30, 0.27, −0.27)。
 *
 *   側視：       ╲ 踏板墊（約 x 0.41, y 0.46）
 *                 ╲
 *     [感知器]═●鉸鏈      ← 電線 ──▶ 防火牆 ──▶ DME
 *     ▀▀▀▀▀▀▀▀▀▀▀▀▀ 地板
 *
 * 動畫：`pedal` group（原點在鉸鏈，繞 Z 轉，負角度 = 往下踩）。
 * 電線終點用整車座標寫（W2A 換成區域座標）；DME 移動時要一起改。
 */
const ACC_ORIGIN = [0.30, 0.27, -0.27] as const
const W2A = (x: number, y: number, z: number): [number, number, number] => [x - ACC_ORIGIN[0], y - ACC_ORIGIN[1], z - ACC_ORIGIN[2]]
registerProcedural('accel_pedal_v1', (d) => {
  const g = grp('')
  g.add(mesh(rbox(d, 0.16, 0.008, 0.1, 0.003), M.darkSteel(), -0.02, 0.004, 0))     // 地板底座
  g.add(mesh(rbox(d, 0.05, 0.035, 0.07, 0.006), M.blackPlastic(), -0.07, 0.025, 0)) // 踏板位置感知器（霍爾 / 非接觸式，示意）
  g.add(mesh(rbox(d, 0.02, 0.02, 0.025, 0.004), M.blackPlastic(), -0.07, 0.05, 0.03)) // 插頭
  g.add(mesh(cylZ(d, 0.008, 0.08), M.darkSteel(), 0, 0.025, 0))                      // 鉸鏈銷
  const pedal = grp('pedal'); pedal.position.set(0, 0.025, 0)
  const a = 0.6, L = 0.2
  const lean = -a   // 往車頭（+X）傾
  pedal.add(mesh(rbox(d, 0.014, L, 0.05, 0.004), M.darkSteel(), -Math.sin(lean) * L / 2, Math.cos(lean) * L / 2, 0, 0, 0, lean))
  pedal.add(mesh(rbox(d, 0.012, 0.15, 0.055, 0.005), M.rubber(), -Math.sin(lean) * L, Math.cos(lean) * L, 0, 0, 0, lean))
  g.add(pedal)
  // 電線：感知器插頭 → 沿座艙往防火牆 → 穿過防火牆 → 引擎室裡沿引擎左後方到進氣歧管上的 DME
  g.add(mesh(tube(d, [
    W2A(0.23, 0.32, -0.24), W2A(0.35, 0.45, -0.22), W2A(0.5, 0.62, -0.2), W2A(0.6, 0.72, -0.19),
    W2A(0.66, 0.79, -0.12), W2A(0.73, 0.8, -0.14), W2A(0.81, 0.765, -0.2), W2A(0.9, 0.735, -0.26), W2A(1.01, 0.718, -0.272),
  ], 0.004), M.blackPlastic()))
  return g
})

// ───────────────────────── 電系 ─────────────────────────
registerProcedural('o2_sensor_v1', (d) => grp('',
  mesh(cylY(d, 0.011, 0.05), M.steel(), 0, 0.02, 0), mesh(cylY(d, 0.009, 0.03), M.darkSteel(), 0, 0.06, 0),
  mesh(cylY(d, 0.004, 0.08), M.blackPlastic(), 0.02, 0.1, 0),
))
registerProcedural('sensor_pair_v1', (d) => grp('',
  mesh(cylZ(d, 0.012, 0.02), M.blackPlastic(), -0.06, 0, 0), mesh(cylZ(d, 0.012, 0.02), M.blackPlastic(), 0.06, 0, 0),
  mesh(rbox(d, 0.14, 0.006, 0.006, 0.002), M.blackPlastic(), 0, 0.01, 0),
))

// ───────────────────────── 車身蓋板 ─────────────────────────
// 前後保桿、行李廂蓋、引擎蓋改用 Blender 做：scripts/blender/build_body.py → public/models/body.lod.glb
registerProcedural('undertray_v1', (d) => grp('',
  mesh(rbox(d, 0.98, 0.01, 1.1, 0.02), M.dark(), -0.16, 0, 0),
  mesh(rbox(d, 0.35, 0.01, 1.1, 0.02), M.dark(), 0.49, 0.035, 0, 0, 0, 0.21),   // 前段往上翹，接到前保桿下緣
  mesh(rbox(d, 0.4, 0.01, 0.3, 0.01), M.dark(), 0, 0.005, 0),
))

// ── P6：保養用到的車身零件 ──
/** 冷氣濾網：長方形框 + 一排摺紙 */
registerProcedural('cabin_filter_v1', (d) => {
  const g = grp('', mesh(rbox(d, 0.24, 0.03, 0.4, 0.004), M.greyPlastic()))
  const n = d === 'low' ? 6 : 14
  for (let i = 0; i < n; i++) g.add(mesh(rbox(d, 0.012, 0.022, 0.38, 0.002), M.filter(), -0.11 + (0.22 * i) / (n - 1), 0.022, 0))
  return g
})
