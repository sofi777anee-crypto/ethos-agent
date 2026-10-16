import { useEffect, useMemo, useState } from "react";
import { CheckCircle2, CircleAlert, Clock3, LoaderCircle, RefreshCw } from "lucide-react";
import { Button } from "@nous-research/ui/ui/components/button";
import { taskRuntimeApi, type TaskRecord, type TaskStatus } from "@/lib/task-runtime";

const labels: Record<TaskStatus, string> = {
  queued: "Queued", planning: "Planning", executing: "Executing", waiting_approval: "Awaiting approval",
  verifying: "Verifying", repairing: "Repairing", paused: "متوقفة مؤقتًا", stopping: "Stopping",
  completed: "Completed", failed: "Failedت", cancelled: "Cancelled", timeout: "Timed out",
};

function StatusIcon({ status }: { status: TaskStatus }) {
  if (["completed"].includes(status)) return <CheckCircle2 className="h-4 w-4 text-emerald-400" />;
  if (["failed", "cancelled", "timeout"].includes(status)) return <CircleAlert className="h-4 w-4 text-red-300" />;
  if (["queued", "paused"].includes(status)) return <Clock3 className="h-4 w-4 text-amber-300" />;
  return <LoaderCircle className="h-4 w-4 animate-spin text-sky-300" />;
}

function formatTime(value: number) {
  return new Date(value * 1000).toLocaleString([], { dateStyle: "short", timeStyle: "short" });
}

export default function TasksPage() {
  const [tasks, setTasks] = useState<TaskRecord[]>([]);
  const [selected, setSelected] = useState<TaskRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setError(null);
    try {
      const result = await taskRuntimeApi.list();
      setTasks(result.tasks);
      if (selected) setSelected((current) => result.tasks.find((task) => task.id === current?.id) ?? current);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { void load(); }, []);

  const activeCount = useMemo(() => tasks.filter((task) => task.is_active).length, [tasks]);

  return (
    <main className="mx-auto flex h-full w-full max-w-6xl flex-col gap-4 overflow-auto p-5" dir="rtl">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div>
          <p className="text-xs uppercase tracking-[0.16em] text-text-tertiary">Task Runtime</p>
          <h1 className="mt-1 text-2xl font-semibold text-midground">Task workspace</h1>
          <p className="mt-1 text-sm text-text-secondary">Unified task log with execution phases and events.</p>
        </div>
        <div className="flex items-center gap-3 text-sm text-text-secondary">
          <span>{activeCount} in progress</span>
          <Button ghost size="icon" onClick={() => void load()} aria-label="Refresh المهام" title="Refresh"><RefreshCw className="h-4 w-4" /></Button>
        </div>
      </header>
      {error && <div className="rounded-lg border border-red-300/30 bg-red-300/10 p-3 text-sm text-red-100">{error}</div>}
      <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]">
        <section className="min-h-0 overflow-auto rounded-xl border border-border bg-card/50 p-2">
          {loading ? <div className="p-6 text-sm text-text-secondary">Loading task history…</div> : tasks.length === 0 ? <div className="p-6 text-sm text-text-secondary">No tasks recorded yet.</div> : tasks.map((task) => (
            <button key={task.id} type="button" onClick={() => { setSelected(task); void taskRuntimeApi.get(task.id).then(setSelected).catch(() => undefined); }} className={`mb-2 w-full rounded-lg border p-3 text-right transition ${selected?.id === task.id ? "border-sky-300/60 bg-sky-300/10" : "border-border hover:bg-midground/5"}`}>
              <div className="flex items-center gap-2"><StatusIcon status={task.status} /><strong className="truncate text-sm text-midground">{task.title}</strong><span className="ms-auto text-xs text-text-tertiary">{labels[task.status]}</span></div>
              <div className="mt-2 flex items-center justify-between text-xs text-text-tertiary"><span>{task.source} · {task.kind}</span><span>{formatTime(task.updated_at)}</span></div>
              <div className="mt-2 h-1 overflow-hidden rounded bg-midground/10"><div className="h-full rounded bg-sky-300 transition-all" style={{ width: `${Math.max(0, Math.min(100, task.progress))}%` }} /></div>
            </button>
          ))}
        </section>
        <section className="min-h-0 overflow-auto rounded-xl border border-border bg-card/50 p-4">
          {!selected ? <div className="flex h-full items-center justify-center text-sm text-text-secondary">Select a task to view its execution log.</div> : <TaskDetails task={selected} onRefresh={async () => { const result = await taskRuntimeApi.get(selected.id); setSelected(result); }} />}
        </section>
      </div>
    </main>
  );
}

