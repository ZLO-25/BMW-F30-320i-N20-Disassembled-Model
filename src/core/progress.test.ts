import { describe, it, expect } from 'vitest'
import { LevelFile, QuizFile, PartFile, type Part } from './schema'
import { emptyProgress, suggestedLevel, recordScore, scorePct, isCorrect, mistakesFor, recordMistake } from './progress'
import levelsJson from '../../data/levels.json'
import quizJson from '../../data/quizzes/samples.json'
import engineJson from '../../data/parts/engine.json'

const levels = LevelFile.parse(levelsJson)
const quizzes = QuizFile.parse(quizJson)

describe('學習路徑的建議順序', () => {
  it('一開始建議 Lv1', () => {
    expect(suggestedLevel(levels, emptyProgress())).toBe(1)
  })
  it('Lv1 考 80% 之後建議 Lv2，79% 還是建議 Lv1', () => {
    expect(suggestedLevel(levels, recordScore(emptyProgress(), 1, 79))).toBe(1)
    expect(suggestedLevel(levels, recordScore(emptyProgress(), 1, 80))).toBe(2)
  })
  it('跳著做也可以：先通過 Lv3，建議仍是最前面還沒通過的那一級', () => {
    expect(suggestedLevel(levels, recordScore(emptyProgress(), 3, 100))).toBe(1)
  })
  it('全部通過就沒有建議', () => {
    expect(suggestedLevel(levels, levels.reduce((p, l) => recordScore(p, l.id, 100), emptyProgress()))).toBe(null)
  })
  it('成績只往上記', () => {
    const p = recordScore(recordScore(emptyProgress(), 1, 100), 1, 50)
    expect(p.levelBest[1]).toBe(100)
  })
})

describe('測驗計分', () => {
  const lv1 = quizzes.filter(q => q.level === 1)
  it('每一級都有 3–5 題示範題', () => {
    for (const l of levels) { const n = quizzes.filter(q => q.level === l.id).length; expect(n).toBeGreaterThanOrEqual(3); expect(n).toBeLessThanOrEqual(5) }
  })
  it('全對 100、全錯 0、沒答算錯', () => {
    expect(scorePct(lv1, lv1.map(q => q.answer))).toBe(100)
    expect(scorePct(lv1, lv1.map(() => 99))).toBe(0)
    expect(scorePct(lv1, lv1.map(() => null))).toBe(0)
  })
  it('order 題順序錯一個就算錯', () => {
    const q = quizzes.find(q => q.type === 'order')!
    const right = q.answer as number[]
    expect(isCorrect(q, right)).toBe(true)
    expect(isCorrect(q, [...right].reverse())).toBe(false)
  })
})

describe('錯誤示範', () => {
  const parts = PartFile.parse(engineJson)
  const cam = parts.find(p => p.id === 'eng.head.camshaft_intake') as Part
  it('沒拿正時鎖就拆凸輪軸 → 觸發 critical', () => {
    const m = mistakesFor(cam, new Set(), new Set())
    expect(m).toHaveLength(1)
    expect(m[0].severity).toBe('critical')
    expect(m[0].toolId).toBe('tool.n20_timing_lock')
  })
  it('拿了正時鎖就不觸發', () => {
    expect(mistakesFor(cam, new Set(), new Set(['tool.n20_timing_lock']))).toEqual([])
  })
  it('remove_before：該先拆的還裝著才觸發', () => {
    const fake = { ...cam, removal: { ...cam.removal, mistakes: [{ trigger: 'remove_before:elec.battery', severity: 'critical' as const, consequence: { zh: 'x', en: 'x' } }] } }
    expect(mistakesFor(fake, new Set(), new Set())).toHaveLength(1)
    expect(mistakesFor(fake, new Set(['elec.battery']), new Set())).toHaveLength(0)
  })
  it('紀錄最多留 50 筆', () => {
    let p = emptyProgress()
    for (let i = 0; i < 60; i++) p = recordMistake(p, { partId: 'x', trigger: 't', severity: 'info' }, i)
    expect(p.mistakes).toHaveLength(50)
    expect(p.mistakes[0].at).toBe(10)
  })
})
