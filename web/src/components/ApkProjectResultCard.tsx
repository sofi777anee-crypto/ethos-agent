import { Download, Eye, FileCode2, Loader2, RefreshCw, Smartphone } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { apkProjectsApi, type ApkCapabilities, type ApkProject, type ApkProjectEvent } from "@/lib/apk-projects";
import { hideInternalProviderName } from "@/lib/provider-display";
import { ToolActivityTimeline } from "@/components/ToolActivityTimeline";
import { projectEventsToToolActivities } from "@/lib/project-timeline";

type Props = { project: ApkProject; busy?: boolean; onRefresh: () => void; onBuild: () => void; onRelease: () => void; onRetry: () => void };

export function ApkProjectResultCard({ project, busy = false, onRefresh, onBuild, onRelease, onRetry }: Props) {
  const [events, setEvents] = useState<ApkProjectEvent[]>(project.events || []);
  const [capabilities, setCapabilities] = useState<ApkCapabilities | null>(null);
  const timeline = useMemo(() => projectEventsToToolActivities(events), [events]);
  useEffect(() => {
    let cancelled = false;
    const refreshEvents = () => void apkProjectsApi.events(project.id).then((result) => { if (!cancelled) setEvents(result.events); }).catch(() => undefined);
    refreshEvents();
    const timer = ["Generating", "Building", "Signing"].includes(project.status) ? window.setInterval(refreshEvents, 1200) : undefined;
    void apkProjectsApi.capabilities().then((result) => { if (!cancelled) setCapabilities(result); }).catch(() => undefined);
    return () => { cancelled = true; if (timer !== undefined) window.clearInterval(timer); };
  }, [project.id, project.status]);
  const active = busy || ["Generating", "Building", "Signing"].includes(project.status);
  const ready = project.status === "Ready" && project.artifact;
  return (
    <section className="website-result-card apk-result-card" aria-label={`نتيجة إنشاء تطبيق Android: ${project.name}`} dir="ltr">
      <header className="website-result-header">
        <div className="website-result-brand">
          <div className="website-result-icon" aria-hidden="true"><Smartphone className="h-5 w-5" /></div>
          <div className="min-w-0"><strong title={project.name}>{project.name}</strong><span>Android · {project.status}</span></div>
        </div>
        {ready ? <a className="website-publish-button" href={apkProjectsApi.downloadUrl(project.id)}>Download APK</a> : null}
      </header>
      <div className="website-result-toolbar"><span className="website-result-status"><span className="website-status-dot" />{project.phase}</span><span className="website-result-version">{project.progress}%</span><span className="text-xs text-muted-foreground">Debug build</span></div>
      {active ? <div className="website-result-progress" role="status" aria-live="polite"><Loader2 className="h-4 w-4 animate-spin" /><span>{project.status === "Generating" ? "Ethos Code ينشئ مشروع Android…" : project.status === "Signing" ? "يُبنى Release APK ويُتحقق من التوقيع…" : "يُبنى APK ويُفحص…"}</span></div> : null}
      {project.status === "Failed" ? <div className="website-result-error" role="alert"><strong>Could not complete app build</strong><span>{hideInternalProviderName(project.last_error || "Review the task log and try again.")}</span></div> : null}
      {project.preview?.status === "ready" ? <div className="website-result-preview-wrap"><img className="website-result-preview object-contain bg-slate-100" src={apkProjectsApi.previewUrl(project.id)} alt={`App preview: ${project.name}`} /></div> : <div className="website-result-preview-wrap website-result-preview-pending" role="status">{project.preview?.status === "unavailable" ? "تم البناء، لكن محاكي Android غير متاح لالتقاط Preview في هذه البيئة." : "The device preview will appear when an Android emulator is available."}</div>}
      {timeline.length ? <div className="mx-4 my-3"><ToolActivityTimeline tools={timeline.slice(-80)} /></div> : null}
      {events.length ? <details className="mx-4 my-3 rounded-xl border border-border/60 bg-card/70" open={active}><summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2 text-sm font-medium">App build log<span className="ms-auto text-xs text-muted-foreground">{events.length} events</span></summary><ol className="grid gap-2 border-t border-border/60 px-3 py-3">{events.map((event) => <li key={event.id} className="flex gap-2 text-xs"><span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-blue-500" /><span><strong className="block">{event.message}</strong><span className="text-muted-foreground">{new Date(event.created_at * 1000).toLocaleTimeString()}</span></span></li>)}</ol></details> : null}
      <footer className="website-result-footer">
        {ready ? <div className="grid gap-1 text-xs text-muted-foreground"><span>Type: Debug APK — this is not a production release signature.</span><span>Size: {Math.round(project.artifact!.bytes / 1024)} KB</span><span className="break-all">SHA-256: {project.artifact!.sha256}</span></div> : null}
        <div className="website-result-actions">{ready ? <><a href={apkProjectsApi.previewUrl(project.id)} target="_blank" rel="noreferrer" className="website-result-action"><Eye className="h-4 w-4" />فتح Preview</a><a href={project.artifact_url || apkProjectsApi.downloadUrl(project.id)} className="website-result-action website-result-action-primary"><Download className="h-4 w-4" />Download Debug APK</a></> : null}{project.release_artifact ? <a href={project.artifact_url || apkProjectsApi.releaseDownloadUrl(project.id)} className="website-result-action website-result-action-primary"><Download className="h-4 w-4" />تنزيل Release APK</a> : null}{project.status === "Generated" || project.status === "Draft" ? <button type="button" className="website-result-action website-result-action-primary" onClick={onBuild} disabled={active}><RefreshCw className="h-4 w-4" />Build APK</button> : null}{project.status === "Ready" && capabilities?.release_ready ? <button type="button" className="website-result-action" onClick={() => { if (window.confirm("سيتم Sign Release APK باستخدام Keystore مساحة العمل. لا يمكن التراجع عن artifact الناتج. هل تريد المتابعة؟")) onRelease(); }} disabled={active}><FileCode2 className="h-4 w-4" />Sign Release</button> : null}<button type="button" className="website-result-action" onClick={project.status === "Failed" ? onRetry : onRefresh} disabled={active}><FileCode2 className="h-4 w-4" />{project.status === "Failed" ? "إعادة المحاولة" : "Refresh"}</button></div>
        <span className="website-result-hint">Debug is always available. Release requires an isolated workspace keystore, apksigner, zipalign, and explicit confirmation.</span>
      </footer>
    </section>
  );
}
