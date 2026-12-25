/**
 * Blender 匯出的車身與輪子（public/models/body.*.glb、wheel.*.glb）：
 *   - 資料引用的節點三種畫質都要有，面數與檔案大小守在預算內
 *   - 外形對得上官方車長、寬、高與前後懸，也對得上實車照片疊圖用的 CAR 常數
 *   - 輪子踩在地上（y = 0）、引擎室零件不會頂到引擎蓋
 */
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import * as THREE from 'three'
import { CARS } from '../core/cars'
import { outlineOf } from '../core/photoOverlay'

interface GNode { name?: string; children?: number[]; mesh?: number; translation?: [number, number, number]; scale?: [number, number, number]; rotation?: [number, number, number, number] }
interface Gltf {
  nodes: GNode[]
  materials: { name: string }[]
  meshes: { primitives: { indices: number; material: number; attributes: Record<string, number> }[] }[]
  accessors: { count: number; min?: number[]; max?: number[]; normalized?: boolean; componentType: number }[]
}
const LODS = ['high', 'mid', 'low'] as const
const read = (file: string) => {
  const buf = readFileSync(`public/models/${file}.glb`)
  return { json: JSON.parse(buf.subarray(20, 20 + buf.readUInt32LE(12)).toString('utf8')) as Gltf, kb: buf.length / 1024 }
}
const tris = (g: Gltf) => g.meshes.flatMap((m) => m.primitives).reduce((s, p) => s + g.accessors[p.indices].count / 3, 0)
const byName = (g: Gltf, name: string) => g.nodes.findIndex((n) => n.name === name)

type Part = { id: string; modelRef: string; position?: { x: number; y: number; z: number }; parent?: string | null }
const parts = readdirSync('data/parts').flatMap((f) => JSON.parse(readFileSync(join('data/parts', f), 'utf8')) as Part[])
const part = (id: string) => parts.find((p) => p.id === id)!
/** 零件原點的整車座標（資料裡是相對父件） */
const origin = (id: string): THREE.Vector3 => {
  const p = part(id), v = new THREE.Vector3(p.position?.x, p.position?.y, p.position?.z)
  return p.parent ? v.add(origin(p.parent)) : v
}

/** 節點（含子節點）的外框；用 accessor 的 min / max 算，不用解壓縮頂點 */
function box(g: Gltf, i: number, keep: (material: string) => boolean = () => true, parent = new THREE.Matrix4()): THREE.Box3 {
  const n = g.nodes[i], out = new THREE.Box3()
  const m = parent.clone().multiply(new THREE.Matrix4().compose(
    new THREE.Vector3(...(n.translation ?? [0, 0, 0])), new THREE.Quaternion(...(n.rotation ?? [0, 0, 0, 1])), new THREE.Vector3(...(n.scale ?? [1, 1, 1]))))
  if (n.mesh !== undefined) for (const p of g.meshes[n.mesh].primitives) {
    if (!keep(g.materials[p.material].name)) continue
    const a = g.accessors[p.attributes.POSITION], k = a.normalized ? 1 / 32767 : 1
    out.union(new THREE.Box3(new THREE.Vector3(...(a.min as [number, number, number])).multiplyScalar(k), new THREE.Vector3(...(a.max as [number, number, number])).multiplyScalar(k)).applyMatrix4(m))
  }
  for (const c of n.children ?? []) out.union(box(g, c, keep, m))
  return out
}
const partBox = (g: Gltf, id: string, keep?: (m: string) => boolean) => box(g, byName(g, id), keep).translate(origin(id))

// 每台車各有自己的車身與輪子檔；外形容許的誤差（前後懸 3 公分）一樣
const REAR = { f30: 1.044, f32: 1.058 } as Record<string, number>      // 後懸 = 車長 − 軸距 2.81 − 前懸

