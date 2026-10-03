import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams, useParams } from "react-router";
import { Activity, ArrowLeft, Award, Bot, CheckCircle2, ChevronRight, Clock3, Download, FileCode2, FileText, FolderOpen, Gauge, History, LoaderCircle, Play, Share2, ShieldCheck, Users } from "lucide-react";
import { AgentProjectResultCard } from "@/pages/BubbleChatPage";
import { Markdown } from "@/components/Markdown";
import { agentProjectsApi, type AgentCollaborator, type AgentProject, type AgentRunHistory, useAgentPreviewTicket } from "@/lib/agent-projects";

const sections = [
  { id: "overview", label: "نظرة عامة", icon: Activity },
  { id: "run", label: "تجربة الوكيل", icon: Bot },
  { id: "files", label: "الملفات والمخرجات", icon: FolderOpen },
  { id: "history", label: "سجل التجارب", icon: History },
  { id: "collaborators", label: "التعاون والصلاحيات", icon: Users },
] as const;
type SectionId = (typeof sections)[number]["id"];

function WorkspaceTimeline({ project }: { project: AgentProject }) {
  const steps = [
    { label: "إنشاء الوكيل", detail: "تم تجهيز تعريف المشروع", done: project.status !== "generating" },
    { label: "فحص البيئة", detail: project.test?.status === "passed" ? "البيئة جاهزة للتشغيل" : project.test?.reason || "يحتاج إلى اختبار", done: project.test?.status === "passed" },
    { label: "التجربة التفاعلية", detail: project.status === "ready" ? "يمكنك بدء تجربة جديدة" : "بانتظار جاهزية المشروع", done: false, active: project.status === "ready" },
  ];
  return <section className="agent-workspace-timeline" aria-label="مراحل تنفيذ الوكيل"><div className="agent-workspace-section-heading"><div><span className="agent-workspace-eyebrow">Execution timeline</span><h2>رحلة الوكيل</h2></div><span className="agent-workspace-live"><span />حالة مباشرة</span></div><div className="agent-workspace-timeline-steps">{steps.map((step, index) => <div className={`agent-workspace-step ${step.done ? "is-done" : ""} ${step.active ? "is-active" : ""}`} key={step.label}><div className="agent-workspace-step-marker">{step.done ? <CheckCircle2 className="h-4 w-4" /> : <span>{index + 1}</span>}</div><div><strong>{step.label}</strong><small>{step.detail}</small></div></div>)}</div></section>;
}

function WorkspaceEvaluation({ history }: { history: AgentRunHistory[] }) {
  const passed = history.filter((run) => run.status === "passed").length;
  const rated = history.filter((run) => typeof run.rating === "number");
  const average = rated.length ? (rated.reduce((sum, run) => sum + (run.rating || 0), 0) / rated.length).toFixed(1) : "—";
  return <section className="agent-workspace-evaluation"><div className="agent-workspace-section-heading"><div><span className="agent-workspace-eyebrow">Evaluation center</span><h2>تقييم التجارب</h2></div><span className="agent-workspace-live"><Award className="h-4 w-4" />نتائج قابلة للمقارنة</span></div><div className="agent-workspace-evaluation-metrics"><div><Gauge className="h-4 w-4" /><strong>{history.length}</strong><span>إجمالي التجارب</span></div><div><CheckCircle2 className="h-4 w-4" /><strong>{passed}</strong><span>تجارب ناجحة</span></div><div><Award className="h-4 w-4" /><strong>{average}</strong><span>متوسط التقييم</span></div></div>{history.length > 1 ? <div className="agent-workspace-comparison"><strong>آخر تجربتين للمقارنة</strong>{history.slice().reverse().slice(0, 2).map((run) => <div className="agent-workspace-comparison-row" key={run.run_id}><span>{run.status}</span><small>{run.input.slice(0, 90)}</small><b>{run.duration_ms ? `${run.duration_ms}ms` : "—"}</b></div>)}</div> : <div className="agent-workspace-empty"><Award className="h-6 w-6" /><span>شغّل تجربتين على الأقل لعرض المقارنة.</span></div>}</section>;
}

