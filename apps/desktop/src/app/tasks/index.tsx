import { useEffect, useMemo, useState } from 'react'

import {
  approveTask,
  controlTask,
  executeTask,
  getTask,
  listTasks,
  rejectTask,
  type TaskRecord,
  type TaskStatus
} from '@/ethos'
import { notify, notifyError } from '@/store/notifications'

import { PanelEmpty } from '../overlays/panel'

const labels: Record<TaskStatus, string> = {
  queued: 'Queued',
  planning: 'Planning',
  executing: 'Executing',
  waiting_approval: 'Awaiting approval',
  verifying: 'Verifying',
  repairing: 'Repairing',
  paused: 'Paused',
  stopping: 'Stopping',
  completed: 'Completed',
  failed: 'Failed',
  cancelled: 'Cancelled',
  timeout: 'Timed out'
}

function formatTime(value: number): string {
  return new Date(value * 1000).toLocaleString([], { dateStyle: 'short', timeStyle: 'short' })
}

function statusTone(status: TaskStatus): string {
  if (status === 'completed') return 'text-emerald-400'
  if (['failed', 'cancelled', 'timeout'].includes(status)) return 'text-red-300'
  if (['queued', 'paused'].includes(status)) return 'text-amber-300'
  return 'text-sky-300'
}