describe.each(CARS.map((c) => [c.id, c] as const))('車身 GLB %s', (id, car) => {
  const CAR = outlineOf(car), file = car.models.body ?? 'body'
  const refs = parts.filter((p) => p.modelRef.startsWith('glb:/models/body.')).map((p) => p.modelRef.split('#')[1])

  it.each([['high', 500_000, 5_000], ['mid', 195_000, 2_100], ['low', 50_000, 640]] as const)('%s：節點齊全、面數與大小在預算內', (d, maxTris, maxKB) => {
    const { json, kb } = read(`${file}.${d}`)
    expect(refs.sort()).toEqual(['body.front_bumper', 'body.hood', 'body.rear_bumper', 'body.shell', 'body.trunk_lid'])
    expect(refs.filter((n) => byName(json, n) < 0)).toEqual([])
    expect(tris(json)).toBeLessThan(maxTris)
    expect(kb).toBeLessThan(maxKB)   // 超過多半是忘了跑 npm run models:pack
  })

  it.each(LODS)('%s：每塊車漆都帶著 Blender 算好的光（頂點顏色）', (d) => {
    const { json } = read(`${file}.${d}`)
    const paint = json.meshes.flatMap((m) => m.primitives).filter((p) => json.materials[p.material].name === 'paint_body')
    expect(paint.length).toBeGreaterThanOrEqual(5)
    expect(paint.filter((p) => p.attributes.COLOR_0 === undefined)).toEqual([])
  })

  it('外形對得上官方規格的長、寬、高與前後懸（data/cars.json 的 outline）', () => {
    const { json } = read(`${file}.high`), all = new THREE.Box3()
    for (const ref of refs) all.union(partBox(json, ref, (m) => m === 'paint_body'))
    // 寬度只看車門以下（後視鏡不算在車寬裡）
    const bumper = partBox(json, 'body.rear_bumper', (m) => m === 'paint_body').getSize(new THREE.Vector3())
    expect(all.max.x - all.min.x).toBeCloseTo(CAR.length, 1)
    // 前後懸各自比對（照片描的線，容許 3 公分）
    expect(Math.abs(all.max.x - car.outline.front)).toBeLessThan(0.03)
    expect(Math.abs(-1.31 - all.min.x - REAR[id])).toBeLessThan(0.03)
    expect(bumper.z).toBeLessThan(CAR.width + 0.01)
    expect(bumper.z).toBeGreaterThan(1.7)
    // 鯊魚鰭會高過車頂，所以用擋風玻璃之外的車頂高容許 6 cm
    expect(all.max.y).toBeGreaterThan(CAR.height)
    expect(all.max.y).toBeLessThan(CAR.height + 0.06)
  })

  it('左右對稱（門、燈、後視鏡都有兩邊）', () => {
    for (const d of LODS) {
      const b = partBox(read(`${file}.${d}`).json, 'body.shell')
      expect(b.max.z + b.min.z).toBeCloseTo(0, 2)
    }
  })
})

describe.each(CARS.map((c) => [c.id, c] as const))('輪子 GLB %s', (id, car) => {
  const file = car.models.wheel ?? 'wheel', rearTyre = id === 'f30' ? [0.4, 0.255] : [0.45, 0.225]      // F32：四輪 225/45 R18（官方規格）
  const wheels = parts.filter((p) => p.id.startsWith('chs.wheel_'))
  it('四輪都用 Blender 輪子', () => {
    expect(wheels).toHaveLength(4)
    for (const w of wheels) expect(w.modelRef).toBe(`glb:/models/wheel.lod.glb#wheel_${/wheel_f/.test(w.id) ? 'front' : 'rear'}`)
  })
  it.each([['high', 65_000, 660], ['mid', 26_000, 300], ['low', 7_000, 100]] as const)('%s：面數與大小在預算內', (d, maxTris, maxKB) => {
    const { json, kb } = read(`${file}.${d}`)
    expect(tris(json)).toBeLessThan(maxTris)
    expect(kb).toBeLessThan(maxKB)
  })
  it.each(LODS)('%s：輪胎剛好踩在地上，外徑對得上胎規', (d) => {
    const { json } = read(`${file}.${d}`)
    for (const w of wheels) {
      const front = /wheel_f/.test(w.id), b = box(json, byName(json, front ? 'wheel_front' : 'wheel_rear')).translate(origin(w.id))
      const dia = front ? 2 * 0.45 * 0.225 + 18 * 0.0254 : 2 * rearTyre[0] * rearTyre[1] + 18 * 0.0254
      expect(Math.abs(b.min.y)).toBeLessThan(0.006)
      expect(Math.abs(b.max.y - b.min.y - dia)).toBeLessThan(0.012)
    }
  })
})
