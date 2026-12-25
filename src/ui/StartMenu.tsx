import { useEffect } from 'react'
import type { DataBundle } from '../core/loadData'
import { ui } from '../core/i18n'
import { useAppStore } from '../store/useAppStore'
import { startAnim } from './startAnim'

/**
 * 第一次打開時的開場選單（UX3，取代三步引導）：先問想做什麼，選了就直接帶過去。
 *
 *   看懂零件   ─► 車殼變透視，「零件」頁
 *   看它怎麼動 ─► 引擎運轉動畫直接開始
 *   學著動手   ─► 「學習」頁
 *
 * 選過、關掉或自己選了零件之後就不再出現（localStorage n20.start.v1）；「設定」裡可以再打開。
 */
export function StartMenu({ data }: { data: DataBundle }) {
  const lang = useAppStore(s => s.lang)
  const done = useAppStore(s => s.onboarded)
  const finish = useAppStore(s => s.setOnboarded)
  const selectedId = useAppStore(s => s.selectedId)
  // 已經自己點了零件，就不用再問想做什麼
  useEffect(() => { if (!done && selectedId) finish() }, [done, selectedId, finish])
  if (done || selectedId) return null

  const s = useAppStore.getState()
  const choices = [
    { id: 'parts', icon: '🔩', title: ui('startParts', lang), hint: ui('startPartsHint', lang), go: () => { s.setBodyMode('xray'); s.setDrawer(true, 'parts') } },
    { id: 'anim', icon: '▶', title: ui('startAnim', lang), hint: ui('startAnimHint', lang), go: () => { s.setDrawer(true, 'anim'); startAnim(data, 'engine_running'); s.setAnimPlaying(true) } },
    { id: 'learn', icon: '🎓', title: ui('startLearn', lang), hint: ui('startLearnHint', lang), go: () => s.setDrawer(true, 'learn') },
  ]
  return (
    <div className="start-menu" role="dialog" aria-label={ui('startTitle', lang)}>
      <div className="start-head">
        <strong>{ui('startTitle', lang)}</strong>
        <button className="bar-x" onClick={finish} aria-label={ui('startSkip', lang)} title={ui('startSkip', lang)}>×</button>
      </div>
      <div className="start-choices">
        {choices.map(c => (
          <button key={c.id} data-start={c.id} onClick={() => { finish(); c.go() }}>
            <span className="start-ico" aria-hidden>{c.icon}</span>
            <span><strong>{c.title}</strong><small>{c.hint}</small></span>
          </button>
        ))}
      </div>
      <p className="muted small">{ui('startMove', lang)}</p>
    </div>
  )
}
