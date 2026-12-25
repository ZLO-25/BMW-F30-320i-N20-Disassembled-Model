import { describe, expect, it } from 'vitest'
import { bodyForAnim, bodyModeToSee, coveredByBody } from './reveal'

const p = (id: string, system: string, subsystem: string) => ({ id, system, subsystem })
const plug = p('eng.ignition.spark_plug_set', 'engine', 'ignition')
const hood = p('body.hood', 'body', 'body')
const wheel = p('chs.wheel_fl', 'chassis', 'wheels')
const cabinFilter = p('body.cabin_filter', 'body', 'body')

describe('帶去看零件時的車殼模式', () => {
  it('被車殼蓋住的零件：實體 → 透視', () => {
    expect(bodyModeToSee(plug, 'solid')).toBe('xray')
    expect(bodyModeToSee(cabinFilter, 'solid')).toBe('xray')
  })
  it('車外看得到的零件：維持實體', () => {
    for (const x of [hood, wheel]) { expect(coveredByBody(x)).toBe(false); expect(bodyModeToSee(x, 'solid')).toBe('solid') }
  })
  it('使用者已經選透視或隱藏時不亂動；只有車身件在隱藏時才切回透視', () => {
    expect(bodyModeToSee(plug, 'xray')).toBe('xray')
    expect(bodyModeToSee(plug, 'hidden')).toBe('hidden')
    expect(bodyModeToSee(hood, 'hidden')).toBe('xray')
  })
})

describe('播動畫時車殼聽按鈕（bodyForAnim）', () => {
  const idle = { anim: null, auto: false }
  it('實體時開始播 → 透視，並記住是動畫切的', () => {
    expect(bodyForAnim({ ...idle, bodyMode: 'solid' }, 'engine_running')).toEqual({ bodyMode: 'xray', auto: true })
  })
  it('原本就透視或隱藏 → 不動，停掉時也不動', () => {
    expect(bodyForAnim({ ...idle, bodyMode: 'xray' }, 'engine_running')).toEqual({ bodyMode: 'xray', auto: false })
    expect(bodyForAnim({ ...idle, bodyMode: 'hidden' }, 'engine_running')).toEqual({ bodyMode: 'hidden', auto: false })
    expect(bodyForAnim({ anim: 'engine_running', bodyMode: 'xray', auto: false }, null)).toEqual({ bodyMode: 'xray', auto: false })
  })
  it('停掉動畫 → 回到實體', () => {
    expect(bodyForAnim({ anim: 'engine_running', bodyMode: 'xray', auto: true }, null)).toEqual({ bodyMode: 'solid', auto: false })
  })
  it('換另一個動畫 → 還記得是動畫切的', () => {
    expect(bodyForAnim({ anim: 'engine_running', bodyMode: 'xray', auto: true }, 'manual_shift')).toEqual({ bodyMode: 'xray', auto: true })
  })
  it('播動畫中使用者按了實體，之後換另一個動畫 → 當成重新開始，再切一次透視', () => {
    // 使用者按「實體」後 store 把 auto 設 false；再換一個動畫時，實體 → 透視是新的一次自動切換
    expect(bodyForAnim({ anim: 'engine_running', bodyMode: 'solid', auto: false }, 'manual_shift')).toEqual({ bodyMode: 'xray', auto: true })
  })
})
