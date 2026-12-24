import { useCallback, useEffect, useState } from 'react'

const readPath = () => {
  const raw = window.location.hash.replace(/^#/, '')
  if (!raw || raw === '/') return '/'
  return raw.split('?')[0]
}

export function useHashRoute() {
  const [path, setPath] = useState(readPath)

  useEffect(() => {
    const onChange = () => setPath(readPath())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])

  const navigate = useCallback((to, replace = false) => {
    const target = `#${to}`
    if (window.location.hash === target) return
    if (replace) window.location.replace(target)
    else window.location.hash = target
  }, [])

  return { path, navigate }
}
