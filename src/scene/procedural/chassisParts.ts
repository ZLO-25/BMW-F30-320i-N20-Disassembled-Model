/**
 * P4：傳動、排氣、底盤懸吊、煞車、轉向、電系、車身蓋板的程式化產生器。
 * 座標慣例同 engineParts：+X 車頭、+Y 上、+Z 副駕側。每個產生器的原點 = 資料裡 position 指的那一點。
 * 桿件類（控制臂、連桿）一律沿 +X 畫，長度固定，實際方向用資料的 rotation 轉。
 */
import * as THREE from 'three'
import { ORIGIN_DOWNPIPE, ORIGIN_MID, ORIGIN_MUFFLER, TAILPIPE, J0, MID_PATH, MUFFLER_INLET_PATH, DOWNPIPE_PATH, DOWNPIPE_TOP_PATH, PIPE_R, toLocal, pathLocal } from './exhaustGeom'
import { registerProcedural, segs, mat, M, mesh, rbox, cylX, cylY, cylZ, tube, type Detail } from './registry'

const grp = (name = '', ...objs: THREE.Object3D[]) => { const g = new THREE.Group(); g.name = name; if (objs.length) g.add(...objs); return g }
const shell = <T extends THREE.Object3D>(o: T): T => { o.userData.shell = true; return o }
/** 沿 X 的桿子，兩端有襯套眼 */
const rod = (d: Detail, len: number, r: number, eye = r * 2.2, m: THREE.Material = M.forged()) => {
  const g = grp()
  g.add(mesh(cylX(d, r, len - eye), m))
  for (const s of [-1, 1]) g.add(mesh(cylZ(d, eye, eye * 1.1), m, s * (len / 2 - eye * 0.6), 0, 0), mesh(cylZ(d, eye * 0.45, eye * 1.5), M.rubber(), s * (len / 2 - eye * 0.6), 0, 0))
  return g
}
/** 螺旋彈簧（沿 Y） */
const spring = (d: Detail, r: number, h: number, turns: number, wire: number) => {
  const pts: [number, number, number][] = []
  const n = segs(d, 160, 80, 32)
  for (let i = 0; i <= n; i++) { const t = i / n; const a = t * turns * Math.PI * 2; pts.push([Math.cos(a) * r, -h / 2 + t * h, Math.sin(a) * r]) }
  return new THREE.Mesh(tube(d, pts, wire), M.darkSteel())
}

// ───────────────────────── 碟盤的圓邊、輪子 ─────────────────────────
/** E5：碟盤這種「一眼就看得出是圓的」東西，low 也至少 16 邊（以前是 8 邊，看起來像壞掉）；mid / high 照舊 */
const roundZ = (d: Detail, r: number, len: number) => {
  if (d !== 'low') return cylZ(d, r, len)
  const g = new THREE.CylinderGeometry(r, r, len, 16)
  g.rotateX(Math.PI / 2)
  return g
}
// 輪胎與輪圈改用 Blender 做：scripts/blender/build_wheel.py → public/models/wheel.lod.glb

