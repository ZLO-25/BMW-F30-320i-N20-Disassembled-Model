import { useEffect, useRef, useState } from 'react'
import { CARS, PAINT_LIST, carById, paintById } from '../core/cars'
import { fmt, t, ui } from '../core/i18n'
import { useAppStore } from '../store/useAppStore'

/** 畫面左上角的「車款與車色」：平常只有一顆按鈕（色點 + 車名），點開才看到選項。每台車各記一個顏色 */
export function CarPicker() {
  const lang = useAppStore(s => s.lang)
  const car = useAppStore(s => s.car)
  const setCar = useAppStore(s => s.setCar)
  const paint = useAppStore(s => s.paint)
  const setPaint = useAppStore(s => s.setPaint)
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)

  // 點外面或按 Esc 就收起來
  useEffect(() => {
    if (!open) return
    const down = (e: PointerEvent) => { if (!root.current?.contains(e.target as Node)) setOpen(false) }
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    window.addEventListener('pointerdown', down, true)
    window.addEventListener('keydown', key)
    return () => { window.removeEventListener('pointerdown', down, true); window.removeEventListener('keydown', key) }
  }, [open])

  const now = paintById(paint)
  const pick = (id: string) => {
    setPaint(id)
    const s = useAppStore.getState()
    if (s.bodyMode === 'hidden') s.setBodyMode('solid')   // 車殼藏起來時選顏色看不到，先叫回來
  }
  return (
    <div className="car-picker" ref={root}>
      <button className="car-fab" aria-expanded={open} aria-label={ui('carPicker', lang)} onClick={() => setOpen(o => !o)}>
        <i className="swatch" style={{ background: now.color }} /> {carById(car).short} · {t(now.name, lang)} <span aria-hidden>▾</span>
      </button>
      {open && (
        <div className="car-pop" role="dialog" aria-label={ui('carPicker', lang)}>
          {CARS.length > 1 && (
            <div className="seg cars" role="group" aria-label={ui('carModel', lang)}>
              {CARS.map(c => <button key={c.id} className={c.id === car ? 'on' : ''} aria-pressed={c.id === car} onClick={() => setCar(c.id)}>{t(c.name, lang)}</button>)}
            </div>
          )}
          <div className="paints" role="group" aria-label={ui('paint', lang)}>
            {PAINT_LIST.map(p => (
              <button key={p.id} className={p.id === paint ? 'sel' : ''} aria-pressed={p.id === paint} title={`${t(p.name, lang)}（${p.code}）`} onClick={() => pick(p.id)}>
                <i className="swatch" style={{ background: p.metalness ? `linear-gradient(135deg, color-mix(in srgb, ${p.color} 62%, white), ${p.color} 48%, color-mix(in srgb, ${p.color} 70%, black))` : p.color }} />
                <span>{t(p.name, lang)}</span>
              </button>
            ))}
          </div>
          <p className="muted small">{fmt(ui('paintNote', lang), { name: `${now.name.en}`, code: now.code })}</p>
        </div>
      )}
    </div>
  )
}
