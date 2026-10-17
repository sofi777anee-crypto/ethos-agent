import { useEffect, useMemo, useState } from "react";
import { ArrowLeft, Copy, ExternalLink, Globe2, LoaderCircle, RotateCcw, Send, Sparkles } from "lucide-react";
import { Link, useSearchParams } from "react-router";
import { Button } from "@nous-research/ui/ui/components/button";
import { cn } from "@/lib/utils";
import { websiteProjectsApi, type RuntimeAgentQuestion, type WebsiteJobEvent, type WebsiteProject, type WebsiteStatus, useWebsitePreviewTicket } from "@/lib/website-projects";
import { copyTextToClipboard } from "@/lib/clipboard";
import { AgentQuestionCard } from "@/components/AgentQuestionCard";
import { ToolActivityTimeline } from "@/components/ToolActivityTimeline";
import { projectEventsToToolActivities } from "@/lib/project-timeline";

const statusLabel: Record<WebsiteStatus, string> = {
  Draft: "Draft",
  Generating: "Preparing website",
  Building: "Building website",
  Paused: "Paused",
  "Preview ready": "Preview ready",
  Deploying: "Deploying",
  Published: "Published",
  Failed: "Failed",
};

type PendingWebsiteAction = { kind: "create" | "edit"; prompt: string };

