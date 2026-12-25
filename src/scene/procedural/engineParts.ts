/**
 * N20 引擎「內部」零件的程式化模型：曲軸、活塞、氣門、凸輪軸、鏈條、考爾、皮帶…（會動的或小的）。
 * 缸體、缸頭、氣門室蓋、油底殼、歧管、渦輪、水箱、發電機等外部零件改用 Blender 做：scripts/blender/build_engine.py。
 * 目標：形狀像、比例近似、位置關係正確；尺寸是示意，沒有對照原廠圖。
 * 座標：每個產生器的原點 = 資料裡該零件的 position。引擎座標原點在缸體中心。
 *       +X 車頭（皮帶側，正時鏈也在這一側、皮帶盤後面）、+Y 上、+Z 右（渦輪/排氣側）、-X 後方（飛輪／變速箱側）。曲軸沿 X，在 y=-0.09。
 * 零件位置寫在 data/parts/engine.json，改這裡的尺寸時兩邊要一起改。
 */
import * as THREE from 'three'
import {
  registerProcedural, getProcedural, segs, mat, COLORS, M, at, mesh, rbox, cylX, cylY, cylZ, tube, beltLoop, sprocket,
  type Detail,
} from './registry'

import { CYL_X, CRANK_Y, STROKE_R, ROD_L, CRANK_ANGLE, BORE_R } from './engineGeom'
export { CYL_X }
const BEARING_X = [-0.182, -0.091, 0, 0.091, 0.182]                    // 五道主軸承
const HEAD_Y = 0.183
const CAM_Y = 0.115                                                    // 缸頭座標
const CAM_Z = 0.055

const grp = (...objs: THREE.Object3D[]) => { const g = new THREE.Group(); g.add(...objs); return g }

registerProcedural('empty', () => new THREE.Group())
registerProcedural('box', (d: Detail) => grp(mesh(rbox(d, 0.1, 0.1, 0.1), M.steel())))

// ───────────────────────── 缸體 ─────────────────────────

registerProcedural('head_gasket_v1', (d) => {
  const s = new THREE.Shape()
  s.moveTo(-0.288, -0.148); s.lineTo(0.288, -0.148); s.lineTo(0.288, 0.148); s.lineTo(-0.288, 0.148); s.closePath()
  for (const x of CYL_X) { const h = new THREE.Path(); h.absarc(x, 0, BORE_R + 0.002, 0, Math.PI * 2, true); s.holes.push(h) }
  for (const x of [-0.22, -0.09, 0.09, 0.22]) for (const z of [-0.11, 0.11]) { const h = new THREE.Path(); h.absarc(x, z, 0.008, 0, Math.PI * 2, true); s.holes.push(h) }
  const geo = new THREE.ExtrudeGeometry(s, { depth: 0.003, bevelEnabled: false, curveSegments: segs(d, 24, 12, 6) })
  geo.rotateX(-Math.PI / 2)
  return grp(mesh(geo, mat(0x2a2c30, { metalness: 0.8, roughness: 0.45 })))
})

// ───────────────────────── 缸頭 ─────────────────────────

registerProcedural('coil_set_v2', (d) => {
  const g = new THREE.Group()
  for (const x of CYL_X) {
    const c = new THREE.Group()
    c.add(mesh(cylY(d, 0.0145, 0.1), M.blackPlastic(), 0, -0.05, 0))
    c.add(mesh(cylY(d, 0.011, 0.02), M.rubber(), 0, -0.105, 0))
    c.add(mesh(rbox(d, 0.04, 0.026, 0.062, 0.008), M.glossPlastic(), 0, 0.012, 0.008))
    c.add(mesh(rbox(d, 0.022, 0.018, 0.02, 0.004), M.greyPlastic(), 0, 0.012, 0.048))
    c.add(mesh(cylY(d, 0.005, 0.008), M.steel(), 0.012, 0.028, -0.014))
    c.position.x = x
    g.add(c)
  }
  // R2：線束。四個考爾插頭接到同一條波紋管線束，往後方（-X）走出去接 DME
  const loomZ = 0.072, loomY = 0.02
  g.add(mesh(tube(d, [[CYL_X[3] + 0.04, loomY, loomZ], [0, loomY + 0.004, loomZ + 0.004], [CYL_X[0] - 0.03, loomY, loomZ], [-0.26, loomY - 0.01, loomZ + 0.02], [-0.32, loomY - 0.04, loomZ + 0.05]], 0.0075), M.rubber()))
  for (const x of CYL_X) g.add(mesh(tube(d, [[x, 0.014, 0.058], [x - 0.006, loomY, loomZ - 0.004]], 0.004), M.rubber()))
  if (d === 'high') for (let i = 0; i < 26; i++) {
    // 波紋管的環紋
    const x = CYL_X[3] + 0.035 - i * 0.0155
    g.add(mesh(new THREE.TorusGeometry(0.0078, 0.0011, 4, 12), M.rubber(), x, loomY + 0.002, loomZ + 0.002, 0, Math.PI / 2, 0))
  }
  return g
})