export function TasksView() {
  const [tasks, setTasks] = useState<TaskRecord[]>([])
  const [selected, setSelected] = useState<TaskRecord | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = async () => {
    setError(null)
    try {
      const result = await listTasks()
      setTasks(result.tasks)
      if (selected) {
        setSelected(current => result.tasks.find(task => task.id === current?.id) ?? current)
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
    const timer = window.setInterval(() => void load(), 5000)
    return () => window.clearInterval(timer)
    // The selected task is intentionally read from the current closure only when
    // a refresh happens; the interval must not be recreated on every selection.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const activeCount = useMemo(() => tasks.filter(task => task.is_active).length, [tasks])

  const selectTask = async (task: TaskRecord) => {
    setSelected(task)
    try {
      setSelected(await getTask(task.id))
    } catch {
      // Keep the list row usable when a detail request races a backend refresh.
    }
  }

  return (
    <main className="flex h-full min-h-0 w-full flex-col gap-4 overflow-auto p-5" dir="ltr">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-(--ui-stroke-secondary) pb-4">
        <div>
          <p className="text-xs uppercase tracking-[0.16em] text-(--ui-text-quaternary)">Task Runtime</p>
          <h1 className="mt-1 text-2xl font-semibold text-(--ui-text-primary)">Task workspace</h1>
          <p className="mt-1 text-sm text-(--ui-text-secondary)">Unified execution history, approvals, and runtime controls.</p>
        </div>
        <div className="flex items-center gap-3 text-sm text-(--ui-text-secondary)">
          <span>{activeCount} in progress</span>
          <button className="rounded-md border border-(--ui-stroke-secondary) px-3 py-1.5 hover:bg-(--ui-fill-quaternary)" onClick={() => void load()} type="button">
            Refresh
          </button>
        </div>
      </header>

      {error && <div className="rounded-lg border border-red-300/30 bg-red-300/10 p-3 text-sm text-red-100">{error}</div>}

      <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]">
        <section className="min-h-0 overflow-auto rounded-xl border border-(--ui-stroke-secondary) p-2">
          {loading ? (
            <div className="p-6 text-sm text-(--ui-text-secondary)">Loading task history…</div>
          ) : tasks.length === 0 ? (
            <PanelEmpty description="Tasks created by agent projects and scheduled work will appear here." title="No tasks recorded yet" />
          ) : (
            tasks.map(task => (
              <button
                className={`mb-2 w-full rounded-lg border p-3 text-left transition ${selected?.id === task.id ? 'border-sky-300/60 bg-sky-300/10' : 'border-(--ui-stroke-secondary) hover:bg-(--ui-fill-quaternary)'}`}
                key={task.id}
                onClick={() => void selectTask(task)}
                type="button"
              >
                <div className="flex items-center gap-2">
                  <span className={`h-2 w-2 rounded-full ${statusTone(task.status)} bg-current`} />
                  <strong className="truncate text-sm text-(--ui-text-primary)">{task.title}</strong>
                  <span className="ml-auto text-xs text-(--ui-text-quaternary)">{labels[task.status]}</span>
                </div>
                <div className="mt-2 flex items-center justify-between text-xs text-(--ui-text-quaternary)">
                  <span>{task.source} · {task.kind}</span>
                  <span>{formatTime(task.updated_at)}</span>
                </div>
                <div className="mt-2 h-1 overflow-hidden rounded bg-(--ui-fill-quaternary)">
                  <div className="h-full rounded bg-sky-300 transition-all" style={{ width: `${Math.max(0, Math.min(100, task.progress))}%` }} />
                </div>
              </button>
            ))
          )}
        </section>

        <section className="min-h-0 overflow-auto rounded-xl border border-(--ui-stroke-secondary) p-4">
          {!selected ? <div className="flex h-full items-center justify-center text-sm text-(--ui-text-secondary)">Select a task to view its execution log.</div> : <TaskDetails task={selected} onRefresh={async () => setSelected(await getTask(selected.id))} />}
        </section>
      </div>
    </main>
  )
}

function TaskDetails({ task, onRefresh }: { task: TaskRecord; onRefresh: () => Promise<void> }) {
  const [busy, setBusy] = useState(false)
  const act = async (operation: () => Promise<TaskRecord>, message: string) => {
    setBusy(true)
    try {
      const next = await operation()
      notify({ kind: 'success', title: message, message: next.title })
      await onRefresh()
    } catch (reason) {
      notifyError(reason, 'Task action failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-(--ui-stroke-secondary) pb-4">
        <div><h2 className="text-lg font-semibold text-(--ui-text-primary)">{task.title}</h2><p className="mt-1 text-xs text-(--ui-text-quaternary)">{task.id} · {task.source_id}</p></div>
        <div className="flex flex-wrap items-center gap-2">
          <button className="rounded-md border border-(--ui-stroke-secondary) px-2.5 py-1.5 text-sm hover:bg-(--ui-fill-quaternary)" disabled={busy} onClick={() => void onRefresh()} type="button">Refresh</button>
          {task.status === 'paused' && <button className="rounded-md bg-sky-300 px-2.5 py-1.5 text-sm text-slate-950" disabled={busy} onClick={() => void act(() => controlTask(task.id, 'resume'), 'Task resumed')} type="button">Resume</button>}
          {task.is_active && task.status !== 'paused' && <button className="rounded-md border border-(--ui-stroke-secondary) px-2.5 py-1.5 text-sm" disabled={busy} onClick={() => void act(() => controlTask(task.id, 'pause'), 'Task paused')} type="button">Pause</button>}
          {task.is_active && <button className="rounded-md border border-red-300/40 px-2.5 py-1.5 text-sm text-red-200" disabled={busy} onClick={() => void act(() => controlTask(task.id, 'cancel'), 'Task cancelled')} type="button">Cancel</button>}
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-2 text-xs"><div className="rounded-lg bg-(--ui-fill-quaternary) p-3"><span className="text-(--ui-text-quaternary)">Status</span><strong className="mt-1 block text-(--ui-text-primary)">{labels[task.status]}</strong></div><div className="rounded-lg bg-(--ui-fill-quaternary) p-3"><span className="text-(--ui-text-quaternary)">Phase</span><strong className="mt-1 block text-(--ui-text-primary)">{task.phase}</strong></div></div>

      {task.plan && <section className="mt-5 rounded-lg border border-sky-300/30 bg-sky-300/5 p-3"><div className="flex items-center justify-between gap-2"><h3 className="text-sm font-semibold text-(--ui-text-primary)">Execution plan</h3><span className="text-xs text-(--ui-text-quaternary)">{task.plan.approval_status}</span></div><p className="mt-2 text-sm text-(--ui-text-secondary)">{task.plan.goal}</p><p className="mt-2 break-all text-[0.68rem] text-(--ui-text-quaternary)">Hash: {task.plan.plan_hash}</p>{task.plan.approval_status === 'pending' && <div className="mt-3 flex gap-2"><button className="rounded-md bg-sky-300 px-2.5 py-1.5 text-sm text-slate-950" disabled={busy} onClick={() => void act(() => approveTask(task.id), 'Plan approved')} type="button">Approve plan</button><button className="rounded-md border border-(--ui-stroke-secondary) px-2.5 py-1.5 text-sm" disabled={busy} onClick={() => void act(() => rejectTask(task.id), 'Plan rejected')} type="button">Reject plan</button></div>}{task.plan.approval_status === 'approved' && task.status === 'planning' && <div className="mt-3"><button className="rounded-md bg-sky-300 px-2.5 py-1.5 text-sm text-slate-950" disabled={busy} onClick={() => void act(() => executeTask(task.id), 'Execution started')} type="button">Start execution</button></div>}</section>}

      <h3 className="mt-6 border-b border-(--ui-stroke-secondary) pb-2 text-sm font-semibold text-(--ui-text-primary)">Execution steps</h3>
      <ol className="mt-3 space-y-2">{(task.steps ?? []).map(step => <li className="rounded-lg border border-(--ui-stroke-secondary) p-3" key={step.id}><div className="flex items-center justify-between gap-2"><strong className="text-sm text-(--ui-text-primary)">{step.title}</strong><span className="text-xs text-(--ui-text-quaternary)">{step.status} · {step.attempt}/{step.max_attempts}</span></div>{step.depends_on?.length ? <p className="mt-1 text-[0.68rem] text-(--ui-text-quaternary)">Depends on: {step.depends_on.join(', ')}</p> : null}<div className="mt-2 h-1 overflow-hidden rounded bg-(--ui-fill-quaternary)"><div className="h-full rounded bg-sky-300" style={{ width: `${Math.max(0, Math.min(100, step.progress))}%` }} /></div></li>)}</ol>

      <h3 className="mt-6 border-b border-(--ui-stroke-secondary) pb-2 text-sm font-semibold text-(--ui-text-primary)">Event log</h3>
      <ol className="mt-3 space-y-3">{(task.events ?? []).map(event => <li className="relative border-l border-(--ui-stroke-secondary) pl-4" key={event.id}><span className="absolute -left-[0.35rem] top-1 h-2 w-2 rounded-full bg-sky-300" /><div className="flex items-center justify-between gap-2 text-xs"><strong className="text-(--ui-text-primary)">{event.message}</strong><time className="text-(--ui-text-quaternary)">{formatTime(event.created_at)}</time></div><p className="mt-1 text-[0.68rem] text-(--ui-text-quaternary)">{event.event_type}{event.phase ? ` · ${event.phase}` : ''}</p></li>)}</ol>
    </div>
  )
}
