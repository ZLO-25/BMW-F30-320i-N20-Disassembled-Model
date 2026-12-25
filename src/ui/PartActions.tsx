import type { DataBundle } from '../core/loadData'
import type { Part } from '../core/schema'
import { partName, ui, fmt } from '../core/i18n'
import { unitOf } from '../core/disassembly'
import { useAppStore } from '../store/useAppStore'

/**
 * 一個零件現在能做什麼：拆下 / 裝回 / 看這個。資訊卡（完整）和 3D 畫面上的選取列（compact）共用，
 * 規則只寫在這裡。拆下只有這些按鈕會做，點 3D 零件一律只是選取（UX2）。
 */
export function PartActions({ part, data, compact = false, canRemove = true }: { part: Part; data: DataBundle; compact?: boolean; canRemove?: boolean }) {
  const lang = useAppStore(s => s.lang)
  const select = useAppStore(s => s.select)
  const teardown = useAppStore(s => s.teardown)
  const removed = useAppStore(s => s.removedIds.has(part.id))
  const tryRemove = useAppStore(s => s.tryRemove)
  const tryInstall = useAppStore(s => s.tryInstall)
  const focusPart = useAppStore(s => s.focusPart)
  const revealPart = useAppStore(s => s.revealPart)

  const look = (
    <button onClick={() => { revealPart(part); focusPart(part.id) }} title={ui('focusPart', lang)}>🎯 {ui(compact ? 'focusPartShort' : 'focusPart', lang)}</button>
  )
  if (!part.removable) return <><span className="status fixed">🔒 {ui(compact ? 'statusFixedShort' : 'statusFixed', lang)}</span>{look}</>

  const unit = removed ? unitOf(teardown, part.id) : undefined
  if (unit && unit.root !== part.id) {
    const rp = data.graph.byId.get(unit.root)
    return <><span className="status removed">{fmt(ui('statusCarried', lang), { p: rp ? partName(rp.name) : unit.root })}</span>
      <button onClick={() => select(unit.root)} aria-label={rp ? partName(rp.name) : unit.root}>→</button></>
  }
  return (
    <>
      {!compact && <span className={`status ${removed ? 'removed' : 'installed'}`}>{removed ? '📦 ' + ui('statusRemoved', lang) : '✔ ' + ui('statusInstalled', lang)}</span>}
      {canRemove && (removed
        ? <button className="primary" onClick={() => tryInstall(data.graph, part.id)}>⤺ {ui('install', lang)}</button>
        : <button className="primary" onClick={() => tryRemove(data.graph, part.id)}>🔧 {ui('remove', lang)}</button>)}
      {!removed && look}
    </>
  )
}
