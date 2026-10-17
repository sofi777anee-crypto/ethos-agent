import { Check, Clock3, Eye, FileCode2, Globe, Loader2, RotateCw, Share2, Sparkles, Undo2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { cn } from "@/lib/utils";
import { copyTextToClipboard } from "@/lib/clipboard";
import { websiteProjectsApi, type WebsiteJobEvent, type WebsiteProject, type WebsiteVerificationReport, useWebsitePreviewTicket } from "@/lib/website-projects";
import { ToolActivityTimeline } from "@/components/ToolActivityTimeline";
import { projectEventsToToolActivities } from "@/lib/project-timeline";

export type WebsiteProjectAction = "refresh" | "publish" | "pause" | "resume" | "cancel" | "retry" | null;

type Props = {
  project: WebsiteProject;
  busy: WebsiteProjectAction;
  onRefresh: () => void;
  onBuild: () => void;
  onPublish: () => void;
  onEdit: () => void;
  progress?: string | null;
  onRetry: () => void;
  onPause: () => void;
  onCancel: () => void;
  onResume: () => void;
  onRollback: (version: string) => void;
};

export function WebsiteProjectResultCard({ project, busy, onRefresh, onBuild, onPublish, onEdit, progress, onRetry, onPause, onCancel, onResume, onRollback }: Props) {
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const [fileContent, setFileContent] = useState<string>("");
  const [compareVersion, setCompareVersion] = useState<string>("");
  const [compareContent, setCompareContent] = useState<string>("");
  const [savingFile, setSavingFile] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);
  const [events, setEvents] = useState<WebsiteJobEvent[]>([]);
  const [verificationReport, setVerificationReport] = useState<WebsiteVerificationReport | null>(null);
  const [verificationLoading, setVerificationLoading] = useState(false);
  const [shareCopied, setShareCopied] = useState(false);
  const timeline = useMemo(() => projectEventsToToolActivities(events), [events]);
  const previewTicket = useWebsitePreviewTicket(project.id, project.status === "Preview ready" || project.status === "Published");
  const previewUrl = previewTicket ? websiteProjectsApi.previewUrl(project.id, "index.html", project.active_version, previewTicket) : "";
  const shareUrl = previewUrl && typeof window !== "undefined"
    ? new URL(previewUrl, window.location.origin).toString()
    : "";
  const version = project.active_version || project.versions.at(-1) || "1";
  const published = Boolean(project.published_url) || project.status === "Published";
  const updatedAt = project.updated_at > 10_000_000_000 ? project.updated_at : project.updated_at * 1000;
  const time = Number.isFinite(updatedAt)
    ? new Date(updatedAt).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })
    : "";
  const status = project.status === "Published" ? "Published" : project.status === "Preview ready" ? "Preview ready" : project.status;
  useEffect(() => {
    if (!selectedFile) return;
    let cancelled = false;
    void websiteProjectsApi.readFile(project.id, selectedFile).then((result) => { if (!cancelled) setFileContent(result.content); }).catch(() => { if (!cancelled) setFileContent("Could not read file"); });
    return () => { cancelled = true; };
  }, [project.id, selectedFile]);
  useEffect(() => {
    if (!selectedFile || !compareVersion) return;
    let cancelled = false;
    void websiteProjectsApi.readFile(project.id, selectedFile, compareVersion).then((result) => { if (!cancelled) setCompareContent(result.content); }).catch(() => { if (!cancelled) setCompareContent("Could not read version"); });
    return () => { cancelled = true; };
  }, [project.id, selectedFile, compareVersion]);
  useEffect(() => {
    let cancelled = false;
    const refreshEvents = async () => {
      try {
        const result = await websiteProjectsApi.getProjectEvents(project.id);
        if (!cancelled) setEvents(result.events);
      } catch { /* Keep the card usable if the event endpoint is temporarily unavailable. */ }
    };
    void refreshEvents();
    const timer = window.setInterval(() => void refreshEvents(), 2000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [project.id]);
  async function loadVerificationReport() {
    if (!version || verificationLoading) return;
    setVerificationLoading(true);
    try { setVerificationReport(await websiteProjectsApi.getVerificationReport(project.id, version)); }
    catch { setVerificationReport({ status: "failed", error: "تعذر تحميل Verification report." }); }
    finally { setVerificationLoading(false); }
  }
  async function saveSelectedFile() {
    if (!selectedFile || savingFile) return;
    setSavingFile(true);
    setFileError(null);
    try { await websiteProjectsApi.writeFile(project.id, selectedFile, fileContent); onRefresh(); }
    catch { setFileError("Could not save the file. Check the connection and try again."); }
    finally { setSavingFile(false); }
  }
  async function copyShareLink() {
    if (!shareUrl) return;
    const copied = await copyTextToClipboard(shareUrl);
    if (copied) {
      setShareCopied(true);
      window.setTimeout(() => setShareCopied(false), 2200);
    }
  }

  return (
    <section className="website-result-card" aria-label={`Website generation result: ${project.name}`}>
      <header className="website-result-header">
        <div className="website-result-brand">
          <div className="website-result-icon" aria-hidden="true"><Globe className="h-5 w-5" /></div>
          <div className="min-w-0">
            <strong title={project.name}>{project.name}</strong>
            <span>{published ? "Published" : "Not published"}{time ? ` · ${time}` : ""}</span>
          </div>
        </div>
        <button type="button" className="website-publish-button" onClick={onPublish} disabled={busy !== null || published || project.status === "Paused"}>
          {busy === "publish" ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
          {published ? "Published" : "Publish"}
        </button>
      </header>
      <div className="website-result-toolbar">
        <span className="website-result-status"><span className="website-status-dot" />{status}</span>
        <span className="website-result-version">Version {version}</span>
        {project.verification_comparison ? <span className={cn("text-xs", project.verification_comparison.status === "regressed" ? "text-red-600" : project.verification_comparison.status === "warning" ? "text-amber-600" : "text-emerald-600")}>Quality: {project.verification_comparison.status}</span> : null}
      </div>
      {(project.last_good_version || project.queue_stats) ? <div className="mx-4 mt-2 flex flex-wrap items-center gap-2 text-xs text-muted-foreground"><span>آخر إصدار سليم: {project.last_good_version || "—"}</span>{project.queue_stats?.running ? <span className="rounded-full bg-blue-50 px-2 py-0.5 text-blue-700">Workers running: {project.queue_stats.running}</span> : null}{project.queue_stats?.queued ? <span className="rounded-full bg-amber-50 px-2 py-0.5 text-amber-700">Queued: {project.queue_stats.queued}</span> : null}{project.verification_comparison?.issues?.length ? <span className="text-red-600">{project.verification_comparison.issues.length} quality issue(s)</span> : null}</div> : null}
      {progress ? <div className="website-result-progress" role="status" aria-live="polite"><Loader2 className="h-4 w-4 animate-spin" /><span>{progress}</span></div> : null}
      {project.generation_fallback ? <div className="website-result-fallback" role="status"><strong>Fallback preview</strong><span>تعذر الوصول إلى مولّد المواقع؛ هذه Preview مرتبطة بطلبك وليست نتيجة التوليد الكامل.</span><small>Retry when the generation service returns or request a specific change.</small></div> : null}
      {project.status === "Failed" && project.last_error ? <div className="website-result-error" role="alert"><strong>Could not complete the operation</strong><span>{project.last_error}</span><small>Review publishing settings, then click Retry.</small></div> : null}
      {project.status === "Preview ready" || project.status === "Published" ? <div className="website-result-preview-wrap">
        {previewUrl ? <iframe title={`معاينة ${project.name}`} src={previewUrl} className="website-result-preview" sandbox="allow-scripts allow-forms allow-popups" /> : <div className="website-result-preview-pending" role="status">جارٍ تأمين رابط Preview…</div>}
      </div> : <div className="website-result-preview-wrap website-result-preview-pending" role="status">ستظهر Preview بعد اكتمال البناء.</div>}
      {timeline.length ? <div className="mx-4 my-3"><ToolActivityTimeline tools={timeline.slice(-80)} /></div> : null}
      {events.length ? <details className="mx-4 my-3 rounded-xl border border-border/60 bg-card/70" open={project.job_status === "running" || project.job_status === "cancelling"}>
        <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2 text-sm font-medium"><Clock3 className="h-4 w-4 text-blue-600" />Task execution log<span className="ms-auto text-xs text-muted-foreground">{events.length} events</span></summary>
        <ol className="grid gap-2 border-t border-border/60 px-3 py-3">
          {events.slice(-12).map((event) => <li key={event.id} className="flex gap-2 text-xs"><span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-blue-500" /><span className="min-w-0 flex-1"><strong className="block font-medium">{event.message}</strong><span className="text-muted-foreground">{event.phase || event.event_type} · {new Date(event.created_at * 1000).toLocaleTimeString()}</span></span></li>)}
        </ol>
      </details> : null}
      {verificationReport ? <details className="mx-4 my-3 rounded-xl border border-border/60 bg-card/70" open>
        <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2 text-sm font-medium"><Eye className="h-4 w-4 text-blue-600" />Verification report<span className={cn("ms-auto text-xs", verificationReport.status === "passed" ? "text-emerald-600" : "text-red-600")}>{verificationReport.status === "passed" ? "Passed" : "Failed"}</span></summary>
        <div className="grid gap-3 border-t border-border/60 px-3 py-3 text-xs">
          {verificationReport.error ? <p className="text-red-600">{verificationReport.error}</p> : null}
          {verificationReport.performance ? <p className="text-muted-foreground">{verificationReport.performance.ttfb_ms !== undefined ? `زمن الاستجابة ${verificationReport.performance.ttfb_ms}ms` : ""}{verificationReport.performance.body_bytes !== undefined ? ` · حجم الصفحة ${Math.round(verificationReport.performance.body_bytes / 1024)}KB` : ""}{verificationReport.performance.total_asset_bytes !== undefined ? ` · الأصول ${Math.round(verificationReport.performance.total_asset_bytes / 1024)}KB` : ""}{verificationReport.performance.request_count_estimate !== undefined ? ` · الطلبات ${verificationReport.performance.request_count_estimate}` : ""}</p> : null}
          {verificationReport.performance?.recommendations?.length ? <ul className="list-disc ps-5 text-amber-600">{verificationReport.performance.recommendations.map((recommendation) => <li key={recommendation}>{recommendation}</li>)}</ul> : null}
          {verificationReport.published ? <p className={verificationReport.published.status === "passed" ? "text-emerald-600" : "text-red-600"}>Published version: {verificationReport.published.status === "passed" ? "Passedت" : "Failedت"}{verificationReport.published.performance?.ttfb_ms !== undefined ? ` · ${verificationReport.published.performance.ttfb_ms}ms` : ""}</p> : null}
          <div className="grid gap-3 sm:grid-cols-2">{Object.entries(verificationReport.viewports || {}).map(([name, result]) => <figure key={name} className="overflow-hidden rounded-lg border border-border/60"><img src={websiteProjectsApi.verificationUrl(project.id, version, `${name}.png`, previewTicket)} alt={`نتيجة فحص ${name}`} className="w-full" /><figcaption className="px-2 py-1">{name === "mobile" ? "Mobile" : "Desktop"} · {result.status}{result.quality?.warnings.length ? <span className="block text-amber-600">{result.quality.warnings.join(" · ")}</span> : null}</figcaption></figure>)}</div>
        </div>
      </details> : null}
      <footer className="website-result-footer">
        {project.files?.length ? <details className="website-files-panel"><summary><FileCode2 className="h-4 w-4" />Files and versions</summary><div className="website-files-list">{project.files.slice(0, 80).map((file) => <button type="button" key={file} onClick={() => { setSelectedFile(file); setFileError(null); }}>{file}</button>)}</div>{selectedFile ? <div className="website-editor"><textarea value={fileContent} onChange={(event) => setFileContent(event.target.value)} spellCheck={false} aria-label={`Edit ${selectedFile}`} /><button type="button" onClick={() => void saveSelectedFile()} disabled={savingFile || busy !== null}>{savingFile ? "Saving…" : "Save file"}</button>{fileError ? <span className="website-file-error" role="alert">{fileError}</span> : null}</div> : null}{selectedFile && project.versions.length > 1 ? <div className="website-compare"><label>Compare with <select value={compareVersion} onChange={(event) => setCompareVersion(event.target.value)}><option value="">Choose version</option>{project.versions.filter((item) => item !== project.active_version).map((item) => <option key={item} value={item}>{item}</option>)}</select></label>{compareVersion ? <div className="website-diff-grid"><div><strong>Current</strong><pre className="website-file-viewer">{fileContent}</pre></div><div><strong>{compareVersion}</strong><pre className="website-file-viewer">{compareContent}</pre></div></div> : null}</div> : null}<div className="website-version-list">{project.versions.map((item) => <button type="button" key={item} onClick={() => onRollback(item)} disabled={busy !== null || item === project.active_version}><Undo2 className="h-3.5 w-3.5" />{item === project.active_version ? `Active ${item}` : `Rollback ${item}`}</button>)}</div></details> : null}
        <div className="website-result-actions">
          {project.status === "Preview ready" || project.status === "Published" ? <a href={previewUrl} target="_blank" rel="noreferrer" className="website-result-action website-result-action-primary"><Eye className="h-4 w-4" />Open preview</a> : null}
          {project.status === "Preview ready" || project.status === "Published" ? <button type="button" className="website-result-action website-result-action-share" onClick={() => void copyShareLink()} disabled={!shareUrl}>{shareCopied ? <Check className="h-4 w-4" /> : <Share2 className="h-4 w-4" />}{shareCopied ? "Copied temporary link" : "Copy temporary link"}</button> : null}
          {project.published_url ? <a href={project.published_url} target="_blank" rel="noreferrer" className="website-result-action website-result-action-success"><Globe className="h-4 w-4" />Open published site</a> : null}
          {project.status === "Preview ready" || project.status === "Published" ? <button type="button" className="website-result-action" onClick={() => void loadVerificationReport()} disabled={verificationLoading}>{verificationLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Eye className="h-4 w-4" />}Verification report</button> : null}
          <button type="button" className="website-result-action" onClick={onEdit}><Sparkles className="h-4 w-4" />Ask for changes</button>
          {project.status === "Paused" ? <button type="button" className="website-result-action" onClick={onResume} disabled={busy !== null}><RotateCw className={cn("h-4 w-4", busy === "resume" && "animate-spin")} />Resume</button> : null}
          {project.job_id && project.job_status === "queued" ? <button type="button" className="website-result-action" onClick={onPause} disabled={busy !== null}><RotateCw className={cn("h-4 w-4", busy === "pause" && "animate-spin")} />Pause</button> : null}
          {project.job_id && ["queued", "running", "cancelling"].includes(project.job_status || "") ? <button type="button" className="website-result-action" onClick={onCancel} disabled={busy !== null}><RotateCw className={cn("h-4 w-4", busy === "cancel" && "animate-spin")} />Cancel</button> : null}
          {project.status === "Draft" ? <button type="button" className="website-result-action website-result-action-primary" onClick={onBuild} disabled={busy !== null}><RotateCw className={cn("h-4 w-4", busy === "refresh" && "animate-spin")} />Build preview</button> : null}
          <button type="button" className="website-result-action" onClick={project.status === "Failed" ? onRetry : onRefresh} disabled={busy !== null}><RotateCw className={cn("h-4 w-4", busy === "refresh" && "animate-spin")} />{project.status === "Failed" ? "Retry" : "Refresh"}</button>
        </div>
        <span className="website-result-hint">Your site is ready to review. The temporary preview link expires after 20 minutes and stays scoped to this project.</span>
      </footer>
    </section>
  );
}
