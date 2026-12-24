import AuditTrail from '../components/AuditTrail'

export default function Audit({ audit, navigate }) {
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="page-kicker">Traceability</span>
          <h1>Audit trail</h1>
          <p className="page-sub">
            Every change is recorded with the actor, the parcel, the rule, the source it came from and the confidence score.
            Newest entries are on top. Search by parcel, source, reason or rule.
          </p>
        </div>
        <div className="page-actions">
          <span className="chip">{audit.length} entries</span>
          <button className="btn outline" onClick={() => navigate('/reports')}>
            Open report
          </button>
        </div>
      </div>

      <section className="card page-card">
        <AuditTrail entries={audit} />
      </section>
    </div>
  )
}