// ───────────────────────── 前懸吊 ─────────────────────────
/** 麥花臣支柱：阻尼筒 + 彈簧 + 上座，原點在下端（夾進轉向節的地方） */
registerProcedural('front_strut_v1', (d) => {
  const g = grp()
  g.add(mesh(cylY(d, 0.028, 0.28), M.darkSteel(), 0, 0.14, 0))          // 阻尼筒
  g.add(mesh(cylY(d, 0.011, 0.18), M.machinedAl(), 0, 0.35, 0))           // 活塞桿
  g.add(mesh(cylY(d, 0.085, 0.012), M.darkSteel(), 0, 0.21, 0))          // 下彈簧座
  const sp = spring(d, 0.075, 0.21, 5, 0.012); sp.position.y = 0.325; g.add(sp)
  g.add(mesh(cylY(d, 0.09, 0.02), M.rubber(), 0, 0.44, 0))               // 上座
  g.add(mesh(rbox(d, 0.06, 0.1, 0.05, 0.01), M.darkSteel(), 0, 0.03, 0)) // 夾持腳
  return g
})
/** 轉向節 / 羽臂：含輪轂與軸承 */
registerProcedural('knuckle_front_v1', (d) => {
  const g = grp()
  g.add(mesh(rbox(d, 0.07, 0.2, 0.06, 0.015), M.castIron()))
  g.add(mesh(cylZ(d, 0.07, 0.06), M.castIron(), 0, 0, -0.04))           // 軸承座（向車內）
  g.add(mesh(cylZ(d, 0.06, 0.05), M.machinedAl(), 0, 0, 0.045))          // 輪轂法蘭（向車外）
  for (let i = 0; i < 5; i++) g.add(mesh(cylZ(d, 0.006, 0.03), M.darkSteel(), Math.cos(i * Math.PI * 2 / 5) * 0.04, Math.sin(i * Math.PI * 2 / 5) * 0.04, 0.075))
  g.add(mesh(rbox(d, 0.05, 0.03, 0.12, 0.01), M.castIron(), -0.03, -0.08, -0.03)) // 下球接頭座
  g.add(mesh(rbox(d, 0.12, 0.025, 0.04, 0.008), M.castIron(), 0.06, 0.03, -0.03))  // 轉向臂
  return g
})
registerProcedural('control_arm_v1', (d) => {
  // 下控制臂（F30 雙關節：後臂彎的）；從球接頭（原點）往車內後方
  const g = rod(d, 0.42, 0.014, 0.03, mat(0x8f9399, { metalness: 0.8, roughness: 0.5 }))
  g.add(mesh(rbox(d, 0.12, 0.02, 0.05, 0.006), M.forged(), 0.05, 0, 0.02))
  return g
})
registerProcedural('tension_strut_v1', (d) => rod(d, 0.42, 0.013, 0.028, M.forged()))
registerProcedural('sway_bar_v1', (d) => {
  const g = grp()
  g.add(new THREE.Mesh(tube(d, [[0.1, 0, -0.6], [0, 0, -0.5], [0, 0, 0.5], [0.1, 0, 0.6]], 0.012), M.darkSteel()))
  for (const z of [-0.6, 0.6]) g.add(mesh(cylY(d, 0.006, 0.16), M.steel(), 0.1, 0.08, z))  // 連桿（end link）
  for (const z of [-0.3, 0.3]) g.add(mesh(rbox(d, 0.05, 0.035, 0.04, 0.008), M.rubber(), 0, 0, z))  // 襯套座
  return g
})
registerProcedural('subframe_front_v1', (d) => {
  const g = grp()
  for (const z of [-0.42, 0.42]) g.add(mesh(rbox(d, 0.85, 0.07, 0.07, 0.015), M.darkSteel(), 0, 0, z))
  for (const x of [-0.35, 0.3]) g.add(mesh(rbox(d, 0.07, 0.07, 0.9, 0.015), M.darkSteel(), x, 0, 0))
  for (const x of [-0.4, 0.4]) for (const z of [-0.42, 0.42]) g.add(mesh(cylY(d, 0.02, 0.1), M.darkSteel(), x, 0.05, z))  // 固定螺栓塔
  return g
})
registerProcedural('engine_mount_v1', (d) => grp('',
  mesh(rbox(d, 0.1, 0.06, 0.1, 0.012), M.castAl(), 0, 0.03, 0),
  mesh(cylY(d, 0.045, 0.05), M.rubber(), 0, 0.08, 0),
  mesh(rbox(d, 0.12, 0.012, 0.08, 0.004), M.darkSteel(), 0, 0.11, 0),
))

