import { ui } from '../core/i18n'
import { useAppStore } from '../store/useAppStore'

/** 頂列「自排 ▾」打開：說明兩種變速箱並切換。拆了零件時先確認，因為切換會全部裝回 */
export function VariantModal() {
  const open = useAppStore(s => s.variantModalOpen)
  const variant = useAppStore(s => s.variant)
  const lang = useAppStore(s => s.lang)
  const setVariant = useAppStore(s => s.setVariant)
  const close = useAppStore(s => s.setVariantModalOpen)
  const tray = useAppStore(s => s.teardown.units.length)
  if (!open) return null
  const pick = (v: 'manual' | 'auto') => {
    if (v === variant) { close(false); return }
    if (tray > 0 && !window.confirm(ui('switchVariantConfirm', lang))) return
    setVariant(v)
  }
  return (
    <div className="modal-backdrop" onClick={() => variant && close(false)}>
      <div className="modal variant-modal" onClick={e => e.stopPropagation()}>
        <h2>{ui('chooseVariant', lang)}</h2>
        <p className="muted">{ui('chooseVariantHint', lang)}</p>
        <div className="variant-cards">
          <button className={`variant-card ${variant === 'manual' ? 'on' : ''}`} onClick={() => pick('manual')}>
            <span className="big">🦶 {ui('variantManual', lang)}</span>
            <small>{ui('manualBlurb', lang)}</small>
          </button>
          <button className={`variant-card ${variant === 'auto' ? 'on' : ''}`} onClick={() => pick('auto')}>
            <span className="big">🅿 {ui('variantAuto', lang)}</span>
            <small>{ui('autoBlurb', lang)}</small>
          </button>
        </div>
        {variant && <button onClick={() => close(false)}>{ui('close', lang)}</button>}
      </div>
    </div>
  )
}
