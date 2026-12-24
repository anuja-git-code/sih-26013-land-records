import { useMemo } from 'react'
import { num, pct } from '../api'

const humanize = (value) => String(value ?? '').replaceAll('_', ' ')

export default function Overview({
  user,
  role,
  dataset,
  stats,
  conflicts,
  harmonized,
  audit,
  busy,
  booting,
  canEdit,
  onRun,
  navigate,
  onOpenConflict,
}) {
  const open = useMemo(() => conflicts.filter((c) => c.requires_human && c.status === 'open'), [conflicts])
  const decided = useMemo(() => conflicts.filter((c) => c.requires_human && c.status !== 'open'), [conflicts])
  const autoResolved = useMemo(() => conflicts.filter((c) => !c.requires_human), [conflicts])

  const byType = useMemo(() => {
    const out = {}
    for (const c of open) out[c.type] = (out[c.type] || 0) + 1
    return Object.entries(out).sort((a, b) => b[1] - a[1])
  }, [open])

  const severity = useMemo(() => {
    const out = { high: 0, medium: 0, low: 0 }
    for (const c of open) out[c.severity] = (out[c.severity] || 0) + 1
    return out
  }, [open])

  const lowConfidence = useMemo(() => {
    const features = harmonized?.features || []
    return features.filter((f) => (f.properties?.confidence ?? 1) < 0.6).length
  }, [harmonized])

  const recentAudit = useMemo(() => [...audit].slice(-6).reverse(), [audit])
  const latestRun = stats?.elapsed_ms

  if (!stats) {
    return (
      <div className="page">
        <div className="page-head">
          <div>
            <span className="page-kicker">Department overview</span>
            <h1>Welcome, {user.name}</h1>
            <p className="page-sub">{role.label} · {dataset?.site || 'Synthetic demo site'}</p>
          </div>
        </div>

        <div className="empty-run card">
          <span className="empty-mark">◎</span>
          <h2>No harmonisation run yet</h2>
          <p>
            The sample dataset is loaded: {dataset?.parcel_count ?? 120} parcels from {dataset?.layers?.length ?? 6} vector
            sources and 3 image files. Run the pipeline to fill the dashboards, the map and the audit trail.
          </p>
          {canEdit ? (
            <button className="btn primary large" onClick={onRun} disabled={busy || booting}>
              {busy ? 'Running…' : 'Run harmonisation'}
            </button>
          ) : (
            <p className="readonly-note">Your role is read only. An admin or officer must run harmonisation first.</p>
          )}
          <div className="empty-run-steps">
            <span>1 · Convert coordinates</span>
            <span>2 · Extract buildings</span>
            <span>3 · Match parcels</span>
            <span>4 · Apply rules</span>
          </div>
        </div>
      </div>
    )
  }

  const parcels = stats.parcels || 1
  const autoShare = stats.auto_approved / parcels
  const decidedShare = decided.length / parcels
  const openShare = open.length / parcels

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="page-kicker">Department overview</span>
          <h1>Welcome, {user.name}</h1>
          <p className="page-sub">
            {role.label} · {dataset?.site || 'Synthetic demo site'} · last run {latestRun} ms
          </p>
        </div>
        <div className="page-actions">
          {canEdit ? (
            <button className="btn primary" onClick={onRun} disabled={busy || booting}>
              {busy ? 'Running…' : 'Run harmonisation again'}
            </button>
          ) : (
            <span className="chip">Read-only role</span>
          )}
          <button className="btn outline" onClick={() => navigate('/workbench')}>
            Open map workbench
          </button>
        </div>
      </div>

      <section className="stat-row">
        <div className="stat-card">
          <span className="stat-label">Harmonised parcels</span>
          <strong className="stat-value">{stats.parcels}</strong>
          <span className="stat-foot">{stats.matched} matched to municipal survey</span>
        </div>
        <div className="stat-card good">
          <span className="stat-label">Auto-approved</span>
          <strong className="stat-value">{stats.auto_approved}</strong>
          <span className="stat-foot">{pct(autoShare)} of all parcels · no officer needed</span>
        </div>
        <div className="stat-card warn">
          <span className="stat-label">Open conflicts</span>
          <strong className="stat-value">{open.length}</strong>
          <span className="stat-foot">{decided.length} already decided by an officer</span>
        </div>
        <div className="stat-card info">
          <span className="stat-label">Mean confidence</span>
          <strong className="stat-value">{num(stats.mean_confidence, 2)}</strong>
          <span className="stat-foot">{lowConfidence} parcels below 0.60</span>
        </div>
        <div className="stat-card">
          <span className="stat-label">Auto-resolved</span>
          <strong className="stat-value">{autoResolved.length}</strong>
          <span className="stat-foot">safe fixes written to the audit trail</span>
        </div>
        <div className="stat-card">
          <span className="stat-label">Run time</span>
          <strong className="stat-value">{stats.elapsed_ms} ms</strong>
          <span className="stat-foot">{stats.layers_ingested} sources read · {stats.extraction?.footprints} buildings found</span>
        </div>
      </section>

      <div className="overview-grid">
        <section className="card">
          <div className="card-head">
            <h2>Resolution status</h2>
            <span className="chip">{stats.parcels} parcels</span>
          </div>
          <div className="stack-bar" aria-label="Resolution status of all parcels">
            <span className="seg good" style={{ width: `${Math.max(2, autoShare * 100)}%` }} />
            <span className="seg teal" style={{ width: `${Math.max(0, decidedShare * 100)}%` }} />
            <span className="seg warn" style={{ width: `${Math.max(0, openShare * 100)}%` }} />
          </div>
          <ul className="status-list">
            <li>
              <span className="legend-dot high" />
              <span className="status-name">Auto-approved</span>
              <strong>{stats.auto_approved}</strong>
              <span className="status-pct">{pct(autoShare)}</span>
            </li>
            <li>
              <span className="legend-dot teal" />
              <span className="status-name">Decided by officer</span>
              <strong>{decided.length}</strong>
              <span className="status-pct">{pct(decidedShare)}</span>
            </li>
            <li>
              <span className="legend-dot medium" />
              <span className="status-name">Waiting for officer</span>
              <strong>{open.length}</strong>
              <span className="status-pct">{pct(openShare)}</span>
            </li>
          </ul>

          <div className="severity-row">
            <div className="severity-box high">
              <span>High severity</span>
              <strong>{severity.high}</strong>
            </div>
            <div className="severity-box medium">
              <span>Medium</span>
              <strong>{severity.medium}</strong>
            </div>
            <div className="severity-box low">
              <span>Low</span>
              <strong>{severity.low}</strong>
            </div>
          </div>

          <button
            className="btn outline wide"
            onClick={() => navigate('/conflicts')}
            disabled={open.length === 0}
          >
            Open conflict queue ({open.length})
          </button>
        </section>

        <section className="card">
          <div className="card-head">
            <h2>Open conflicts by type</h2>
            <span className="chip">{open.length} open</span>
          </div>
          {byType.length === 0 ? (
            <div className="empty-state small">
              <h3>Queue is clear</h3>
              <p>No open conflicts remain. Every parcel is auto-approved or decided.</p>
            </div>
          ) : (
            <ul className="bar-list">
              {byType.map(([type, count]) => (
                <li key={type}>
                  <span className="bar-label">{humanize(type)}</span>
                  <span className="bar-track">
                    <span className="bar-fill" style={{ width: `${(count / byType[0][1]) * 100}%` }} />
                  </span>
                  <strong className="bar-count">{count}</strong>
                </li>
              ))}
            </ul>
          )}
          <div className="quick-links">
            <button className="link-btn" onClick={() => navigate('/audit')}>
              View full audit trail →
            </button>
            <button className="link-btn" onClick={() => navigate('/reports')}>
              Open integration report →
            </button>
          </div>
        </section>

        <section className="card">
          <div className="card-head">
            <h2>Priority conflicts</h2>
            <span className="chip">Top 5</span>
          </div>
          {open.length === 0 ? (
            <div className="empty-state small">
              <p>Nothing waits for an officer.</p>
            </div>
          ) : (
            <ul className="mini-list">
              {[...open]
                .sort((a, b) => {
                  const order = { high: 0, medium: 1, low: 2 }
                  return (order[a.severity] ?? 3) - (order[b.severity] ?? 3)
                })
                .slice(0, 5)
                .map((c) => (
                  <li key={c.id}>
                    <button className="mini-row" onClick={() => onOpenConflict(c)}>
                      <span className={`severity ${c.severity}`} />
                      <span className="mini-text">
                        <strong>{c.title}</strong>
                        <small>
                          {c.id} · {c.parcel_id} · {humanize(c.rule)}
                        </small>
                      </span>
                      <span className="mini-go" aria-hidden="true">
                        →
                      </span>
                    </button>
                  </li>
                ))}
            </ul>
          )}
        </section>

        <section className="card">
          <div className="card-head">
            <h2>Latest activity</h2>
            <span className="chip">{audit.length} entries</span>
          </div>
          {recentAudit.length === 0 ? (
            <div className="empty-state small">
              <p>No audit entries yet.</p>
            </div>
          ) : (
            <ul className="mini-list">
              {recentAudit.map((entry) => (
                <li key={entry.id} className="mini-static">
                  <span className={`severity ${entry.action === 'officer_reject' ? 'high' : entry.action?.startsWith('officer') ? 'medium' : 'low'}`} />
                  <span className="mini-text">
                    <strong>{humanize(entry.action)}</strong>
                    <small>
                      {entry.parcel_id || '—'} · {entry.actor} ·{' '}
                      {entry.ts ? new Date(entry.ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '—'}
                    </small>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="card span-2">
          <div className="card-head">
            <h2>Sources in this run</h2>
            <button className="link-btn" onClick={() => navigate('/sources')}>
              Manage data sources →
            </button>
          </div>
          <div className="source-strip">
            {(dataset?.layers || []).map((layer) => (
              <div className="source-chip" key={layer.key}>
                <span className="swatch" style={{ background: layer.colour }} />
                <span className="source-chip-text">
                  <strong>{layer.label}</strong>
                  <small>
                    {layer.declared_crs} → EPSG:32643 · {layer.count}
                  </small>
                </span>
              </div>
            ))}
            <div className="source-chip">
              <span className="swatch" style={{ background: '#f97316' }} />
              <span className="source-chip-text">
                <strong>Ortho + DSM/DTM</strong>
                <small>raster → {stats.extraction?.footprints} buildings</small>
              </span>
            </div>
          </div>
        </section>
      </div>
    </div>
  )
}
