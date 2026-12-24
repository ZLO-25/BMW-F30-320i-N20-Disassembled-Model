/** 測試用：在 Node 裡解開壓縮過的 GLB（meshopt），拿到真的網格。App 本身用 ModelResolver 載入，不會 import 這個檔案。 */
import { readFileSync } from 'node:fs'
import * as THREE from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js'

/** 節點名稱（GLB 裡的原名，例如 eng.assembly）→ 物件 */
export async function loadGlbNodes(file: string): Promise<Map<string, THREE.Object3D>> {
  const buf = readFileSync(file)
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder)
  const gltf = await loader.parseAsync(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength) as ArrayBuffer, '')
  const json = gltf.parser.json as { nodes: { name?: string }[] }
  const out = new Map<string, THREE.Object3D>()
  gltf.scene.traverse((o) => {
    const i = gltf.parser.associations.get(o)?.nodes
    const name = i === undefined ? undefined : json.nodes[i].name
    if (name && !out.has(name)) out.set(name, o)
  })
  return out
}
