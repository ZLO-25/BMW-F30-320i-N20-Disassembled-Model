/**
 * Blender 匯出的引擎室模型（public/models/bay.*.glb）：
 *   - 資料裡引用的每個節點，三種畫質的檔案都要有（少一個，那個零件會變成整包模型疊在一起）
 *   - 面數與檔案大小守在預算內（手機只下載 low / mid）
 */
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { parseModelRef } from './ModelResolver'

type Gltf = { nodes: { name?: string }[]; meshes: { primitives: { indices: number }[] }[]; accessors: { count: number }[] }
function readGlb(path: string): { json: Gltf; bytes: number } {
  const buf = readFileSync(path)
  return { json: JSON.parse(buf.subarray(20, 20 + buf.readUInt32LE(12)).toString('utf8')), bytes: buf.length }
}
const refs = readdirSync('data/parts').flatMap((f) => JSON.parse(readFileSync(join('data/parts', f), 'utf8')) as { id: string; modelRef: string }[])
  .filter((p) => p.modelRef.startsWith('glb:/models/bay.'))

describe.each(['bay', 'bay_f32'])('引擎室 GLB %s', (file) => {
  it('.lod.glb 依畫質換檔名；一般 glb 不變', () => {
    expect(parseModelRef('glb:/models/bay.lod.glb#eng.intake.airbox', 'low')).toMatchObject({ kind: 'glb', node: 'eng.intake.airbox' })
    expect((parseModelRef('glb:/models/bay.lod.glb#x', 'mid') as { url: string }).url).toMatch(/models\/bay\.mid\.glb$/)
    expect((parseModelRef('glb:/models/a.glb#x', 'low') as { url: string }).url).toMatch(/models\/a\.glb$/)
  })

  it.each([['high', 180_000, 900], ['mid', 60_000, 400], ['low', 16_000, 160]] as const)('%s：節點齊全、面數與大小在預算內', (d, maxTris, maxKB) => {
    const { json, bytes } = readGlb(`public/models/${file}.${d}.glb`)
    const names = new Set(json.nodes.map((n) => n.name))
    expect(refs.length).toBeGreaterThanOrEqual(12)
    expect(refs.map((p) => p.modelRef.split('#')[1]).filter((n) => !names.has(n))).toEqual([])
    const tris = json.meshes.flatMap((m) => m.primitives).reduce((s, p) => s + json.accessors[p.indices].count / 3, 0)
    expect(tris).toBeLessThan(maxTris)
    expect(bytes / 1024).toBeLessThan(maxKB)   // 超過多半是忘了跑 npm run models:pack
  })
})
