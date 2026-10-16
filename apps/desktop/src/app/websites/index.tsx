import { useCallback, useEffect, useMemo, useState } from 'react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  buildWebsite,
  cancelWebsiteJob,
  createWebsiteProject,
  deployWebsite,
  editWebsite,
  generateWebsite,
  getWebsitePreviewTicket,
  listWebsiteProjects,
  pauseWebsiteJob,
  resumeWebsiteJob,
  retryWebsiteJob,
  websitePreviewUrl,
  type WebsiteProject
} from '@/ethos'
import { openExternalLink } from '@/lib/external-link'
import { Globe, RefreshCw } from '@/lib/icons'
import { openPreview } from '@/store/preview'
import { notify, notifyError } from '@/store/notifications'

function statusTone(status: WebsiteProject['status']): string {
  if (status === 'Published' || status === 'Preview ready') return 'text-emerald-300'
  if (status === 'Failed') return 'text-red-300'
  if (status === 'Generating' || status === 'Building' || status === 'Deploying') return 'text-amber-300'
  return 'text-(--ui-text-secondary)'
}

export function WebsitesView() {
  const [projects, setProjects] = useState<WebsiteProject[]>([])
  const [selected, setSelected] = useState<WebsiteProject | null>(null)
  const [prompt, setPrompt] = useState('')
  const [name, setName] = useState('')
  const [editPrompt, setEditPrompt] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      const result = await listWebsiteProjects()
      setProjects(result.projects)
      setSelected(current => current ? result.projects.find(project => project.id === current.id) ?? current : result.projects[0] ?? null)
    } catch (error) {
      notifyError(error, 'Unable to load website projects')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { void load() }, [load])
  useEffect(() => {
    const active = selected?.job_status === 'queued' || selected?.job_status === 'running' || selected?.status === 'Generating' || selected?.status === 'Building' || selected?.status === 'Deploying'
    if (!active) return
    const timer = window.setInterval(() => void load(), 3000)
    return () => window.clearInterval(timer)
  }, [load, selected?.id, selected?.job_status, selected?.status])

  const selectedProject = useMemo(() => selected ? projects.find(project => project.id === selected.id) ?? selected : null, [projects, selected])

  async function act(action: () => Promise<WebsiteProject>, success: string) {
    setBusy(true)
    try {
      const result = await action()
      setSelected(result)
      setProjects(current => current.map(project => project.id === result.id ? result : project))
      notify({ kind: 'success', title: success, message: 'The website project was updated.' })
    } catch (error) {
      notifyError(error, 'Website operation failed')
    } finally {
      setBusy(false)
    }
  }

  async function create() {
    if (!prompt.trim()) return
    setBusy(true)
    try {
      const project = await createWebsiteProject(prompt.trim(), name.trim() || undefined)
      setPrompt('')
      setName('')
      setSelected(project)
      setProjects(current => [project, ...current])
      notify({ kind: 'success', title: 'Website project created', message: 'Generation is starting.' })
      if (project.status === 'Draft') await act(() => generateWebsite(project.id, project.prompt, true), 'Website generation started')
    } catch (error) {
      notifyError(error, 'Unable to create website project')
    } finally {
      setBusy(false)
    }
  }

  async function preview(project: WebsiteProject) {
    try {
      const ticket = await getWebsitePreviewTicket(project.id)
      const url = websitePreviewUrl(project.id, ticket.ticket, project.active_version)
      openPreview({ kind: 'url', label: project.name, source: 'explicit-link', url }, 'explicit-link')
    } catch (error) {
      notifyError(error, 'Unable to open website preview')
    }
  }

  return (
    <main className="flex h-full min-h-0 w-full flex-col gap-5 overflow-auto p-5">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-(--ui-stroke-secondary) pb-4"><div className="flex items-center gap-3"><Globe className="size-5 text-sky-300" /><div><p className="text-xs uppercase tracking-[0.16em] text-(--ui-text-quaternary)">Agent Studio</p><h1 className="mt-1 text-2xl font-semibold text-(--ui-text-primary)">Create a website</h1><p className="mt-1 text-sm text-(--ui-text-secondary)">Generate, edit, build, preview, and deploy websites with the agent.</p></div></div><Button disabled={loading} onClick={() => void load()} size="sm" type="button"><RefreshCw className="size-4" /> Refresh</Button></header>
      <section className="rounded-xl border border-(--ui-stroke-secondary) p-4"><h2 className="text-base font-semibold text-(--ui-text-primary)">New website</h2><div className="mt-3 grid gap-2 md:grid-cols-[minmax(0,1fr)_220px_auto]"><Input onChange={event => setPrompt(event.target.value)} placeholder="Describe the website you want to create…" value={prompt} /><Input onChange={event => setName(event.target.value)} placeholder="Project name (optional)" value={name} /><Button disabled={busy || !prompt.trim()} onClick={() => void create()} type="button">Create and generate</Button></div></section>
      <div className="grid min-h-0 gap-5 lg:grid-cols-[260px_minmax(0,1fr)]"><aside className="space-y-2">{loading ? <p className="text-sm text-(--ui-text-secondary)">Loading projects…</p> : projects.length === 0 ? <p className="text-sm text-(--ui-text-secondary)">No website projects yet.</p> : projects.map(project => <button className={`w-full rounded-lg border p-3 text-left ${selectedProject?.id === project.id ? 'border-sky-300/60 bg-sky-300/10' : 'border-(--ui-stroke-secondary)'}`} key={project.id} onClick={() => setSelected(project)} type="button"><div className="truncate text-sm font-medium text-(--ui-text-primary)">{project.name}</div><div className={`mt-1 text-xs ${statusTone(project.status)}`}>{project.status}</div></button>)}</aside>
        <section className="rounded-xl border border-(--ui-stroke-secondary) p-4">{selectedProject ? <><div className="flex flex-wrap items-start justify-between gap-3"><div><h2 className="text-lg font-semibold text-(--ui-text-primary)">{selectedProject.name}</h2><p className={`mt-1 text-sm ${statusTone(selectedProject.status)}`}>{selectedProject.status}{selectedProject.job_status ? ` · ${selectedProject.job_status}` : ''}</p></div><div className="flex flex-wrap gap-2"><Button disabled={busy} onClick={() => void preview(selectedProject)} size="sm" type="button">Preview</Button>{selectedProject.published_url && <Button onClick={() => openExternalLink(selectedProject.published_url!)} size="sm" type="button">Open published</Button>}</div></div><p className="mt-4 text-sm text-(--ui-text-secondary)">{selectedProject.agent_summary || selectedProject.prompt}</p><div className="mt-5 flex flex-wrap gap-2"><Button disabled={busy} onClick={() => void act(() => buildWebsite(selectedProject.id, true), 'Build started')} size="sm" type="button">Build</Button><Button disabled={busy} onClick={() => void act(() => deployWebsite(selectedProject.id, true), 'Deployment started')} size="sm" type="button">Deploy</Button>{selectedProject.job_id && selectedProject.job_status === 'running' && <Button disabled={busy} onClick={() => void act(() => pauseWebsiteJob(selectedProject.id, selectedProject.job_id!), 'Job paused')} size="sm" type="button">Pause</Button>}{selectedProject.job_id && selectedProject.job_status === 'paused' && <Button disabled={busy} onClick={() => void act(() => resumeWebsiteJob(selectedProject.id, selectedProject.job_id!), 'Job resumed')} size="sm" type="button">Resume</Button>}{selectedProject.job_id && (selectedProject.job_status === 'running' || selectedProject.job_status === 'queued' || selectedProject.job_status === 'paused') && <Button disabled={busy} onClick={() => void act(() => cancelWebsiteJob(selectedProject.id, selectedProject.job_id!), 'Job cancelled')} size="sm" type="button">Cancel</Button>}{selectedProject.job_id && selectedProject.job_status === 'failed' && <Button disabled={busy} onClick={() => void act(() => retryWebsiteJob(selectedProject.id, selectedProject.job_id!), 'Job retry started')} size="sm" type="button">Retry</Button>}</div><div className="mt-5 flex gap-2"><Input onChange={event => setEditPrompt(event.target.value)} placeholder="Ask the agent to edit this website…" value={editPrompt} /><Button disabled={busy || !editPrompt.trim()} onClick={() => { const message = editPrompt.trim(); setEditPrompt(''); void act(() => editWebsite(selectedProject.id, message, true), 'Website edit started') }} type="button">Edit with agent</Button></div>{selectedProject.last_error && <p className="mt-4 rounded-md border border-red-300/30 bg-red-300/10 p-3 text-sm text-red-100">{selectedProject.last_error}</p>}</> : <div className="py-16 text-center text-sm text-(--ui-text-secondary)">Select a project or create a new website.</div>}</section>
      </div>
    </main>
  )
}