/**
 * 火星塞。F0：整組從缸頭 y +0.09 降到 +0.04，讓側電極（零件內 y −0.025）落在燃燒室頂（引擎座標 y ≈ 0.198，
 * 見 engineGeom.ts 的 SPARK_Y），燃燒特效的火花才會和火焰接得起來。陶瓷段加長 12 mm，頂端仍插進點火線圈的橡膠套。
 */
registerProcedural('spark_plug_set_v2', (d) => {
  const g = new THREE.Group()
  for (const x of CYL_X) {
    const p = new THREE.Group()
    p.add(mesh(cylY(d, 0.007, 0.022), M.steel(), 0, -0.012, 0))                                    // 螺牙
    p.add(mesh(new THREE.CylinderGeometry(0.009, 0.009, 0.012, 6), M.steel(), 0, 0.006, 0))         // 六角
    p.add(mesh(cylY(d, 0.0055, 0.054), M.ceramic(), 0, 0.039, 0))                                   // 陶瓷
    p.add(mesh(cylY(d, 0.0032, 0.008), M.steel(), 0, 0.07, 0))                                      // 頂端接頭
    p.add(mesh(rbox(d, 0.002, 0.004, 0.004, 0.0005), M.steel(), 0, -0.025, 0.002))                  // 側電極
    p.position.x = x
    g.add(p)
  }
  return g
})

// ───────────────────────── 凸輪軸、VANOS、Valvetronic ─────────────────────────
registerProcedural('cam_caps_v1', (d) => {
  const g = new THREE.Group()
  for (const x of BEARING_X) for (const z of [CAM_Z, -CAM_Z]) {
    g.add(mesh(rbox(d, 0.02, 0.018, 0.036, 0.004), M.castAl(), x, 0, z))
    for (const dz of [-0.013, 0.013]) g.add(mesh(cylY(d, 0.004, 0.006), M.darkSteel(), x, 0.011, z + dz))
  }
  return g
})

function camshaft(d: Detail, phase: number): THREE.Group {
  const g = new THREE.Group()
  g.add(mesh(cylX(d, 0.011, 0.6), M.forged(), -0.01, 0, 0))
  for (const x of BEARING_X) g.add(mesh(cylX(d, 0.0135, 0.018), M.steel(), x, 0, 0))
  // 凸輪（蛋形）：每缸兩個，依點火順序 1-3-4-2 錯開角度
  const egg = new THREE.Shape()
  const n = segs(d, 28, 16, 10)
  for (let i = 0; i <= n; i++) {
    const a = (i / n) * Math.PI * 2
    const rr = 0.015 + 0.007 * Math.max(0, Math.cos(a)) ** 2
    const px = Math.cos(a) * rr, py = Math.sin(a) * rr
    if (i === 0) egg.moveTo(px, py); else egg.lineTo(px, py)
  }
  const lobeGeo = new THREE.ExtrudeGeometry(egg, { depth: 0.012, bevelEnabled: false })
  lobeGeo.translate(0, 0, -0.006)
  lobeGeo.rotateY(Math.PI / 2)
  const order = [0, 3, 1, 2]   // 1、3、4、2 缸各差 90° 凸輪角
  CYL_X.forEach((x, i) => {
    for (const dx of [-0.018, 0.018]) {
      const lobe = mesh(lobeGeo, M.steel(), x + dx, 0, 0)
      lobe.rotation.x = phase + order[i] * Math.PI / 2
      g.add(lobe)
    }
  })
  // 後端六角（扳手固定用）
  g.add(mesh(new THREE.CylinderGeometry(0.014, 0.014, 0.014, 6).rotateZ(Math.PI / 2), M.steel(), -0.255, 0, 0))
  return g
}
registerProcedural('camshaft_intake_v1', (d) => camshaft(d, 0))
registerProcedural('camshaft_exhaust_v1', (d) => camshaft(d, Math.PI / 3))

