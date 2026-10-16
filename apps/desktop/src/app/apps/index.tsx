import { useCallback, useEffect, useState } from 'react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { apkDownloadUrl, apkReleaseDownloadUrl, apkPreviewUrl, buildApkProject, createApkProject, generateApkProject, getApkCapabilities, listApkProjects, releaseApkProject, type ApkCapabilities, type ApkProject } from '@/ethos'
import { openExternalLink } from '@/lib/external-link'
import { AppWindow, RefreshCw } from '@/lib/icons'
import { notify, notifyError } from '@/store/notifications'

export function AppsView() {
  const [projects, setProjects] = useState<ApkProject[]>([])
  const [selected, setSelected] = useState<ApkProject | null>(null)
  const [capabilities, setCapabilities] = useState<ApkCapabilities | null>(null)
  const [prompt, setPrompt] = useState('')
  const [name, setName] = useState('')
  const [version, setVersion] = useState('1.0.0')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      const [result, caps] = await Promise.all([listApkProjects(), getApkCapabilities()])
      setProjects(result.projects)
      setCapabilities(caps)
      setSelected(current => current ? result.projects.find(project => project.id === current.id) ?? current : result.projects[0] ?? null)
    } catch (error) { notifyError(error, 'Unable to load app projects') }
  }, [])
  useEffect(() => { void load() }, [load])
  useEffect(() => {
    if (!selected || !['Generating', 'Building', 'Signing'].includes(selected.status)) return
    const timer = window.setInterval(() => void load(), 1500)
    return () => window.clearInterval(timer)
  }, [load, selected?.id, selected?.status])

  async function create() {
    if (!prompt.trim()) return
    setBusy(true)
    try {
      const project = await createApkProject(prompt.trim(), name.trim() || undefined)
      setProjects(current => [project, ...current]); setSelected(project); setPrompt(''); setName('')
      const generated = await generateApkProject(project.id)
      setSelected(generated); setProjects(current => current.map(item => item.id === generated.id ? generated : item))
      notify({ kind: 'success', title: 'App generation started', message: 'The project is running in the background.' })
    } catch (error) { notifyError(error, 'Unable to create app project') } finally { setBusy(false) }
  }
  async function action(fn: () => Promise<ApkProject>, title: string) {
    setBusy(true); try { const result = await fn(); setSelected(result); setProjects(current => current.map(item => item.id === result.id ? result : item)); notify({ kind: 'success', title, message: 'The app project was updated.' }) } catch (error) { notifyError(error, 'App operation failed') } finally { setBusy(false) }
  }

  return <main className="flex h-full min-h-0 w-full flex-col gap-5 overflow-auto p-5"><header className="flex flex-wrap items-center justify-between gap-3 border-b border-(--ui-stroke-secondary) pb-4"><div className="flex items-center gap-3"><AppWindow className="size-5 text-violet-300" /><div><p className="text-xs uppercase tracking-[0.16em] text-(--ui-text-quaternary)">Agent Studio</p><h1 className="mt-1 text-2xl font-semibold text-(--ui-text-primary)">Create an Android app</h1><p className="mt-1 text-sm text-(--ui-text-secondary)">Generate, build, preview, and release APK applications.</p></div></div><Button onClick={() => void load()} size="sm" type="button"><RefreshCw className="size-4" /> Refresh</Button></header><section className="rounded-xl border border-(--ui-stroke-secondary) p-4"><h2 className="text-base font-semibold text-(--ui-text-primary)">New app</h2><div className="mt-3 grid gap-2 md:grid-cols-[minmax(0,1fr)_220px_auto]"><Input onChange={event => setPrompt(event.target.value)} placeholder="Describe the Android app you want…" value={prompt} /><Input onChange={event => setName(event.target.value)} placeholder="App name (optional)" value={name} /><Button disabled={busy || !prompt.trim()} onClick={() => void create()} type="button">Create and generate</Button></div>{capabilities && <p className="mt-3 text-xs text-(--ui-text-secondary)">Build environment: {capabilities.ready ? 'ready' : `missing ${capabilities.missing.join(', ') || 'requirements'}`} · Release: {capabilities.release_ready ? 'ready' : 'debug APK only'}</p>}</section><div className="grid min-h-0 gap-5 lg:grid-cols-[260px_minmax(0,1fr)]"><aside className="space-y-2">{projects.map(project => <button className={`w-full rounded-lg border p-3 text-left ${selected?.id === project.id ? 'border-violet-300/60 bg-violet-300/10' : 'border-(--ui-stroke-secondary)'}`} key={project.id} onClick={() => setSelected(project)} type="button"><div className="truncate text-sm font-medium text-(--ui-text-primary)">{project.name}</div><div className="mt-1 text-xs text-(--ui-text-secondary)">{project.status} · {project.progress}%</div></button>)}</aside><section className="rounded-xl border border-(--ui-stroke-secondary) p-4">{selected ? <><h2 className="text-lg font-semibold text-(--ui-text-primary)">{selected.name}</h2><p className="mt-1 text-sm text-(--ui-text-secondary)">{selected.phase || selected.status} · {selected.progress}%</p><div className="mt-5 flex flex-wrap gap-2"><Button disabled={busy} onClick={() => void action(() => generateApkProject(selected.id), 'Generation started')} size="sm" type="button">Generate</Button><Button disabled={busy} onClick={() => void action(() => buildApkProject(selected.id), 'Build started')} size="sm" type="button">Build APK</Button><Input className="w-28" onChange={event => setVersion(event.target.value)} value={version} /><Button disabled={busy || !capabilities?.release_ready} onClick={() => void action(() => releaseApkProject(selected.id, version), 'Release started')} size="sm" type="button">Release</Button>{selected.preview?.status === 'ready' && <Button onClick={() => openExternalLink(apkPreviewUrl(selected.id))} size="sm" type="button">Preview</Button>}{selected.artifact && <Button onClick={() => openExternalLink(apkDownloadUrl(selected.id))} size="sm" type="button">Download APK</Button>}{selected.release_artifact && <Button onClick={() => openExternalLink(apkReleaseDownloadUrl(selected.id))} size="sm" type="button">Download release</Button>}</div>{selected.last_error && <p className="mt-4 rounded-md border border-red-300/30 bg-red-300/10 p-3 text-sm text-red-100">{selected.last_error}</p>}</> : <div className="py-16 text-center text-sm text-(--ui-text-secondary)">Create an app project to begin.</div>}</section></div></main>
}