// ───────────────────────── 後懸吊（五連桿） ─────────────────────────
registerProcedural('knuckle_rear_v1', (d) => {
  const g = grp()
  g.add(mesh(rbox(d, 0.08, 0.26, 0.05, 0.015), M.castAl()))
  g.add(mesh(cylZ(d, 0.065, 0.06), M.castAl(), 0, 0, -0.04))
  g.add(mesh(cylZ(d, 0.06, 0.05), M.machinedAl(), 0, 0, 0.045))
  for (let i = 0; i < 5; i++) g.add(mesh(cylZ(d, 0.006, 0.03), M.darkSteel(), Math.cos(i * Math.PI * 2 / 5) * 0.04, Math.sin(i * Math.PI * 2 / 5) * 0.04, 0.075))
  g.add(mesh(cylZ(d, 0.02, 0.06), M.darkSteel(), 0, 0, -0.08))         // 半軸穿過的花鍵孔
  return g
})
registerProcedural('coil_spring_v1', (d) => {
  const g = grp()
  const sp = spring(d, 0.07, 0.24, 5, 0.013); g.add(sp)
  g.add(mesh(cylY(d, 0.08, 0.01), M.rubber(), 0, -0.125, 0), mesh(cylY(d, 0.08, 0.01), M.rubber(), 0, 0.125, 0))
  return g
})
registerProcedural('damper_v1', (d) => grp('',
  mesh(cylY(d, 0.024, 0.3), M.darkSteel(), 0, 0.15, 0),
  mesh(cylY(d, 0.009, 0.22), M.machinedAl(), 0, 0.4, 0),
  mesh(cylY(d, 0.04, 0.02), M.rubber(), 0, 0.52, 0),
  mesh(cylZ(d, 0.02, 0.04), M.darkSteel(), 0, 0.0, 0),
))
registerProcedural('link_v1', (d) => rod(d, 0.36, 0.011, 0.026, M.forged()))
registerProcedural('wishbone_v1', (d) => {
  const g = grp()
  g.add(new THREE.Mesh(tube(d, [[-0.2, 0, -0.1], [0, 0, 0], [-0.2, 0, 0.1]], 0.012), M.castAl()))
  g.add(mesh(cylY(d, 0.03, 0.04), M.castAl(), 0.0, 0, 0))
  for (const z of [-0.1, 0.1]) g.add(mesh(cylZ(d, 0.026, 0.03), M.castAl(), -0.2, 0, z))
  return g
})
registerProcedural('trailing_arm_v1', (d) => {
  const g = rod(d, 0.5, 0.012, 0.03, M.castAl())
  g.add(mesh(rbox(d, 0.2, 0.03, 0.04, 0.008), M.castAl(), -0.08, -0.02, 0))
  return g
})
registerProcedural('subframe_rear_v1', (d) => {
  const g = grp()
  for (const z of [-0.5, 0.5]) g.add(mesh(rbox(d, 0.7, 0.07, 0.07, 0.015), M.darkSteel(), 0, 0, z))
  for (const x of [-0.3, 0.3]) g.add(mesh(rbox(d, 0.07, 0.07, 1.05, 0.015), M.darkSteel(), x, 0, 0))
  for (const x of [-0.3, 0.3]) for (const z of [-0.5, 0.5]) g.add(mesh(cylY(d, 0.03, 0.08), M.rubber(), x, 0.05, z))
  return g
})