registerProcedural('vanos_unit_v1', (d) => {
  const g = new THREE.Group()
  g.add(mesh(sprocket(d, 0.05, 32, 0.01), M.darkSteel(), -0.016, 0, 0))
  g.add(mesh(cylX(d, 0.04, 0.03), M.steel(), 0, 0, 0))
  g.add(mesh(cylX(d, 0.03, 0.006), M.machinedAl(), -0.022, 0, 0))
  g.add(mesh(new THREE.CylinderGeometry(0.009, 0.009, 0.012, 6).rotateZ(Math.PI / 2), M.darkSteel(), -0.028, 0, 0))
  return g
})

registerProcedural('vanos_solenoids_v1', (d) => {
  const g = new THREE.Group()
  for (const z of [-0.04, 0.04]) {
    g.add(mesh(cylY(d, 0.011, 0.045), M.steel(), 0, 0.01, z))
    g.add(mesh(rbox(d, 0.022, 0.018, 0.026, 0.004), M.blackPlastic(), 0, 0.04, z))
  }
  return g
})

registerProcedural('eccentric_shaft_v1', (d) => {
  const g = grp(mesh(cylX(d, 0.008, 0.56), M.forged()))
  for (const x of CYL_X) g.add(mesh(cylX(d, 0.014, 0.014), M.steel(), x, 0.004, 0))
  // 蝸輪扇形（馬達從這裡帶動）
  const sector = new THREE.CylinderGeometry(0.035, 0.035, 0.008, segs(d, 24, 12, 8), 1, false, 0, Math.PI * 0.7).rotateZ(Math.PI / 2)
  g.add(mesh(sector, M.steel(), 0.05, 0, 0))
  return g
})

registerProcedural('valvetronic_motor_v1', (d) => {
  const g = new THREE.Group()
  g.add(mesh(cylZ(d, 0.024, 0.07), M.darkSteel(), 0, 0, -0.01))
  g.add(mesh(cylZ(d, 0.03, 0.01), M.castAl(), 0, 0, 0.03))
  g.add(mesh(rbox(d, 0.025, 0.02, 0.03, 0.005), M.blackPlastic(), 0, 0.028, -0.02))
  return g
})

registerProcedural('rocker_set_v1', (d) => {
  const g = new THREE.Group()
  for (const x of CYL_X) for (const dx of [-0.018, 0.018]) {
    // 排氣側：滾子搖臂 + 液壓頂桿
    g.add(mesh(rbox(d, 0.012, 0.007, 0.034, 0.002), M.steel(), x + dx, 0, 0.045))
    g.add(mesh(cylY(d, 0.006, 0.014), M.steel(), x + dx, -0.006, 0.062))
    // 進氣側：多一支 Valvetronic 中間搖臂（斜立）
    g.add(mesh(rbox(d, 0.012, 0.007, 0.034, 0.002), M.steel(), x + dx, 0, -0.045))
    g.add(mesh(rbox(d, 0.01, 0.04, 0.008, 0.002), M.darkSteel(), x + dx, 0.02, -0.075, 0.5, 0, 0))
    g.add(mesh(cylY(d, 0.006, 0.014), M.steel(), x + dx, -0.006, -0.062))
  }
  return g
})

registerProcedural('valve_set_v1', (d) => {
  const g = new THREE.Group()
  const helix = (r: number, h: number, turns: number) => {
    const pts: [number, number, number][] = []
    const n = segs(d, 36, 30, 12)
    for (let i = 0; i <= n; i++) { const a = (i / n) * turns * Math.PI * 2; pts.push([Math.cos(a) * r, (i / n) * h - h / 2, Math.sin(a) * r]) }
    // E6：氣門彈簧線徑 1.2 mm、整組藏在缸頭裡，不需要 96 段 × 12 邊的細管（以前 16 支共約 3.7 萬個三角形，全車最多的零件）
    return new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts.map(p => new THREE.Vector3(...p)), false, 'catmullrom', 0.3), segs(d, 72, 48, 20), 0.0012, segs(d, 5, 5, 4), false)
  }
  const springGeo = d === 'low' ? cylY(d, 0.009, 0.028) : helix(0.0085, 0.028, 6)
  // R4：每缸的進氣門（vi_i，-Z 側）與排氣門（ve_i，+Z 側）各成一組，運轉動畫把它們往下推開
  CYL_X.forEach((x, i) => {
    for (const [side, z, rHead] of [['vi', -0.035, 0.014], ['ve', 0.035, 0.012]] as const) {
      const v = new THREE.Group()
      v.name = `${side}_${i}`
      for (const dx of [-0.018, 0.018]) {
        v.add(mesh(cylY(d, 0.0028, 0.085), M.steel(), x + dx, -0.005, z))
        v.add(mesh(cylY(d, rHead, 0.003, rHead * 0.7), M.steel(), x + dx, -0.048, z))
        v.add(mesh(cylY(d, 0.007, 0.004), d === 'high' ? M.darkSteel() : M.steel(), x + dx, 0.035, z))
        g.add(mesh(springGeo, M.steel(), x + dx, 0.02, z))
      }
      g.add(v)
    }
  })
  return g
})

