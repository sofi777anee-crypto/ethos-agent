import { Eye, Globe, Loader2, RotateCw, Sparkles } from "lucide-react";
import { cn } from "@/lib/utils";
import { websiteProjectsApi, type WebsiteProject } from "@/lib/website-projects";

export type WebsiteProjectAction = "refresh" | "publish" | null;

type Props = {
  project: WebsiteProject;
  busy: WebsiteProjectAction;
  onRefresh: () => void;
  onPublish: () => void;
  onEdit: () => void;
  progress?: string | null;
};

export function WebsiteProjectResultCard({ project, busy, onRefresh, onPublish, onEdit, progress }: Props) {
  const previewUrl = websiteProjectsApi.previewUrl(project.id, "index.html", project.active_version);
  const version = project.active_version || project.versions.at(-1) || "1";
  const published = Boolean(project.published_url) || project.status === "Published";
  const updatedAt = project.updated_at > 10_000_000_000 ? project.updated_at : project.updated_at * 1000;
  const time = Number.isFinite(updatedAt)
    ? new Date(updatedAt).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })
    : "";
  const status = project.status === "Published" ? "Published" : project.status === "Preview ready" ? "Preview ready" : project.status;

  return (
    <section className="website-result-card" aria-label={`نتيجة إنشاء الموقع: ${project.name}`}>
      <header className="website-result-header">
        <div className="website-result-brand">
          <div className="website-result-icon" aria-hidden="true"><Globe className="h-5 w-5" /></div>
          <div className="min-w-0">
            <strong title={project.name}>{project.name}</strong>
            <span>{published ? "Published" : "Not published"}{time ? ` · ${time}` : ""}</span>
          </div>
        </div>
        <button type="button" className="website-publish-button" onClick={onPublish} disabled={busy !== null || published}>
          {busy === "publish" ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
          {published ? "Published" : "Publish"}
        </button>
      </header>
      <div className="website-result-toolbar">
        <span className="website-result-status"><span className="website-status-dot" />{status}</span>
        <span className="website-result-version">Version {version}</span>
      </div>
      {progress ? <div className="website-result-progress" role="status" aria-live="polite"><Loader2 className="h-4 w-4 animate-spin" /><span>{progress}</span></div> : null}
      <div className="website-result-preview-wrap">
        <iframe title={`معاينة ${project.name}`} src={previewUrl} className="website-result-preview" sandbox="allow-scripts allow-same-origin allow-forms allow-popups" />
      </div>
      <footer className="website-result-footer">
        <div className="website-result-actions">
          <a href={previewUrl} target="_blank" rel="noreferrer" className="website-result-action website-result-action-primary"><Eye className="h-4 w-4" />Open preview</a>
          {project.published_url ? <a href={project.published_url} target="_blank" rel="noreferrer" className="website-result-action website-result-action-success"><Globe className="h-4 w-4" />Open published site</a> : null}
          <button type="button" className="website-result-action" onClick={onEdit}><Sparkles className="h-4 w-4" />Ask for changes</button>
          <button type="button" className="website-result-action" onClick={onRefresh} disabled={busy !== null}><RotateCw className={cn("h-4 w-4", busy === "refresh" && "animate-spin")} />Refresh</button>
        </div>
        <span className="website-result-hint">Your site is ready to review. Changes stay in this conversation.</span>
      </footer>
    </section>
  );
}
