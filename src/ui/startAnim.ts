import type { DataBundle } from '../core/loadData'
import { worldPosition } from '../core/partGraph'
import { ANIM_BY_ID } from '../scene/animations'
import { useAppStore } from '../store/useAppStore'

const DIST: Record<string, number> = { power_path: 1.3, engine_running: 0.95, manual_shift: 0.9 }

/** 選一個動畫（null = 關閉），鏡頭對準它的第一個零件。動畫分頁與開場選單共用 */
export function startAnim(data: DataBundle, id: string | null) {
  const s = useAppStore.getState()
  s.setAnim(id)
  const def = id ? ANIM_BY_ID.get(id) : undefined
  const first = def?.parts.map(p => data.graph.byId.get(p)).find(Boolean)
  if (!def || !first) return
  const w = worldPosition(data.graph, first.id)
  if (w) s.focusOn(w, DIST[def.id] ?? 0.75)
  // 只標示零件、不切到「零件」頁（切頁會把動畫面板藏起來）
  useAppStore.setState({ selectedId: first.id })
}