// ───────────────────────── 煞車 ─────────────────────────
registerProcedural('rotor_v1', (d) => {
  const g = grp('spin')
  g.add(mesh(roundZ(d, 0.155, 0.022), M.steel()))
  g.add(mesh(cylZ(d, 0.085, 0.045), M.darkSteel(), 0, 0, 0.02))   // 帽（hat）
  for (let i = 0; i < 5; i++) g.add(mesh(cylZ(d, 0.007, 0.01), M.darkSteel(), Math.cos(i * Math.PI * 2 / 5) * 0.06, Math.sin(i * Math.PI * 2 / 5) * 0.06, 0.045))
  return grp('', g)
})
registerProcedural('rotor_rear_v1', (d) => {
  const g = grp('spin')
  g.add(mesh(roundZ(d, 0.145, 0.018), M.steel()))
  g.add(mesh(cylZ(d, 0.09, 0.05), M.darkSteel(), 0, 0, 0.02))      // 帽裡面有手煞車鼓
  return grp('', g)
})
registerProcedural('caliper_v1', (d) => {
  const g = grp()
  g.add(mesh(rbox(d, 0.12, 0.09, 0.07, 0.015), M.castIron()))                       // 卡鉗本體（跨過碟盤）
  g.add(mesh(cylX(d, 0.028, 0.03), M.castIron(), 0, 0.02, -0.04))                    // 活塞缸（單活塞浮動）
  g.add(mesh(rbox(d, 0.14, 0.03, 0.09, 0.008), M.darkSteel(), 0, -0.05, 0))          // 支架
  g.add(mesh(cylY(d, 0.005, 0.12), M.rubber(), -0.05, 0.08, -0.03))                   // 油管
  return g
})
registerProcedural('pads_v1', (d) => grp('',
  mesh(rbox(d, 0.1, 0.05, 0.012, 0.003), M.darkSteel(), 0, 0, -0.02), mesh(rbox(d, 0.1, 0.05, 0.012, 0.003), M.darkSteel(), 0, 0, 0.02),
  mesh(rbox(d, 0.095, 0.045, 0.008, 0.002), mat(0x4a4038, { roughness: 0.95, metalness: 0.1 }), 0, 0, -0.01),
  mesh(rbox(d, 0.095, 0.045, 0.008, 0.002), mat(0x4a4038, { roughness: 0.95, metalness: 0.1 }), 0, 0, 0.01),
))
registerProcedural('master_cylinder_v1', (d) => grp('',
  mesh(cylX(d, 0.11, 0.07), M.dark(), -0.05, 0, 0),              // 真空倍力器
  mesh(cylX(d, 0.016, 0.1), M.machinedAl(), 0.04, 0, 0),         // 總泵
  mesh(rbox(d, 0.07, 0.07, 0.05, 0.01), mat(0xf4f1e8, { roughness: 0.7, metalness: 0 }), 0.05, 0.06, 0),  // 油壺
))
/**
 * 煞車倍力器 v2：和 v1 一樣的主體，但後面加安裝法蘭 + 四根雙頭螺栓，原點仍在倍力器中心偏前。
 * 零件 position = (0.695, 0.8, −0.38)：倍力器後面（x −0.085）貼在防火牆車頭側（防火牆板 x 0.59–0.61）。
 * 推桿從座艙側的煞車踏板（brk.pedal）穿過防火牆插進倍力器後面。
 * 離合器供油管終點用到油壺頂（transParts.ts 的 clutch_master_v2），這個零件移動時兩邊一起改。
 */