function WorkspaceCollaborators({ collaborators }: { collaborators: AgentCollaborator[] }) {
  return <section className="agent-workspace-collaboration"><div className="agent-workspace-section-heading"><div><span className="agent-workspace-eyebrow">Team access</span><h2>التعاون والصلاحيات</h2></div><ShieldCheck className="h-5 w-5 text-sky-600" /></div><p>الأدوار تُطبّق من الخادم على القراءة والتشغيل والإدارة.</p>{collaborators.length ? <div className="agent-workspace-member-list">{collaborators.map((member) => <div className="agent-workspace-member" key={member.user_id}><span className="agent-workspace-avatar">{member.user_id.slice(0, 1).toUpperCase()}</span><div><strong>{member.user_id}</strong><small>أضيف بواسطة {member.added_by || "المالك"}</small></div><b>{member.role}</b></div>)}</div> : <div className="agent-workspace-empty"><Users className="h-6 w-6" /><span>لا يوجد متعاونون بعد.</span></div>}</section>;
}

function WorkspaceExecutionCenter({ history, onRefresh }: { history: AgentRunHistory[]; onRefresh: () => void }) {
  const latest = history.slice().sort((a, b) => b.created_at - a.created_at)[0];
  return <section className="agent-workspace-execution-center"><div className="agent-workspace-section-heading"><div><span className="agent-workspace-eyebrow">Background execution</span><h2>مركز التنفيذ</h2></div><button type="button" className="agent-workspace-refresh" onClick={onRefresh}>تحديث الحالة</button></div><div className="agent-workspace-execution-state"><span className={`agent-workspace-execution-dot ${latest?.status === "passed" ? "is-complete" : ""}`} /><div><strong>{latest ? `آخر تشغيل: ${latest.status}` : "لا توجد مهام محفوظة"}</strong><small>{latest ? `تمت استعادة النتيجة من ${new Date(latest.created_at * 1000).toLocaleString()}` : "شغّل الوكيل من تبويب التجربة لبدء التنفيذ."}</small></div></div><div className="agent-workspace-execution-actions"><span>السجل محفوظ على الخادم ويمكن استعادته بعد العودة إلى Workspace.</span><button type="button" onClick={onRefresh}>استعادة آخر النتائج</button></div></section>;
}