export default function WebsiteBuilderPage() {
  const [params] = useSearchParams();
  const [project, setProject] = useState<WebsiteProject | null>(null);
  const [projectEvents, setProjectEvents] = useState<WebsiteJobEvent[]>([]);
  const [prompt, setPrompt] = useState(params.get("prompt") || "");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [agentQuestion, setAgentQuestion] = useState<RuntimeAgentQuestion | null>(null);
  const [pendingAction, setPendingAction] = useState<PendingWebsiteAction | null>(null);
  const timeline = useMemo(() => projectEventsToToolActivities(projectEvents), [projectEvents]);
  const previewTicket = useWebsitePreviewTicket(project?.id, Boolean(project && ["Preview ready", "Published"].includes(project.status)));
  const previewUrl = useMemo(() => project && previewTicket ? websiteProjectsApi.previewUrl(project.id, "index.html", project.active_version, previewTicket) : "", [project, previewTicket]);

  async function waitForProject(id: string): Promise<WebsiteProject> {
    // Match the server-side OpenCode cap so the page does not give up early.
    for (let attempt = 0; attempt < 1800; attempt += 1) {
      const current = await websiteProjectsApi.get(id);
      setProject(current);
      if (!["Generating", "Building", "Deploying"].includes(current.status)) return current;
      await new Promise(resolve => setTimeout(resolve, 500));
    }
    throw new Error("The background task timed out");
  }

  useEffect(() => {
    if (!project?.id) return;
    let alive = true;
    const refresh = async () => {
      try {
        const result = await websiteProjectsApi.getProjectEvents(project.id);
        if (alive) setProjectEvents(result.events);
      } catch { /* Keep the project workspace usable during event-service interruptions. */ }
    };
    void refresh();
    const timer = window.setInterval(() => void refresh(), 1500);
    return () => { alive = false; window.clearInterval(timer); };
  }, [project?.id]);

  async function prepareRuntime(action: PendingWebsiteAction): Promise<boolean> {
    const runtime = await websiteProjectsApi.runtimeStatus();
    if (runtime.ready) return true;
    if (!runtime.installable) throw new Error(runtime.message || "Ethos Code is unavailable in this environment.");
    const question = await websiteProjectsApi.runtimeQuestion(action.prompt, action.kind);
    setPendingAction(action);
    setAgentQuestion(question);
    return false;
  }

  async function executeCreate(text: string) {
    setProjectEvents([]);
    const created = await websiteProjectsApi.create(text);
    setProject(created);
    const generated = await websiteProjectsApi.generate(created.id, text, true);
    setProject(generated);
    const ready = await waitForProject(generated.id);
    const building = await websiteProjectsApi.build(ready.id, true);
    setProject(await waitForProject(building.id));
    setPrompt("");
  }

  async function executeEdit(text: string) {
    if (!project) return;
    const edited = await websiteProjectsApi.agentEdit(project.id, text, true);
    setProject(edited);
    const ready = await waitForProject(edited.id);
    const building = await websiteProjectsApi.build(ready.id, true);
    setMessage("");
    setProject(await waitForProject(building.id));
  }

  // The URL prompt is intentionally consumed once when the page opens.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { if (prompt.trim()) void create(prompt); }, []);

  async function create(text: string) {
    if (!text.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      const ready = await prepareRuntime({ kind: "create", prompt: text });
      if (!ready) return;
      await executeCreate(text);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create website");
    } finally {
      setBusy(false);
    }
  }

  async function build() {
    if (!project || busy) return;
    setBusy(true);
    setError("");
    try {
      const queued = await websiteProjectsApi.build(project.id, true);
      setProject(await waitForProject(queued.id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not build website");
    } finally {
      setBusy(false);
    }
  }

  async function publish() {
    if (!project || busy) return;
    setBusy(true);
    setError("");
    try {
      const queued = await websiteProjectsApi.deploy(project.id, true);
      setProject(await waitForProject(queued.id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not publish website");
    } finally {
      setBusy(false);
    }
  }

  async function copyPublishedUrl() {
    if (!project?.published_url) return;
    if (!(await copyTextToClipboard(project.published_url))) setError("Could not copy link");
  }

  async function applyEdit() {
    if (!project || !message.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      const ready = await prepareRuntime({ kind: "edit", prompt: message });
      if (!ready) return;
      await executeEdit(message);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not apply edit");
    } finally {
      setBusy(false);
    }
  }

  async function answerAgentQuestion(choice: "approve" | "decline", thoughts: string) {
    if (!pendingAction || busy) return;
    const action = pendingAction;
    setBusy(true);
    setError("");
    try {
      if (choice === "decline") {
        setError(agentQuestion?.decline_reply || "");
        setAgentQuestion(null);
        setPendingAction(null);
        return;
      }
      const installed = await websiteProjectsApi.installRuntime(true);
      if (!installed.ready) throw new Error(installed.error || installed.message || "Ethos Code could not be prepared.");
      setAgentQuestion(null);
      setPendingAction(null);
      const request = thoughts ? `${action.prompt}\n\nAdditional instructions from the user's reply: ${thoughts}` : action.prompt;
      if (action.kind === "create") await executeCreate(request);
      else await executeEdit(request);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not continue the website task");
    } finally {
      setBusy(false);
    }
  }

  async function rollback(version: string) {
    if (!project || busy || version === project.active_version) return;
    setBusy(true);
    setError("");
    try {
      setProject(await websiteProjectsApi.rollback(project.id, version));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not restore version");
    } finally {
      setBusy(false);
    }
  }

  return <div className="flex min-h-0 flex-1 flex-col gap-4 p-1 sm:p-3">
    <header className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border/60 bg-card/80 p-4 shadow-sm">
      <div className="flex items-center gap-3">
        <Link to="/chat-bubbles" className="rounded-lg p-2 hover:bg-muted" aria-label="Back to chat"><ArrowLeft className="h-4 w-4" /></Link>
        <div className="rounded-xl bg-blue-600 p-2 text-white"><Globe2 className="h-5 w-5" /></div>
        <div><h1 className="text-lg font-semibold">Create a website</h1><p className="text-xs text-muted-foreground">A dedicated workspace with preview and versions</p></div>
      </div>
      {project && <div className="flex flex-wrap items-center gap-2">
        <span className={cn("rounded-full px-3 py-1 text-xs font-medium", project.status === "Failed" ? "bg-red-100 text-red-700" : project.status === "Published" ? "bg-emerald-100 text-emerald-700" : "bg-blue-100 text-blue-700")}>{statusLabel[project.status]}</span>
        <Button size="sm" onClick={() => void build()} disabled={busy}><RotateCcw className="me-1 h-3.5 w-3.5" />Rebuild</Button>
        <Button size="sm" onClick={() => void publish()} disabled={busy || !["Preview ready", "Published"].includes(project.status)}>{busy ? <LoaderCircle className="me-1 h-3.5 w-3.5 animate-spin" /> : <Globe2 className="me-1 h-3.5 w-3.5" />}{project.status === "Published" ? "Republish" : "Publish"}</Button>
      </div>}
    </header>

    {error && <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800" role="alert">{error}</div>}
    {project && timeline.length > 0 && <section className="rounded-2xl border border-border/60 bg-card/80 p-4 shadow-sm"><ToolActivityTimeline tools={timeline.slice(-80)} /></section>}
    {agentQuestion && pendingAction ? <div className="grid flex-1 place-items-center px-2 py-8"><AgentQuestionCard question={agentQuestion} busy={busy} onSubmit={(choice, thoughts) => void answerAgentQuestion(choice, thoughts)} /></div> : !project ? <section className="grid flex-1 place-items-center rounded-2xl border border-dashed border-border/70 bg-muted/20 p-8">
      <div className="w-full max-w-xl text-center">
        <Sparkles className="mx-auto mb-4 h-10 w-10 text-blue-600" />
        <h2 className="text-2xl font-semibold">What website do you want to create?</h2>
        <p className="mt-2 text-sm text-muted-foreground">Describe the idea, audience, and style. The agent will build pages and files for the project.</p>
        <div className="mt-6 flex gap-2">
          <input className="min-w-0 flex-1 rounded-xl border border-border bg-background px-4 py-3 text-sm outline-none focus:ring-2 focus:ring-blue-500" value={prompt} onChange={event => setPrompt(event.target.value)} onKeyDown={event => { if (event.key === "Enter") void create(prompt); }} placeholder="Create a modern specialty coffee shop" />
          <Button onClick={() => void create(prompt)} disabled={busy || !prompt.trim()}>{busy ? <LoaderCircle className="me-1 h-4 w-4 animate-spin" /> : <Send className="me-1 h-4 w-4" />}{busy ? "Creating website…" : "إنشاء"}</Button>
        </div>
        {busy && <p className="mt-3 text-xs text-muted-foreground">The agent is analyzing the brief and generating website files. You can follow the progress here.</p>}
      </div>
    </section> : <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[minmax(280px,0.8fr)_minmax(0,1.6fr)]">
      <section className="flex min-h-0 flex-col rounded-2xl border border-border/60 bg-card p-4 shadow-sm">
        <div className="mb-3"><h2 className="font-semibold">{project.name}</h2><p className="mt-1 text-xs text-muted-foreground">{project.agent_summary || project.prompt}</p></div>
        <div className="mb-3 rounded-xl border border-border/60 bg-muted/20 p-3">
          <div className="mb-2 flex items-center justify-between"><p className="text-xs font-medium">Versions</p><span className="text-[11px] text-muted-foreground">Active: {project.active_version ? project.active_version.slice(-8) : "—"}</span></div>
          <div className="grid max-h-32 gap-1 overflow-auto">{project.versions.map(version => <button key={version} type="button" onClick={() => void rollback(version)} disabled={busy || version === project.active_version} className={cn("rounded-md px-2 py-1.5 text-start text-xs transition-colors", version === project.active_version ? "bg-blue-100 font-medium text-blue-700" : "hover:bg-muted")}>{version}{version === project.active_version ? " · Active" : " · Rollback"}</button>)}</div>
        </div>
        <div className="mt-auto rounded-xl border border-border/60 bg-muted/20 p-3">
          <p className="mb-2 text-xs font-medium">Request any edit in natural language</p>
          <textarea className="min-h-24 w-full resize-none rounded-lg border border-border bg-background p-3 text-sm outline-none focus:ring-2 focus:ring-blue-500" value={message} onChange={event => setMessage(event.target.value)} placeholder="Add a pricing page and make the design more premium" />
          <Button className="mt-2 w-full" onClick={() => void applyEdit()} disabled={busy || !message.trim()}>{busy ? <LoaderCircle className="me-1 h-4 w-4 animate-spin" /> : <Send className="me-1 h-4 w-4" />}Apply edit</Button>
        </div>
        {project.published_url && <div className="mt-3 grid gap-2">
          <p className="rounded-lg bg-emerald-50 p-3 text-center text-sm font-medium text-emerald-700">تم Publish موقعك بنجاح</p>
          <a href={project.published_url} target="_blank" rel="noreferrer" className="flex items-center justify-center gap-2 rounded-lg bg-emerald-50 p-3 text-sm font-medium text-emerald-700">Open website<ExternalLink className="h-4 w-4" /></a>
          <Button onClick={() => void copyPublishedUrl()}><Copy className="me-1 h-4 w-4" />Copy link</Button>
        </div>}
      </section>
      <section className="flex min-h-[420px] min-w-0 flex-col overflow-hidden rounded-2xl border border-border/60 bg-muted/30 shadow-sm">
        <div className="flex items-center justify-between border-b border-border/60 bg-card px-4 py-3"><span className="text-sm font-medium">Preview</span><span className="text-xs text-muted-foreground">Appears after a successful build</span></div>
        {project.status === "Preview ready" || project.status === "Published" ? previewUrl ? <iframe title="معاينة الموقع" src={previewUrl} className="min-h-0 flex-1 bg-white" sandbox="allow-scripts" /> : <div className="grid flex-1 place-items-center p-8 text-center text-sm text-muted-foreground">Securing preview URL…</div> : <div className="grid flex-1 place-items-center p-8 text-center text-sm text-muted-foreground">{project.last_error || "Preparing website…"}</div>}
      </section>
    </div>}
  </div>;
}
