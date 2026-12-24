import { useMemo } from 'react'

const humanize = (value) => String(value ?? '').replaceAll('_', ' ')

const UPLOADABLE = [
  { key: 'revenue_parcels', label: 'Revenue parcels' },
  { key: 'municipal_utility_parcels', label: 'Municipal utility parcels' },
  { key: 'drone_footprints', label: 'Drone footprints' },
  { key: 'ground_truth_points', label: 'Ground truth points' },
  { key: 'gnss_control_points', label: 'GNSS control points' },
]

const HANDLING = {
  revenue_parcels: 'Projected from WGS84 to UTM 43N. Joined to the revenue register by survey number.',
  municipal_utility_parcels: 'Local engineering grid projected to UTM 43N. Legacy offset of 12.4 m / −7.8 m removed before matching.',
  drone_footprints: 'Already in UTM 43N. Compared with buildings extracted from the orthophoto and height data.',
  ground_truth_points: 'WGS84 points projected to UTM 43N. Used to check the extracted building positions.',
  gnss_control_points: 'WGS84 points projected to UTM 43N. Checked against revenue parcel corners.',
  building_extraction: 'Built from the orthophoto and DSM/DTM. Trees are rejected by colour and height.',
}

export default function Sources({
  dataset,
  layers,
  stats,
  uploadLayer,
  setUploadLayer,
  onUpload,
  busy,
  canEdit,
}) {
  const featureCounts = useMemo(() => {
    const out = {}
    for (const [key, geo] of Object.entries(layers)) out[key] = geo?.features?.length ?? 0
    return out
  }, [layers])

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="page-kicker">Data pipeline input</span>
          <h1>Data sources</h1>
          <p className="page-sub">
            Six sources arrive in three coordinate systems. BhuSetu converts each one to the working grid (EPSG:32643)
            before it matches parcels. You can replace a source with your own GeoJSON file.
          </p>
        </div>
        <div className="page-actions">
          <span className="chip chip-ok">Dataset loaded</span>
        </div>
      </div>

      <div className="sources-layout">
        <section className="card">
          <div className="card-head">
            <h2>Sources in the dataset</h2>
            <span className="chip">{dataset?.layers?.length ?? 0} vector · 3 raster</span>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Source</th>
                  <th>Coordinate system</th>
                  <th>Features</th>
                  <th>How BhuSetu handles it</th>
                </tr>
              </thead>
              <tbody>
                {(dataset?.layers || []).map((layer) => (
                  <tr key={layer.key}>
                    <td>
                      <span className="source-cell">
                        <span className="swatch" style={{ background: layer.colour }} />
                        <span>
                          <strong>{layer.label}</strong>
                          <small>{layer.key}</small>
                        </span>
                      </span>
                    </td>
                    <td>
                      <code>{layer.declared_crs}</code>
                    </td>
                    <td>{featureCounts[layer.key] ?? layer.count}</td>
                    <td className="cell-text">{HANDLING[layer.key] || 'Projected to the working grid.'}</td>
                  </tr>
                ))}
                <tr>
                  <td>
                    <span className="source-cell">
                      <span className="swatch" style={{ background: '#f97316' }} />
                      <span>
                        <strong>Orthophoto + DSM/DTM</strong>
                        <small>ortho.tif · dsm.tif · dtm.tif</small>
                      </span>
                    </span>
                  </td>
                  <td>
                    <code>EPSG:32643</code>
                  </td>
                  <td>{stats?.extraction?.footprints ?? '—'}</td>
                  <td className="cell-text">{HANDLING.building_extraction}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <div className="side-stack">
          <section className="card">
            <div className="card-head">
              <h2>Add a source file</h2>
              <span className="chip">GeoJSON</span>
            </div>
            {canEdit ? (
              <>
                <label className="field plain">
                  <span>Replace which source?</span>
                  <select value={uploadLayer} onChange={(e) => setUploadLayer(e.target.value)}>
                    {UPLOADABLE.map((l) => (
                      <option key={l.key} value={l.key}>
                        {l.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="file-drop">
                  <input
                    type="file"
                    accept=".geojson,.json,application/geo+json"
                    onChange={(e) => onUpload(e.target.files?.[0])}
                    disabled={busy}
                  />
                  <span className="file-drop-mark">＋</span>
                  <span>
                    <strong>Choose a .geojson file</strong>
                    <small>BhuSetu checks the CRS and field names, then replaces the selected layer.</small>
                  </span>
                </label>
                <p className="hint">
                  Unknown CRS? Add a <code>crs</code> member to the file. Without one, the layer default is used. After an
                  upload, run harmonisation again.
                </p>
              </>
            ) : (
              <p className="readonly-note">Your role is read only. An admin or officer can upload source files.</p>
            )}
          </section>

          <section className="card">
            <div className="card-head">
              <h2>Defects in the sample</h2>
              <span className="chip">Injected on purpose</span>
            </div>
            <div className="defect-grid">
              {Object.entries(dataset?.injected_defects || {}).map(([key, value]) => (
                <div className="defect" key={key}>
                  <span>{humanize(key)}</span>
                  <strong>{value}</strong>
                </div>
              ))}
            </div>
            <p className="hint">
              Every defect is recorded in the metadata. This lets the demo show each rule with a known answer.
            </p>
          </section>

          <section className="card">
            <div className="card-head">
              <h2>Sample provenance</h2>
            </div>
            <ul className="plain-list">
              <li>
                <span>Dataset</span>
                <strong>{dataset?.name || 'urban_multisource_demo'}</strong>
              </li>
              <li>
                <span>Seed</span>
                <strong>{dataset?.seed || 26013}</strong>
              </li>
              <li>
                <span>Parcels</span>
                <strong>{dataset?.parcel_count ?? '—'}</strong>
              </li>
              <li>
                <span>Revenue records</span>
                <strong>{dataset?.record_count ?? '—'}</strong>
              </li>
              <li>
                <span>Data type</span>
                <strong>Synthetic · no restricted data</strong>
              </li>
            </ul>
          </section>
        </div>
      </div>
    </div>
  )
}
