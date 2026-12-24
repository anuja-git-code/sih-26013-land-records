export const ROLES = {
  admin: {
    key: 'admin',
    label: 'Department admin',
    canEdit: true,
    summary: 'Full access. Run harmonisation, upload sources and decide conflicts.',
  },
  officer: {
    key: 'officer',
    label: 'Land records officer',
    canEdit: true,
    summary: 'Run harmonisation, upload sources and decide conflicts.',
  },
  viewer: {
    key: 'viewer',
    label: 'Reviewer (read only)',
    canEdit: false,
    summary: 'View every dashboard, the map, audit trail and reports. Cannot change records.',
  },
}

export const DEMO_ACCOUNTS = [
  {
    id: 'admin',
    name: 'Ana Sathe',
    role: 'admin',
    email: 'admin@bhusetu.demo',
    note: 'Can run the pipeline, load sources and approve or reject conflicts.',
  },
  {
    id: 'officer',
    name: 'R. Kulkarni',
    role: 'officer',
    email: 'officer@bhusetu.demo',
    note: 'Reviews the conflict queue and records decisions with a note.',
  },
  {
    id: 'viewer',
    name: 'Jury guest',
    role: 'viewer',
    email: 'guest@bhusetu.demo',
    note: 'Looks at every page in read-only mode. No records change.',
  },
]

const KEY = 'bhusetu.session'

export function loadSession() {
  try {
    const raw = window.localStorage.getItem(KEY)
    if (!raw) return null
    const data = JSON.parse(raw)
    if (!data?.name || !ROLES[data.role]) return null
    return { name: String(data.name), role: data.role, email: data.email || '' }
  } catch {
    return null
  }
}

export function saveSession(user) {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(user))
  } catch {
    /* private mode: session stays in memory only */
  }
}

export function clearSession() {
  try {
    window.localStorage.removeItem(KEY)
  } catch {
    /* ignore */
  }
}

export const initials = (name = '') =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() || '')
    .join('')
