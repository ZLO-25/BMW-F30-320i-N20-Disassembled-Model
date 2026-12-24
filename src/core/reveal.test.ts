import { describe, expect, it } from 'vitest'
import { bodyModeToSee, coveredByBody } from './reveal'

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
