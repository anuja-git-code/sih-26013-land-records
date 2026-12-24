const SOURCES = [
  'Revenue parcels + register',
  'Municipal utility parcels',
  'Drone footprints',
  'Orthophoto + DSM/DTM',
  'Ground truth points',
  'GNSS control points',
]

const PROBLEMS = [
  {
    title: 'Every office keeps its own map',
    text: 'Revenue, municipal and survey teams draw the same parcel on different grids. When you overlay them, boundaries shift by metres.',
  },
  {
    title: 'Records disagree with each other',
    text: 'One survey number can sit on two parcels. Owner names are spelt in different ways. Register area does not match surveyed area.',
  },
  {
    title: 'Joining the data takes weeks',
    text: 'Officers open files from many departments and match parcels by hand. One ward can take weeks of manual work.',
  },
  {
    title: 'Mistakes leave no trace',
    text: 'When a boundary moves without a record, the original value is lost. That causes disputes and delays months later.',
  },
]

const STEPS = [
  {
    n: '01',
    title: 'Bring every source in',
    text: 'The system reads parcel maps, registers, drone data and survey points. It converts each source to one coordinate system.',
  },
  {
    n: '02',
    title: 'Read the imagery',
    text: 'It finds building shapes in the orthophoto and height data. Trees are rejected by checking colour and height together.',
  },
  {
    n: '03',
    title: 'Match each parcel and score it',
    text: 'Every parcel is matched across sources on shape, position, area and owner details. Each match gets a confidence score from 0 to 1.',
  },
  {
    n: '04',
    title: 'Resolve, review, record',
    text: 'Clear cases are fixed by rules. Doubtful cases go to the officer queue. Every change is written to an audit trail.',
  },
]

