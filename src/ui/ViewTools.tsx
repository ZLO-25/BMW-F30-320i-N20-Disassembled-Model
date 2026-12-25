import { useMemo } from 'react'
import type { DataBundle } from '../core/loadData'
import { t, ui, SUBSYSTEM_NAMES, SYSTEM_NAMES } from '../core/i18n'
import { useAppStore, type SysVis } from '../store/useAppStore'

const SECTION_RANGE = { x: [0.5, 2.3], z: [-0.55, 0.55] } as const
const SECTION_DEFAULT = { x: 1.15, z: 0 }

/** 「更多檢視」面板：只放改變「怎麼看」的東西（爆炸圖、剖面、各系統顯示/半透明/隱藏/隔離）。偏好設定在 SettingsMenu */
export function ViewTools({ data }: { data: DataBundle }) {
  const lang = useAppStore(s => s.lang)
  const setOpen = useAppStore(s => s.setToolsOpen)
  const explode = useAppStore(s => s.explode)
  const setExplode = useAppStore(s => s.setExplode)
  const axis = useAppStore(s => s.sectionAxis)
  const pos = useAppStore(s => s.sectionPos)
  const setSection = useAppStore(s => s.setSection)
  const sysVis = useAppStore(s => s.sysVis)
  const setSysVis = useAppStore(s => s.setSysVis)
  const isolate = useAppStore(s => s.isolate)

  // E5：系統清單依大系統分組、可收合（預設只展開引擎），不然 20 多列平面列表在手機上會蓋住整個畫面
  const { subs, groups } = useMemo(() => {
    const bySys = new Map<string, string[]>()
    for (const p of data.graph.byId.values()) {
      if (p.subsystem === 'root' || p.system === 'body') continue
      const arr = bySys.get(p.system) ?? []
      if (!arr.includes(p.subsystem)) arr.push(p.subsystem)
      bySys.set(p.system, arr)
    }
    return { subs: [...bySys.values()].flat(), groups: [...bySys.entries()] }
  }, [data.graph])

  const cycle: SysVis[] = ['show', 'ghost', 'hide']
  return (
    <div className="tools-panel">
      <div className="tools-head">
        <strong>{ui('viewTools', lang)}</strong>
        <button onClick={() => setOpen(false)} aria-label="close">×</button>
      </div>
      <label className="slider">
        <span>{ui('explode', lang)}</span>
        <input type="range" min={0} max={1} step={0.01} value={explode} onChange={e => setExplode(Number(e.target.value))} />
      </label>
      <div className="row">
        <span>{ui('section', lang)}</span>
        <div className="seg">
          {(['off', 'x', 'z'] as const).map(a => (
            <button key={a} className={axis === a ? 'on' : ''} onClick={() => setSection(a, a === 'off' ? pos : SECTION_DEFAULT[a])}>
              {ui(a === 'off' ? 'sectionOff' : a === 'x' ? 'sectionX' : 'sectionZ', lang)}
            </button>
          ))}
        </div>
      </div>
      {axis !== 'off' && (
        <label className="slider">
          <span />
          <input type="range" min={SECTION_RANGE[axis][0]} max={SECTION_RANGE[axis][1]} step={0.005} value={pos} onChange={e => setSection(axis, Number(e.target.value))} />
        </label>
      )}
      <div className="row"><span>{ui('systems', lang)}</span><button className="link" onClick={() => isolate(null, subs)}>{ui('showAll', lang)}</button></div>
      {groups.map(([sys, list]) => (
        <details key={sys} className="sys-group" open={sys === 'engine'}>
          <summary>{t(SYSTEM_NAMES[sys] ?? { zh: sys, en: sys }, lang)} <span className="muted small">({list.length})</span></summary>
          <ul className="sys-list">
            {list.map(sub => {
              const v = sysVis[sub] ?? 'show'
              return (
                <li key={sub}>
                  <span>{t(SUBSYSTEM_NAMES[sub] ?? { zh: sub, en: sub }, lang)}</span>
                  <button className={`vis vis-${v}`} onClick={() => setSysVis(sub, cycle[(cycle.indexOf(v) + 1) % 3])}>
                    {ui(v === 'show' ? 'visShow' : v === 'ghost' ? 'visGhost' : 'visHide', lang)}
                  </button>
                  <button className="link" onClick={() => isolate(sub, subs)}>{ui('isolate', lang)}</button>
                </li>
              )
            })}
          </ul>
        </details>
      ))}
    </div>
  )
}
