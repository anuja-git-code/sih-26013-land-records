import { useEffect, useState } from 'react'

const SOURCE_COLOR = {
  revenue_parcels: '#1d4ed8',
  municipal_utility_parcels: '#7c3aed',
  building_extraction: '#f97316',
}

const ACTION_TEXT = {
  geometry_shift: 'Adopt the municipal survey geometry for this parcel',
  boundary_overlap: 'Confirm the overlap on record, then correct the boundary in the field',
  duplicate_identifier: 'Check the mutation register before keeping both parcels',
  missing_survey_no: 'Add the survey number from the revenue register',
  low_confidence_match: 'Check the match by hand; nothing is merged automatically',
  unmatched_parcel: 'Check whether the parcel exists in the municipal layer',
  confidence_review: 'Confirm the suggested match',
  ambiguous_match: 'Choose one candidate after checking the map',
  attribute_mismatch: 'Check the owner name in the revenue register',
}

const humanize = (value) =>
  String(value ?? '—')
    .replaceAll('_', ' ')
    .replace(/^./, (ch) => ch.toUpperCase())

export default function EvidencePanel({ conflict, onClose, onDecide, onShowOnMap, officer, busy, canDecide = true }) {
  const [note, setNote] = useState('')

  useEffect(() => {
    setNote('')
  }, [conflict.id])

  const metrics = conflict.metrics || {}
  const decided = conflict.status !== 'open'

  return (
    <div className="evidence">
      <div className="evidence-head">
        <button className="link-btn" onClick={onClose}>
          ← All conflicts
        </button>
        <span className="evidence-head-actions">
          {onShowOnMap && (
            <button className="btn outline tiny" onClick={() => onShowOnMap(conflict)}>
              Show on map
            </button>
          )}
          <span className={`status-pill ${conflict.requires_human ? conflict.status : 'auto'}`}>
            {conflict.requires_human ? conflict.status.replaceAll('_', ' ') : 'auto-resolved'}
          </span>
        </span>
      </div>

      <h3>{conflict.title}</h3>
      <div className="evidence-sub">
        <code>{conflict.id}</code>
        <span className="chip">{conflict.rule}</span>
        <span className={`severity-text ${conflict.severity}`}>{humanize(conflict.severity)} severity</span>
      </div>

      <div className="rule-box">
        <strong>Rule {conflict.rule}</strong>
        <p>{conflict.description}</p>
      </div>

      <div className="metric-grid">
        <div>
          <span className="metric-label">Confidence</span>
          <span className="metric-value">{metrics.score !== undefined && metrics.score !== null ? Number(metrics.score).toFixed(2) : '—'}</span>
        </div>
        <div>
          <span className="metric-label">IoU</span>
          <span className="metric-value">{metrics.iou !== undefined && metrics.iou !== null ? Number(metrics.iou).toFixed(2) : '—'}</span>
        </div>
        <div>
          <span className="metric-label">Centroid shift</span>
          <span className="metric-value">{metrics.centroid_distance_m !== undefined && metrics.centroid_distance_m !== null ? `${Number(metrics.centroid_distance_m).toFixed(1)} m` : '—'}</span>
        </div>
        <div>
          <span className="metric-label">Attribute agreement</span>
          <span className="metric-value">{metrics.attribute_score !== undefined && metrics.attribute_score !== null ? Number(metrics.attribute_score).toFixed(2) : '—'}</span>
        </div>
      </div>

      <h4 className="section-label">Evidence from each source</h4>
      <div className="evidence-cards">
        {(conflict.evidence || []).map((item, idx) => (
          <div className="evidence-card" key={`${item.source}-${item.id}-${idx}`}>
            <div className="evidence-card-head">
              <span className="swatch" style={{ background: SOURCE_COLOR[item.source] || '#334155' }} />
              <span className="evidence-source">{item.label}</span>
              <code>{item.id}</code>
            </div>
            <dl>
              {Object.entries(item.attributes || {}).map(([key, value]) => (
                <div key={key}>
                  <dt>{humanize(key)}</dt>
                  <dd>{value === null || value === undefined || value === '' ? <em>not recorded</em> : String(value)}</dd>
                </div>
              ))}
            </dl>
          </div>
        ))}
      </div>

      <div className="suggestion">
        <span className="suggestion-label">System suggestion</span>
        <p>{ACTION_TEXT[conflict.type] || conflict.suggested_action}</p>
        {conflict.suggested_geometry_from && (
          <p className="suggestion-note">
            On approval the geometry comes from <strong>{humanize(conflict.suggested_geometry_from)}</strong>. The change is written to the
            harmonised layer and the audit log.
          </p>
        )}
        {conflict.auto_note && <p className="suggestion-note">{humanize(conflict.auto_note)}</p>}
      </div>

      {conflict.requires_human ? (
        decided ? (
          <div className={`decision-banner ${conflict.status}`}>
            <strong>{humanize(conflict.status)}</strong> by {conflict.decision?.officer || 'officer'} on{' '}
            {conflict.decision?.ts ? new Date(conflict.decision.ts).toLocaleString() : '—'}
            {conflict.decision?.note ? <p>Note: {conflict.decision.note}</p> : null}
            <p>The decision is in the audit trail.</p>
          </div>
        ) : !canDecide ? (
          <div className="decision-banner auto">
            <strong>Read-only role.</strong> Sign in as an officer or admin to approve or reject this conflict.
          </div>
        ) : (
          <div className="decision">
            <label className="field">
              <span>Officer note (optional)</span>
              <textarea
                value={note}
                onChange={(e) => setNote(e.target.value)}
                rows={2}
                placeholder="Field verification reference, mutation number, reason…"
              />
            </label>
            <div className="decision-actions">
              <button className="btn primary" disabled={busy} onClick={() => onDecide(conflict, 'approve', note)}>
                Approve match
              </button>
              <button className="btn danger" disabled={busy} onClick={() => onDecide(conflict, 'reject', note)}>
                Reject
              </button>
            </div>
            <p className="hint">Decision is recorded against {officer || 'the duty officer'}.</p>
          </div>
        )
      ) : (
        <div className="decision-banner auto">
          <strong>Resolved by rule.</strong> No officer action is needed. See the audit trail for the exact change.
        </div>
      )}
    </div>
  )
}
