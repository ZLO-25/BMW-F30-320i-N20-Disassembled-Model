/**
 * 選到的零件被「別的零件」擋住時，用橘色透出來（例：火星塞埋在飾蓋、考爾、氣門室蓋底下）。
 *
 *   鏡頭 ─► 飾蓋 ─► 考爾 ─► 火星塞
 *                            └─ 只畫「前面有東西擋住」的像素（GreaterDepth），沒被擋住的地方不動
 *
 * 做法：把選到零件的 mesh 用同一份幾何再畫一次。放在獨立的群組，不掛到零件底下，
 * 不然 applyVisibility / applyHighlight / disposeObject 會改到它。幾何是借用的，這裡不能 dispose。
 * 車身件不畫（整片車殼都是橘色反而看不清楚）；播動畫時不畫（選取只是用來對鏡頭）。
 */
import { useContext, useEffect, useRef } from 'react'
import * as THREE from 'three'
import { useFrame } from '@react-three/fiber'
import { useAppStore } from '../store/useAppStore'
import type { PartGraph } from '../core/partGraph'
import { PartRegistryCtx } from './PartNode'
import { redraw } from './redraw'

const MATERIAL = new THREE.MeshBasicMaterial({
  color: '#ffa726', transparent: true, opacity: 0.4, depthWrite: false, depthFunc: THREE.GreaterDepth, fog: false,
})

const shown = (o: THREE.Object3D | null): boolean => { for (let n = o; n; n = n.parent) if (!n.visible) return false; return true }

export function SelectedThrough({ graph }: { graph: PartGraph }) {
  const registry = useContext(PartRegistryCtx)
  const id = useAppStore(s => {
    const p = s.selectedId && s.anim === null ? graph.byId.get(s.selectedId) : undefined
    return p && p.system !== 'body' ? p.id : null
  })
  const group = useRef<THREE.Group>(null)
  const built = useRef<{ src: THREE.Object3D | undefined; pairs: [THREE.Mesh, THREE.Mesh][] }>({ src: undefined, pairs: [] })
  useEffect(() => { redraw() }, [id])

  useFrame(() => {
    const g = group.current
    if (!g) return
    const src = id ? registry.get(id) : undefined
    if (src !== built.current.src) {   // 換零件、換畫質（模型重建）時重新配對
      g.clear()
      const pairs: [THREE.Mesh, THREE.Mesh][] = []
      src?.traverse(o => {
        const m = o as THREE.Mesh
        if (!m.isMesh || (m as THREE.InstancedMesh).isInstancedMesh) return
        const copy = new THREE.Mesh(m.geometry, MATERIAL)
        copy.matrixAutoUpdate = false
        copy.renderOrder = 10
        copy.raycast = () => {}
        g.add(copy); pairs.push([m, copy])
      })
      built.current = { src, pairs }
    }
    for (const [m, copy] of built.current.pairs) {
      copy.visible = shown(m)
      if (!copy.visible) continue
      m.updateWorldMatrix(true, false)
      copy.matrix.copy(m.matrixWorld)
      copy.matrixWorldNeedsUpdate = true
    }
  })
  return <group ref={group} name="selected_through" />
}
