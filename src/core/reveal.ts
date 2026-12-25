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

/**
 * 播動畫時車殼怎麼辦（純邏輯，有測試）。
 *
 * 以前：播任何動畫，車皮就「偷偷」變半透明，按鈕卻還亮著「實體」，按了也沒用（車皮跟著動畫走，不跟按鈕走）；
 * 動畫在別的分頁也還在播，所以使用者看起來就是「選回實體，車殼還是透明」。
 * 現在：車皮只聽按鈕。開始播動畫時如果是實體，就把按鈕切到透視（`auto` 記住是動畫切的）；
 * 使用者自己按了按鈕就不再管（auto = false）；動畫停掉時，如果還是動畫切的那個透視，就切回實體。
 *
 *   實體 ──開始播動畫──► 透視（auto）──停掉動畫──► 實體
 *                          │
 *                          └─使用者按「實體」──► 實體（auto 取消，動畫照播，車殼不再透明）
 */
export interface AnimBody { bodyMode: BodyMode; auto: boolean }

export function bodyForAnim(prev: { anim: string | null } & AnimBody, nextAnim: string | null): AnimBody {
  if (nextAnim !== null) {
    if (prev.bodyMode === 'solid') return { bodyMode: 'xray', auto: true }
    return { bodyMode: prev.bodyMode, auto: prev.anim !== null && prev.auto }
  }
  if (prev.auto && prev.bodyMode === 'xray') return { bodyMode: 'solid', auto: false }
  return { bodyMode: prev.bodyMode, auto: false }
}
