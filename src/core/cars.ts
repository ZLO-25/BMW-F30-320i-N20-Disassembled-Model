/**
 * 車款與車色（純邏輯）。機械零件兩台車共用同一份 data/parts，車款只換外觀模型檔與少數說明。
 *
 *   data/parts（F30 為底）─► applyCar(parts, car) ─► 換模型檔名、蓋掉名稱／說明／規格 ─► buildGraph
 *
 * 新增一台車：做好 public/models/body_<id>.*.glb，再加一筆 data/cars.json，不用改程式。
 */
import carsJson from '../../data/cars.json'
import paintsJson from '../../data/paints.json'
import { CarFile, PaintFile, type Car, type Paint, type Part } from './schema'

export const CARS: Car[] = CarFile.parse(carsJson)
export const PAINT_LIST: Paint[] = PaintFile.parse(paintsJson)
export const DEFAULT_PAINT = PAINT_LIST[0].id

export const carById = (id: string): Car => CARS.find(c => c.id === id) ?? CARS[0]
export const paintById = (id: string): Paint => PAINT_LIST.find(p => p.id === id) ?? PAINT_LIST[0]

/** 舊版（五個顏色）存在瀏覽器裡的名稱 */
const OLD_PAINTS: Record<string, string> = { zl_white: 'alpine_white', blue: 'estoril_blue', black: 'black_sapphire', silver: 'glacier_silver', red: 'melbourne_red' }
const known = (id: unknown): id is string => typeof id === 'string' && PAINT_LIST.some(p => p.id === id)

/** 讀存檔：每台車各記一個顏色。壞掉或沒有就用預設；old 是舊版單一顏色的值 */
export function parsePaints(raw: string | null, old: string | null): Record<string, string> {
  const out: Record<string, string> = {}
  const legacy = old ? OLD_PAINTS[old] : undefined
  if (legacy) out[CARS[0].id] = legacy
  try {
    const v: unknown = raw ? JSON.parse(raw) : null
    if (v && typeof v === 'object') for (const c of CARS) { const p = (v as Record<string, unknown>)[c.id]; if (known(p)) out[c.id] = p }
  } catch { /* 存檔壞了就當沒有 */ }
  return out
}

/** 要顯示哪台車：網址 ?car= 優先，再來是上次選的，都沒有就第一台 */
export function pickCar(search: string, saved: string | null): string {
  const url = new URLSearchParams(search).get('car')?.toLowerCase()
  return [url, saved].find(id => CARS.some(c => c.id === id)) ?? CARS[0].id
}

/** glb:/models/body.lod.glb#x + { body: 'body_f32' } → glb:/models/body_f32.lod.glb#x */
export function carModelRef(ref: string, car: Car): string {
  return ref.replace(/^glb:\/models\/([a-z0-9_]+)\./, (all, file: string) => (car.models[file] ? `glb:/models/${car.models[file]}.` : all))
}

export function applyCar(parts: Part[], car: Car): Part[] {
  return parts.map(p => {
    const modelRef = carModelRef(p.modelRef, car), o = car.parts[p.id]
    if (modelRef === p.modelRef && !o) return p
    return {
      ...p, modelRef,
      name: o?.name ?? p.name,
      specs: o?.specs ?? p.specs,
      shape: o?.shape ?? p.shape,
      explain: o?.specific ? { ...p.explain, specific: o.specific } : p.explain,
    }
  })
}
