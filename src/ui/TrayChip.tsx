import type { DataBundle } from '../core/loadData'
import { fmt, ui } from '../core/i18n'
import { useAppStore } from '../store/useAppStore'
import { Tray } from './Tray'

/** 3D 畫面右上角的「已拆 3 件」：拆了東西才出現，點開就是可以裝回的清單（UX2，取代「托盤」分頁） */
export function TrayChip({ data }: { data: DataBundle }) {
  const lang = useAppStore(s => s.lang)
  const n = useAppStore(s => s.teardown.units.length)
  const open = useAppStore(s => s.trayOpen)
  const setOpen = useAppStore(s => s.setTrayOpen)
  if (!n) return null
  return (
    <div className="tray-chip">
      <button className="tray-fab" aria-expanded={open} onClick={() => setOpen(!open)}>
        📦 {fmt(ui('trayChip', lang), { n })} <span aria-hidden>{open ? '▴' : '▾'}</span>
      </button>
      {open && <div className="tray-pop"><Tray data={data} /></div>}
    </div>
  )
}
