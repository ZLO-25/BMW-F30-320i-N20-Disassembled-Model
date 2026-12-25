import type { DataBundle } from '../core/loadData'
import { ui } from '../core/i18n'
import { useAppStore } from '../store/useAppStore'
import { SelectedBar } from './SelectedBar'
import { StartMenu } from './StartMenu'
import { ViewTools } from './ViewTools'

/**
 * 3D 畫面左下角：和「怎麼看」有關的控制項都在畫面上，不放頂列（UX2）。
 *
 *   [火星塞  拆下  看這個  ×]            ← 選到零件才有
 *   [實體│透視│隱藏] [還原] [更多檢視▾]   ← 更多檢視 = 爆炸圖、剖面、只看某系統
 */
export function ViewBar({ data }: { data: DataBundle }) {
  const lang = useAppStore(s => s.lang)
  const bodyMode = useAppStore(s => s.bodyMode)
  const setBodyMode = useAppStore(s => s.setBodyMode)
  const resetView = useAppStore(s => s.resetView)
  const open = useAppStore(s => s.toolsOpen)
  const setOpen = useAppStore(s => s.setToolsOpen)
  return (
    <div className="view-dock">
      {/* 開場選單和其他東西排在同一欄，才不會蓋住「拆下」 */}
      {open ? <ViewTools data={data} /> : <StartMenu data={data} />}
      <SelectedBar data={data} />
      <div className="view-bar">
        <div className="seg" role="group" aria-label={ui('body', lang)}>
          <span className="seg-label">{ui('body', lang)}</span>
          {(['solid', 'xray', 'hidden'] as const).map(m => (
            <button key={m} className={bodyMode === m ? 'on' : ''} aria-pressed={bodyMode === m} onClick={() => setBodyMode(m)}>
              {ui(m === 'solid' ? 'bodySolid' : m === 'xray' ? 'bodyXray' : 'bodyHidden', lang)}
            </button>
          ))}
        </div>
        <button className="reset-view" onClick={resetView} title={ui('resetViewHint', lang)}>⟲ {ui('resetViewShort', lang)}</button>
        <button className="tools-fab" aria-expanded={open} onClick={() => setOpen(!open)}>{ui('viewTools', lang)} <span aria-hidden>{open ? '▴' : '▾'}</span></button>
      </div>
    </div>
  )
}
