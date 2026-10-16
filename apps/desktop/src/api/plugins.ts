import type { EthosConnection } from '@/global'
import { reconnectBackoffDelayMs } from '@/lib/reconnect-backoff'
import { RECONNECT_ATTEMPT_TIMEOUT_MS, withTimeout } from '@/lib/with-timeout'

import { getApiRequestConnection, getApiRequestProfile, ethosApi, profileScoped, type ProfileScope } from './client'

/** Resolve the ACTIVE backend's connection descriptor, (connectionId,
 *  profile)-scoped — mirroring how store/profile resolves $connection: a
 *  registry agent's descriptor comes from getConnectionFor (its SOURCE
 *  connection), everything else from the profile-keyed local pool. The
 *  getConnectionFor bridge is optional (older Desktop mains); without it the
 *  profile-scoped pool lookup is the best available answer.
 *
 *  Both branches are IPC round-trips into the main process with no timeout of
 *  their own (#93454) — a wedged main-process round-trip otherwise hangs
 *  pluginSocket's connect() forever instead of falling back to the polling
 *  fallback every consumer already has. Bound the same way store/gateway's
 *  openSecondary bounds the same *For/plain pair.
 *
 *  Exported for tests. */
export async function activeConnection(): Promise<EthosConnection> {
  const getConnectionFor = window.ethosDesktop.getConnectionFor
  const connectionId = getApiRequestConnection()
  const profile = getApiRequestProfile()

  if (connectionId && getConnectionFor) {
    return withTimeout(
      getConnectionFor({ connectionId, profile }),
      RECONNECT_ATTEMPT_TIMEOUT_MS,
      `Timed out connecting to profile "${profile}"`
    )
  }

  return withTimeout(
    window.ethosDesktop.getConnection(profile),
    RECONNECT_ATTEMPT_TIMEOUT_MS,
    `Timed out connecting to profile "${profile}"`
  )
}

/** Options for a plugin REST call — mirrors the app's own `ethosDesktop.api`
 *  shape, minus the path (which is namespace-derived). */
export interface PluginRestOptions {
  method?: string
  body?: unknown
  /** Single-file multipart upload (see EthosApiRequest.upload). */
  upload?: { filename: string; contentType?: string; bytes: ArrayBuffer }
  timeoutMs?: number
}