registerProcedural('master_cylinder_v2', (d) => {
  const g = grp('',
    mesh(cylX(d, 0.11, 0.07), M.dark(), -0.05, 0, 0),              // 真空倍力器
    mesh(cylX(d, 0.016, 0.1), M.machinedAl(), 0.04, 0, 0),         // 總泵
    mesh(rbox(d, 0.07, 0.07, 0.05, 0.01), mat(0xf4f1e8, { roughness: 0.7, metalness: 0 }), 0.05, 0.06, 0),  // 油壺
    mesh(rbox(d, 0.01, 0.2, 0.2, 0.004), M.steel(), -0.09, 0, 0),    // 安裝法蘭（貼防火牆）
  )
  for (const [y, z] of [[0.08, 0.08], [0.08, -0.08], [-0.08, 0.08], [-0.08, -0.08]]) g.add(mesh(cylX(d, 0.005, 0.03), M.darkSteel(), -0.1, y, z))
  g.add(mesh(cylX(d, 0.012, 0.03), M.rubber(), -0.1, 0, 0))     // 推桿防塵套（穿過防火牆）
  return g
})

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
 * 感知器的電線經防火牆接到 DME（elec.dme，(0.72, 0.92, 0.55)），DME 再控制電子節氣門馬達。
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
  // 電線：感知器插頭 → 沿座艙往防火牆 → 穿過防火牆 → 引擎室裡斜向右到 DME
  g.add(mesh(tube(d, [
    W2A(0.23, 0.32, -0.24), W2A(0.35, 0.45, -0.22), W2A(0.5, 0.62, -0.2), W2A(0.6, 0.72, -0.19),
    W2A(0.64, 0.76, -0.15), W2A(0.66, 0.85, 0.2), W2A(0.7, 0.9, 0.48), W2A(0.72, 0.9, 0.52),
  ], 0.004), M.blackPlastic()))
  return g
})
registerProcedural('abs_module_v1', (d) => grp('',
  mesh(rbox(d, 0.09, 0.07, 0.09, 0.01), M.machinedAl()),
  mesh(cylX(d, 0.035, 0.06), M.dark(), -0.07, 0, 0),             // 泵馬達
  mesh(rbox(d, 0.08, 0.04, 0.09, 0.008), M.blackPlastic(), 0, 0.055, 0),  // 控制電腦
))

// ───────────────────────── 轉向 ─────────────────────────
registerProcedural('steering_rack_v1', (d) => {
  const g = grp()
  g.add(mesh(cylZ(d, 0.03, 0.75), M.castAl()))                                   // 齒條殼
  g.add(mesh(cylZ(d, 0.012, 1.3), M.machinedAl()))                               // 齒條（露出兩端接內拉桿）
  g.add(mesh(cylY(d, 0.05, 0.1), M.dark(), 0.0, 0.0, -0.22), mesh(cylX(d, 0.02, 0.12), M.castAl(), -0.06, 0.02, -0.22))  // 電動馬達 + 小齒輪殼
  for (const z of [-0.3, 0.3]) g.add(mesh(cylZ(d, 0.045, 0.08), M.rubber(), 0, 0, z))  // 防塵套
  return g
})
registerProcedural('tie_rod_end_v1', (d) => grp('',
  mesh(cylZ(d, 0.009, 0.18), M.steel(), 0, 0, 0),
  mesh(cylY(d, 0.022, 0.04), M.forged(), 0, 0, 0.09), mesh(cylY(d, 0.007, 0.05), M.steel(), 0, 0.03, 0.09),
))
registerProcedural('steering_column_v1', (d) => grp('',
  mesh(cylX(d, 0.03, 0.5), M.dark(), 0, 0, 0),
  mesh(cylX(d, 0.012, 0.3), M.steel(), -0.35, 0, 0),
  mesh(rbox(d, 0.08, 0.06, 0.12, 0.01), M.blackPlastic(), 0.1, -0.02, 0),
))