// ───────────────────────── 進氣 ─────────────────────────

registerProcedural('air_filter_v2', (d) => {
  // 大片平板濾芯：橡膠框 + 摺紙
  const g = grp(mesh(rbox(d, 0.15, 0.012, 0.58, 0.004), M.rubber(), 0, -0.012, 0))
  const n = d === 'low' ? 16 : 48
  for (let i = 0; i < n; i++) g.add(mesh(new THREE.BoxGeometry(0.135, 0.03, 0.004), M.filter(), 0, 0.006, -0.272 + (i / (n - 1)) * 0.544))
  return g
})

// ───────────────────────── 正時（前置：鏈條在皮帶盤後面，VANOS 在凸輪軸前端）─────────────────────────
const CHAIN_CIRCLES = [
  { y: CRANK_Y, z: 0, r: 0.031 },
  { y: HEAD_Y + CAM_Y, z: -CAM_Z, r: 0.053 },
  { y: HEAD_Y + CAM_Y, z: CAM_Z, r: 0.053 },
]

registerProcedural('timing_chain_v1', (d) => {
  const loop = beltLoop(CHAIN_CIRCLES)
  const g = grp(mesh(tube(d, loop, 0.0045, true), M.darkSteel()))
  // 鏈節的凹凸感：每隔一段放一片小鏈板
  if (d === 'high') {
    const curve = new THREE.CatmullRomCurve3(loop.map(p => new THREE.Vector3(...p)), true)
    const plate = new THREE.BoxGeometry(0.012, 0.008, 0.003)
    const N = 110
    for (let i = 0; i < N; i++) {
      const t = i / N
      const p = curve.getPointAt(t), tg = curve.getTangentAt(t)
      const m = mesh(plate, M.steel(), p.x, p.y, p.z)
      m.rotation.x = Math.atan2(tg.z, tg.y)
      g.add(m)
    }
  }
  return g
})

registerProcedural('chain_guides_v1', (d) => {
  const g = new THREE.Group()
  const strip = (y0: number, z0: number, y1: number, z1: number, off: number) => {
    const len = Math.hypot(y1 - y0, z1 - z0)
    const m = mesh(rbox(d, 0.016, len, 0.012, 0.004), mat(0x2d2a26, { metalness: 0, roughness: 0.7 }), 0, (y0 + y1) / 2, (z0 + z1) / 2 + off)
    m.rotation.x = Math.atan2(-(z1 - z0), y1 - y0)
    return m
  }
  g.add(strip(CRANK_Y + 0.01, -0.034, HEAD_Y + CAM_Y - 0.03, -CAM_Z - 0.054, -0.01))
  g.add(strip(CRANK_Y + 0.01, 0.034, HEAD_Y + CAM_Y - 0.03, CAM_Z + 0.054, 0.01))
  return g
})

registerProcedural('chain_tensioner_v1', (d) => grp(
  mesh(cylZ(d, 0.011, 0.04), M.steel(), 0, 0, -0.01),
  mesh(new THREE.CylinderGeometry(0.016, 0.016, 0.012, 6).rotateX(Math.PI / 2), M.steel(), 0, 0, 0.014),
))

