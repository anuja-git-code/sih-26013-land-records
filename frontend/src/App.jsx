import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from './api'
import { ROLES, clearSession, loadSession, saveSession } from './auth'
import { useHashRoute } from './router'
import Shell from './components/Shell'
import Home from './pages/Home'
import Login from './pages/Login'
import Overview from './pages/Overview'
import Workbench from './pages/Workbench'
import Conflicts from './pages/Conflicts'
import Sources from './pages/Sources'
import Audit from './pages/Audit'
import Reports from './pages/Reports'

const DEFAULT_VISIBLE = {
  ortho: true,
  revenue_parcels: true,
  municipal_utility_parcels: false,
  drone_footprints: false,
  building_extraction: false,
  ground_truth_points: false,
  gnss_control_points: false,
  harmonized_cadastral: true,
}

const PROTECTED = ['/dashboard', '/workbench', '/conflicts', '/sources', '/audit', '/reports']

export default function App() {
  const { path, navigate } = useHashRoute()
  const [user, setUser] = useState(() => loadSession())

  const [dataset, setDataset] = useState(null)
  const [layers, setLayers] = useState({})
  const [raster, setRaster] = useState(null)
  const [visible, setVisible] = useState(DEFAULT_VISIBLE)
  const [harmonized, setHarmonized] = useState(null)
  const [conflicts, setConflicts] = useState([])
  const [rules, setRules] = useState([])
  const [audit, setAudit] = useState([])
  const [stats, setStats] = useState(null)
  const [selectedId, setSelectedId] = useState(null)
  const [filter, setFilter] = useState('open')
  const [busy, setBusy] = useState(false)
  const [booting, setBooting] = useState(true)
  const [booted, setBooted] = useState(false)
  const [error, setError] = useState(null)
  const [toast, setToast] = useState(null)
  const [uploadLayer, setUploadLayer] = useState('revenue_parcels')

  const canEdit = !!ROLES[user?.role]?.canEdit

  const loadLayers = useCallback(async () => {
    const data = await api.layers()
    const byKey = {}
    for (const layer of data.layers) byKey[layer.key] = layer.geojson
    if (data.extracted) byKey.building_extraction = data.extracted
    setLayers(byKey)
    setRaster({ ...data.raster, url: data.ortho_url })
    if (data.harmonized) setHarmonized(data.harmonized)
    return data
  }, [])

  const loadResults = useCallback(async () => {
    const [conflictData, auditData, statsData] = await Promise.all([api.conflicts(), api.audit(), api.stats()])
    setConflicts(conflictData.conflicts)
    setRules(conflictData.rules || [])
    setAudit(auditData.entries)
    setStats(statsData)
    await loadLayers()
  }, [loadLayers])

  // Load the sample dataset only after sign-in, so the public home page stays light.
  useEffect(() => {
    if (!user || booted) return undefined
    let cancelled = false
    ;(async () => {
      setBooting(true)
      try {
        let status = await api.status()
        if (!status.dataset_loaded) {
          await api.load()
          status = await api.status()
        }
        if (cancelled) return
        setDataset(status.dataset)
        await loadLayers()
        if (status.harmonized) await loadResults()
        if (!cancelled) setBooted(true)
      } catch (err) {
        if (!cancelled) setError(`Could not reach the backend. ${err.message}`)
      } finally {
        if (!cancelled) setBooting(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [user, booted, loadLayers, loadResults])

  // Route guard: unknown or protected pages send the visitor to the right place.
  useEffect(() => {
    if (!user && PROTECTED.includes(path)) {
      const next = path === '/dashboard' ? '/login' : `/login?next=${encodeURIComponent(path)}`
      navigate(next, true)
    } else if (user && (path === '/login' || path === '/')) {
      const wanted = new URLSearchParams(window.location.hash.split('?')[1] || '').get('next')
      navigate(wanted && PROTECTED.includes(wanted) ? wanted : '/dashboard', true)
    }
  }, [user, path, navigate])

  useEffect(() => {
    if (!toast) return undefined
    const timer = setTimeout(() => setToast(null), 4200)
    return () => clearTimeout(timer)
  }, [toast])

  const signIn = (account) => {
    saveSession(account)
    setUser(account)
    // The route guard below sends the user to ?next=… or to the overview.
    setToast(`Signed in as ${account.name} · ${ROLES[account.role].label}`)
  }

  const signOut = () => {
    clearSession()
    setUser(null)
    setSelectedId(null)
    navigate('/', true)
    setToast('Signed out')
  }

  const runHarmonization = async () => {
    if (!canEdit) {
      setToast('Read-only role: you cannot run harmonisation.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const result = await api.harmonize()
      setHarmonized(result.harmonized)
      setLayers((prev) => ({ ...prev, building_extraction: result.extracted }))
      setConflicts(result.conflicts)
      setRules(result.rules)
      setAudit(result.audit)
      setStats(result.stats)
      setVisible((prev) => ({ ...prev, harmonized_cadastral: true }))
      setFilter('open')
      setToast(
        `Harmonised ${result.stats.parcels} parcels in ${result.stats.elapsed_ms} ms · ${result.stats.conflicts_open} items for officer review`,
      )
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const decide = async (conflict, action, note) => {
    if (!canEdit) {
      setToast('Read-only role: you cannot decide conflicts.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const response = await api.decide(conflict.id, action, user.name, note)
      setConflicts((prev) => prev.map((c) => (c.id === conflict.id ? response.conflict : c)))
      setAudit((prev) => [...prev, response.audit_entry])
      setStats(response.stats)
      if (response.parcel) {
        setHarmonized((prev) => ({
          ...prev,
          features: prev.features.map((f) => (f.id === response.parcel.id ? response.parcel : f)),
        }))
      }
      setToast(`${action === 'approve' ? 'Approved' : 'Rejected'} ${conflict.id} · audit entry ${response.audit_entry.id}`)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const onUpload = async (file) => {
    if (!file) return
    if (!canEdit) {
      setToast('Read-only role: you cannot upload source files.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const res = await api.upload(uploadLayer, file)
      await loadLayers()
      setToast(`Loaded ${res.count} features into ${res.layer} (${res.declared_crs}). Run harmonisation again.`)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const openConflicts = useMemo(() => conflicts.filter((c) => c.requires_human && c.status === 'open'), [conflicts])
  const autoResolved = useMemo(() => conflicts.filter((c) => !c.requires_human), [conflicts])
  const selected = useMemo(() => conflicts.find((c) => c.id === selectedId) || null, [conflicts, selectedId])

  const onSelect = (conflict) => setSelectedId(conflict.id)
  const onToggle = (key) => setVisible((prev) => ({ ...prev, [key]: !prev[key] }))

  const openConflictOnMap = (conflict) => {
    setSelectedId(conflict.id)
    navigate('/workbench')
  }

  let page = null

  if (!user) {
    page = path === '/login' ? <Login onLogin={signIn} user={user} navigate={navigate} /> : <Home user={user} navigate={navigate} />
  } else if (path === '/workbench') {
    page = (
      <Shell
        user={user}
        path={path}
        navigate={navigate}
        onLogout={signOut}
        dataset={dataset}
        openCount={openConflicts.length}
        auditCount={audit.length}
        error={error}
        onDismissError={() => setError(null)}
        flush
      >
        <Workbench
          dataset={dataset}
          layers={layers}
          raster={raster}
          visible={visible}
          onToggle={onToggle}
          harmonized={harmonized}
          conflicts={conflicts}
          rules={rules}
          audit={audit}
          stats={stats}
          selectedId={selectedId}
          selected={selected}
          openConflicts={openConflicts}
          autoResolved={autoResolved}
          filter={filter}
          setFilter={setFilter}
          busy={busy}
          booting={booting}
          canEdit={canEdit}
          user={user}
          onRun={runHarmonization}
          onDecide={decide}
          onSelect={onSelect}
          onClose={() => setSelectedId(null)}
          onUpload={onUpload}
          uploadLayer={uploadLayer}
          setUploadLayer={setUploadLayer}
          navigate={navigate}
        />
      </Shell>
    )
  } else {
    let body
    if (path === '/conflicts') {
      body = (
        <Conflicts
          conflicts={conflicts}
          rules={rules}
          filter={filter}
          setFilter={setFilter}
          selected={selected}
          selectedId={selectedId}
          onSelect={onSelect}
          onClose={() => setSelectedId(null)}
          onDecide={decide}
          onShowOnMap={openConflictOnMap}
          officer={user.name}
          busy={busy}
          canEdit={canEdit}
          hasRun={!!stats}
          autoResolved={autoResolved}
        />
      )
    } else if (path === '/sources') {
      body = (
        <Sources
          dataset={dataset}
          layers={layers}
          stats={stats}
          uploadLayer={uploadLayer}
          setUploadLayer={setUploadLayer}
          onUpload={onUpload}
          busy={busy}
          canEdit={canEdit}
        />
      )
    } else if (path === '/audit') {
      body = <Audit audit={audit} navigate={navigate} />
    } else if (path === '/reports') {
      body = <Reports stats={stats} dataset={dataset} rules={rules} conflicts={conflicts} navigate={navigate} />
    } else {
      body = (
        <Overview
          user={user}
          role={ROLES[user.role]}
          dataset={dataset}
          stats={stats}
          conflicts={conflicts}
          harmonized={harmonized}
          audit={audit}
          busy={busy}
          booting={booting}
          canEdit={canEdit}
          onRun={runHarmonization}
          navigate={navigate}
          onOpenConflict={openConflictOnMap}
        />
      )
    }

    page = (
      <Shell
        user={user}
        path={PROTECTED.includes(path) ? path : '/dashboard'}
        navigate={navigate}
        onLogout={signOut}
        dataset={dataset}
        openCount={openConflicts.length}
        auditCount={audit.length}
        error={error}
        onDismissError={() => setError(null)}
      >
        {body}
      </Shell>
    )
  }

  return (
    <>
      {page}
      {toast && <div className="toast">{toast}</div>}
    </>
  )
}