// ───────────────────────── 傳動 ─────────────────────────
registerProcedural('driveshaft_v1', (d) => {
  const g = grp('spin')
  // 兩截各 0.53 m：變速箱輸出法蘭（x≈0.09）到差速器法蘭（x≈-1.01），軸距 2.81 m 時全長約 1.1 m
  g.add(mesh(cylX(d, 0.038, 0.53), M.steel(), 0.285, 0, 0), mesh(cylX(d, 0.034, 0.53), M.steel(), -0.285, 0, 0))
  g.add(mesh(cylX(d, 0.045, 0.06), M.darkSteel(), 0, 0, 0))                          // 中間滑套
  g.add(mesh(cylX(d, 0.06, 0.03), M.darkSteel(), 0.56, 0, 0), mesh(cylX(d, 0.06, 0.03), M.darkSteel(), -0.56, 0, 0))  // 法蘭
  return grp('', g)
})
registerProcedural('center_bearing_v1', (d) => grp('',
  mesh(cylX(d, 0.06, 0.03), M.rubber()), mesh(rbox(d, 0.03, 0.02, 0.18, 0.006), M.darkSteel(), 0, 0.055, 0),
))
registerProcedural('flex_disc_v1', (d) => {
  const g = grp()
  g.add(mesh(cylX(d, 0.085, 0.03), M.rubber()))
  for (let i = 0; i < 6; i++) g.add(mesh(cylX(d, 0.012, 0.04), M.darkSteel(), 0, Math.cos(i * Math.PI / 3) * 0.06, Math.sin(i * Math.PI / 3) * 0.06))
  return g
})
registerProcedural('rear_diff_v1', (d) => {
  const g = grp()
  g.add(shell(mesh(rbox(d, 0.26, 0.24, 0.3, 0.05), M.castAl())))
  g.add(mesh(cylX(d, 0.06, 0.12), M.castAl(), 0.18, 0.0, 0))                        // 小齒輪頸
  g.add(mesh(cylX(d, 0.055, 0.025), M.darkSteel(), 0.25, 0, 0))                     // 輸入法蘭
  for (const z of [-0.18, 0.18]) g.add(mesh(cylZ(d, 0.04, 0.06), M.castAl(), 0, 0, z))  // 輸出法蘭
  g.add(mesh(rbox(d, 0.14, 0.02, 0.2, 0.004), M.castAl(), -0.08, 0.13, 0))         // 上蓋肋
  return g
})
registerProcedural('axle_shaft_v1', (d) => grp('',
  mesh(cylZ(d, 0.016, 0.44), M.steel()),
  mesh(cylZ(d, 0.045, 0.08), M.rubber(), 0, 0, -0.2), mesh(cylZ(d, 0.045, 0.08), M.rubber(), 0, 0, 0.2),  // 兩端 CV 防塵套
  mesh(cylZ(d, 0.05, 0.05), M.darkSteel(), 0, 0, -0.245), mesh(cylZ(d, 0.05, 0.05), M.darkSteel(), 0, 0, 0.245),
))
registerProcedural('trans_crossmember_v1', (d) => grp('',
  mesh(rbox(d, 0.08, 0.04, 0.9, 0.01), M.darkSteel()),
  mesh(rbox(d, 0.1, 0.06, 0.12, 0.012), M.rubber(), 0, 0.04, 0),   // 變速箱腳
))

