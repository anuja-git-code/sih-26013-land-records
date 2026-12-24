import ConflictList from '../components/ConflictList'
import EvidencePanel from '../components/EvidencePanel'

export default function Conflicts({
  conflicts,
  rules,
  filter,
  setFilter,
  selected,
  selectedId,
  onSelect,
  onClose,
  onDecide,
  onShowOnMap,
  officer,
  busy,
  canEdit,
  hasRun,
  autoResolved,
}) {
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="page-kicker">Officer review desk</span>
          <h1>Conflict queue</h1>
          <p className="page-sub">
            Only the doubtful matches appear here. Safe fixes are resolved by rule and written to the audit trail. Open an
            item to see the evidence from each source.
          </p>
        </div>
        <div className="page-actions">
          <span className="chip">{rules.length} rules active</span>
        </div>
      </div>

      <div className="queue-layout">
        <section className="card queue-card">
          <div className="card-head">
            <h2>Queue</h2>
            <span className="chip">{conflicts.length} items</span>
          </div>
          <ConflictList
            conflicts={conflicts}
            filter={filter}
            setFilter={setFilter}
            onSelect={onSelect}
            selectedId={selectedId}
            hasRun={hasRun}
            autoResolved={autoResolved}
          />
        </section>

        <section className="card evidence-card-wrap">
          {selected ? (
            <EvidencePanel
              conflict={selected}
              onClose={onClose}
              onDecide={onDecide}
              onShowOnMap={onShowOnMap}
              officer={officer}
              busy={busy}
              canDecide={canEdit}
            />
          ) : (
            <div className="empty-state">
              <div className="empty-mark">⚑</div>
              <h3>Select a conflict</h3>
              <p>Pick an item from the queue. You will see the rule, the metrics, the attributes from each source and the
                system suggestion.</p>
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
