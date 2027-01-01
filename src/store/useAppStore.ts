import { QUALITY_KEY, initialQuality, parseSaved, modeLevel, guessLevel, stepDown, levelFromUrl, type Level, type QualityMode } from '../core/quality'
import { isMobileDevice, probeGpuRenderer } from './device'
import { create } from 'zustand'
import type { Lang } from '../core/i18n'
import type { PartGraph, Variant } from '../core/partGraph'
import { loadProgress, saveProgress, recordMistake, recordProcedure, recordScore, recordScenario, mistakesFor, type Progress, type TriggeredMistake } from '../core/progress'
import {
  emptyTeardown, removedSet, checkRemove, checkInstall, applyRemove, applyInstall, undoEntry, redoEntry,
  type TeardownState, type HistoryEntry,
} from '../core/disassembly'
import { needsBoltSteps } from '../core/boltSteps'
import { DEFAULT_PAINT, parsePaints, pickCar } from '../core/cars'
import { bodyForAnim, bodyModeToSee, type BodyMode, type RevealPart } from '../core/reveal'

export type { BodyMode } from '../core/reveal'
export type DrawerTab = 'parts' | 'anim' | 'learn' | 'maint'
export type SysVis = 'show' | 'ghost' | 'hide'
/** R1：場景背景。workshop = 修車廠（水泥地、日光燈反射）；studio = 原本的深色格線 */
export type Stage = 'workshop' | 'studio'
export type SectionAxis = 'off' | 'x' | 'z'

/** 被擋住時的提示：要先拆（remove）或要先裝回（install）哪些零件 */
export interface Hint {
  kind: 'blocked_remove' | 'blocked_install' | 'fixed' | 'removed' | 'installed' | 'mistake'
  target: string
  ids: string[]
  token: number
  /** kind=mistake 時：發生了什麼後果（已依語言選好） */
  text?: string
}

/** 導覽進行中的狀態（P5） */
export interface GuideState { procId: string; step: number }
/**
 * 故障情境進行中的狀態（P6）。step：0..n-1 是問診題，n 是判斷原因。
 * firstTry[i]：第 i 題第一次就答對嗎（成績用）。
 */
export interface ScenarioState {
  id: string
  phase: 'ask' | 'remove' | 'replace' | 'install' | 'done'
  step: number
  firstTry: boolean[]
  /** 目前這一題答錯過的選項 */
  wrong: number[]
  /** 目前這一題答對了沒 */
  solved: boolean
  /** 開始時的錯誤示範紀錄筆數（結束時相減 = 這次犯了幾個錯） */
  mistakes0: number
  pct: number | null
}
/** 測驗進行中的狀態（P5） */
export interface QuizState { level: number; index: number; answers: Array<number | number[] | null>; done: boolean }

interface AppState {
  lang: Lang
  /** 變速箱變體；預設自排，上方可切換（「?」可叫出說明視窗） */
  variant: Variant | null
  variantModalOpen: boolean
  compareOpen: boolean
  /** 動畫：目前播放的動畫 id、參數 t（0–1）、檔位 */
  anim: string | null
  animT: number
  gear: string
  animPlaying: boolean
  /** R4 引擎運轉：慢動作（預設開，看得清楚活塞與氣門） */
  engineSlow: boolean
  setEngineSlow: (v: boolean) => void
  /** G2 手排換檔台：離合器 / 煞車按住中、自動離合器（預設開）、慢動作 */
  clutchHeld: boolean
  brakeHeld: boolean
  autoClutch: boolean
  shiftSlow: boolean
  setClutchHeld: (v: boolean) => void
  setBrakeHeld: (v: boolean) => void
  setAutoClutch: (v: boolean) => void
  setShiftSlow: (v: boolean) => void
  /** 鏡頭對準：改 token 讓 Scene 把鏡頭移到 target */
  focus: { target: [number, number, number]; dist: number; token: number } | null
  /** E5：「看這個零件」：Scene 依該零件的世界包圍盒算鏡頭位置 */
  focusPartReq: { id: string; token: number } | null
  focusPart: (id: string) => void
  /** UX3：開場選單是否已看過 */
  onboarded: boolean
  setOnboarded: () => void
  /** 「設定」裡再打開開場選單：清掉選取，不然選單會自己收起來 */
  openStart: () => void
  selectedId: string | null
  hoveredId: string | null
  expanded: Set<string>
  search: string
  bodyMode: BodyMode
  /** 現在的透視是不是動畫開始時自動切的（動畫停掉要切回實體）；使用者自己按車殼按鈕就變 false */
  animBodyAuto: boolean
  drawerOpen: boolean
  drawerTab: DrawerTab
  /** 「零件」分頁：選到零件後仍要看清單（搜尋中、按了「全部零件」） */
  partsList: boolean
  setPartsList: (open: boolean) => void
  /** 3D 畫面右上角「已拆 n 件」清單是否展開 */
  trayOpen: boolean
  setTrayOpen: (open: boolean) => void
  drawerHeight: number
  cameraResetToken: number
  aboutOpen: boolean