function TaskDetails({ task, onRefresh }: { task: TaskRecord; onRefresh: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const control = async (action: "pause" | "resume" | "cancel") => {
    setBusy(true);
    setActionError(null);
    try {
      await taskRuntimeApi.control(task.id, action);
      await onRefresh();
    } catch (reason) {
      setActionError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  };
  const decide = async (decision: "approve" | "reject") => {
    setBusy(true);
    setActionError(null);
    try {
      await (decision === "approve" ? taskRuntimeApi.approve(task.id) : taskRuntimeApi.reject(task.id));
      await onRefresh();
    } catch (reason) {
      setActionError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  };
  const execute = async () => {
    setBusy(true);
    setActionError(null);
    try {
      await taskRuntimeApi.execute(task.id);
      await onRefresh();
    } catch (reason) {
      setActionError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  };

  return <div>
    <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-4"><div><h2 className="text-lg font-semibold text-midground">{task.title}</h2><p className="mt-1 text-xs text-text-tertiary">{task.id} · {task.source_id}</p></div><div className="flex items-center gap-2"><Button ghost size="icon" onClick={() => void onRefresh()} aria-label="Refresh المهمة" title="Refresh"><RefreshCw className="h-4 w-4" /></Button>{task.status === "paused" && <Button onClick={() => void control("resume")} disabled={busy}>Resume</Button>}{task.is_active && task.status !== "paused" && <Button ghost onClick={() => void control("pause")} disabled={busy}>Pause</Button>}{task.is_active && <Button ghost onClick={() => void control("cancel")} disabled={busy}>Cancel</Button>}</div></div>
    {actionError && <div className="mt-3 rounded-lg border border-red-300/30 bg-red-300/10 p-2 text-xs text-red-100">{actionError}</div>}
    <div className="mt-4 grid grid-cols-2 gap-2 text-xs"><div className="rounded-lg bg-midground/5 p-3"><span className="text-text-tertiary">Status</span><strong className="mt-1 block text-midground">{labels[task.status]}</strong></div><div className="rounded-lg bg-midground/5 p-3"><span className="text-text-tertiary">Phase</span><strong className="mt-1 block text-midground">{task.phase}</strong></div></div>
    {task.plan && <section className="mt-5 rounded-lg border border-sky-300/30 bg-sky-300/5 p-3"><div className="flex items-center justify-between gap-2"><h3 className="text-sm font-semibold text-midground">Execution plan</h3><span className="text-xs text-text-tertiary">{task.plan.approval_status}</span></div><p className="mt-2 text-sm text-text-secondary">{task.plan.goal}</p><p className="mt-2 break-all text-[0.68rem] text-text-tertiary">Hash: {task.plan.plan_hash}</p>{task.plan.approval_status === "pending" && <div className="mt-3 flex gap-2"><Button onClick={() => void decide("approve")} disabled={busy}>Approve plan</Button><Button ghost onClick={() => void decide("reject")} disabled={busy}>Reject plan</Button></div>}{task.plan.approval_status === "approved" && task.status === "planning" && <div className="mt-3"><Button onClick={() => void execute()} disabled={busy}>Start execution</Button></div>}</section>}
    <h3 className="mt-6 border-b border-border pb-2 text-sm font-semibold text-midground">Execution steps</h3>
    <ol className="mt-3 space-y-2">{(task.steps ?? []).map((step) => <li key={step.id} className="rounded-lg border border-border p-3"><div className="flex items-center justify-between gap-2"><strong className="text-sm text-midground">{step.title}</strong><span className="text-xs text-text-tertiary">{step.status} · {step.attempt}/{step.max_attempts}</span></div>{step.depends_on?.length ? <p className="mt-1 text-[0.68rem] text-text-tertiary">Depends on: {step.depends_on.join(", ")}</p> : null}<div className="mt-2 h-1 overflow-hidden rounded bg-midground/10"><div className="h-full rounded bg-sky-300" style={{ width: `${Math.max(0, Math.min(100, step.progress))}%` }} /></div></li>)}</ol>
    <h3 className="mt-6 border-b border-border pb-2 text-sm font-semibold text-midground">Event log</h3>
    <ol className="mt-3 space-y-3">{(task.events ?? []).map((event) => <li key={event.id} className="relative border-s border-border pe-3 ps-4 text-right"><span className="absolute -start-[0.35rem] top-1 h-2 w-2 rounded-full bg-sky-300" /><div className="flex items-center justify-between gap-2 text-xs"><strong className="text-midground">{event.message}</strong><time className="text-text-tertiary">{formatTime(event.created_at)}</time></div><p className="mt-1 text-[0.68rem] text-text-tertiary">{event.event_type}{event.phase ? ` · ${event.phase}` : ""}</p></li>)}</ol>
  </div>;
}
