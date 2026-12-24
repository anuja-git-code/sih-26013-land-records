import ReportPanel from '../components/ReportPanel'

export default function Reports({ stats, dataset, rules, conflicts, navigate }) {
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="page-kicker">Integration output</span>
          <h1>Reports</h1>
          <p className="page-sub">
            Run summary, source coordinate handling, building extraction quality, pipeline timing and the full rule
            catalogue.
          </p>
        </div>
        <div className="page-actions">
          <a className="btn primary" href="/api/harmonized.geojson" download>
            Export GeoJSON
          </a>
          <button className="btn outline" onClick={() => navigate('/workbench')}>
            Open map workbench
          </button>
        </div>
      </div>

      <section className="card page-card report-card">
        <ReportPanel stats={stats} dataset={dataset} rules={rules} conflicts={conflicts} />
      </section>
    </div>
  )
}
