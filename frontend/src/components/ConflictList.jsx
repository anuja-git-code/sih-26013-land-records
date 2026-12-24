import { useMemo } from 'react'

const SEVERITY_LABEL = { high: 'High', medium: 'Medium', low: 'Low' }

export default function ConflictList({ conflicts, filter, setFilter, onSelect, selectedId, hasRun, autoResolved }) {
  const counts = useMemo(() => {
    const open = conflicts.filter((c) => c.requires_human && c.status === 'open').length
    const decided = conflicts.filter((c) => c.requires_human && c.status !== 'open').length
    return { open, decided, auto: autoResolved.length, all: conflicts.length }
  }, [conflicts, autoResolved])

  const shown = useMemo(() => {
    let items = conflicts
    if (filter === 'open') items = conflicts.filter((c) => c.requires_human && c.status === 'open')
    else if (filter === 'decided') items = conflicts.filter((c) => c.requires_human && c.status !== 'open')
    else if (filter === 'auto') items = conflicts.filter((c) => !c.requires_human)
    return items
  }, [conflicts, filter])

  if (!hasRun) {
    return (
      <div className="empty-state">
        <div className="empty-mark">◎</div>
        <h3>No harmonisation run yet</h3>
        <p>Load the sample dataset and run harmonisation. Matches, rule conflicts and the audit trail appear here.</p>
      </div>
    )
  }

  return (
    <div className="conflict-list">
      <div className="filter-row">
        {[
          ['open', 'Open', counts.open],
          ['decided', 'Decided', counts.decided],
          ['auto', 'Auto-resolved', counts.auto],
          ['all', 'All', counts.all],
        ].map(([value, label, count]) => (
          <button key={value} className={filter === value ? 'active' : ''} onClick={() => setFilter(value)}>
            {label} <span>{count}</span>
          </button>
        ))}
      </div>

      {shown.length === 0 && (
        <div className="empty-state small">
          <h3>Nothing here</h3>
          <p>No conflicts match this filter.</p>
        </div>
      )}

      <ul>
        {shown.map((conflict) => (
          <li key={conflict.id}>
            <button className={`conflict-item ${selectedId === conflict.id ? 'selected' : ''}`} onClick={() => onSelect(conflict)}>
              <div className="conflict-top">
                <span className={`severity ${conflict.severity}`} title={`${SEVERITY_LABEL[conflict.severity]} severity`} />
                <span className="conflict-title">{conflict.title}</span>
                <span className={`status-pill ${conflict.requires_human ? conflict.status : 'auto'}`}>
                  {conflict.requires_human ? conflict.status.replaceAll('_', ' ') : 'auto-resolved'}
                </span>
              </div>
              <div className="conflict-meta">
                <code>{conflict.id}</code>
                <span>{conflict.parcel_id}</span>
                <span className="dot">·</span>
                <span>{conflict.type.replaceAll('_', ' ')}</span>
                {conflict.confidence !== undefined && (
                  <>
                    <span className="dot">·</span>
                    <span>conf {Number(conflict.confidence).toFixed(2)}</span>
                  </>
                )}
              </div>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