// ───────────────────────── 曲軸箱內部 ─────────────────────────
registerProcedural('crankshaft_v1', (d) => {
  const g = new THREE.Group()
  for (const x of BEARING_X) g.add(mesh(cylX(d, 0.027, 0.02), M.steel(), x, 0, 0))
  CYL_X.forEach((x, i) => {
    const a = CRANK_ANGLE[i]
    const py = Math.cos(a) * STROKE_R, pz = Math.sin(a) * STROKE_R
    g.add(mesh(cylX(d, 0.023, 0.022), M.steel(), x, py, pz))
    // 兩片曲柄臂 + 配重
    for (const dx of [-0.024, 0.024]) {
      const web = new THREE.Group()
      web.add(mesh(rbox(d, 0.012, 0.075, 0.05, 0.01), M.forged(), 0, STROKE_R / 2, 0))
      web.add(mesh(new THREE.CylinderGeometry(0.055, 0.055, 0.012, segs(d, 24, 12, 8), 1, false, Math.PI * 0.65, Math.PI * 0.7).rotateZ(Math.PI / 2), M.forged(), 0, 0, 0))
      web.position.x = x + dx
      web.rotation.x = -a
      g.add(web)
    }
  })
  g.add(mesh(cylX(d, 0.02, 0.13), M.steel(), 0.265, 0, 0))                 // 前端軸頸（到減震盤）
  g.add(mesh(cylX(d, 0.045, 0.012), M.steel(), -0.205, 0, 0))              // 後端飛輪法蘭
  g.add(mesh(sprocket(d, 0.031, 20, 0.012), M.darkSteel(), 0.318, 0, 0))   // 正時鏈輪（在前方，減震皮帶盤後面）
  g.add(mesh(cylX(d, 0.018, 0.05), M.steel(), -0.235, 0, 0))              // 後端短軸頸（到飛輪法蘭）
  return g
})

registerProcedural('piston_rod_set_v1', (d) => {
  // R4：每缸的活塞（piston_i）與連桿（rod_i）是有名字的節點，運轉動畫才能各自動
  const g = new THREE.Group()
  CYL_X.forEach((x, i) => {
    const a = CRANK_ANGLE[i]
    const pin = new THREE.Vector3(x, CRANK_Y + Math.cos(a) * STROKE_R, Math.sin(a) * STROKE_R)
    const top = new THREE.Vector3(x, pin.y + ROD_L, 0)
    // 活塞：群組原點在活塞銷
    const piston = new THREE.Group()
    piston.name = `piston_${i}`
    piston.add(mesh(cylY(d, 0.0405, 0.05), M.machinedAl(), 0, 0.01, 0))
    // 活塞頂與活塞環另外上材質只在 high（每多一種材質手機就多一個 draw call，四缸 × 會動 = 不能合併）
    if (d === 'high') {
      piston.add(mesh(cylY(d, 0.03, 0.004), mat(0x9a9da2, { metalness: 0.8, roughness: 0.5 }), 0, 0.0355, 0))
      for (const dy of [0.022, 0.016, 0.01]) piston.add(mesh(new THREE.TorusGeometry(0.0405, 0.0012, 4, segs(d, 32, 16, 8)), M.darkSteel(), 0, dy, 0, Math.PI / 2, 0, 0))
    }
    piston.position.copy(top)
    g.add(piston)
    // 連桿：群組原點在曲柄銷
    const rod = new THREE.Group()
    rod.name = `rod_${i}`
    const len = pin.distanceTo(top)
    rod.add(mesh(rbox(d, 0.014, len - 0.04, 0.02, 0.004), M.forged(), 0, len / 2, 0))
    rod.add(mesh(cylX(d, 0.03, 0.02), M.forged(), 0, 0, 0))
    rod.add(mesh(cylX(d, 0.015, 0.02), M.forged(), 0, len, 0))
    rod.position.copy(pin)
    rod.rotation.x = Math.atan2(-(top.z - pin.z), top.y - pin.y)
    g.add(rod)
  })
  return g
})

registerProcedural('main_caps_v1', (d) => {
  const g = new THREE.Group()
  for (const x of BEARING_X) {
    g.add(mesh(rbox(d, 0.022, 0.045, 0.16, 0.008), M.castIron(), x, -0.04, 0))
    for (const z of [-0.055, 0.055]) g.add(mesh(cylY(d, 0.007, 0.012), M.darkSteel(), x, -0.067, z))
  }
  return g
})

registerProcedural('balance_shafts_v1', (d) => {
  const g = new THREE.Group()
  g.add(mesh(rbox(d, 0.3, 0.02, 0.15, 0.006), M.castAl(), 0, 0.02, 0))
  for (const [i, z] of [[0, -0.05], [1, 0.05]]) {
    // R4：兩支平衡軸各自是有名字的節點（bal_0 / bal_1），以兩倍曲軸轉速反向旋轉
    const shaft = new THREE.Group()
    shaft.name = `bal_${i}`
    shaft.add(mesh(cylX(d, 0.01, 0.3), M.steel()))
    for (const x of [-0.08, 0.08]) shaft.add(mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.06, segs(d, 24, 12, 8), 1, false, 0, Math.PI).rotateZ(Math.PI / 2), M.forged(), x, 0, 0))
    shaft.position.z = z
    g.add(shaft)
  }
  return g
})

