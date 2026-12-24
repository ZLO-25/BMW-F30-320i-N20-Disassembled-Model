import { describe, expect, it } from 'vitest'
import { existsSync, readFileSync } from 'node:fs'
import { CARS, PAINT_LIST, DEFAULT_PAINT, applyCar, carModelRef, parsePaints, pickCar } from './cars'
import { loadData } from './loadData'

const f30 = CARS[0]
const other = { ...f30, id: 'x', models: { body: 'body_x' }, parts: { 'car.root': { name: { zh: '甲', en: 'A' } } } }
const sources = new Set((JSON.parse(readFileSync('data/sources.json', 'utf8')) as { id: string }[]).map(s => s.id))

describe('車款', () => {
  it('只換列在 models 裡的模型檔，其他零件共用', () => {
    expect(carModelRef('glb:/models/body.lod.glb#body.hood', other)).toBe('glb:/models/body_x.lod.glb#body.hood')
    expect(carModelRef('glb:/models/engine.lod.glb#eng.assembly', other)).toBe('glb:/models/engine.lod.glb#eng.assembly')
    expect(carModelRef('procedural:empty', other)).toBe('procedural:empty')
  })
  it('換車不會動到原本的零件資料', () => {
    const parts = loadData('auto').parts, before = JSON.stringify(parts)
    const out = applyCar(parts, other)
    expect(out.find(p => p.id === 'car.root')!.name.zh).toBe('甲')
    expect(out).toHaveLength(parts.length)
    expect(JSON.stringify(parts)).toBe(before)
  })
  it('每台車的零件與相依關係完全一樣，引用的檔案都在', () => {
    const ids = (c: string, v: 'auto' | 'manual') => [...loadData(v, c).graph.byId.keys()].sort()
    for (const c of CARS) {
      for (const v of ['auto', 'manual'] as const) expect(ids(c.id, v)).toEqual(ids(f30.id, v))
      for (const id of Object.keys(c.parts)) expect(loadData('auto', c.id).parts.some(p => p.id === id), id).toBe(true)
      for (const file of Object.values(c.models)) for (const d of ['high', 'mid', 'low']) expect(existsSync(`public/models/${file}.${d}.glb`), `${file}.${d}`).toBe(true)
      expect(existsSync(`public/env/${c.groundShadow}`)).toBe(true)
      expect(sources.has(c.outline.source)).toBe(true)
      for (const s of Object.values(c.parts).flatMap(p => p.specs ?? [])) if (s.source) expect(sources.has(s.source), s.source).toBe(true)
    }
  })
  it('網址優先於上次的選擇，亂填就用第一台', () => {
    const last = CARS[CARS.length - 1].id
    expect(pickCar(`?car=${last.toUpperCase()}`, f30.id)).toBe(last)
    expect(pickCar('', last)).toBe(last)
    expect(pickCar('?car=zzz', 'nope')).toBe(f30.id)
  })
})

describe('車色', () => {
  it('色票不重複，來源都登記過', () => {
    expect(new Set(PAINT_LIST.map(p => p.id)).size).toBe(PAINT_LIST.length)
    expect(new Set(PAINT_LIST.map(p => p.code)).size).toBe(PAINT_LIST.length)
    for (const s of PAINT_LIST.flatMap(p => p.sources)) expect(sources.has(s), s).toBe(true)
  })
  it('舊版存的五種顏色會轉成新的；壞掉的存檔不會當掉', () => {
    expect(parsePaints(null, 'red')).toEqual({ f30: 'melbourne_red' })
    expect(parsePaints('{"f30":"jet_black"}', 'red')).toEqual({ f30: 'jet_black' })
    expect(parsePaints('{bad', null)).toEqual({})
    expect(parsePaints('{"f30":"nope"}', null)).toEqual({})
    expect(PAINT_LIST.some(p => p.id === DEFAULT_PAINT)).toBe(true)
  })
})
