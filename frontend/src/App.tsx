import { useEffect, useRef, useState } from 'react'
import { Link, Navigate, NavLink, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { motion } from 'framer-motion'
import {
  ArrowDownToLine, ChartNoAxesCombined, ChevronRight, Cloud, CreditCard, Database,
  LayoutGrid, Menu, Monitor, Moon, Package, PanelLeftClose, PanelLeftOpen,
  RefreshCw, Search, Settings, Store, Sun, UsersRound, Workflow, X,
} from 'lucide-react'
import { Analytics } from './Analytics'
import { Pipeline, Cloud as CloudPage } from './Platform'
import { Landing } from './Landing'
import { Brand } from './Brand'
import { useData, baseURL, cloudMode, exportCsv } from './api'
import './App.css'

const pages = [
  ['dashboard', 'Overview', LayoutGrid, 'KPIs performance metrics'],
  ['sales', 'Sales Analytics', ChartNoAxesCombined, 'growth transactions revenue discounts'],
  ['products', 'Product Intelligence', Package, 'units ranking'],
  ['customers', 'Customer Intelligence', UsersRound, 'activity RFM segments events'],
  ['stores', 'Store Performance', Store, 'locations ranking'],
  ['channels', 'Channels & Payments', CreditCard, 'transactions methods'],
  ['pipeline', 'Data Pipeline', Workflow, 'ETL warehouse Oracle quality reconciliation'],
  ['cloud', 'Cloud Analytics', Cloud, 'AWS Athena Parquet S3'],
  ['settings', 'Settings', Settings, 'theme connection preferences API'],
] as const

function usePreference(key: string, initial: string) {
  const [value, setValue] = useState(() => localStorage.getItem('rx-' + key) ?? initial)
  useEffect(() => localStorage.setItem('rx-' + key, value), [key, value])
  return [value, setValue] as const
}

function Navigation({ close }: { close?: () => void }) {
  return <nav aria-label="Dashboard sections">
    {pages.map(([path, name, Icon]) => <NavLink key={path} to={'/' + path} aria-label={name}
      onClick={close} className="rx-item">
      <Icon size={19} /><span>{name}</span>
    </NavLink>)}
  </nav>
}

function ModuleSearch() {
  const dialog = useRef<HTMLDialogElement>(null)
  const [term, setTerm] = useState('')
  const navigate = useNavigate()
  const matches = pages.filter(([, name,, keywords]) =>
    (name + ' ' + keywords).toLowerCase().includes(term.trim().toLowerCase()))
  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        if (!document.querySelector('dialog[open]')) dialog.current?.showModal()
      }
    }
    window.addEventListener('keydown', shortcut)
    return () => window.removeEventListener('keydown', shortcut)
  }, [])
  return <>
    <button className="rx-control rx-search" aria-label="Search modules" onClick={() => dialog.current?.showModal()}>
      <Search size={17} /><span>Search modules</span><kbd>Ctrl K</kbd>
    </button>
    <dialog ref={dialog} aria-label="Search modules" className="rx-dialog rx-palette"
      onClose={() => setTerm('')} onClick={e => { if (e.target === e.currentTarget) e.currentTarget.close() }}>
      <div>
        <form onSubmit={e => {
          e.preventDefault()
          if (matches.length) {
            navigate('/' + matches[0][0])
            dialog.current?.close()
          }
        }}>
          <Search size={18} />
          <input autoFocus type="search" aria-label="Find a dashboard module" placeholder="Search modules or metrics"
            value={term} onChange={e => setTerm(e.target.value)} />
          <button type="button" aria-label="Close search" onClick={() => dialog.current?.close()}><X size={18} /></button>
        </form>
        {matches.map(([path, name, Icon]) =>
          <Link className="rx-item" key={path} to={'/' + path} onClick={() => dialog.current?.close()}>
            <Icon size={17} />{name}
          </Link>)}
        {!matches.length && <p className="p-4">No matching modules</p>}
      </div>
    </dialog>
  </>
}

function Connection() {
  const { data, isPending, isError } = useData('health')
  const connected = !isError && data?.database_connected
  const source = data?.database || (cloudMode ? 'S3' : 'Oracle')
  const label = isPending ? 'Checking '+source : !connected ? source+' unavailable'
    : data?.stale ? 'Stale snapshot' : source+' connected'
  return <Link to="/settings" className="rx-connection" title={label} aria-label={label}>
    <i style={{ background: isPending ? 'var(--muted)' : connected && !data?.stale ? '#16A34A' : '#F59E0B' }} />
    <span>{label}</span>
  </Link>
}

function Publication() {
  const health = useData('health', cloudMode)
  if (!cloudMode) return null
  if (health.isError) return <p role="alert" className="rx-publication">Publication status unavailable</p>
  const snapshot = health.data
  if (!snapshot?.published_at) return null
  return <p className="rx-publication" role="status">
    {snapshot.stale && <strong>Stale data · </strong>}
    S3 snapshot published {new Date(snapshot.published_at).toLocaleString()}
  </p>
}

