import { ROLES, initials } from '../auth'

const NAV = [
  { path: '/dashboard', label: 'Overview', mark: '▦' },
  { path: '/workbench', label: 'Map workbench', mark: '◈' },
  { path: '/conflicts', label: 'Conflict queue', mark: '⚑', badge: 'open' },
  { path: '/sources', label: 'Data sources', mark: '▤' },
  { path: '/audit', label: 'Audit trail', mark: '✎', badge: 'audit' },
  { path: '/reports', label: 'Reports', mark: '◫' },
]

function Emblem() {
  return (
    <span className="emblem" aria-hidden="true">
      <svg viewBox="0 0 32 32" width="26" height="26">
        <path d="M16 3l11 6v8c0 6.4-4.6 10.9-11 12C9.6 27.9 5 23.4 5 17V9l11-6z" fill="#f4b740" opacity="0.95" />
        <path d="M10 20l3-4 2.4 2.6L20 12l2 8H10z" fill="#0b2545" />
      </svg>
    </span>
  )
}

export default function Shell({
  user,
  path,
  navigate,
  onLogout,
  dataset,
  openCount,
  auditCount,
  error,
  onDismissError,
  flush = false,
  children,
}) {
  const role = ROLES[user.role] || ROLES.viewer

  return (
    <div className="portal">
      <div className="gov-strip">
        <span>Land records modernisation · multi-source geospatial integration</span>
        <span className="gov-strip-tag">Prototype · synthetic data</span>
      </div>

      <header className="topbar">
        <button className="brand brand-btn" onClick={() => navigate('/dashboard')} aria-label="Go to overview">
          <Emblem />
          <span className="brand-text">
            <span className="brand-title">
              BhuSetu <span>Geo-Harmonisation Console</span>
            </span>
            <span className="brand-sub">
              Automated integration of multi-source geospatial data for urban land records · SIH 2026 · PS 26013
            </span>
          </span>
        </button>

        <div className="topbar-meta">
          <div className="meta-item">
            <span className="meta-label">Site</span>
            <span className="meta-value">{dataset?.site || 'Synthetic demo site'}</span>
          </div>
          <div className="user-chip" title={`${role.label} — ${role.summary}`}>
            <span className="user-avatar" aria-hidden="true">
              {initials(user.name)}
            </span>
            <span className="user-text">
              <span className="user-name">{user.name}</span>
              <span className="user-role">{role.label}</span>
            </span>
          </div>
          <a className="btn ghost" href="/api/harmonized.geojson" download>
            Export GeoJSON
          </a>
          <button className="btn ghost" onClick={onLogout}>
            Sign out
          </button>
        </div>
      </header>

      <div className="portal-body">
        <aside className="sidenav" aria-label="Dashboard sections">
          <nav>
            {NAV.map((item) => {
              const active = path === item.path
              const count = item.badge === 'open' ? openCount : item.badge === 'audit' ? auditCount : null
              return (
                <button
                  key={item.path}
                  className={`nav-item ${active ? 'active' : ''}`}
                  onClick={() => navigate(item.path)}
                  aria-current={active ? 'page' : undefined}
                >
                  <span className="nav-mark" aria-hidden="true">
                    {item.mark}
                  </span>
                  <span className="nav-label">{item.label}</span>
                  {count !== null && <span className="nav-badge">{count}</span>}
                </button>
              )
            })}
          </nav>

          <div className="sidenav-foot">
            <div className="sidenav-card">
              <span className="meta-label">Dataset</span>
              <strong>{dataset?.name || 'urban_multisource_demo'}</strong>
              <span className="sidenav-foot-sub">
                {dataset ? `${dataset.parcel_count} parcels · ${dataset.layers.length} sources` : 'Sample data'}
              </span>
            </div>
            <div className={`role-note ${role.canEdit ? '' : 'readonly'}`}>
              <strong>{role.canEdit ? 'Edit access' : 'Read-only access'}</strong>
              <span>{role.summary}</span>
            </div>
          </div>
        </aside>

        {error && (
          <div className="error-banner global" role="alert">
            {error}
            <button onClick={onDismissError} aria-label="Dismiss">
              ✕
            </button>
          </div>
        )}

        <main className={`page-area ${flush ? 'flush' : ''}`}>{children}</main>
      </div>
    </div>
  )
}
