import { useEffect, useRef, useState } from 'react'
import { fmt, ui, type UiKey } from '../core/i18n'
import { useAppStore, PAINT_KEYS } from '../store/useAppStore'
import { useOverlayStore } from '../store/useOverlayStore'

/** 頂列的「設定」：設一次就好、不是每次都要用的選項全部在這裡（UX2）。開著時看得到 3D 畫面，換車色馬上看到結果 */
export function SettingsMenu() {
  const lang = useAppStore(s => s.lang)
  const setLang = useAppStore(s => s.setLang)
  const openStart = useAppStore(s => s.openStart)
  const setAboutOpen = useAppStore(s => s.setAboutOpen)
  const stage = useAppStore(s => s.stage)
  const setStage = useAppStore(s => s.setStage)
  const boltMode = useAppStore(s => s.boltMode)
  const setBoltMode = useAppStore(s => s.setBoltMode)
  const paint = useAppStore(s => s.paint)
  const setPaint = useAppStore(s => s.setPaint)
  const qMode = useAppStore(s => s.qualityMode)
  const qLevel = useAppStore(s => s.qualityLevel)
  const qLocked = useAppStore(s => s.qualityLocked)
  const setQMode = useAppStore(s => s.setQualityMode)
  const overlayOpen = useOverlayStore(s => s.panelOpen)
  const setOverlayOpen = useOverlayStore(s => s.setPanelOpen)
  const setTrayOpen = useAppStore(s => s.setTrayOpen)   // 疊圖面板和「已拆 n 件」清單都在右上角，不能疊在一起
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const btn = useRef<HTMLButtonElement>(null)

  // 點外面或按 Esc 就收起來
  useEffect(() => {
    if (!open) return
    const down = (e: PointerEvent) => { if (!root.current?.contains(e.target as Node)) setOpen(false) }
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') { setOpen(false); btn.current?.focus() } }
    window.addEventListener('pointerdown', down, true)
    window.addEventListener('keydown', key)
    return () => { window.removeEventListener('pointerdown', down, true); window.removeEventListener('keydown', key) }
  }, [open])

  return (
    <div className="settings" ref={root}>
      <button ref={btn} className="settings-btn" aria-expanded={open} aria-label={ui('settings', lang)} onClick={() => setOpen(o => !o)}>⚙<span className="hide-sm"> {ui('settings', lang)}</span></button>
      {open && (
        <div className="settings-panel" role="dialog" aria-label={ui('settings', lang)}>
          <div className="row">
            <span>{ui('paint', lang)}</span>
            <select value={paint} aria-label={ui('paint', lang)} onChange={e => setPaint(e.target.value as typeof paint)}>
              {PAINT_KEYS.map(k => <option key={k} value={k}>{ui(`paint_${k}` as UiKey, lang)}</option>)}
            </select>
          </div>
          <div className="row">
            <span>{ui('stage', lang)}</span>
            <div className="seg" role="group" aria-label={ui('stage', lang)}>
              {(['workshop', 'studio'] as const).map(st => (
                <button key={st} className={stage === st ? 'on' : ''} onClick={() => setStage(st)}>
                  {ui(st === 'workshop' ? 'stageWorkshop' : 'stageStudio', lang)}
                </button>
              ))}
            </div>
          </div>
          <div className="row">
            <span>{ui('quality', lang)}</span>
            <div className="seg" role="group" aria-label={ui('quality', lang)}>
              {(['auto', 'smooth', 'balanced', 'fine'] as const).map(m => (
                <button key={m} className={qMode === m && !qLocked ? 'on' : ''} onClick={() => setQMode(m)}>
                  {ui(m === 'auto' ? 'qualityAuto' : m === 'smooth' ? 'qualitySmooth' : m === 'balanced' ? 'qualityBalanced' : 'qualityFine', lang)}
                </button>
              ))}
            </div>
          </div>
          <p className="muted small tools-note">{fmt(ui('qualityNow', lang), { n: qLevel })}</p>
          <label className="row">
            <span>{ui('boltMode', lang)}<small className="muted">{ui('boltModeHint', lang)}</small></span>
            <input type="checkbox" checked={boltMode} onChange={e => setBoltMode(e.target.checked)} />
          </label>
          <div className="row">
            <span>{ui('language', lang)}</span>
            <div className="seg" role="group" aria-label={ui('language', lang)}>
              <button className={lang === 'zh' ? 'on' : ''} onClick={() => setLang('zh')}>中文</button>
              <button className={lang === 'en' ? 'on' : ''} onClick={() => setLang('en')}>English</button>
            </div>
          </div>
          <button className={overlayOpen ? 'on' : ''} onClick={() => { setOverlayOpen(!overlayOpen); setTrayOpen(false); setOpen(false) }}>{ui('overlayOpen', lang)}</button>
          <button onClick={() => { openStart(); setOpen(false) }}>{ui('startAgain', lang)}</button>
          <button onClick={() => { setAboutOpen(true); setOpen(false) }}>{ui('about', lang)}</button>
        </div>
      )}
    </div>
  )
}