function Actions({ page }: { page: string }) {
  const client = useQueryClient()
  const [refreshing, setRefreshing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [status, setStatus] = useState('')
  useEffect(() => {
    if (!status) return
    const timer = setTimeout(() => setStatus(''), 4000)
    return () => clearTimeout(timer)
  }, [status])
  async function refresh() {
    if (!navigator.onLine) {
      setStatus('Offline. Reconnect to refresh data.')
      return
    }
    setRefreshing(true)
    try {
      await client.invalidateQueries({}, { throwOnError: true })
      setStatus(page === 'cloud' ? 'Connection checked. Cloud reports are saved snapshots.'
        : page === 'pipeline' ? 'Warehouse refreshed. Stage reports are saved snapshots.' : 'Data refreshed')
    } catch {
      setStatus('Some data could not be refreshed')
    } finally { setRefreshing(false) }
  }
  async function download() {
    setSaving(true)
    try {
      setStatus(await exportCsv(page))
    } catch {
      setStatus('Export failed. Please try again.')
    } finally { setSaving(false) }
  }
  return <>
    <button className="rx-control" title={page === 'cloud' ? 'Check connection' : 'Refresh data'} aria-label={page === 'cloud' ? 'Check connection' : 'Refresh data'} disabled={refreshing} onClick={refresh}>
      <RefreshCw size={16} className={refreshing ? 'animate-spin' : ''} />
    </button>
    {page !== 'settings' && <button className="rx-control rx-export" title="Export report as CSV"
      aria-label="Export report as CSV" disabled={saving} onClick={download}>
      <ArrowDownToLine size={17} /><span>{saving ? 'Exporting…' : 'Export report'}</span>
    </button>}
    {status && <div role="status" className="rx-toast">{status}</div>}
  </>
}

function Preferences({refresh, setRefresh}: {refresh: string; setRefresh: (value: string) => void}) {
  const [theme, setTheme] = usePreference('theme', 'light')
  const health = useData('health')
  return <div className="rx-settings">
    <section>
      <h2>Appearance</h2>
      <p>Choose how RetailX looks on this device.</p>
      <div className="flex flex-wrap gap-2">
        {([['light', Sun], ['dark', Moon], ['system', Monitor]] as const).map(([name, Icon]) =>
          <button key={name} className="rx-control capitalize" aria-pressed={theme === name}
            onClick={() => { setTheme(name); applyTheme(name) }}><Icon size={16} />{name}</button>)}
      </div>
    </section>
    <section>
      <h2>Automatic refresh</h2>
      <p>Update the open dashboard while this tab is visible.</p>
      <select aria-label="Automatic refresh" className="rx-control" value={refresh} onChange={e => {
        setRefresh(e.target.value)
      }}>
        <option value="0">Manual only</option>
        <option value="1">Every minute</option>
        <option value="5">Every 5 minutes</option>
        <option value="15">Every 15 minutes</option>
      </select>
    </section>
    <section>
      <h2><Database size={18} /> API connection</h2>
      <p>{baseURL}</p>
      <Connection />
      {health.data && <p>Last checked {new Date(health.data.timestamp).toLocaleString()}</p>}
      <button className="rx-control" disabled={health.isFetching} onClick={() => health.refetch()}>
        {health.isFetching ? 'Checking…' : 'Test connection'}
      </button>
    </section>
  </div>
}

function applyTheme(name: string) {
  document.documentElement.dataset.theme = name === 'system'
    ? window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
    : name
}

function Dashboard() {
  const { pathname } = useLocation()
  const [expanded, setExpanded] = usePreference('sidebar', 'false')
  const drawer = useRef<HTMLDialogElement>(null)
  const [refresh, setRefresh] = usePreference('refresh', '0')
  const client = useQueryClient()
  useEffect(() => {
    if (!Number(refresh)) return
    const timer = setInterval(() => {
      if (!document.hidden) void client.invalidateQueries()
    }, Number(refresh) * 60000)
    return () => clearInterval(timer)
  }, [client, refresh])
  const section = pages.find(([path]) => '/' + path === pathname.replace(/\/$/, ''))
  if (!section) return <Navigate to="/dashboard" replace />
  const [page, title] = section
  const open = expanded === 'true'
  const label = open ? 'Collapse sidebar' : 'Expand sidebar'
  return <div className={'rx-shell' + (open ? ' rx-expanded' : '')}>
    <title>{title + ' | RetailX'}</title>
    <header className="rx-header">
      <button className="rx-control rx-menu" aria-label="Open navigation" onClick={() => drawer.current?.showModal()}><Menu size={18} /></button>
      <Brand />
      <nav className="rx-breadcrumb" aria-label="Breadcrumb">
        <Link to="/dashboard">Dashboard</Link><ChevronRight size={14} /><h1>{title}</h1>
      </nav>
      <ModuleSearch />
      <Connection />
      <Actions key={page} page={page} />
    </header>
    <aside className="rx-rail">
      <button className="rx-item rx-toggle" aria-label={label} aria-expanded={open} onClick={() => setExpanded(String(!open))}>
        {open ? <PanelLeftClose size={19} /> : <PanelLeftOpen size={19} />}<span>{label}</span>
      </button>
      <Navigation />
    </aside>
    <dialog className="rx-dialog rx-drawer" ref={drawer} aria-label="Navigation"
      onClick={e => { if (e.target === e.currentTarget) e.currentTarget.close() }}>
      <div>
        <button className="rx-item" aria-label="Close navigation" onClick={() => drawer.current?.close()}><X size={19} />Close</button>
        <Navigation close={() => drawer.current?.close()} />
      </div>
    </dialog>
    <motion.main key={page} initial={{ opacity: 0.55 }} animate={{ opacity: 1 }} transition={{ duration: 0.18 }}>
      <Publication />
      {page === 'settings' ? <Preferences refresh={refresh} setRefresh={setRefresh} /> : page === 'cloud' ? <CloudPage /> :
        page === 'pipeline' ? <Pipeline /> : <Analytics page={page} />}
    </motion.main>
  </div>
}

export default function App() {
  const { pathname } = useLocation()
  useEffect(() => {
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    const sync = () => applyTheme(localStorage.getItem('rx-theme') ?? 'light')
    sync()
    media.addEventListener('change', sync)
    return () => media.removeEventListener('change', sync)
  }, [])
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])
  return <Routes>
    <Route path="/" element={<><Publication /><Landing /></>} />
    <Route path="*" element={<Dashboard />} />
  </Routes>
}
