/** T1 烘焙貼圖：有 UV 的零件一定有對應的貼圖檔（反過來也是）、大小在預算內、low 不帶 UV */
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import * as THREE from 'three'
import { withGrain } from './grain'
import { wearFile, withWear } from './wear'

const DIR = 'public/textures/wear'
type Gltf = { nodes: { name?: string; mesh?: number; children?: number[] }[]; meshes: { primitives: { attributes: Record<string, number> }[] }[] }
/** 帶 UV 的零件 id */
function uvNodes(file: string): string[] {
  const buf = readFileSync(file), g = JSON.parse(buf.subarray(20, 20 + buf.readUInt32LE(12)).toString('utf8')) as Gltf
  const has = (i: number): boolean => { const n = g.nodes[i]; return n.mesh !== undefined && g.meshes[n.mesh].primitives.some((p) => 'TEXCOORD_0' in p.attributes) }
  return g.nodes.filter((n) => n.children?.some(has)).map((n) => n.name!)
}

describe('烘焙貼圖', () => {
  it('左右煞車碟共用一張；low 沒有貼圖', () => {
    expect(wearFile('brk.f_rotor_l', './models/chassis.mid.glb')).toEqual({ path: 'textures/wear/brk.f_rotor.mid.webp', kind: 'disc' })
    expect(wearFile('eng.head.engine_cover', './models/bay_f32.high.glb')?.path).toBe('textures/wear/eng.head.engine_cover.high.webp')
    expect(wearFile('eng.head.engine_cover', './models/bay.low.glb')).toBeNull()
    expect(wearFile(undefined, './models/bay.high.glb')).toBeNull()
  })

  it.each(['high', 'mid', 'low'])('%s：帶 UV 的零件和貼圖檔一一對應', (d) => {
    const need = new Set<string>()
    for (const f of readdirSync('public/models').filter((n) => n.endsWith(`.${d}.glb`)))
      for (const id of uvNodes(`public/models/${f}`)) need.add(d === 'low' ? `${f} ${id}` : wearFile(id, f)!.path)
    const have = readdirSync(DIR).filter((n) => n.includes(`.${d}.`)).map((n) => `textures/wear/${n}`)
    expect([...need].sort()).toEqual(have.sort())
    expect(need.size).toBe(d === 'low' ? 0 : 4)
  })

  it('下載量：手機（mid）全部 < 260 KB、桌機（high）< 650 KB', () => {
    const kb = (d: string) => readdirSync(DIR).filter((n) => n.includes(`.${d}.`)).reduce((s, n) => s + statSync(`${DIR}/${n}`).size / 1024, 0)
    expect(existsSync(DIR)).toBe(true)
    expect(kb('mid')).toBeLessThan(260)
    expect(kb('high')).toBeLessThan(650)
  })

  it('疊在顆粒紋理上：兩段著色器都還在，而且程式快取分得開', () => {
    const a = withGrain(new THREE.MeshStandardMaterial(), 'plastic'), b = withGrain(new THREE.MeshStandardMaterial(), 'plastic')
    withWear(b, new THREE.Texture(), 'dust')
    const s = { uniforms: {}, vertexShader: THREE.ShaderLib.standard.vertexShader, fragmentShader: THREE.ShaderLib.standard.fragmentShader }
    b.onBeforeCompile(s as never, null as never)
    expect(s.fragmentShader).toContain('grainFine')
    expect(s.fragmentShader.match(/vec3 wearTex/g)).toHaveLength(1)
    expect(s.fragmentShader).toContain('wearTex.g * 0.16')
    expect(a.customProgramCacheKey()).not.toBe(b.customProgramCacheKey())
  })
})
