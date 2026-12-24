import { num, pct } from '../api'

const humanize = (value) => String(value ?? '').replaceAll('_', ' ')

export default function ReportPanel({ stats, dataset, rules, conflicts }) {
  if (!stats) {
    return (
      <div className="empty-state">
        <div className="empty-mark">▤</div>
        <h3>Report is empty</h3>
        <p>Run harmonisation to produce the integration report.</p>
      </div>
    )
  }

  const byType = conflicts.reduce((acc, c) => {
    acc[c.type] = (acc[c.type] || 0) + 1
    return acc
  }, {})

  const controls = stats.control_check || {}
  const validation = stats.building_validation || {}
  const extraction = stats.extraction || {}

  return (
    <div className="report">
      <section>
        <h3>Integration summary</h3>
        <dl className="report-grid">
          <div><dt>Parcels harmonised</dt><dd>{stats.parcels}</dd></div>
          <div><dt>Matched to municipal</dt><dd>{stats.matched}</dd></div>
          <div><dt>Auto-approved</dt><dd>{stats.auto_approved} <em>({pct(stats.auto_approved / stats.parcels)})</em></dd></div>
          <div><dt>Needs officer review</dt><dd>{stats.needs_review}</dd></div>
          <div><dt>Mean confidence</dt><dd>{num(stats.mean_confidence, 2)}</dd></div>
          <div><dt>Run time</dt><dd>{stats.elapsed_ms} ms</dd></div>
          <div><dt>Open conflicts</dt><dd>{stats.conflicts_open}</dd></div>
          <div><dt>Auto-resolved</dt><dd>{stats.conflicts_auto_resolved}</dd></div>
        </dl>
      </section>

      <section>
        <h3>Sources and coordinate reference systems</h3>
        <ul className="source-table">
          {(dataset?.layers || []).map((layer) => (
            <li key={layer.key}>
              <span className="swatch" style={{ background: layer.colour }} />
              <span className="source-name">{layer.label}</span>
              <span className="mono">{layer.declared_crs}</span>
              <span className="arrow">→</span>
              <span className="mono">EPSG:32643</span>
              <span className="count">{layer.count}</span>
            </li>
          ))}
          <li>
            <span className="swatch" style={{ background: '#f97316' }} />
            <span className="source-name">Ortho + DSM/DTM extraction</span>
            <span className="mono">raster (EPSG:32643)</span>
            <span className="arrow">→</span>
            <span className="mono">vector</span>
            <span className="count">{extraction.footprints}</span>
          </li>
        </ul>
      </section>

      <section>
        <h3>Feature extraction &amp; validation</h3>
        <dl className="report-grid">
          <div><dt>Buildings extracted</dt><dd>{extraction.footprints}</dd></div>
          <div><dt>nDSM threshold</dt><dd>{extraction.ndsm_threshold_m} m</dd></div>
          <div><dt>Vegetation pixels rejected</dt><dd>{extraction.vegetation_rejected_px}</dd></div>
          <div><dt>Small polygons rejected</dt><dd>{extraction.polygons_rejected_small}</dd></div>
          <div><dt>Drone footprints matched</dt><dd>{validation.matched} / {validation.drone_count}</dd></div>
          <div><dt>Mean IoU vs drone</dt><dd>{num(validation.mean_iou, 2)}</dd></div>
          <div><dt>Height agreement</dt><dd>{num(validation.height_agreement, 2)}</dd></div>
          <div><dt>GT residual (mean)</dt><dd>{controls.gt_vs_extracted?.mean_offset_m ?? '—'} m</dd></div>
          <div><dt>GNSS residual (mean)</dt><dd>{controls.gnss_vs_revenue?.mean_offset_m ?? '—'} m</dd></div>
        </dl>
      </section>

      <section>
        <h3>Pipeline timing</h3>
        <ul className="timing-list">
          {(stats.timings || []).map((step) => (
            <li key={step.step}>
              <span>{step.label}</span>
              <span className="timing-bar">
                <span style={{ width: `${Math.max(3, (step.ms / stats.elapsed_ms) * 100)}%` }} />
              </span>
              <span className="mono">{step.ms} ms</span>
            </li>
          ))}
        </ul>
      </section>

      <section>
        <h3>Conflict types found</h3>
        <ul className="type-list">
          {Object.entries(byType).map(([type, count]) => (
            <li key={type}>
              <span>{humanize(type)}</span>
              <strong>{count}</strong>
            </li>
          ))}
        </ul>
      </section>

      <section>
        <h3>Resolution rules</h3>
        <ul className="rule-list">
          {rules.map((rule) => (
            <li key={rule.code}>
              <div className="rule-head">
                <code>{rule.code}</code>
                <strong>{rule.name}</strong>
                <span className={`chip tiny ${rule.auto ? 'ok' : 'warn'}`}>{rule.auto ? 'can auto-resolve' : 'officer decides'}</span>
              </div>
              <p>{rule.text}</p>
            </li>
          ))}
        </ul>
      </section>

      <section>
        <h3>Sample data provenance</h3>
        <p className="provenance-note">
          All layers are synthetic and generated locally with seed {dataset?.seed || 26013}. No restricted government data is used.
          Defects are injected on purpose so every rule can be shown live.
        </p>
        <div className="defect-grid compact">
          {Object.entries(dataset?.injected_defects || {}).map(([key, value]) => (
            <div className="defect" key={key}>
              <span>{humanize(key)}</span>
              <strong>{value}</strong>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
