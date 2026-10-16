import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router'

import { getSessionMessages, listSessions, type SessionInfo, type SessionMessage } from '@/ethos'
import { openExternalLink } from '@/lib/external-link'
import { normalizeOrLocalPreviewTarget } from '@/lib/local-preview'
import { openPreview } from '@/store/preview'

import { sessionRoute } from '../routes'

const CATEGORIES = ['All', 'Websites', 'Documents', 'Slides', 'Spreadsheets', 'Images', 'Audio & Video', 'Others'] as const
type Category = (typeof CATEGORIES)[number]

type LibraryItem = {
  id: string
  name: string
  value: string
  category: Category
  kind: string
}

type LibraryGroup = {
  session: SessionInfo
  items: LibraryItem[]
  loaded: boolean
}

const URL_RE = /https?:\/\/[^\s"'<>]+/gi
const FILE_RE = /(?:^|[\s`"'(])((?:\/?[A-Za-z0-9._~:@%+\-]+)+(?:\.[A-Za-z0-9][A-Za-z0-9._-]*))(?:[\s`"'),;]|$)/g

function categoryFor(value: string, isUrl = false): Category {
  if (isUrl || /\.(?:html?|css|js|jsx|ts|tsx|vue|svelte)$/i.test(value)) return 'Websites'
  if (/\.(?:pptx?|odp)$/i.test(value)) return 'Slides'
  if (/\.(?:docx?|odt|pdf|txt|md|rtf)$/i.test(value)) return 'Documents'
  if (/\.(?:xlsx?|ods|csv|tsv)$/i.test(value)) return 'Spreadsheets'
  if (/\.(?:png|jpe?g|webp|gif|svg|ico)$/i.test(value)) return 'Images'
  if (/\.(?:mp3|wav|m4a|ogg|mp4|webm|mov)$/i.test(value)) return 'Audio & Video'
  return 'Others'
}

function displayName(value: string): string {
  const clean = value.split(/[\\/]/).filter(Boolean).pop() || value
  return clean.length > 52 ? `${clean.slice(0, 49)}…` : clean
}

function messageText(message: SessionMessage): string {
  if (typeof message.content === 'string') return message.content
  if (typeof message.text === 'string') return message.text
  try {
    return JSON.stringify(message.content ?? message.tool_calls ?? '')
  } catch {
    return ''
  }
}

function collectItems(messages: SessionMessage[]): LibraryItem[] {
  const found = new Map<string, LibraryItem>()
  const values = messages.map(message => `${messageText(message)} ${JSON.stringify(message.tool_calls ?? '')}`)

  for (const value of values) {
    for (const url of value.match(URL_RE) ?? []) {
      const clean = url.replace(/[),.;]+$/, '')
      found.set(`url:${clean}`, { id: `url:${clean}`, name: displayName(clean), value: clean, category: 'Websites', kind: 'Website' })
    }

    for (const match of value.matchAll(FILE_RE)) {
      const raw = match[1]
      if (!raw || raw.length < 3 || /^(?:https?|data):/i.test(raw)) continue
      const name = displayName(raw)
      const category = categoryFor(name)
      const id = `file:${raw}`
      if (!found.has(id)) found.set(id, { id, name, value: raw, category, kind: category === 'Websites' ? 'Website' : category.slice(0, -1) })
    }
  }

  return [...found.values()].slice(0, 40)
}

function sessionTitle(session: SessionInfo): string {
  return session.title?.trim() || session.preview?.trim() || 'Untitled task'
}

function formatTime(value: number): string {
  return new Date(value * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
}

export function LibraryView() {
  const navigate = useNavigate()
  const [groups, setGroups] = useState<LibraryGroup[]>([])
  const [category, setCategory] = useState<Category>('All')
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [loadingSession, setLoadingSession] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const result = await listSessions(30, 0, 'exclude', 'recent')
      setGroups(result.sessions.map(session => ({ session, items: [], loaded: false })))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const loadOutputs = async (session: SessionInfo) => {
    if (loadingSession) return
    setLoadingSession(session.id)
    try {
      const response = await getSessionMessages(session.id, undefined, { limit: 80, order: 'latest' })
      const items = collectItems(response.messages)
      setGroups(current => current.map(group => group.session.id === session.id ? { ...group, items, loaded: true } : group))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason))
    } finally {
      setLoadingSession(null)
    }
  }

  const visibleGroups = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return groups
      .map(group => ({
        ...group,
        items: group.items.filter(item => (category === 'All' || item.category === category) && (!needle || `${item.name} ${sessionTitle(group.session)}`.toLowerCase().includes(needle)))
      }))
      .filter(group => !needle || sessionTitle(group.session).toLowerCase().includes(needle) || group.items.length > 0)
  }, [category, groups, query])

  const counts = useMemo(() => {
    const items = groups.flatMap(group => group.items)
    return Object.fromEntries(CATEGORIES.map(key => [key, key === 'All' ? items.length : items.filter(item => item.category === key).length])) as Record<Category, number>
  }, [groups])

  const openItem = async (item: LibraryItem, session: SessionInfo) => {
    if (item.category === 'Websites' && /^https?:\/\//i.test(item.value)) {
      openExternalLink(item.value)
      return
    }
    if (item.value.startsWith('/')) {
      const target = await normalizeOrLocalPreviewTarget(item.value)
      if (target) openPreview(target, 'file-browser')
      return
    }
    navigate(sessionRoute(session.id))
  }

  return (
    <main className="flex h-full min-h-0 w-full flex-col gap-5 overflow-auto p-5" dir="ltr">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-(--ui-stroke-secondary) pb-4">
        <div><p className="text-xs uppercase tracking-[0.16em] text-(--ui-text-quaternary)">Library</p><h1 className="mt-1 text-2xl font-semibold text-(--ui-text-primary)">Agent outputs</h1><p className="mt-1 text-sm text-(--ui-text-secondary)">Browse files and websites mentioned in recent conversations.</p></div>
        <div className="flex items-center gap-2"><input aria-label="Search library" className="h-9 w-64 rounded-md border border-(--ui-stroke-secondary) bg-transparent px-3 text-sm outline-none focus:border-sky-300" onChange={event => setQuery(event.target.value)} placeholder="Search library" value={query} /><button className="rounded-md border border-(--ui-stroke-secondary) px-3 py-1.5 text-sm hover:bg-(--ui-fill-quaternary)" onClick={() => void load()} type="button">Refresh</button></div>
      </header>

      <nav aria-label="Library categories" className="flex flex-wrap gap-2 border-b border-(--ui-stroke-secondary) pb-3">{CATEGORIES.map(item => <button className={`rounded-lg px-3 py-1.5 text-sm ${category === item ? 'bg-(--ui-fill-quaternary) font-medium text-(--ui-text-primary)' : 'text-(--ui-text-secondary) hover:bg-(--ui-fill-quaternary)'}`} key={item} onClick={() => setCategory(item)} type="button">{item}{counts[item] ? <span className="ml-1.5 text-xs text-(--ui-text-quaternary)">{counts[item]}</span> : null}</button>)}</nav>

      {loading ? <div className="flex justify-center py-20 text-sm text-(--ui-text-secondary)">Loading library…</div> : error ? <div className="rounded-xl border border-red-300/30 bg-red-300/10 p-5 text-sm text-red-100">Unable to load library: {error}</div> : visibleGroups.length === 0 ? <div className="rounded-xl border border-dashed border-(--ui-stroke-secondary) p-12 text-center text-sm text-(--ui-text-secondary)">No conversations or outputs found.</div> : <div className="space-y-8">{visibleGroups.map(group => <section key={group.session.id}><div className="mb-3 flex flex-wrap items-center justify-between gap-3"><div className="min-w-0"><button className="truncate text-left text-base font-semibold text-(--ui-text-primary) hover:underline" onClick={() => navigate(sessionRoute(group.session.id))} type="button">{sessionTitle(group.session)}</button><p className="mt-1 text-xs text-(--ui-text-quaternary)">{formatTime(group.session.last_active)} · {group.items.length ? `${group.items.length} outputs` : group.loaded ? 'No outputs found' : 'Outputs not loaded'}</p></div><button className="rounded-md border border-(--ui-stroke-secondary) px-3 py-1.5 text-sm hover:bg-(--ui-fill-quaternary)" disabled={loadingSession !== null} onClick={() => void loadOutputs(group.session)} type="button">{loadingSession === group.session.id ? 'Loading…' : group.loaded ? 'Refresh outputs' : 'Load outputs'}</button></div>{group.items.length ? <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">{group.items.map(item => <article className="rounded-xl border border-(--ui-stroke-secondary) p-4" key={item.id}><div className="flex items-center justify-between gap-2"><span className="text-xs uppercase tracking-wide text-(--ui-text-quaternary)">{item.kind}</span><span className="text-xs text-(--ui-text-quaternary)">{item.category}</span></div><h2 className="mt-3 truncate text-sm font-medium text-(--ui-text-primary)" title={item.value}>{item.name}</h2><button className="mt-3 text-xs text-sky-300 hover:underline" onClick={() => openItem(item, group.session)} type="button">Open output</button></article>)}</div> : <div className="rounded-xl border border-dashed border-(--ui-stroke-secondary) p-4 text-sm text-(--ui-text-secondary)">Load outputs to inspect files and websites mentioned in this conversation.</div>}</section>)}</div>}
    </main>
  )
}