function WorkspaceFilePreview({ project, ticket, file }: { project: AgentProject; ticket: string; file: string }) {
  const [content, setContent] = useState("");
  const [loading, setLoading] = useState(true);
  const url = agentProjectsApi.previewUrl(project.id, file, ticket);
  const extension = file.split(".").pop()?.toLowerCase() || "";
  const image = /^(png|jpe?g|webp|gif)$/.test(extension);
  useEffect(() => {
    if (image) { setLoading(false); return; }
    let alive = true; setLoading(true); setContent("");
    void fetch(url).then((response) => response.ok ? response.text() : Promise.reject(new Error("preview"))).then((text) => { if (alive) setContent(text.slice(0, 250_000)); }).catch(() => { if (alive) setContent("تعذر تحميل المعاينة."); }).finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [image, url]);
  if (image) return <img className="agent-workspace-image-preview" src={url} alt={`معاينة ${file}`} />;
  if (loading) return <div className="agent-workspace-preview-loading"><LoaderCircle className="animate-spin" />جارٍ تحميل المعاينة…</div>;
  if (extension === "md" || extension === "markdown") return <div className="agent-workspace-markdown-preview"><Markdown content={content} /></div>;
  if (extension === "json") { try { return <pre className="agent-workspace-code-preview">{JSON.stringify(JSON.parse(content), null, 2)}</pre>; } catch { /* fall through to text */ } }
  if (/^(csv|tsv)$/.test(extension)) { const rows = content.split(/\r?\n/).filter(Boolean).slice(0, 100).map((row) => row.split(extension === "tsv" ? "\t" : ",")); const headers = rows[0] || []; return <div className="agent-workspace-table-wrap"><table><thead><tr>{headers.map((cell, i) => <th key={i}>{cell}</th>)}</tr></thead><tbody>{rows.slice(1).map((row, ri) => <tr key={ri}>{headers.map((_, ci) => <td key={ci}>{row[ci] || ""}</td>)}</tr>)}</tbody></table></div>; }
  return <pre className="agent-workspace-code-preview">{content}</pre>;
}

function WorkspaceFiles({ project, ticket }: { project: AgentProject; ticket: string | null }) {
  const files = project.files || [];
  const [selectedFile, setSelectedFile] = useState(files[0] || "");
  useEffect(() => { if (!selectedFile && files[0]) setSelectedFile(files[0]); }, [files, selectedFile]);
  return <section className="agent-workspace-file-browser"><div className="agent-workspace-section-heading"><div><span className="agent-workspace-eyebrow">Rich output preview</span><h2>ملفات المشروع</h2></div>{ticket ? <a className="agent-workspace-download" href={agentProjectsApi.archiveUrl(project.id, ticket)}><Download className="h-4 w-4" />تنزيل ZIP</a> : null}</div>{files.length && ticket ? <div className="agent-workspace-file-layout"><div className="agent-workspace-file-list">{files.map((file) => <button type="button" className={`agent-workspace-file-row ${selectedFile === file ? "is-selected" : ""}`} key={file} onClick={() => setSelectedFile(file)}><FileCode2 className="h-4 w-4" /><span>{file}</span><small>فتح</small></button>)}</div><div className="agent-workspace-preview"><div className="agent-workspace-preview-title"><strong>{selectedFile}</strong><a href={agentProjectsApi.previewUrl(project.id, selectedFile, ticket)} target="_blank" rel="noreferrer">فتح خارجي</a></div>{selectedFile ? <WorkspaceFilePreview project={project} ticket={ticket} file={selectedFile} /> : null}</div></div> : <div className="agent-workspace-empty"><FileText className="h-6 w-6" /><span>لا توجد ملفات جاهزة للعرض بعد.</span><small>ستظهر الملفات هنا بعد اكتمال إنشاء الوكيل.</small></div>}<p className="agent-workspace-note">المعاينة تدعم Markdown وJSON وCSV/TSV والصور والنصوص. تظهر الملفات المسموح بها فقط.</p></section>;
}

export default function AgentWorkspacePage() {
  const { projectId } = useParams<{ projectId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const [project, setProject] = useState<AgentProject | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [history, setHistory] = useState<AgentRunHistory[]>([]);
  const [collaborators, setCollaborators] = useState<AgentCollaborator[]>([]);
  const requestedView = searchParams.get("view") as SectionId | null;
  const activeView: SectionId = sections.some((item) => item.id === requestedView) ? requestedView! : "overview";
  const ticket = useAgentPreviewTicket(project?.id, Boolean(project?.status === "ready"));
  const activeLabel = useMemo(() => sections.find((item) => item.id === activeView)?.label || "نظرة عامة", [activeView]);
  const refreshHistory = () => { if (!projectId) return; void agentProjectsApi.history(projectId).then((result) => setHistory(result.runs)).catch(() => undefined); };
  useEffect(() => { if (!projectId) return; const timer = window.setInterval(refreshHistory, 5000); return () => window.clearInterval(timer); }, [projectId]);

  useEffect(() => {
    let alive = true;
    if (!projectId) { setError("معرف المشروع غير صالح."); setLoading(false); return; }
    setLoading(true);
    void agentProjectsApi.get(projectId).then((value) => { if (alive) setProject(value); }).catch((reason) => { if (alive) setError(reason instanceof Error ? reason.message : "تعذر تحميل مساحة العمل."); }).finally(() => { if (alive) setLoading(false); });
    void agentProjectsApi.history(projectId).then((result) => { if (alive) setHistory(result.runs); }).catch(() => undefined);
    void agentProjectsApi.collaborators(projectId).then((result) => { if (alive) setCollaborators(result.collaborators); }).catch(() => undefined);
    return () => { alive = false; };
  }, [projectId]);

  if (loading) return <div className="agent-workspace-loading" aria-busy="true"><LoaderCircle className="animate-spin" /><span>جارٍ تجهيز مساحة العمل…</span></div>;
  if (!project) return <section className="agent-workspace-error"><strong>تعذر فتح مساحة الوكيل</strong><span>{error || "المشروع غير موجود أو لا تملك صلاحية الوصول إليه."}</span><Link to="/chat-bubbles">العودة إلى المحادثة</Link></section>;

  const selectView = (view: SectionId) => setSearchParams(view === "overview" ? {} : { view });
  return <div className="agent-workspace" dir="rtl">
    <header className="agent-workspace-header"><div className="agent-workspace-breadcrumb"><Link to="/chat-bubbles">المحادثة</Link><ChevronRight className="h-4 w-4" /><span>Agent Workspace</span><ChevronRight className="h-4 w-4" /><strong>{activeLabel}</strong></div><div className="agent-workspace-header-actions"><span className={`agent-workspace-status is-${project.status}`}>{project.status === "ready" ? "جاهز" : project.status === "generating" ? "قيد الإنشاء" : "يحتاج مراجعة"}</span><Link to="/chat-bubbles" className="agent-workspace-back"><ArrowLeft className="h-4 w-4" />العودة للمحادثة</Link></div></header>
    <div className="agent-workspace-layout">
      <aside className="agent-workspace-sidebar" aria-label="تنقل مساحة الوكيل"><div className="agent-workspace-project"><div className="agent-workspace-project-icon"><Bot className="h-5 w-5" /></div><div><strong>{project.name}</strong><span>{project.manifest?.description || "وكيل مخصص"}</span></div></div><nav className="agent-workspace-nav">{sections.map(({ id, label, icon: Icon }) => <button type="button" className={activeView === id ? "is-active" : ""} key={id} onClick={() => selectView(id)}><Icon className="h-4 w-4" /><span>{label}</span></button>)}</nav><div className="agent-workspace-sidebar-footer"><span><Clock3 className="h-4 w-4" />تحديثات حية</span><small>الدور: {project.access_role === "owner" ? "المالك" : project.access_role || "مستخدم"}</small></div></aside>
      <main className="agent-workspace-main">
        {activeView === "overview" ? <><section className="agent-workspace-hero"><div><span className="agent-workspace-eyebrow">مساحة عمل الوكيل</span><h1>{project.name}</h1><p>{project.prompt}</p><button type="button" className="agent-workspace-primary-action" onClick={() => selectView("run")}><Play className="h-4 w-4" />ابدأ تجربة الوكيل</button></div><div className="agent-workspace-hero-icon"><Bot className="h-8 w-8" /></div></section><section className="agent-workspace-metrics" aria-label="ملخص المشروع"><div><FileText className="h-4 w-4" /><strong>{project.files?.length || 0}</strong><span>ملف ناتج</span></div><div><Activity className="h-4 w-4" /><strong>{project.test?.status === "passed" ? "ناجح" : project.test?.status === "blocked" ? "محجوب" : "—"}</strong><span>حالة الاختبار</span></div><div><Share2 className="h-4 w-4" /><strong>20 دقيقة</strong><span>صلاحية الروابط</span></div></section><WorkspaceTimeline project={project} /><WorkspaceExecutionCenter history={history} onRefresh={refreshHistory} /></> : null}
        {activeView === "files" ? <WorkspaceFiles project={project} ticket={ticket} /> : null}
        {activeView === "history" ? <WorkspaceEvaluation history={history} /> : null}
        {activeView === "collaborators" ? <WorkspaceCollaborators collaborators={collaborators} /> : null}
        {activeView === "run" || activeView === "history" || activeView === "collaborators" ? <section className="agent-workspace-canvas"><div className="agent-workspace-view-heading"><div><span className="agent-workspace-eyebrow">{activeLabel}</span><h1>{activeLabel}</h1></div>{activeView !== "run" ? <button type="button" onClick={() => selectView("run")}>فتح مختبر التشغيل</button> : null}</div><AgentProjectResultCard project={project} /></section> : null}
      </main>
    </div>
  </div>;
}
