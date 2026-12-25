/**
 * Blender 匯出的機械零件（public/models/chassis.*.glb、engine.*.glb）：
 *   - 資料引用的節點三種畫質都要有，面數與檔案大小守在預算內
 *   - 缸體的缸孔真的是空的（活塞、燃燒特效在裡面動）、曲軸通道沒有被擋住
 *   - 動畫時要變半透明的外殼有標 shell
 */
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import * as THREE from 'three'
import { loadGlbNodes } from './glbForTest'
import { BORE_R, CRANK_Y, CYL_X } from './procedural/engineGeom'

type Gltf = { nodes: { name?: string; extras?: { shell?: boolean }; children?: number[] }[]; meshes: { primitives: { indices: number }[] }[]; accessors: { count: number }[] }
const LODS = ['high', 'mid', 'low'] as const
const read = (file: string) => {
  const buf = readFileSync(`public/models/${file}.glb`)
  return { json: JSON.parse(buf.subarray(20, 20 + buf.readUInt32LE(12)).toString('utf8')) as Gltf, kb: buf.length / 1024 }
}
const parts = readdirSync('data/parts').flatMap((f) => JSON.parse(readFileSync(join('data/parts', f), 'utf8')) as { id: string; modelRef: string }[])
const refs = (file: string) => parts.filter((p) => p.modelRef.startsWith(`glb:/models/${file}.lod.glb#`)).map((p) => p.modelRef.split('#')[1])

describe.each([
  ['chassis', 45, { high: [420_000, 2_500], mid: [145_000, 1_200], low: [48_000, 620] }],
  ['engine', 30, { high: [480_000, 2_900], mid: [155_000, 1_300], low: [42_000, 580] }],
] as const)('%s GLB', (file, minRefs, budget) => {
  it.each(LODS)('%s：節點齊全、面數與大小在預算內', (d) => {
    const { json, kb } = read(`${file}.${d}`), names = new Set(json.nodes.map((n) => n.name))
    expect(refs(file).length).toBeGreaterThanOrEqual(minRefs)
    expect(refs(file).filter((n) => !names.has(n))).toEqual([])
    expect(json.meshes.flatMap((m) => m.primitives).reduce((s, p) => s + json.accessors[p.indices].count / 3, 0)).toBeLessThan(budget[d][0])
    expect(kb).toBeLessThan(budget[d][1])   // 超過多半是忘了跑 npm run models:pack
  })
})

describe('引擎外殼', () => {
  it('動畫時要透明的外殼都有標 shell', () => {
    for (const d of LODS) {
      const { json } = read(`engine.${d}`)
      for (const id of ['eng.assembly', 'eng.head.cylinder_head', 'eng.head.valve_cover', 'eng.lube.oil_pan', 'eng.intake.manifold', 'eng.boost.turbo']) {
        const n = json.nodes.find((x) => x.name === id)!, own = [n, ...(n.children ?? []).map((i) => json.nodes[i])]
        expect(own.some((x) => x.extras?.shell), `${d} ${id}`).toBe(true)
      }
    }
  })

  it.each(LODS)('%s：四個缸孔與曲軸通道是空的', async (d) => {
    const block = (await loadGlbNodes(`public/models/engine.${d}.glb`)).get('eng.assembly')!
    block.updateMatrixWorld(true)
    const v = new THREE.Vector3(), bad: string[] = []
    let n = 0
    block.traverse((o) => {
      const pos = (o as THREE.Mesh).geometry?.getAttribute('position')
      if (!pos) return
      for (let i = 0; i < pos.count; i++) {
        v.fromBufferAttribute(pos, i).applyMatrix4(o.matrixWorld); n++
        if (v.y > 0.002 && v.y < 0.178) for (const x of CYL_X) if (Math.hypot(v.x - x, v.z) < BORE_R - 0.0025) bad.push(`缸孔 ${v.toArray().map((q) => q.toFixed(3))}`)
        if (Math.abs(v.x) < 0.28 && Math.hypot(v.y - CRANK_Y, v.z) < 0.024) bad.push(`曲軸 ${v.toArray().map((q) => q.toFixed(3))}`)
      }
    })
    expect(n).toBeGreaterThan(1000)
    expect(bad.slice(0, 5)).toEqual([])
  })
})

describe('機械零件的外形', () => {
  const org = (id: string): THREE.Vector3 => {
    const p = parts.find((x) => x.id === id)! as { position?: { x: number; y: number; z: number }; parent?: string | null }
    const v = new THREE.Vector3(p.position?.x, p.position?.y, p.position?.z)
    return p.parent ? v.add(org(p.parent)) : v
  }
  it.each(['chassis', 'engine'])('%s：整車座標下沒有零件伸出車身外、碰到地面', async (file) => {
    const nodes = await loadGlbNodes(`public/models/${file}.mid.glb`), bad: string[] = []
    for (const id of refs(file)) {
      const o = nodes.get(id)!
      o.updateMatrixWorld(true)
      const b = new THREE.Box3().setFromObject(o, true).translate(org(id))
      if (b.min.x < -2.36 || b.max.x > 2.3 || b.min.y < 0.085 || b.max.y > 1 || b.min.z < -0.92 || b.max.z > 0.92) bad.push(`${id} ${[...b.min.toArray(), ...b.max.toArray()].map((v) => v.toFixed(2))}`)
    }
    expect(bad).toEqual([])
  })
})
