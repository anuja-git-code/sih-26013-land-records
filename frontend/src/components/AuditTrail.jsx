import { useMemo, useState } from 'react'

const ACTION_STYLE = {
  crs_transform: 'info',
  attribute_normalise: 'info',
  table_join: 'info',
  dataset_upload: 'info',
  feature_extraction: 'system',
  match: 'system',
  geometry_change: 'system',
  conflict_flagged: 'warn',
  conflict_auto_resolved: 'ok',
  officer_approve: 'ok',
  officer_reject: 'danger',
  record_unjoined: 'warn',
}

const humanize = (value) => String(value || '').replaceAll('_', ' ')

export default function AuditTrail({ entries }) {
  const [query, setQuery] = useState('')
  const [action, setAction] = useState('all')

  const actions = useMemo(() => [...new Set(entries.map((e) => e.action))].sort(), [entries])
  const ordered = useMemo(
    () => [...entries].sort((a, b) => String(b.id || '').localeCompare(String(a.id || ''))),
    [entries],
  )
  const shown = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return ordered.filter((entry) => {
      if (action !== 'all' && entry.action !== action) return false
      if (!needle) return true
      return [entry.parcel_id, entry.reason, entry.action, entry.from_source, entry.to_source, entry.rule, entry.actor]
        .filter(Boolean)
        .join(' ')
        .toLowerCase()
        .includes(needle)
    })
  }, [ordered, action, query])

  return (
    <div className="audit">
      <div className="audit-tools">
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search parcel, reason, source…" aria-label="Search audit trail" />
        <select value={action} onChange={(e) => setAction(e.target.value)} aria-label="Filter by action">
          <option value="all">All actions</option>
          {actions.map((a) => (
            <option key={a} value={a}>
              {humanize(a)}
            </option>
          ))}
        </select>
      </div>
      <div className="audit-count">
        {shown.length} of {entries.length} entries · newest first
      </div>
      <ul className="audit-list">
        {shown.map((entry) => (
          <li key={entry.id} className={`audit-entry ${ACTION_STYLE[entry.action] || 'info'}`}>
            <div className="audit-line">
              <span className="audit-action">{humanize(entry.action)}</span>
              <code>{entry.id}</code>
              <span className="audit-time">
                {entry.ts && !Number.isNaN(new Date(entry.ts).getTime())
                  ? new Date(entry.ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
                  : '—'}
              </span>
            </div>
            <div className="audit-reason">{entry.reason}</div>
            <div className="audit-meta">
              {entry.parcel_id && <span className="mono">{entry.parcel_id}</span>}
              {entry.from_source && (
                <span className="provenance">
                  {entry.from_source} <span className="arrow">→</span> {entry.to_source || 'harmonised'}
                </span>
              )}
              {entry.rule && <span className="chip tiny">{entry.rule}</span>}
              {entry.confidence !== undefined && <span>conf {Number(entry.confidence).toFixed(2)}</span>}
              <span className="actor">{entry.actor}</span>
            </div>
          </li>
        ))}
      </ul>
      {shown.length === 0 && <div className="empty-state small"><p>No audit entries match.</p></div>}
    </div>
  )
}