registerProcedural('oil_pump_v1', (d) => {
  const g = grp(mesh(rbox(d, 0.12, 0.045, 0.12, 0.01), M.castAl()))
  g.add(mesh(sprocket(d, 0.03, 18, 0.008), M.darkSteel(), 0.065, 0.01, 0))
  g.add(mesh(cylY(d, 0.012, 0.03), M.castAl(), 0.03, 0.03, 0.04))
  return g
})

registerProcedural('oil_pickup_v1', (d) => grp(
  mesh(tube(d, [[0, 0.03, 0], [0, -0.01, 0.01], [0, -0.035, 0.04]], 0.009), M.steel()),
  mesh(cylY(d, 0.035, 0.008), mat(0x777b80, { metalness: 0.9, roughness: 0.6, wireframe: false }), 0, -0.042, 0.04),
))

registerProcedural('oil_level_sensor_v1', (d) => grp(
  mesh(cylY(d, 0.02, 0.05), M.blackPlastic(), 0, 0.025, 0),
  mesh(rbox(d, 0.05, 0.006, 0.05, 0.004), M.castAl(), 0, -0.002, 0),
  mesh(rbox(d, 0.018, 0.014, 0.02, 0.003), M.blackPlastic(), 0.03, -0.01, 0),
))

// ───────────────────────── 前端附件 ─────────────────────────
const BELT_CIRCLES = [
  { y: CRANK_Y, z: 0, r: 0.08 },
  { y: 0.05, z: -0.228, r: 0.03 },
  { y: -0.15, z: -0.248, r: 0.055 },
  { y: 0.075, z: -0.07, r: 0.03 },
]

registerProcedural('vibration_damper_v1', (d) => {
  const g = new THREE.Group()
  g.add(mesh(cylX(d, 0.08, 0.026), M.steel(), 0.012, 0, 0))
  for (let i = 0; i < 6; i++) g.add(mesh(new THREE.TorusGeometry(0.08, 0.0015, 4, segs(d, 40, 20, 10)), M.darkSteel(), 0.002 + i * 0.004, 0, 0, 0, Math.PI / 2, 0))
  g.add(mesh(cylX(d, 0.07, 0.008), M.rubber(), -0.004, 0, 0))
  g.add(mesh(cylX(d, 0.055, 0.03), M.castIron(), -0.012, 0, 0))
  g.add(mesh(new THREE.CylinderGeometry(0.014, 0.014, 0.012, 6).rotateZ(Math.PI / 2), M.darkSteel(), 0.03, 0, 0))
  return g
})

registerProcedural('belt_v1', (d) => {
  const m = mesh(tube(d, beltLoop(BELT_CIRCLES), 0.0035, true), M.rubber())
  m.scale.x = 3.2
  return grp(m)
})

registerProcedural('belt_tensioner_v1', (d) => grp(
  mesh(cylX(d, 0.03, 0.022), M.steel(), 0.015, 0.015, 0),
  mesh(rbox(d, 0.015, 0.07, 0.025, 0.006), M.castAl(), -0.005, -0.015, 0.015, 0.6, 0, 0),
  mesh(cylX(d, 0.025, 0.04), M.castAl(), -0.02, -0.045, 0.03),
))

registerProcedural('sensor_v1', (d) => grp(
  mesh(cylZ(d, 0.008, 0.035), M.blackPlastic(), 0, 0, -0.005),
  mesh(rbox(d, 0.02, 0.016, 0.02, 0.004), M.blackPlastic(), 0, 0.01, 0.015),
))

// ───────────────────────── 冷卻 ─────────────────────────

// ───────────────────────── 潤滑 ─────────────────────────

// 讓 tsc 不抱怨沒用到
void COLORS; void at

/**
 * R4：引擎的「外殼」零件（缸體、缸頭、氣門室蓋、油底殼、進排氣歧管…）標成 shell，
 * 播放任何運轉動畫時會自動半透明，才看得到裡面的活塞、曲軸、凸輪軸。
 */
for (const name of ['head_gasket_v1', 'cam_caps_v1', 'main_caps_v1', 'coil_set_v2']) {
  const gen = getProcedural(name)
  if (!gen) continue
  registerProcedural(name, (d) => {
    const o = gen(d)
    o.traverse(c => { if ((c as THREE.Mesh).isMesh) c.userData.shell = true })
    return o
  })
}
