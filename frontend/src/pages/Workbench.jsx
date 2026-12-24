import { useEffect, useState } from 'react'
import { num, pct } from '../api'
import MapView from '../components/MapView'
import ConflictList from '../components/ConflictList'
import EvidencePanel from '../components/EvidencePanel'
import AuditTrail from '../components/AuditTrail'
import ReportPanel from '../components/ReportPanel'

const SOURCE_LAYERS = [
  { key: 'revenue_parcels', label: 'Revenue parcels', source: 'Revenue register', color: '#2563eb' },
  { key: 'municipal_utility_parcels', label: 'Municipal utility parcels', source: 'Municipal GIS', color: '#7c3aed' },
  { key: 'drone_footprints', label: 'Drone footprints', source: 'Drone survey', color: '#0f766e' },
  { key: 'building_extraction', label: 'Extracted buildings', source: 'Ortho + DSM/DTM', color: '#f97316' },
  { key: 'ground_truth_points', label: 'Ground truth points', source: 'Field GT', color: '#b45309' },
  { key: 'gnss_control_points', label: 'GNSS control points', source: 'CORS-GNSS', color: '#be123c' },
  { key: 'harmonized_cadastral', label: 'Harmonised cadastral', source: 'Pipeline output', color: '#15803d' },
]

const UPLOADABLE = SOURCE_LAYERS.filter((l) => !['building_extraction', 'harmonized_cadastral'].includes(l.key))