// ───────────────────────── 排氣 ─────────────────────────
// 排氣系統串接（座標與原點都在 exhaustGeom.ts，exhaust.test.ts 會檢查接點、連續性、與底盤零件的間隙）：
//   渦輪出口 J0 (1.09, 0.468, 0.27) → 下導管 + 觸媒 → J1 (0.40, 0.15, 0.20)
//   → 中段（一根直管 x 0.40 → −1.36，y 0.15 / z 0.20）→ J2 (−1.36, 0.15, 0.20) → 消音器進口管
//   → 在副車架與後軸下方（y 0.15）通過，到 x −1.67 才爬升到 y 0.21 進入箱體。
// 改任何原點或接點：exhaustGeom.ts 與 data/parts/exhaust.json 一起改。
registerProcedural('downpipe_v1', (d) => {
  const g = grp()
  const O = ORIGIN_DOWNPIPE
  const top = toLocal(O, J0)
  g.add(mesh(cylY(d, 0.045, 0.012), M.darkSteel(), top[0], top[1] - 0.006, top[2]))         // 渦輪出口法蘭
  g.add(new THREE.Mesh(tube(d, pathLocal(O, DOWNPIPE_TOP_PATH), 0.032), M.steel()))
  g.add(mesh(cylY(d, 0.07, 0.16), M.steel(), top[0], top[1] - 0.148, top[2]))              // 觸媒
  const run = pathLocal(O, DOWNPIPE_PATH)
  g.add(new THREE.Mesh(tube(d, run, PIPE_R), M.steel()))
  const e = run[run.length - 1]
  g.add(mesh(cylX(d, 0.04, 0.012), M.darkSteel(), e[0] + 0.005, e[1], e[2]))               // 與中段相接的法蘭
  return g
})
registerProcedural('exhaust_mid_v1', (d) => {
  const g = grp()
  const [a, b] = pathLocal(ORIGIN_MID, MID_PATH)                                          // 區域 x 0.88 → −0.88，y = z = 0
  const len = a[0] - b[0], cx = (a[0] + b[0]) / 2
  g.add(mesh(cylX(d, PIPE_R, len), M.steel(), cx, a[1], a[2]))                              // 直管
  g.add(mesh(cylX(d, 0.07, 0.4), M.steel(), 0.1, 0, 0))                                    // 共鳴箱
  g.add(mesh(cylX(d, 0.04, 0.05), M.darkSteel(), a[0] - 0.005, a[1], a[2]), mesh(cylX(d, 0.04, 0.05), M.darkSteel(), b[0] + 0.005, b[1], b[2]))  // 前後束環
  for (const x of [0.3, -0.45]) g.add(mesh(cylY(d, 0.01, 0.07), M.rubber(), x, 0.065, 0))  // 吊耳
  return g
})
registerProcedural('muffler_v1', (d) => {
  const g = grp()
  g.add(mesh(rbox(d, 0.42, 0.16, 0.98, 0.06), M.steel()))
  g.add(new THREE.Mesh(tube(d, pathLocal(ORIGIN_MUFFLER, MUFFLER_INLET_PATH), PIPE_R), M.steel()))  // 進口管：從 J2 貼地走，過副車架後爬升進箱體
  // 單支尾管在左側（-Z，駕駛座側），位置依 ZL 實車車尾照片反推；管口是空心的
  const [tx, ty, tz] = toLocal(ORIGIN_MUFFLER, TAILPIPE)
  const tip = new THREE.LatheGeometry([[0.0365, -0.17], [0.0375, 0.0], [0.0365, 0.002], [0.0335, 0.0], [0.0325, -0.12], [0, -0.12]].map(([r, y]) => new THREE.Vector2(r, y)), d === 'low' ? 12 : 28)
  tip.rotateZ(Math.PI / 2)
  g.add(mesh(tip, M.machinedAl(), tx, ty, tz))
  for (const z of [-0.2, 0.2]) g.add(mesh(cylY(d, 0.004, 0.12), M.rubber(), 0, 0.12, z))  // 吊耳
  return g
})

// ───────────────────────── 電系 ─────────────────────────
registerProcedural('battery_v1', (d) => {
  const g = grp()
  g.add(mesh(rbox(d, 0.17, 0.19, 0.3, 0.01), M.blackPlastic()))
  for (const z of [-0.1, 0.1]) g.add(mesh(cylY(d, 0.012, 0.02), z < 0 ? M.copper() : M.darkSteel(), 0, 0.105, z))
  g.add(mesh(rbox(d, 0.17, 0.01, 0.3, 0.004), M.greyPlastic(), 0, 0.09, 0))
  return g
})
registerProcedural('ibs_v1', (d) => grp('', mesh(rbox(d, 0.035, 0.03, 0.04, 0.006), M.blackPlastic()), mesh(cylY(d, 0.014, 0.02), M.darkSteel(), 0, 0.02, 0)))
registerProcedural('dme_v1', (d) => grp('',
  mesh(rbox(d, 0.2, 0.05, 0.16, 0.01), M.machinedAl()),
  mesh(rbox(d, 0.17, 0.015, 0.03, 0.004), M.blackPlastic(), 0, 0, 0.09),
  mesh(rbox(d, 0.17, 0.015, 0.03, 0.004), M.blackPlastic(), 0, 0, -0.09),
))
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
  mesh(rbox(d, 1.3, 0.01, 1.1, 0.02), M.dark()),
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
