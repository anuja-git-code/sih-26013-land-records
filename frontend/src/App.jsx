import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, num, pct } from './api'
import MapView from './components/MapView'
import ConflictList from './components/ConflictList'
import EvidencePanel from './components/EvidencePanel'
import AuditTrail from './components/AuditTrail'
import ReportPanel from './components/ReportPanel'

const SOURCE_LAYERS = [
  { key: 'revenue_parcels', label: 'Revenue parcels', source: 'Revenue register', color: '#2563eb' },
  { key: 'municipal_utility_parcels', label: 'Municipal utility parcels', source: 'Municipal GIS', color: '#7c3aed' },
  { key: 'drone_footprints', label: 'Drone footprints', source: 'Drone survey', color: '#0f766e' },
  { key: 'building_extraction', label: 'Extracted buildings', source: 'Ortho + DSM/DTM', color: '#f97316' },
  { key: 'ground_truth_points', label: 'Ground truth points', source: 'Field GT', color: '#b45309' },
  { key: 'gnss_control_points', label: 'GNSS control points', source: 'CORS-GNSS', color: '#be123c' },
  { key: 'harmonized_cadastral', label: 'Harmonised cadastral', source: 'Pipeline output', color: '#15803d' },
]

const DEFAULT_VISIBLE = {
  ortho: true,
  revenue_parcels: true,
  municipal_utility_parcels: false,
  drone_footprints: false,
  building_extraction: false,
  ground_truth_points: false,
  gnss_control_points: false,
  harmonized_cadastral: true,
}