export default function Workbench({
  dataset,
  layers,
  raster,
  visible,
  onToggle,
  harmonized,
  conflicts,
  rules,
  audit,
  stats,
  selectedId,
  selected,
  openConflicts,
  autoResolved,
  filter,
  setFilter,
  busy,
  booting,
  canEdit,
  user,
  onRun,
  onDecide,
  onSelect,
  onClose,
  onUpload,
  uploadLayer,
  setUploadLayer,
  navigate,
}) {
  const [tab, setTab] = useState('conflicts')

  useEffect(() => {
    if (selectedId) setTab('conflicts')
  }, [selectedId])

  return (
    <div className="workspace">
      <aside className="panel left-panel">
        <section className="card">
          <div className="card-head">
            <h2>Dataset</h2>
            <span className={`chip ${dataset ? 'chip-ok' : ''}`}>{dataset ? 'Loaded' : 'Not loaded'}</span>
          </div>
          <div className="dataset-name">{dataset?.name || 'urban_multisource_demo'}</div>
          <div className="dataset-sub">
            {dataset
              ? `${dataset.parcel_count} parcels · ${dataset.record_count} revenue records · ${dataset.layers.length} sources`
              : 'Loading sample dataset…'}
          </div>
          {canEdit ? (
            <button className="btn primary wide" onClick={onRun} disabled={busy || booting}>
              {busy ? 'Working…' : stats ? 'Run harmonisation again' : 'Run harmonisation'}
            </button>
          ) : (
            <p className="readonly-note">Read-only role. Run harmonisation is disabled.</p>
          )}
          <div className="run-note">
            {stats
              ? `Last run ${stats.elapsed_ms} ms · ${stats.layers_ingested} sources · ${stats.extraction.footprints} footprints extracted`
              : 'CRS normalisation → feature extraction → matching → conflict rules'}
          </div>
        </section>

        <section className="kpis">
          <div className="kpi">
            <span className="kpi-value">{stats ? stats.parcels : '—'}</span>
            <span className="kpi-label">Harmonised parcels</span>
          </div>
          <div className="kpi">
            <span className="kpi-value">{stats ? pct(stats.auto_approved / stats.parcels) : '—'}</span>
            <span className="kpi-label">Auto-approved</span>
          </div>
          <div className="kpi warn">
            <span className="kpi-value">{stats ? openConflicts.length : '—'}</span>
            <span className="kpi-label">Open conflicts</span>
          </div>
          <div className="kpi">
            <span className="kpi-value">{stats ? num(stats.mean_confidence, 2) : '—'}</span>
            <span className="kpi-label">Mean confidence</span>
          </div>
        </section>

        <section className="card">
          <div className="card-head">
            <h2>Layers</h2>
            <span className="chip">{Object.keys(layers).length} available</span>
          </div>
          <ul className="layer-list">
            <li>
              <label className="layer-row">
                <input type="checkbox" checked={!!visible.ortho} onChange={() => onToggle('ortho')} />
                <span className="swatch ortho" />
                <span className="layer-name">
                  Orthophoto tile
                  <small>EPSG:32643 · GeoTIFF</small>
                </span>
              </label>
            </li>
            {SOURCE_LAYERS.map((layer) => {
              const geo = layer.key === 'harmonized_cadastral' ? harmonized || layers[layer.key] : layers[layer.key]
              const count = geo?.features?.length
              const sourceMeta = dataset?.layers?.find((l) => l.key === layer.key)
              return (
                <li key={layer.key}>
                  <label className={`layer-row ${geo ? '' : 'disabled'}`}>
                    <input
                      type="checkbox"
                      disabled={!geo}
                      checked={!!visible[layer.key] && !!geo}
                      onChange={() => onToggle(layer.key)}
                    />
                    <span className="swatch" style={{ background: layer.color }} />
                    <span className="layer-name">
                      {layer.label}
                      <small>
                        {sourceMeta?.declared_crs || layer.source}
                        {count !== undefined ? ` · ${count}` : ''}
                      </small>
                    </span>
                  </label>
                </li>
              )
            })}
          </ul>
          {canEdit ? (
            <details className="upload">
              <summary>Add a source file (.geojson)</summary>
              <div className="upload-row">
                <select value={uploadLayer} onChange={(e) => setUploadLayer(e.target.value)}>
                  {UPLOADABLE.map((l) => (
                    <option key={l.key} value={l.key}>
                      {l.label}
                    </option>
                  ))}
                </select>
                <input
                  type="file"
                  accept=".geojson,.json,application/geo+json"
                  onChange={(e) => onUpload(e.target.files?.[0])}
                />
              </div>
              <p className="hint">
                Unknown CRS? Add a <code>crs</code> member to the file. Defaults to the layer CRS.
              </p>
            </details>
          ) : (
            <p className="hint">Read-only role: uploading a source file is disabled.</p>
          )}
        </section>

        <section className="card">
          <div className="card-head">
            <h2>Confidence</h2>
          </div>
          <ul className="legend">
            <li>
              <span className="legend-dot high" /> ≥ 0.80 · auto-approved
            </li>
            <li>
              <span className="legend-dot medium" /> 0.60 – 0.80 · officer check
            </li>
            <li>
              <span className="legend-dot low" /> &lt; 0.60 · review required
            </li>
          </ul>
          <div className="legend-extra">
            <span className="line-sample dashed" /> source geometry
            <span className="line-sample solid" /> harmonised geometry
          </div>
        </section>
      </aside>

      <main className="map-wrap">
        <MapView
          layers={layers}
          visible={visible}
          raster={raster}
          harmonized={harmonized}
          selectedConflict={selected}
        />
        <div className="map-overlay">
          <span className="map-badge">Working CRS · EPSG:32643</span>
          {stats && <span className="map-badge">Last run · {stats.elapsed_ms} ms</span>}
        </div>
      </main>

      <aside className="panel right-panel">
        <div className="tabs">
          <button className={tab === 'conflicts' ? 'active' : ''} onClick={() => setTab('conflicts')}>
            Conflicts <span>{openConflicts.length}</span>
          </button>
          <button className={tab === 'audit' ? 'active' : ''} onClick={() => setTab('audit')}>
            Audit trail <span>{audit.length}</span>
          </button>
          <button className={tab === 'report' ? 'active' : ''} onClick={() => setTab('report')}>
            Report
          </button>
        </div>

        <div className="tab-body">
          {tab === 'conflicts' &&
            (selected ? (
              <EvidencePanel
                conflict={selected}
                onClose={onClose}
                onDecide={onDecide}
                onShowOnMap={null}
                officer={user.name}
                busy={busy}
                canDecide={canEdit}
              />
            ) : (
              <ConflictList
                conflicts={conflicts}
                filter={filter}
                setFilter={setFilter}
                onSelect={onSelect}
                selectedId={selectedId}
                hasRun={!!stats}
                autoResolved={autoResolved}
              />
            ))}
          {tab === 'audit' && <AuditTrail entries={audit} />}
          {tab === 'report' && <ReportPanel stats={stats} dataset={dataset} rules={rules} conflicts={conflicts} />}
        </div>
      </aside>
    </div>
  )
}