  teardown: TeardownState
  removedIds: Set<string>
  history: HistoryEntry[]
  future: HistoryEntry[]
  hint: Hint | null

  explode: number
  sectionAxis: SectionAxis
  sectionPos: number
  sysVis: Record<string, SysVis>
  toolsOpen: boolean
  stage: Stage
  /** 車款（data/cars.json 的 id） */
  car: string
  setCar: (id: string) => void
  /** 每台車各記一個車色；paint 是目前這台的 */
  paints: Record<string, string>
  paint: string
  setPaint: (id: string) => void

  // ── E2 畫質 ──
  qualityMode: QualityMode
  /** 目前實際生效的級別（L0–L5，見 core/quality.ts） */
  qualityLevel: Level
  /** 網址（?quality= / ?level=）強制指定時為 true：不自動降級 */
  qualityLocked: boolean
  /** 是手機 / 平板（裝置偵測，載入時決定一次） */
  mobile: boolean
  /** 自動降級時 +1，HintToast 看到就顯示一句說明 */
  qualityNotice: number
  /** 後處理（AO）現在有沒有掛：透視模式的透明度補償要跟著切（見 PartNode ghostTuning） */
  postfx: boolean

  // ── P5 ──
  progress: Progress
  /** 手上拿著的工具（InfoCard 可以勾），拆零件時用來判斷有沒有「沒用對工具」的錯誤示範 */
  toolsInHand: Set<string>
  /** 正要拆某零件但會犯錯：先問使用者「照正確方式」還是「故意做錯看後果」 */
  pendingMistake: { id: string; mistakes: TriggeredMistake[] } | null
  guide: GuideState | null
  quiz: QuizState | null
  /** 學習分頁裡目前展開的等級 */
  /** 學習頁展開的等級；null = 還沒點過，展開建議的那一級；0 = 全部收合 */
  learnLevel: number | null
  scenario: ScenarioState | null

  setQualityMode: (m: QualityMode) => void
  /** 自動降級一級；回傳有沒有降成功 */
  degradeQuality: () => boolean
  setPostfx: (on: boolean) => void
  setLang: (l: Lang) => void
  setVariant: (v: Variant) => void
  setVariantModalOpen: (o: boolean) => void
  setCompareOpen: (o: boolean) => void
  setAnim: (id: string | null) => void
  setAnimT: (t: number) => void
  setGear: (g: string) => void
  setAnimPlaying: (p: boolean) => void
  focusOn: (target: [number, number, number], dist?: number) => void
  select: (id: string | null) => void
  hover: (id: string | null) => void
  toggleExpanded: (id: string) => void
  expandMany: (ids: Iterable<string>) => void
  setSearch: (q: string) => void
  setBodyMode: (m: BodyMode) => void
  setDrawer: (open: boolean, tab?: DrawerTab) => void
  setDrawerHeight: (px: number) => void
  resetCamera: () => void
  /** 還原畫面：鏡頭、車殼、爆炸圖、剖面、系統顯示一次回到預設；已拆的零件不動 */
  resetView: () => void
  /** 帶使用者去看某個零件之前呼叫：被車殼蓋住就切透視（規則在 core/reveal.ts） */
  revealPart: (p: RevealPart) => void
  setAboutOpen: (o: boolean) => void