// Normalize `path` to a leading-slash suffix relative to `/api/plugins/<id>`.
// The namespace is the boundary — reject `..` so a relative segment can't
// normalize out into another plugin's API or a core route. Check the path
// portion only (before any query/hash).
function pluginPathSuffix(caller: string, path: string): string {
  const suffix = path.startsWith('/') ? path : `/${path}`

  if (suffix.split(/[?#]/, 1)[0].split('/').includes('..')) {
    throw new Error(`${caller}: illegal path traversal in "${path}"`)
  }

  return suffix
}

/** The plugin REST door. Every call is scoped BY CONSTRUCTION to the plugin's
 *  own backend namespace — `path` is relative to `/api/plugins/<pluginId>`
 *  ('/board' → `/api/plugins/kanban/board`), so a plugin can't address another
 *  plugin's API or a core route through it. Profile-aware like every desktop
 *  REST call. Broader reach (core endpoints, another namespace) is the future
 *  declared-capability seam; today the namespace IS the boundary. */
export async function pluginRest<T>(pluginId: string, path: string, opts: PluginRestOptions = {}): Promise<T> {
  if (!window.ethosDesktop?.api) {
    throw new Error('Ethos desktop bridge unavailable')
  }

  const suffix = pluginPathSuffix('pluginRest', path)

  return ethosApi<T>({
    path: `/api/plugins/${pluginId}${suffix}`,
    method: opts.method,
    body: opts.body,
    upload: opts.upload,
    timeoutMs: opts.timeoutMs,
    ...profileScoped()
  })
}

/** The plugin WebSocket door — the live twin of `pluginRest`, scoped the same
 *  way: `path` is relative to `/api/plugins/<pluginId>` ('/events' → the
 *  plugin's own event stream). Token-mode backends auth via the same query
 *  credential the app's own sockets use; OAuth remotes resolve null (callers
 *  keep their polling fallback — every consumer must have one anyway, since a
 *  socket can drop). Auto-reconnects with backoff until disposed. */
export function pluginSocket(pluginId: string, path: string, onMessage: (data: unknown) => void): () => void {
  const suffix = pluginPathSuffix('pluginSocket', path)

  let socket: null | WebSocket = null
  let disposed = false
  let attempt = 0

  const connect = async () => {
    const connection = await activeConnection().catch(() => null)

    // No bridge / OAuth cookie auth (WS tickets are single-use, core-managed):
    // stay on the polling fallback rather than half-working.
    if (disposed || !connection || connection.authMode === 'oauth') {
      return
    }

    const base = connection.baseUrl.replace(/^http/, 'ws')
    const join = suffix.includes('?') ? '&' : '?'
    socket = new WebSocket(
      `${base}/api/plugins/${pluginId}${suffix}${join}token=${encodeURIComponent(connection.token)}`
    )

    socket.onmessage = event => {
      attempt = 0

      try {
        onMessage(JSON.parse(String(event.data)))
      } catch {
        // Non-JSON frame — plugin streams are JSON by contract; skip it.
      }
    }

    socket.onclose = () => {
      socket = null

      if (!disposed) {
        // Full-jitter exponential backoff: same rationale as the gateway
        // socket reconnect loops — an immediate-retry loop across many
        // desktop clients floods the gateway with connection attempts
        // during a restart.
        window.setTimeout(() => void connect(), reconnectBackoffDelayMs(attempt, { baseDelayMs: 500, capMs: 30_000 }))
        attempt += 1
      }
    }
  }

  void connect()

  return () => {
    disposed = true
    socket?.close()
  }
}

export interface DashboardPluginRow {
  auth_command: string
  auth_required: boolean
  can_remove: boolean
  can_update_git: boolean
  dashboard_manifest: unknown | null
  description: string
  has_dashboard_manifest: boolean
  name: string
  path: string
  runtime_status: 'disabled' | 'enabled' | 'inactive'
  source: string
  user_hidden: boolean
  version: string
}

export interface PluginsHubResponse {
  orphan_dashboard_plugins: unknown[]
  plugins: DashboardPluginRow[]
  providers: {
    context_engine: string
    context_options: Array<{ description: string; name: string }>
    memory_options: Array<{ description?: string; name: string; status?: string }>
    memory_provider: string
  }
}

export interface DashboardMemoryConfig {
  fields: Array<{
    description: string
    key: string
    kind: 'boolean' | 'integer' | 'number' | 'secret' | 'select' | 'text'
    label: string
    maximum?: number | null
    minimum?: number | null
    options: Array<{ description?: string; label: string; value: string }>
    placeholder: string
    required: boolean
    url: string
    value: boolean | number | string
    when?: Record<string, boolean | number | string> | null
  }>
  label: string
  name: string
  setup?: {
    dependencies_installed: boolean
    external_dependencies: Array<{ check: string; install: string; name: string }>
    pip_dependencies: string[]
    required_env: string[]
  }
}

export interface MemorySetupResponse {
  ok: boolean
  provider: string
  results: Array<{
    command: string
    kind: string
    name: string
    returncode: number | null
    status: string
    stderr: string
    stdout: string
  }>
}

function profileName(scope?: ProfileScope): string | null {
  return typeof scope === 'string' ? scope : scope?.profile ?? null
}

export function getPluginsHub(): Promise<PluginsHubResponse> {
  return ethosApi<PluginsHubResponse>({ ...profileScoped(), path: '/api/dashboard/plugins/hub' })
}

export function rescanDashboardPlugins(): Promise<{ count: number; ok: boolean }> {
  return ethosApi<{ count: number; ok: boolean }>({
    ...profileScoped(),
    path: '/api/dashboard/plugins/rescan'
  })
}

export function savePluginProviders(
  body: { context_engine?: string; memory_provider?: string },
  profile?: ProfileScope
): Promise<{ ok: boolean }> {
  return ethosApi<{ ok: boolean }>({
    ...profileScoped(profileName(profile)),
    path: '/api/dashboard/plugin-providers',
    method: 'PUT',
    body
  })
}

export function getDashboardMemoryProviderConfig(provider: string, profile?: ProfileScope): Promise<DashboardMemoryConfig> {
  return ethosApi<DashboardMemoryConfig>({
    ...profileScoped(profileName(profile)),
    path: `/api/memory/providers/${encodeURIComponent(provider)}/config`
  })
}

export function updateDashboardMemoryProviderConfig(
  provider: string,
  values: Record<string, unknown>,
  profile?: ProfileScope
): Promise<{ active: string; ok: boolean }> {
  return ethosApi<{ active: string; ok: boolean }>({
    ...profileScoped(profileName(profile)),
    path: `/api/memory/providers/${encodeURIComponent(provider)}/config`,
    method: 'PUT',
    body: { values }
  })
}

export function setupDashboardMemoryProvider(
  provider: string,
  values: Record<string, unknown> = {},
  profile?: ProfileScope
): Promise<MemorySetupResponse> {
  return ethosApi<MemorySetupResponse>({
    ...profileScoped(profileName(profile)),
    path: `/api/memory/providers/${encodeURIComponent(provider)}/setup`,
    method: 'POST',
    body: { values }
  })
}

export function setDashboardMemoryProvider(provider: string, profile?: ProfileScope): Promise<{ active: string; ok: boolean }> {
  return ethosApi<{ active: string; ok: boolean }>({
    ...profileScoped(profileName(profile)),
    path: '/api/memory/provider',
    method: 'PUT',
    body: { provider }
  })
}
