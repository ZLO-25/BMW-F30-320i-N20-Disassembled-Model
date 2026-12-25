/**
 * 「帶使用者去看某個零件」時，車殼該切成什麼模式（純邏輯，有測試）。
 *
 *   車殼實體 ─┬─ 零件在車外看得到（車殼、引擎蓋、保桿、輪子…）─► 不變
 *             └─ 零件被車殼蓋住 ───────────────────────────► 透視
 *   車殼隱藏 ─── 零件本身屬於車殼（隱藏時看不到）─────────► 透視
 */
export type BodyMode = 'solid' | 'xray' | 'hidden'

export interface RevealPart { id: string; system: string; subsystem: string }

/** 屬於車身、從車外直接看得到的零件；其餘車身件（冷氣濾網、底護板、內部鈑金…）都被外皮蓋住 */
const OUTSIDE_BODY = new Set([
  'body.shell', 'body.hood', 'body.front_bumper', 'body.rear_bumper', 'body.trunk_lid', 'body.wipers',
])

export const coveredByBody = (p: RevealPart): boolean =>
  p.system === 'body' ? !OUTSIDE_BODY.has(p.id) : p.subsystem !== 'wheels' && p.subsystem !== 'root'

export function bodyModeToSee(p: RevealPart, current: BodyMode): BodyMode {
  if (current === 'solid' && coveredByBody(p)) return 'xray'
  if (current === 'hidden' && p.system === 'body') return 'xray'
  return current
}