  /** 試著拆下；被擋住時設定 hint 並回傳 false */
  tryRemove: (g: PartGraph, id: string, opts?: { skipMistakes?: boolean; skipBolts?: boolean; lang?: Lang }) => boolean
  tryInstall: (g: PartGraph, root: string, opts?: { skipBolts?: boolean }) => boolean
  /** R5 螺栓級拆裝：開啟時拆裝有工具或螺絲資料的零件，要先一步一步做完 */
  boltMode: boolean
  setBoltMode: (v: boolean) => void
  pendingBolt: { id: string; action: 'remove' | 'install' } | null
  cancelBolt: () => void
  finishBolt: (g: PartGraph) => void
  installAll: (g: PartGraph) => void
  undo: () => void
  redo: () => void
  clearHint: () => void

  setExplode: (v: number) => void
  setSection: (axis: SectionAxis, pos?: number) => void
  setSysVis: (sub: string, v: SysVis) => void
  isolate: (sub: string | null, all: string[]) => void
  setToolsOpen: (o: boolean) => void
  setStage: (s: Stage) => void

  // ── P5 ──
  setProgress: (p: Progress) => void
  toggleTool: (id: string) => void
  /** 錯誤示範對話框：故意做錯 → 記一筆、顯示後果、真的拆下 */
  confirmMistake: (g: PartGraph, lang: Lang) => void
  cancelMistake: () => void
  startGuide: (procId: string) => void
  setGuideStep: (step: number) => void
  finishGuide: (procId: string) => void
  exitGuide: () => void
  startQuiz: (level: number, n: number) => void
  answerQuiz: (answer: number | number[]) => void
  nextQuiz: (total: number) => void
  finishQuiz: (pct: number) => void
  exitQuiz: () => void
  setLearnLevel: (l: number) => void
  // ── P6 ──
  startScenario: (id: string) => void
  patchScenario: (patch: Partial<ScenarioState>) => void
  finishScenario: (pct: number) => void
  exitScenario: () => void
}

const safeGet = (k: string): string | null => { try { return localStorage.getItem(k) } catch { return null } }
const safeSet = (k: string, v: string) => { try { localStorage.setItem(k, v) } catch { /* 無痕模式等情況，忽略 */ } }

// E2：載入時決定一次畫質起點（網址 > 儲存值 > 猜）
const DEVICE_MOBILE = isMobileDevice()
const GPU_RENDERER = DEVICE_MOBILE ? null : probeGpuRenderer()
const QUALITY_INIT = initialQuality({
  mobile: DEVICE_MOBILE, cores: navigator.hardwareConcurrency ?? 4,
  gpuRenderer: GPU_RENDERER,
  saved: parseSaved(safeGet(QUALITY_KEY)), search: location.search,
})
const saveQuality = (mode: QualityMode, level: Level) => safeSet(QUALITY_KEY, JSON.stringify({ mode, level }))

const CAR_INIT = pickCar(location.search, safeGet('n20.car.v1'))
const PAINTS_INIT = parsePaints(safeGet('n20.paint.v2'), safeGet('n20.paint.v1'))

let hintToken = 0
const mkHint = (kind: Hint['kind'], target: string, ids: string[] = []): Hint => ({ kind, target, ids, token: ++hintToken })

/** 換 / 停動畫時要一起改的欄位（車殼透視照 bodyForAnim 自動切換、放開離合器與煞車） */
function animPatch(s: AppState, anim: string | null): Partial<AppState> {
  const body = bodyForAnim({ anim: s.anim, bodyMode: s.bodyMode, auto: s.animBodyAuto }, anim)
  return { anim, animT: 0, animPlaying: false, clutchHeld: false, brakeHeld: false, bodyMode: body.bodyMode, animBodyAuto: body.auto }
}

