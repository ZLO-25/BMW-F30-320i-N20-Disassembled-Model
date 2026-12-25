/**
 * T1 烘焙貼圖（試做：引擎飾蓋、氣門室蓋、煞車碟）。貼圖由 scripts/blender/wear_kit.py 產生，一張塞三種資料：
 *
 *   R  自己擋自己的暗影（AO）──► three 的 aoMap：只壓環境光與反射，直射的燈不受影響
 *   G  邊角磨亮              ──► 顏色變亮、變光滑
 *   B  灰塵（蓋子）/ 同心磨痕（碟盤）──► 顏色與粗糙度
 *
 * 和 grain.ts（三面投影的細顆粒）疊在一起用：顆粒給「近看的質感」，這張圖給「這個零件哪裡髒、哪裡磨亮」。
 *
 * 怎麼決定要不要貼：GLB 的 mesh 有 UV 就貼（只有試做的零件有 UV），檔名 = 零件 id + 畫質；low 沒有 UV，不下載。
 * 貼圖載入前、載入失敗都照原本的樣子畫。網址加 ?wear=0 可以關掉（比較前後用）。
 */
import * as THREE from 'three'

export type WearKind = 'dust' | 'disc'
const ON = typeof location === 'undefined' || new URLSearchParams(location.search).get('wear') !== '0'

/** 零件 id + GLB 網址 → 貼圖路徑（相對於網站根目錄）；沒有貼圖的回傳 null。左右煞車碟共用一張 */
export function wearFile(node: string | undefined, glbUrl: string): { path: string; kind: WearKind } | null {
  const detail = /\.(high|mid)\.glb$/.exec(glbUrl)?.[1]
  if (!node || !detail) return null
  const disc = /^(brk\.[fr]_rotor)_[lr]$/.exec(node)
  return { path: `textures/wear/${disc ? disc[1] : node}.${detail}.webp`, kind: disc ? 'disc' : 'dust' }
}

const COLOR: Record<WearKind, string> = {
  // 灰塵是淺灰褐色、不反光；磨邊只比原色亮一點（塑膠磨久了會發白）
  dust: /* glsl */ `
diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.165, 0.155, 0.14), wearTex.b * 0.34);
diffuseColor.rgb = mix(diffuseColor.rgb, diffuseColor.rgb * 2.0 + 0.045, wearTex.g * 0.8);`,
  disc: /* glsl */ `
diffuseColor.rgb *= 0.62 + 0.55 * wearTex.b;
diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.19, 0.115, 0.07), (1.0 - wearTex.r) * 0.6);
diffuseColor.rgb *= 1.0 + 0.5 * wearTex.g;`,
}
const ROUGH: Record<WearKind, string> = {
  dust: /* glsl */ `roughnessFactor = clamp(roughnessFactor + wearTex.b * 0.22 - wearTex.g * 0.16, 0.04, 1.0);`,
  disc: /* glsl */ `roughnessFactor = clamp(roughnessFactor + (0.5 - wearTex.b) * 0.36, 0.04, 1.0);`,
}

/** 把貼圖接到材質上（可以疊在 withGrain 上面） */
export function withWear(m: THREE.MeshStandardMaterial, tex: THREE.Texture, kind: WearKind) {
  const before = m.onBeforeCompile, key = m.customProgramCacheKey()
  m.aoMap = tex
  m.aoMapIntensity = 0.9
  m.onBeforeCompile = (shader, renderer) => {
    before.call(m, shader, renderer)
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <color_fragment>', `#include <color_fragment>\nvec3 wearTex = texture2D(aoMap, vAoMapUv).rgb;${COLOR[kind]}`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>\n${ROUGH[kind]}`)
  }
  m.customProgramCacheKey = () => `${m.userData.grain ?? key}|wear:${kind}`
  m.needsUpdate = true
}

/** 同一張貼圖只下載一次；全站共用，不隨零件釋放（material.dispose 不會動到 texture） */
const cache = new Map<string, Promise<THREE.Texture>>()
function load(url: string): Promise<THREE.Texture> {
  let p = cache.get(url)
  if (!p) {
    p = new THREE.TextureLoader().loadAsync(url).then((t) => {
      t.flipY = false                       // UV 來自 glTF：原點在左上角
      t.colorSpace = THREE.NoColorSpace     // 這是資料，不是顏色
      t.anisotropy = 4
      return t
    })
    p.catch(() => cache.delete(url))        // 失敗的不要記住，下次換畫質時會重試
    cache.set(url, p)
  }
  return p
}

/** 零件載入後呼叫：有 UV 的 mesh 下載貼圖、接上材質，完成後呼叫 done（按需渲染要補畫一格） */
export function applyWear(root: THREE.Object3D, node: string | undefined, glbUrl: string, done: () => void) {
  const f = ON ? wearFile(node, glbUrl) : null
  if (!f) return
  const mats: THREE.MeshStandardMaterial[] = []
  root.traverse((o) => {
    const m = o as THREE.Mesh
    if (m.isMesh && m.geometry.getAttribute('uv')) for (const x of Array.isArray(m.material) ? m.material : [m.material]) if ((x as THREE.MeshStandardMaterial).isMeshStandardMaterial) mats.push(x as THREE.MeshStandardMaterial)
  })
  if (!mats.length) return
  load(`${import.meta.env.BASE_URL}${f.path}`).then((t) => { for (const m of mats) withWear(m, t, f.kind); done() },
    () => console.warn(`[wear] ${f.path} 載入失敗，用沒有貼圖的材質`))
}