export default function App() {
  const [dataset, setDataset] = useState(null)
  const [layers, setLayers] = useState({})
  const [raster, setRaster] = useState(null)
  const [visible, setVisible] = useState(DEFAULT_VISIBLE)
  const [harmonized, setHarmonized] = useState(null)
  const [conflicts, setConflicts] = useState([])
  const [rules, setRules] = useState([])
  const [audit, setAudit] = useState([])
  const [stats, setStats] = useState(null)
  const [selectedId, setSelectedId] = useState(null)
  const [tab, setTab] = useState('conflicts')
  const [filter, setFilter] = useState('open')
  const [officer, setOfficer] = useState('Ana Sathe')
  const [busy, setBusy] = useState(false)
  const [booting, setBooting] = useState(true)
  const [error, setError] = useState(null)
  const [toast, setToast] = useState(null)
  const [uploadLayer, setUploadLayer] = useState('revenue_parcels')

  const loadLayers = useCallback(async () => {
    const data = await api.layers()
    const byKey = {}
    for (const layer of data.layers) byKey[layer.key] = layer.geojson
    if (data.extracted) byKey.building_extraction = data.extracted
    setLayers(byKey)
    setRaster({ ...data.raster, url: data.ortho_url })
    if (data.harmonized) setHarmonized(data.harmonized)
    return data
  }, [])

  const loadResults = useCallback(async () => {
    const [conflictData, auditData, statsData] = await Promise.all([api.conflicts(), api.audit(), api.stats()])
    setConflicts(conflictData.conflicts)
    setRules(conflictData.rules || [])
    setAudit(auditData.entries)
    setStats(statsData)
    await loadLayers()
  }, [loadLayers])

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        let status = await api.status()
        if (!status.dataset_loaded) {
          await api.load()
          status = await api.status()
        }
        if (cancelled) return
        setDataset(status.dataset)
        await loadLayers()
        if (status.harmonized) await loadResults()
      } catch (err) {
        if (!cancelled) setError(`Could not reach the backend. ${err.message}`)
      } finally {
        if (!cancelled) setBooting(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [loadLayers, loadResults])

  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(null), 4200)
    return () => clearTimeout(timer)
  }, [toast])

  const runHarmonization = async () => {
    setBusy(true)
    setError(null)
    try {
      const result = await api.harmonize()
      setHarmonized(result.harmonized)
      setLayers((prev) => ({ ...prev, building_extraction: result.extracted }))
      setConflicts(result.conflicts)
      setRules(result.rules)
      setAudit(result.audit)
      setStats(result.stats)
      setVisible((prev) => ({ ...prev, harmonized_cadastral: true }))
      setFilter('open')
      setToast(`Harmonised ${result.stats.parcels} parcels in ${result.stats.elapsed_ms} ms · ${result.stats.conflicts_open} items for officer review`)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const decide = async (conflict, action, note) => {
    setBusy(true)
    setError(null)
    try {
      const response = await api.decide(conflict.id, action, officer, note)
      setConflicts((prev) => prev.map((c) => (c.id === conflict.id ? response.conflict : c)))
      setAudit((prev) => [...prev, response.audit_entry])
      setStats(response.stats)
      if (response.parcel) {
        setHarmonized((prev) => ({
          ...prev,
          features: prev.features.map((f) => (f.id === response.parcel.id ? response.parcel : f)),
        }))
      }
      setToast(`${action === 'approve' ? 'Approved' : 'Rejected'} ${conflict.id} · audit entry ${response.audit_entry.id}`)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const onUpload = async (file) => {
    if (!file) return
    setBusy(true)
    setError(null)
    try {
      const res = await api.upload(uploadLayer, file)
      await loadLayers()
      setToast(`Loaded ${res.count} features into ${res.layer} (${res.declared_crs}). Run harmonisation again.`)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const openConflicts = useMemo(() => conflicts.filter((c) => c.requires_human && c.status === 'open'), [conflicts])
  const autoResolved = useMemo(() => conflicts.filter((c) => !c.requires_human), [conflicts])
  const selected = useMemo(() => conflicts.find((c) => c.id === selectedId) || null, [conflicts, selectedId])

  const onSelect = (conflict) => {
    setSelectedId(conflict.id)
    setTab('conflicts')
  }

  const toggle = (key) => setVisible((prev) => ({ ...prev, [key]: !prev[key] }))

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <div className="emblem" aria-hidden="true">
            <svg viewBox="0 0 32 32" width="26" height="26">
              <path d="M16 3l11 6v8c0 6.4-4.6 10.9-11 12C9.6 27.9 5 23.4 5 17V9l11-6z" fill="#f4b740" opacity="0.95" />
              <path d="M10 20l3-4 2.4 2.6L20 12l2 8H10z" fill="#0b2545" />
            </svg>
          </div>
          <div>
            <div className="brand-title">BhuSetu <span>Geo-Harmonisation Console</span></div>
            <div className="brand-sub">Automated integration of multi-source geospatial data for urban land records · SIH 2026 · PS 26013</div>
          </div>
        </div>
        <div className="topbar-meta">
          <div className="meta-item">
            <span className="meta-label">Site</span>
            <span className="meta-value">{dataset?.site || 'Synthetic demo site'}</span>
          </div>
          <label className="officer-field">
            <span className="meta-label">Officer on duty</span>
            <input value={officer} onChange={(e) => setOfficer(e.target.value)} aria-label="Officer name" />
          </label>
          <a className="btn ghost" href="/api/harmonized.geojson" download>
            Export GeoJSON
          </a>
        </div>
      </header>

      <div className="workspace">
        <aside className="panel left-panel">
          <section className="card">
            <div className="card-head">
              <h2>Dataset</h2>
              <span className={`chip ${dataset ? 'chip-ok' : ''}`}>{dataset ? 'Loaded' : 'Not loaded'}</span>
            </div>
            <div className="dataset-name">{dataset?.name || 'urban_multisource_demo'}</div>
            <div className="dataset-sub">
              {dataset ? `${dataset.parcel_count} parcels · ${dataset.record_count} revenue records · ${dataset.layers.length} sources` : 'Loading sample dataset…'}
            </div>
            <button className="btn primary wide" onClick={runHarmonization} disabled={busy || booting}>
              {busy ? 'Working…' : stats ? 'Run harmonisation again' : 'Run harmonisation'}
            </button>
            <div className="run-note">
              {stats ? `Last run ${stats.elapsed_ms} ms · ${stats.layers_ingested} sources · ${stats.extraction.footprints} footprints extracted` : 'CRS normalisation → feature extraction → matching → conflict rules'}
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
                  <input type="checkbox" checked={!!visible.ortho} onChange={() => toggle('ortho')} />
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
                        onChange={() => toggle(layer.key)}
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
            <details className="upload">
              <summary>Add a source file (.geojson)</summary>
              <div className="upload-row">
                <select value={uploadLayer} onChange={(e) => setUploadLayer(e.target.value)}>
                  {SOURCE_LAYERS.filter((l) => !['building_extraction', 'harmonized_cadastral'].includes(l.key)).map((l) => (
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
              <p className="hint">Unknown CRS? Add a <code>crs</code> member to the file. Defaults to the layer CRS.</p>
            </details>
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

          {dataset?.injected_defects && (
            <section className="card defects">
              <div className="card-head">
                <h2>Defects in sample</h2>
              </div>
              <div className="defect-grid">
                {Object.entries(dataset.injected_defects).map(([k, v]) => (
                  <div key={k} className="defect">
                    <span>{k.replaceAll('_', ' ')}</span>
                    <strong>{v}</strong>
                  </div>
                ))}
              </div>
            </section>
          )}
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
          {error && (
            <div className="error-banner" role="alert">
              {error}
              <button onClick={() => setError(null)} aria-label="Dismiss">
                ✕
              </button>
            </div>
          )}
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
                  onClose={() => setSelectedId(null)}
                  onDecide={decide}
                  officer={officer}
                  busy={busy}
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

      {toast && <div className="toast">{toast}</div>}
    </div>
  )
}