export const useAppStore = create<AppState>((set, get) => ({
  lang: (safeGet('n20.lang') as Lang) || 'zh',
  variant: (safeGet('n20.variant') as Variant) || 'auto',
  variantModalOpen: false,
  compareOpen: false,
  anim: null,
  animT: 0,
  gear: '1',
  animPlaying: false,
  engineSlow: true,
  setEngineSlow: (engineSlow) => set({ engineSlow }),
  clutchHeld: false,
  brakeHeld: false,
  autoClutch: true,
  shiftSlow: false,
  setClutchHeld: (clutchHeld) => set({ clutchHeld }),
  setBrakeHeld: (brakeHeld) => set({ brakeHeld }),
  setAutoClutch: (autoClutch) => set({ autoClutch }),
  setShiftSlow: (shiftSlow) => set({ shiftSlow }),
  focus: null,
  focusPartReq: null,
  onboarded: safeGet('n20.start.v1') === '1',
  selectedId: null,
  hoveredId: null,
  expanded: new Set<string>(['car.root', 'eng.assembly', 'eng.head.cylinder_head']),
  search: '',
  bodyMode: 'solid',
  animBodyAuto: false,
  drawerOpen: true,
  drawerTab: 'parts',
  partsList: false,
  trayOpen: false,
  drawerHeight: Number(safeGet('n20.drawerH')) || 0,
  cameraResetToken: 0,
  aboutOpen: false,

  teardown: emptyTeardown(),
  removedIds: new Set(),
  history: [],
  future: [],
  hint: null,

  explode: 0,
  sectionAxis: 'off',
  sectionPos: 0,
  sysVis: {},
  toolsOpen: false,
  stage: safeGet('n20.stage.v1') === 'studio' ? 'studio' : 'workshop',
  car: CAR_INIT,
  paints: PAINTS_INIT,
  paint: PAINTS_INIT[CAR_INIT] ?? DEFAULT_PAINT,
  qualityMode: QUALITY_INIT.mode,
  qualityLevel: QUALITY_INIT.level,
  qualityLocked: levelFromUrl(location.search) !== null,
  mobile: DEVICE_MOBILE,
  qualityNotice: 0,
  postfx: false,

  progress: loadProgress(),
  toolsInHand: new Set(),
  pendingMistake: null,
  guide: null,
  quiz: null,
  learnLevel: null,
  scenario: null,

  setQualityMode: (mode) => {
    const mobile = get().mobile
    const level = modeLevel(mode, mobile, guessLevel(mobile, navigator.hardwareConcurrency ?? 4, GPU_RENDERER))
    saveQuality(mode, level)
    set({ qualityMode: mode, qualityLevel: level, qualityLocked: false })
  },
  degradeQuality: () => {
    const s = get()
    if (s.qualityMode !== 'auto' || s.qualityLocked) return false
    const next = stepDown(s.qualityLevel)
    if (next === null) return false
    saveQuality('auto', next)
    set({ qualityLevel: next, qualityNotice: s.qualityNotice + 1 })
    return true
  },
  setPostfx: (postfx) => set({ postfx }),
  setLang: (lang) => { safeSet('n20.lang', lang); set({ lang }) },
  /** 換變速箱 = 換一個世界：托盤、歷史、選取全部歸零 */
  setVariant: (variant) => {
    safeSet('n20.variant', variant)
    const s0 = get()
    const body = bodyForAnim({ anim: s0.anim, bodyMode: s0.bodyMode, auto: s0.animBodyAuto }, null)
    set({ variant, bodyMode: body.bodyMode, animBodyAuto: body.auto, trayOpen: false, variantModalOpen: false, teardown: emptyTeardown(), removedIds: new Set(), history: [], future: [], hint: null, selectedId: null, anim: null, animT: 0, gear: '1', clutchHeld: false, brakeHeld: false, guide: null, scenario: null })
  },
  setVariantModalOpen: (variantModalOpen) => set({ variantModalOpen }),
  setCompareOpen: (compareOpen) => set({ compareOpen }),
  setAnim: (anim) => set((s) => animPatch(s, anim)),
  setAnimT: (animT) => set({ animT }),
  setGear: (gear) => set({ gear }),
  setAnimPlaying: (animPlaying) => set({ animPlaying }),
  focusPart: (id) => set((s) => ({ focusPartReq: { id, token: (s.focusPartReq?.token ?? 0) + 1 } })),
  setOnboarded: () => { safeSet('n20.start.v1', '1'); set({ onboarded: true }) },
  openStart: () => set({ onboarded: false, selectedId: null, toolsOpen: false }),
  focusOn: (target, dist = 1.2) => set((s) => ({ focus: { target, dist, token: (s.focus?.token ?? 0) + 1 } })),
  select: (id) => set((s) => {
    // 選到零件時，手機抽屜切到「零件」頁。導覽 / 小考 / 情境正開著時不換頁，不然做到一半的內容會不見
    const next: Partial<AppState> = { selectedId: id }
    // 動畫播放中點零件也不換頁：換頁會停掉動畫（離開「動畫」分頁 = 停止）
    const busy = (s.drawerTab === 'learn' && (s.guide || s.quiz || s.scenario)) || (s.drawerTab === 'anim' && s.anim !== null)
    if (id) next.partsList = false
    if (id && !busy) { next.drawerTab = 'parts'; next.drawerOpen = true }
    return next
  }),
  hover: (id) => set({ hoveredId: id }),
  toggleExpanded: (id) => set((s) => {
    const e = new Set(s.expanded)
    if (e.has(id)) e.delete(id); else e.add(id)
    return { expanded: e }
  }),
  expandMany: (ids) => set((s) => {
    const e = new Set(s.expanded)
    let changed = false
    for (const id of ids) if (!e.has(id)) { e.add(id); changed = true }
    return changed ? { expanded: e } : {}
  }),
  setSearch: (search) => set({ search }),
  setBodyMode: (bodyMode) => set({ bodyMode, animBodyAuto: false }),
  // 離開「動畫」分頁 = 停掉動畫（ZL 2027-01-01），車殼跟平常停動畫一樣恢復
  setDrawer: (open, tab) => set((s) => {
    const drawerTab = tab ?? s.drawerTab
    const leaving = s.drawerTab === 'anim' && drawerTab !== 'anim' && s.anim !== null
    return { drawerOpen: open, drawerTab, ...(leaving ? animPatch(s, null) : {}) }
  }),
  setDrawerHeight: (px) => { safeSet('n20.drawerH', String(Math.round(px))); set({ drawerHeight: px }) },
  resetCamera: () => set((s) => ({ cameraResetToken: s.cameraResetToken + 1 })),
  // 「還原」= 全部回預設，播到一半的動畫也停掉（不然引擎外殼一直是半透明的）
  resetView: () => set((s) => ({
    cameraResetToken: s.cameraResetToken + 1, bodyMode: 'solid', animBodyAuto: false, explode: 0, sectionAxis: 'off', sysVis: {},
    anim: null, animT: 0, animPlaying: false, clutchHeld: false, brakeHeld: false,
  })),
  revealPart: (p) => { const bodyMode = bodyModeToSee(p, get().bodyMode); if (bodyMode !== get().bodyMode) set({ bodyMode }) },
  setAboutOpen: (aboutOpen) => set({ aboutOpen }),

  tryRemove: (g, id, opts) => {
    const s = get()
    const r = checkRemove(g, s.teardown, id)
    if (!r.ok) {
      if (r.reason === 'blocked') set({ hint: mkHint('blocked_remove', id, r.blockers) })
      else if (r.reason === 'fixed') set({ hint: mkHint('fixed', id) })
      return false
    }
    // 錯誤示範：規則上拆得下來，但沒用對工具或少做一件事 → 先攔下來問
    if (!opts?.skipMistakes) {
      const part = g.byId.get(id)
      const ms = part ? mistakesFor(part, s.removedIds, s.toolsInHand) : []
      if (ms.length) { set({ pendingMistake: { id, mistakes: ms } }); return false }
    }
    // R5：螺栓級模式 → 先跳出步驟，做完才真的拆（導覽、故意做錯不跳）
    if (s.boltMode && !opts?.skipBolts && !opts?.skipMistakes) {
      const part = g.byId.get(id)
      if (part && needsBoltSteps(part)) { set({ pendingBolt: { id, action: 'remove' } }); return false }
    }
    const teardown = applyRemove(s.teardown, r.unit)
    set({
      teardown, removedIds: removedSet(teardown),
      history: [...s.history, { kind: 'remove', unit: r.unit }], future: [],
      hint: mkHint('removed', id, r.unit.members),
      selectedId: s.selectedId && r.unit.members.includes(s.selectedId) ? id : s.selectedId,
    })
    return true
  },

  tryInstall: (g, root, opts) => {
    const s = get()
    const r = checkInstall(g, s.teardown, root)
    if (!r.ok) {
      if (r.reason === 'blocked') set({ hint: mkHint('blocked_install', root, r.blockers) })
      return false
    }
    if (s.boltMode && !opts?.skipBolts) {
      const part = g.byId.get(root)
      if (part && needsBoltSteps(part)) { set({ pendingBolt: { id: root, action: 'install' } }); return false }
    }
    const res = applyInstall(s.teardown, root)!
    set({
      teardown: res.state, removedIds: removedSet(res.state),
      history: [...s.history, { kind: 'install', unit: res.unit, index: res.index }], future: [],
      hint: mkHint('installed', root, res.unit.members),
    })
    return true
  },

  /** 照反順序全部裝回（每一步都走規則檢查，所以一定合法） */
  installAll: (g) => {
    for (let guard = 0; guard < 500; guard++) {
      const units = get().teardown.units
      if (!units.length) break
      if (!get().tryInstall(g, units[units.length - 1].root, { skipBolts: true })) break
    }
    set({ hint: null })
  },

  undo: () => set((s) => {
    const h = s.history[s.history.length - 1]
    if (!h) return {}
    const teardown = undoEntry(s.teardown, h)
    return { teardown, removedIds: removedSet(teardown), history: s.history.slice(0, -1), future: [...s.future, h], hint: null }
  }),
  redo: () => set((s) => {
    const h = s.future[s.future.length - 1]
    if (!h) return {}
    const teardown = redoEntry(s.teardown, h)
    return { teardown, removedIds: removedSet(teardown), history: [...s.history, h], future: s.future.slice(0, -1), hint: null }
  }),
  clearHint: () => set({ hint: null }),

  setExplode: (explode) => set({ explode }),
  setSection: (sectionAxis, pos) => set((s) => ({ sectionAxis, sectionPos: pos ?? s.sectionPos })),
  setSysVis: (sub, v) => set((s) => ({ sysVis: { ...s.sysVis, [sub]: v } })),
  isolate: (sub, all) => set(() => {
    if (!sub) return { sysVis: {} }
    const sysVis: Record<string, SysVis> = {}
    for (const a of all) sysVis[a] = a === sub ? 'show' : 'ghost'
    return { sysVis }
  }),
  setToolsOpen: (toolsOpen) => set({ toolsOpen }),
  setPartsList: (partsList) => set({ partsList }),
  setTrayOpen: (trayOpen) => set({ trayOpen }),
  setStage: (stage) => { safeSet('n20.stage.v1', stage); set({ stage }) },
  setCar: (car) => { safeSet('n20.car.v1', car); set(s => ({ car, paint: s.paints[car] ?? DEFAULT_PAINT })) },
  setPaint: (paint) => set(s => {
    const paints = { ...s.paints, [s.car]: paint }
    safeSet('n20.paint.v2', JSON.stringify(paints))
    return { paints, paint }
  }),

  // ── P5 ──
  setProgress: (progress) => { saveProgress(progress); set({ progress }) },
  toggleTool: (id) => set((s) => { const t = new Set(s.toolsInHand); if (t.has(id)) t.delete(id); else t.add(id); return { toolsInHand: t } }),
  confirmMistake: (g, lang) => {
    const s = get()
    const pm = s.pendingMistake
    if (!pm) return
    let progress = s.progress
    for (const m of pm.mistakes) progress = recordMistake(progress, { partId: pm.id, trigger: m.trigger, severity: m.severity })
    saveProgress(progress)
    set({ pendingMistake: null, progress })
    if (get().tryRemove(g, pm.id, { skipMistakes: true })) {
      // 最嚴重的那一條後果放在提示列（紅色、停留久一點）
      const worst = [...pm.mistakes].sort((a, b) => rank(b.severity) - rank(a.severity))[0]
      set({ hint: { ...mkHint('mistake', pm.id), text: worst.consequence[lang] } })
    }
  },
  cancelMistake: () => set({ pendingMistake: null }),
  boltMode: safeGet('n20.boltMode.v1') === '1',
  setBoltMode: (boltMode) => { safeSet('n20.boltMode.v1', boltMode ? '1' : '0'); set({ boltMode }) },
  pendingBolt: null,
  cancelBolt: () => set({ pendingBolt: null }),
  finishBolt: (g) => {
    const pb = get().pendingBolt
    if (!pb) return
    set({ pendingBolt: null })
    if (pb.action === 'remove') get().tryRemove(g, pb.id, { skipMistakes: true, skipBolts: true })
    else get().tryInstall(g, pb.id, { skipBolts: true })
  },
  startGuide: (procId) => set({ guide: { procId, step: 0 }, quiz: null, scenario: null, drawerOpen: true, drawerTab: 'learn' }),
  setGuideStep: (step) => set((s) => (s.guide ? { guide: { ...s.guide, step } } : {})),
  finishGuide: (procId) => { const p = recordProcedure(get().progress, procId); saveProgress(p); set({ progress: p, guide: null }) },
  exitGuide: () => set({ guide: null }),
  startQuiz: (level, n) => set({ quiz: { level, index: 0, answers: Array(n).fill(null), done: false }, guide: null, scenario: null, drawerOpen: true, drawerTab: 'learn' }),
  answerQuiz: (answer) => set((s) => { if (!s.quiz) return {}; const answers = [...s.quiz.answers]; answers[s.quiz.index] = answer; return { quiz: { ...s.quiz, answers } } }),
  nextQuiz: (total) => set((s) => (s.quiz ? { quiz: { ...s.quiz, index: Math.min(total, s.quiz.index + 1) } } : {})),
  finishQuiz: (pct) => { const s = get(); if (!s.quiz) return; const p = recordScore(s.progress, s.quiz.level, pct); saveProgress(p); set({ progress: p, quiz: { ...s.quiz, done: true } }) },
  exitQuiz: () => set({ quiz: null }),
  setLearnLevel: (learnLevel) => set({ learnLevel }),

  // ── P6 ──
  startScenario: (id) => set((s) => ({
    scenario: { id, phase: 'ask', step: 0, firstTry: [], wrong: [], solved: false, mistakes0: s.progress.mistakes.length, pct: null },
    guide: null, quiz: null, drawerOpen: true, drawerTab: 'learn', bodyMode: 'xray', animBodyAuto: false,
  })),
  patchScenario: (patch) => set((s) => (s.scenario ? { scenario: { ...s.scenario, ...patch } } : {})),
  finishScenario: (pct) => {
    const s = get()
    if (!s.scenario) return
    const p = recordScenario(s.progress, s.scenario.id, pct)
    saveProgress(p)
    set({ progress: p, scenario: { ...s.scenario, phase: 'done', pct } })
  },
  exitScenario: () => set({ scenario: null }),
}))

const rank = (sv: 'info' | 'warning' | 'critical') => (sv === 'critical' ? 2 : sv === 'warning' ? 1 : 0)