export default function Home({ user, navigate }) {
  const openApp = () => navigate(user ? '/dashboard' : '/login')

  return (
    <div className="public-site">
      <div className="gov-strip public">
        <span>Smart India Hackathon 2026 · Problem Statement 26013</span>
        <span className="gov-strip-tag">Prototype · synthetic data only</span>
      </div>

      <header className="public-header">
        <div className="public-brand">
          <span className="emblem dark" aria-hidden="true">
            <svg viewBox="0 0 32 32" width="28" height="28">
              <path d="M16 3l11 6v8c0 6.4-4.6 10.9-11 12C9.6 27.9 5 23.4 5 17V9l11-6z" fill="#f4b740" />
              <path d="M10 20l3-4 2.4 2.6L20 12l2 8H10z" fill="#0b2545" />
            </svg>
          </span>
          <div>
            <div className="public-brand-title">BhuSetu</div>
            <div className="public-brand-sub">Urban Land Records Harmonisation Portal</div>
          </div>
        </div>
        <nav className="public-nav">
          <a href="#why">Why it is needed</a>
          <a href="#how">How it works</a>
          <a href="#outcomes">What you get</a>
          <button className="btn primary" onClick={openApp}>
            {user ? 'Open dashboard' : 'Sign in'}
          </button>
        </nav>
      </header>

      <section className="hero">
        <div className="hero-copy">
          <span className="hero-kicker">Multi-source geospatial harmonisation</span>
          <h1>One trusted map for every land parcel.</h1>
          <p>
            BhuSetu joins land records from revenue, municipal, drone and survey sources into one clean layer. It converts
            coordinates, matches every parcel with a confidence score, resolves clear conflicts by rule, and sends only the
            doubtful cases to an officer.
          </p>
          <div className="hero-actions">
            <button className="btn primary large" onClick={openApp}>
              {user ? 'Open my dashboard' : 'Sign in to the portal'} <span aria-hidden="true">→</span>
            </button>
            <a className="btn outline large" href="#how">
              See how it works
            </a>
          </div>
          <div className="hero-points">
            <span>✓ No paid API</span>
            <span>✓ Works on open-source tools</span>
            <span>✓ Every change audited</span>
          </div>
        </div>

        <div className="hero-panel" aria-label="How sources combine into one layer">
          <div className="hero-panel-head">
            <span className="meta-label">Data flow</span>
            <span className="chip chip-ok">Live prototype</span>
          </div>
          <div className="hero-flow">
            <div className="hero-sources">
              {SOURCES.map((s) => (
                <span className="flow-chip" key={s}>
                  {s}
                </span>
              ))}
            </div>
            <div className="flow-arrow" aria-hidden="true">
              ↓
            </div>
            <div className="flow-stage">
              <strong>One working grid</strong>
              <span>All coordinates converted to EPSG:32643, then to WGS84 for the map</span>
            </div>
            <div className="flow-arrow" aria-hidden="true">
              ↓
            </div>
            <div className="flow-stage gate">
              <div className="flow-gate-row">
                <span className="legend-dot high" /> ≥ 0.80 · accept automatically
              </div>
              <div className="flow-gate-row">
                <span className="legend-dot medium" /> 0.60 – 0.80 · officer checks
              </div>
              <div className="flow-gate-row">
                <span className="legend-dot low" /> &lt; 0.60 · low confidence
              </div>
            </div>
            <div className="flow-arrow" aria-hidden="true">
              ↓
            </div>
            <div className="flow-result">
              <strong>Harmonised parcel layer</strong>
              <span>120 parcels · 1 clean map · full audit trail</span>
            </div>
          </div>
        </div>
      </section>

      <div className="public-notice">
        <strong>Demo notice:</strong> this portal uses a synthetic sample dataset built for SIH 2026. It does not hold real
        government land records.
      </div>

      <section className="public-section" id="why">
        <div className="section-head">
          <span className="hero-kicker">The problem</span>
          <h2>Why urban land records need this</h2>
          <p>Departments hold good data. The trouble starts when the data must work together.</p>
        </div>
        <div className="info-grid four">
          {PROBLEMS.map((item, idx) => (
            <article className="info-card" key={item.title}>
              <span className="info-num">{String(idx + 1).padStart(2, '0')}</span>
              <h3>{item.title}</h3>
              <p>{item.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="public-section tinted" id="how">
        <div className="section-head">
          <span className="hero-kicker">The method</span>
          <h2>How BhuSetu works</h2>
          <p>Four steps turn scattered sources into one parcel map. The whole run takes about 0.1 seconds.</p>
        </div>
        <div className="info-grid four">
          {STEPS.map((step) => (
            <article className="info-card step" key={step.n}>
              <span className="step-num">{step.n}</span>
              <h3>{step.title}</h3>
              <p>{step.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="public-section" id="outcomes">
        <div className="section-head">
          <span className="hero-kicker">What you get</span>
          <h2>Layered dashboards for each role</h2>
          <p>Sign in, pick your role, and the portal opens the dashboards you need.</p>
        </div>
        <div className="outcome-layout">
          <div className="role-cards">
            <article className="role-card">
              <span className="chip">Overview</span>
              <h3>Department dashboard</h3>
              <p>Parcel counts, auto-approval share, open conflicts and latest activity at a glance.</p>
            </article>
            <article className="role-card">
              <span className="chip">Map workbench</span>
              <h3>Live map and layers</h3>
              <p>Toggle each source, see confidence colours on the orthophoto, and inspect evidence for any conflict.</p>
            </article>
            <article className="role-card">
              <span className="chip">Conflict queue</span>
              <h3>Officer review desk</h3>
              <p>Open only the doubtful cases. Approve or reject with a note. The decision goes straight to the audit trail.</p>
            </article>
            <article className="role-card">
              <span className="chip">Audit &amp; reports</span>
              <h3>Traceable output</h3>
              <p>Read every change with actor, rule and confidence. Export the harmonised layer as GeoJSON.</p>
            </article>
          </div>

          <div className="outcome-stats">
            <div className="outcome-stat">
              <strong>0.84</strong>
              <span>mean confidence on the sample run</span>
            </div>
            <div className="outcome-stat">
              <strong>76 / 120</strong>
              <span>parcels accepted without manual work</span>
            </div>
            <div className="outcome-stat">
              <strong>56</strong>
              <span>conflicts sent to the officer queue</span>
            </div>
            <div className="outcome-stat">
              <strong>9</strong>
              <span>explicit rules, each with a written reason</span>
            </div>
          </div>
        </div>

        <div className="public-cta">
          <div>
            <h3>Ready to see the dashboards?</h3>
            <p>Choose a demo role on the sign-in page. No password is needed for this prototype.</p>
          </div>
          <button className="btn primary large" onClick={openApp}>
            {user ? 'Open dashboard' : 'Go to sign in'} <span aria-hidden="true">→</span>
          </button>
        </div>
      </section>

      <footer className="public-footer">
        <div>
          <strong>BhuSetu</strong> · Prototype for Smart India Hackathon 2026, Problem Statement 26013 — Automated Integration
          and Intelligent Harmonization of Multi-source Geospatial Data for Urban Land Record Management.
        </div>
        <div>Ministry of Rural Development · Department of Land Resources · Synthetic data only</div>
      </footer>
    </div>
  )
}
