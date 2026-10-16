import { useCallback, useEffect, useMemo, useState } from 'react'

import { useGatewayRequest } from '@/app/gateway/hooks/use-gateway-request'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  getDashboardMemoryProviderConfig,
  getPluginsHub,
  rescanDashboardPlugins,
  savePluginProviders,
  setDashboardMemoryProvider,
  setupDashboardMemoryProvider,
  updateDashboardMemoryProviderConfig,
  type DashboardMemoryConfig,
  type PluginsHubResponse
} from '@/ethos'
import { openPluginInstallRequest } from '@/store/plugin-install-request'
import { notify, notifyError } from '@/store/notifications'
import { discoverRuntimePlugins } from '@/contrib/runtime-loader'
import { loadAgentPlugins } from '@/store/agent-plugins'
import { Package, RefreshCw } from '@/lib/icons'

import { PluginsSettings } from '../settings/plugins-settings'

function fieldVisible(field: DashboardMemoryConfig['fields'][number], values: Record<string, unknown>): boolean {
  if (!field.when) return true
  return Object.entries(field.when).every(([key, expected]) => values[key] === expected)
}

function PluginHubPanel() {
  const { requestGateway } = useGatewayRequest()
  const [hub, setHub] = useState<PluginsHubResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [installId, setInstallId] = useState('')
  const [search, setSearch] = useState('')
  const [memoryProvider, setMemoryProvider] = useState('')
  const [contextEngine, setContextEngine] = useState('compressor')
  const [memoryConfig, setMemoryConfig] = useState<DashboardMemoryConfig | null>(null)
  const [memoryValues, setMemoryValues] = useState<Record<string, unknown>>({})
  const [memoryLoading, setMemoryLoading] = useState(false)
  const [busy, setBusy] = useState(false)

  const loadHub = useCallback(async (keepMemory = false) => {
    try {
      const result = await getPluginsHub()
      setHub(result)
      if (!keepMemory) {
        setMemoryProvider(result.providers.memory_provider || '')
        setContextEngine(result.providers.context_engine || 'compressor')
      }
    } catch (error) {
      notifyError(error, 'Unable to load plugin dashboard')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadHub()
  }, [loadHub])

  useEffect(() => {
    if (!memoryProvider) {
      setMemoryConfig(null)
      setMemoryValues({})
      return
    }
    let cancelled = false
    setMemoryLoading(true)
    void getDashboardMemoryProviderConfig(memoryProvider)
      .then(config => {
        if (cancelled) return
        setMemoryConfig(config)
        setMemoryValues(Object.fromEntries(config.fields.map(field => [field.key, field.value])))
      })
      .catch(error => {
        if (!cancelled) notifyError(error, 'Unable to load memory provider settings')
      })
      .finally(() => {
        if (!cancelled) setMemoryLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [memoryProvider])

  const visiblePlugins = useMemo(() => {
    const needle = search.trim().toLowerCase()
    return (hub?.plugins ?? []).filter(row => !needle || `${row.name} ${row.description} ${row.source}`.toLowerCase().includes(needle))
  }, [hub?.plugins, search])

  async function refresh() {
    setRefreshing(true)
    try {
      const result = await rescanDashboardPlugins()
      await discoverRuntimePlugins()
      await loadAgentPlugins(requestGateway)
      await loadHub(true)
      notify({ kind: 'success', title: `Plugins refreshed (${result.count})`, message: 'The plugin inventory is up to date.' })
    } catch (error) {
      notifyError(error, 'Plugin rescan failed')
    } finally {
      setRefreshing(false)
    }
  }

  function beginInstall() {
    const repo = installId.trim()
    if (!repo) {
      notifyError('Enter a repository or plugin identifier', 'Plugin installation')
      return
    }
    openPluginInstallRequest({ repo })
    setInstallId('')
  }

  async function saveProviders() {
    setBusy(true)
    try {
      if (memoryProvider) {
        await updateDashboardMemoryProviderConfig(memoryProvider, Object.fromEntries(Object.entries(memoryValues).filter(([key]) => !memoryConfig || fieldVisible(memoryConfig.fields.find(field => field.key === key)!, memoryValues))))
        await setDashboardMemoryProvider(memoryProvider)
      } else {
        await setDashboardMemoryProvider('')
      }
      await savePluginProviders({ context_engine: contextEngine })
      await loadHub()
      notify({ kind: 'success', title: 'Plugin providers saved', message: 'Provider settings were applied.' })
    } catch (error) {
      notifyError(error, 'Unable to save plugin providers')
    } finally {
      setBusy(false)
    }
  }

  async function setupProvider() {
    if (!memoryProvider) return
    setBusy(true)
    try {
      const result = await setupDashboardMemoryProvider(memoryProvider, memoryValues)
      const failed = result.results.filter(row => row.status === 'failed')
      notify({ kind: failed.length ? 'error' : 'success', title: failed.length ? 'Memory provider setup failed' : 'Memory provider setup finished', message: failed.map(row => `${row.name}: ${row.stderr || row.stdout}`).join('\n') })
      await loadHub(true)
    } catch (error) {
      notifyError(error, 'Unable to set up memory provider')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="mb-6 space-y-4 rounded-xl border border-(--ui-stroke-secondary) bg-(--ui-fill-quaternary)/20 p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div><h2 className="text-lg font-semibold text-(--ui-text-primary)">Connectors</h2><p className="text-sm text-(--ui-text-secondary)">Install and configure agent plugins, memory providers, and context engines.</p></div>
        <Button disabled={refreshing || loading} onClick={() => void refresh()} size="sm" type="button"><RefreshCw className={refreshing ? 'size-4 animate-spin' : 'size-4'} /> Refresh</Button>
      </div>
      <div className="flex flex-wrap gap-2"><Input aria-label="Plugin identifier" className="min-w-64 flex-1" onChange={event => setInstallId(event.target.value)} placeholder="Git URL, package, or plugin identifier" value={installId} /><Button disabled={!installId.trim()} onClick={beginInstall} type="button">Install plugin</Button></div>
      <Input aria-label="Search connectors" onChange={event => setSearch(event.target.value)} placeholder="Search connectors" value={search} />
      {loading ? <p className="text-sm text-(--ui-text-secondary)">Loading connectors…</p> : <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">{visiblePlugins.map(plugin => <div className="rounded-lg border border-(--ui-stroke-secondary) p-3" key={plugin.name}><div className="flex items-center justify-between gap-2"><strong className="truncate text-sm text-(--ui-text-primary)">{plugin.name}</strong><span className="text-xs text-(--ui-text-quaternary)">{plugin.runtime_status}</span></div><p className="mt-1 line-clamp-2 text-xs text-(--ui-text-secondary)">{plugin.description || 'No description'}</p><p className="mt-2 text-[0.68rem] text-(--ui-text-quaternary)">{plugin.source} · v{plugin.version || '—'}</p></div>)}</div>}

      {hub && <div className="border-t border-(--ui-stroke-secondary) pt-4"><div className="flex flex-wrap items-end gap-3"><label className="flex min-w-52 flex-1 flex-col gap-1 text-xs text-(--ui-text-secondary)">Memory provider<select className="h-9 rounded-md border border-(--ui-stroke-secondary) bg-transparent px-2 text-sm text-(--ui-text-primary)" onChange={event => setMemoryProvider(event.target.value)} value={memoryProvider}><option value="">Built-in MEMORY.md / USER.md</option>{hub.providers.memory_options.map(option => <option key={option.name} value={option.name}>{option.name}{option.status ? ` (${option.status})` : ''}</option>)}</select></label><label className="flex min-w-52 flex-1 flex-col gap-1 text-xs text-(--ui-text-secondary)">Context engine<select className="h-9 rounded-md border border-(--ui-stroke-secondary) bg-transparent px-2 text-sm text-(--ui-text-primary)" onChange={event => setContextEngine(event.target.value)} value={contextEngine}>{hub.providers.context_options.map(option => <option key={option.name} value={option.name}>{option.name}</option>)}</select></label><Button disabled={busy} onClick={() => void saveProviders()} type="button">Save providers</Button></div>
        {memoryProvider && <div className="mt-4 rounded-lg border border-(--ui-stroke-secondary) p-3"><div className="mb-3 flex items-center justify-between gap-2"><h3 className="text-sm font-medium text-(--ui-text-primary)">{memoryConfig?.label || memoryProvider} settings</h3><Button disabled={busy || memoryLoading} onClick={() => void setupProvider()} size="sm" type="button">Set up dependencies</Button></div>{memoryLoading ? <p className="text-sm text-(--ui-text-secondary)">Loading provider settings…</p> : memoryConfig?.fields.map(field => fieldVisible(field, memoryValues) && <label className="mb-3 block text-xs text-(--ui-text-secondary)" key={field.key}>{field.label}{field.description && <span className="ml-2 text-(--ui-text-quaternary)">{field.description}</span>}{field.kind === 'select' ? <select className="mt-1 h-9 w-full rounded-md border border-(--ui-stroke-secondary) bg-transparent px-2 text-sm text-(--ui-text-primary)" onChange={event => setMemoryValues(values => ({ ...values, [field.key]: event.target.value }))} value={String(memoryValues[field.key] ?? '')}>{field.options.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}</select> : field.kind === 'boolean' ? <input checked={Boolean(memoryValues[field.key])} className="ml-2" onChange={event => setMemoryValues(values => ({ ...values, [field.key]: event.target.checked }))} type="checkbox" /> : <input className="mt-1 h-9 w-full rounded-md border border-(--ui-stroke-secondary) bg-transparent px-2 text-sm text-(--ui-text-primary)" onChange={event => setMemoryValues(values => ({ ...values, [field.key]: field.kind === 'number' || field.kind === 'integer' ? Number(event.target.value) : event.target.value }))} placeholder={field.placeholder} type={field.kind === 'secret' ? 'password' : field.kind === 'number' || field.kind === 'integer' ? 'number' : 'text'} value={String(memoryValues[field.key] ?? '')} />}</label>)}</div>}
      </div>}
    </section>
  )
}

/** Standalone plugin surface matching the dashboard's Plugins destination. */
export function PluginsView() {
  return (
    <main className="flex h-full min-h-0 w-full flex-col overflow-auto p-5">
      <header className="mb-5 flex items-center gap-3 border-b border-(--ui-stroke-secondary) pb-4">
        <Package className="size-5 text-(--ui-text-secondary)" />
        <div><p className="text-xs uppercase tracking-[0.16em] text-(--ui-text-quaternary)">Plugins</p><h1 className="mt-1 text-2xl font-semibold text-(--ui-text-primary)">Plugin management</h1><p className="mt-1 text-sm text-(--ui-text-secondary)">Enable, disable, install, and configure desktop and agent plugins.</p></div>
      </header>
      <section className="min-h-0 max-w-6xl"><PluginHubPanel /><PluginsSettings /></section>
    </main>
  )
}
