import { Eye, FileCode2, Globe, Loader2, RotateCw, Sparkles, Undo2 } from "lucide-react";
import { useEffect, useState } from "react";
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
  onRetry: () => void;
  onRollback: (version: string) => void;
};

export function WebsiteProjectResultCard({ project, busy, onRefresh, onPublish, onEdit, progress, onRetry, onRollback }: Props) {
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const [fileContent, setFileContent] = useState<string>("");
  const [compareVersion, setCompareVersion] = useState<string>("");
  const [compareContent, setCompareContent] = useState<string>("");
  const previewUrl = websiteProjectsApi.previewUrl(project.id, "index.html", project.active_version);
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
    void websiteProjectsApi.readFile(project.id, selectedFile).then((result) => { if (!cancelled) setFileContent(result.content); }).catch(() => { if (!cancelled) setFileContent("تعذر قراءة الملف"); });
    return () => { cancelled = true; };
  }, [project.id, selectedFile]);
  useEffect(() => {
    if (!selectedFile || !compareVersion) { setCompareContent(""); return; }
    let cancelled = false;
    void websiteProjectsApi.readFile(project.id, selectedFile, compareVersion).then((result) => { if (!cancelled) setCompareContent(result.content); }).catch(() => { if (!cancelled) setCompareContent("تعذر قراءة الإصدار"); });
    return () => { cancelled = true; };
  }, [project.id, selectedFile, compareVersion]);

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
      {project.status === "Failed" && project.last_error ? <div className="website-result-error" role="alert"><strong>تعذر إكمال العملية</strong><span>{project.last_error}</span><small>راجع إعدادات النشر ثم اضغط Retry لإعادة المحاولة.</small></div> : null}
      {project.status === "Preview ready" || project.status === "Published" ? <div className="website-result-preview-wrap">
        <iframe title={`معاينة ${project.name}`} src={previewUrl} className="website-result-preview" sandbox="allow-scripts allow-same-origin allow-forms allow-popups" />
      </div> : <div className="website-result-preview-wrap website-result-preview-pending" role="status">ستظهر المعاينة بعد اكتمال البناء.</div>}
      <footer className="website-result-footer">
        {project.files?.length ? <details className="website-files-panel"><summary><FileCode2 className="h-4 w-4" />Files and versions</summary><div className="website-files-list">{project.files.slice(0, 80).map((file) => <button type="button" key={file} onClick={() => setSelectedFile(file)}>{file}</button>)}</div>{selectedFile ? <pre className="website-file-viewer">{fileContent}</pre> : null}{selectedFile && project.versions.length > 1 ? <div className="website-compare"><label>Compare with <select value={compareVersion} onChange={(event) => setCompareVersion(event.target.value)}><option value="">Choose version</option>{project.versions.filter((item) => item !== project.active_version).map((item) => <option key={item} value={item}>{item}</option>)}</select></label>{compareVersion ? <pre className="website-file-viewer">{compareContent}</pre> : null}</div> : null}<div className="website-version-list">{project.versions.map((item) => <button type="button" key={item} onClick={() => onRollback(item)} disabled={busy !== null || item === project.active_version}><Undo2 className="h-3.5 w-3.5" />{item === project.active_version ? `Active ${item}` : `Rollback ${item}`}</button>)}</div></details> : null}
        <div className="website-result-actions">
          {project.status === "Preview ready" || project.status === "Published" ? <a href={previewUrl} target="_blank" rel="noreferrer" className="website-result-action website-result-action-primary"><Eye className="h-4 w-4" />Open preview</a> : null}
          {project.published_url ? <a href={project.published_url} target="_blank" rel="noreferrer" className="website-result-action website-result-action-success"><Globe className="h-4 w-4" />Open published site</a> : null}
          <button type="button" className="website-result-action" onClick={onEdit}><Sparkles className="h-4 w-4" />Ask for changes</button>
          <button type="button" className="website-result-action" onClick={project.status === "Failed" ? onRetry : onRefresh} disabled={busy !== null}><RotateCw className={cn("h-4 w-4", busy === "refresh" && "animate-spin")} />{project.status === "Failed" ? "Retry" : "Refresh"}</button>
        </div>
        <span className="website-result-hint">Your site is ready to review. Changes stay in this conversation.</span>
      </footer>
    </section>
  );
}
