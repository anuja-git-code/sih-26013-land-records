const BASE = import.meta.env.VITE_API_BASE || ''

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: options.body instanceof FormData ? undefined : { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    let detail = res.statusText
    try {
      const data = await res.json()
      detail = data.detail || detail
    } catch {
      /* keep status text */
    }
    throw new Error(detail)
  }
  return res.json()
}

export const api = {
  status: () => request('/api/status'),
  load: () => request('/api/datasets/load', { method: 'POST', body: JSON.stringify({ dataset: 'urban_multisource_demo' }) }),
  layers: () => request('/api/layers'),
  harmonize: () => request('/api/harmonize', { method: 'POST', body: '{}' }),
  conflicts: () => request('/api/conflicts'),
  conflict: (id) => request(`/api/conflicts/${id}`),
  audit: () => request('/api/audit?limit=500'),
  stats: () => request('/api/stats'),
  decide: (id, action, officer, note) =>
    request(`/api/conflicts/${id}/decision`, {
      method: 'POST',
      body: JSON.stringify({ action, officer, note }),
    }),
  upload: (layer, file) => {
    const form = new FormData()
    form.append('file', file)
    return request(`/api/datasets/upload?layer=${encodeURIComponent(layer)}`, { method: 'POST', body: form })
  },
}

export const pct = (value, digits = 0) =>
  value === null || value === undefined || Number.isNaN(value) ? '—' : `${(value * 100).toFixed(digits)}%`

export const num = (value, digits = 0) =>
  value === null || value === undefined || Number.isNaN(value) ? '—' : Number(value).toFixed(digits)
