import { useState } from 'react'
import { DEMO_ACCOUNTS, ROLES, initials } from '../auth'

export default function Login({ onLogin, user, navigate }) {
  const [name, setName] = useState(user?.name || '')
  const [role, setRole] = useState(user?.role || 'officer')
  const [error, setError] = useState('')

  const signIn = (who, selectedRole) => {
    const finalName = String(who || '').trim()
    if (finalName.length < 2) {
      setError('Type your name first, or pick a demo account below.')
      return
    }
    setError('')
    onLogin({ name: finalName, role: selectedRole || role, email: `${who === finalName ? finalName.toLowerCase().replace(/\s+/g, '.') : 'demo'}@bhusetu.demo` })
  }

  return (
    <div className="login-page">
      <div className="gov-strip public">
        <span>Smart India Hackathon 2026 · Problem Statement 26013</span>
        <span className="gov-strip-tag">Prototype · synthetic data only</span>
      </div>

      <div className="login-grid">
        <section className="login-side">
          <button className="login-back" onClick={() => navigate('/')}>
            ← Back to home
          </button>
          <div className="login-brand">
            <span className="emblem dark" aria-hidden="true">
              <svg viewBox="0 0 32 32" width="30" height="30">
                <path d="M16 3l11 6v8c0 6.4-4.6 10.9-11 12C9.6 27.9 5 23.4 5 17V9l11-6z" fill="#f4b740" />
                <path d="M10 20l3-4 2.4 2.6L20 12l2 8H10z" fill="#0b2545" />
              </svg>
            </span>
            <div>
              <div className="public-brand-title">BhuSetu Portal</div>
              <div className="public-brand-sub">Urban Land Records Harmonisation</div>
            </div>
          </div>
          <h1>Sign in to open your dashboards.</h1>
          <p>
            This portal has separate pages for each part of the work: overview, map, conflict queue, sources, audit trail
            and reports. Your role decides what you can change.
          </p>
          <ul className="login-list">
            <li>
              <strong>Admin and officer</strong> can run harmonisation, upload sources and decide conflicts.
            </li>
            <li>
              <strong>Reviewer</strong> sees every dashboard in read-only mode.
            </li>
            <li>Every decision is recorded in the audit trail with your name.</li>
          </ul>
          <div className="login-note">
            <strong>Demo sign-in.</strong> This prototype has no password check and no user database. Pick a role below to
            see how the layered portal behaves.
          </div>
        </section>

        <section className="login-card">
          <h2>Sign in</h2>
          <p className="login-card-sub">Choose a demo account, or enter your name and pick a role.</p>

          <div className="demo-accounts">
            {DEMO_ACCOUNTS.map((account) => (
              <button key={account.id} className="demo-account" onClick={() => signIn(account.name, account.role)}>
                <span className="account-avatar" aria-hidden="true">
                  {initials(account.name)}
                </span>
                <span className="account-text">
                  <strong>
                    {account.name} <span className="account-role">{ROLES[account.role].label}</span>
                  </strong>
                  <span>{account.note}</span>
                </span>
                <span className="account-go" aria-hidden="true">
                  →
                </span>
              </button>
            ))}
          </div>

          <div className="login-divider">
            <span>or sign in with your name</span>
          </div>

          <form
            className="login-form"
            onSubmit={(e) => {
              e.preventDefault()
              signIn(name, role)
            }}
          >
            <label className="field plain">
              <span>Full name</span>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Ana Sathe"
                autoComplete="name"
              />
            </label>
            <label className="field plain">
              <span>Role</span>
              <select value={role} onChange={(e) => setRole(e.target.value)}>
                {Object.values(ROLES).map((r) => (
                  <option key={r.key} value={r.key}>
                    {r.label}
                  </option>
                ))}
              </select>
            </label>
            <p className="login-role-note">{ROLES[role].summary}</p>
            {error && (
              <p className="login-error" role="alert">
                {error}
              </p>
            )}
            <button className="btn primary wide large" type="submit">
              Sign in to dashboard →
            </button>
          </form>

          <button className="link-btn login-home-link" onClick={() => navigate('/')}>
            Return to the public home page
          </button>
        </section>
      </div>
    </div>
  )
}
