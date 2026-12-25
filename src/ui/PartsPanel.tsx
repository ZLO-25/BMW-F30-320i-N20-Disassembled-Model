import { useEffect, useRef } from 'react'
import type { DataBundle } from '../core/loadData'
import { ui } from '../core/i18n'
import { useAppStore } from '../store/useAppStore'
import { InfoCard } from './InfoCard'
import { PartTree } from './PartTree'

/**
 * 「零件」分頁 = 以前的「零件樹」＋「資訊」（UX2）。搜尋框一直在最上面，下面二選一：
 *
 *   還沒選 / 正在搜尋 ─► 零件清單
 *   選到零件          ─► 它的說明（按「全部零件」回清單）
 */
export function PartsPanel({ data }: { data: DataBundle }) {
  const lang = useAppStore(s => s.lang)
  const search = useAppStore(s => s.search)
  const setSearch = useAppStore(s => s.setSearch)
  const selectedId = useAppStore(s => s.selectedId)
  const listOpen = useAppStore(s => s.partsList)
  const setListOpen = useAppStore(s => s.setPartsList)
  const body = useRef<HTMLDivElement>(null)
  const showList = listOpen || !selectedId

  // 換零件：說明從頭看起。回清單：捲到目前選的那一個
  useEffect(() => {
    if (!showList) body.current?.scrollTo(0, 0)
    else body.current?.querySelector('.node.selected')?.scrollIntoView({ block: 'center' })
  }, [showList, selectedId])

  return (
    <div className="parts">
      <div className="parts-head">
        <input className="search" type="search" value={search} aria-label={ui('search', lang)} placeholder={ui('search', lang)}
          onChange={e => { setSearch(e.target.value); setListOpen(true) }} onClick={() => setListOpen(true)} />
        {selectedId && <button className="parts-toggle" onClick={() => setListOpen(!showList)}>{ui(showList ? 'backToPart' : 'allParts', lang)}</button>}
      </div>
      <div className="parts-body" ref={body}>
        <div hidden={!showList}>
          {!selectedId && <p className="muted small parts-hint">{ui('selectHint', lang)}</p>}
          <PartTree data={data} />
        </div>
        {!showList && <InfoCard data={data} />}
      </div>
    </div>
  )
}
