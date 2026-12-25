import type { DataBundle } from '../core/loadData'
import { t, ui } from '../core/i18n'
import { useAppStore } from '../store/useAppStore'
import { PartActions } from './PartActions'

/** 3D 畫面上的選取列：選到什麼、可以對它做什麼。不用先切模式，也不用去側欄找按鈕（UX2） */
export function SelectedBar({ data }: { data: DataBundle }) {
  const lang = useAppStore(s => s.lang)
  const id = useAppStore(s => s.selectedId)
  const select = useAppStore(s => s.select)
  // 導覽照「做這一步」拆，小考只看不動手：這時不給「拆下」，免得拆亂了接不下去
  const canRemove = useAppStore(s => !s.guide && !s.quiz)
  const part = id ? data.graph.byId.get(id) : undefined
  if (!part) return null
  return (
    <div className="selected-bar" role="group" aria-label={ui('selectedBar', lang)}>
      <strong>{t(part.name, lang)}</strong>
      <PartActions part={part} data={data} compact canRemove={canRemove} />
      <button className="bar-x" onClick={() => select(null)} aria-label={ui('unselect', lang)} title={ui('unselect', lang)}>×</button>
    </div>
  )
}
