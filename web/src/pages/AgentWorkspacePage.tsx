import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { Activity, ArrowLeft, Bot, ChevronRight, FileText, FolderOpen, History, Settings2, Share2, Users, LoaderCircle } from "lucide-react";
import { AgentProjectResultCard } from "@/pages/BubbleChatPage";
import { agentProjectsApi, type AgentProject } from "@/lib/agent-projects";

const sections = [
  { id: "overview", label: "نظرة عامة", icon: Activity },
  { id: "run", label: "تجربة الوكيل", icon: Bot },
  { id: "files", label: "الملفات والمخرجات", icon: FolderOpen },
  { id: "history", label: "سجل التجارب", icon: History },
  { id: "collaborators", label: "التعاون والصلاحيات", icon: Users },
] as const;

export default function AgentWorkspacePage() {
  const { projectId } = useParams<{ projectId: string }>();
  const [project, setProject] = useState<AgentProject | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    if (!projectId) { setError("معرف المشروع غير صالح."); setLoading(false); return; }
    setLoading(true);
    void agentProjectsApi.get(projectId)
      .then((value) => { if (alive) setProject(value); })
      .catch((reason) => { if (alive) setError(reason instanceof Error ? reason.message : "تعذر تحميل مساحة العمل."); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [projectId]);

  if (loading) return <div className="agent-workspace-loading" aria-busy="true"><LoaderCircle className="animate-spin" /><span>جارٍ تجهيز مساحة العمل…</span></div>;
  if (!project) return <section className="agent-workspace-error"><strong>تعذر فتح مساحة الوكيل</strong><span>{error || "المشروع غير موجود أو لا تملك صلاحية الوصول إليه."}</span><Link to="/chat-bubbles">العودة إلى المحادثة</Link></section>;

  return <div className="agent-workspace" dir="rtl">
    <header className="agent-workspace-header">
      <div className="agent-workspace-breadcrumb"><Link to="/chat-bubbles">المحادثة</Link><ChevronRight className="h-4 w-4" /><span>Agent Workspace</span></div>
      <div className="agent-workspace-header-actions"><span className={`agent-workspace-status is-${project.status}`}>{project.status === "ready" ? "جاهز" : project.status === "generating" ? "قيد الإنشاء" : "يحتاج مراجعة"}</span><Link to="/chat-bubbles" className="agent-workspace-back"><ArrowLeft className="h-4 w-4" />العودة للمحادثة</Link></div>
    </header>
    <div className="agent-workspace-layout">
      <aside className="agent-workspace-sidebar" aria-label="تنقل مساحة الوكيل">
        <div className="agent-workspace-project"><div className="agent-workspace-project-icon"><Bot className="h-5 w-5" /></div><div><strong>{project.name}</strong><span>{project.manifest?.description || "وكيل مخصص"}</span></div></div>
        <nav className="agent-workspace-nav">{sections.map(({ id, label, icon: Icon }) => <a key={id} href={`#${id}`}><Icon className="h-4 w-4" /><span>{label}</span></a>)}</nav>
        <div className="agent-workspace-sidebar-footer"><span><Settings2 className="h-4 w-4" />إعدادات المشروع</span><small>الدور: {project.access_role === "owner" ? "المالك" : project.access_role || "مستخدم"}</small></div>
      </aside>
      <main className="agent-workspace-main">
        <section id="overview" className="agent-workspace-hero"><div><span className="agent-workspace-eyebrow">مساحة عمل الوكيل</span><h1>{project.name}</h1><p>{project.prompt}</p></div><div className="agent-workspace-hero-icon"><Bot className="h-8 w-8" /></div></section>
        <section className="agent-workspace-metrics" aria-label="ملخص المشروع"><div><FileText className="h-4 w-4" /><strong>{project.files?.length || 0}</strong><span>ملف ناتج</span></div><div><Activity className="h-4 w-4" /><strong>{project.test?.status === "passed" ? "ناجح" : project.test?.status === "blocked" ? "محجوب" : "—"}</strong><span>حالة الاختبار</span></div><div><Share2 className="h-4 w-4" /><strong>20 دقيقة</strong><span>صلاحية الروابط</span></div></section>
        <section id="run" className="agent-workspace-canvas"><AgentProjectResultCard project={project} /></section>
        <section id="files" className="agent-workspace-section"><FolderOpen className="h-5 w-5" /><div><h2>الملفات والمخرجات</h2><p>استعرض الملفات الآمنة أو نزّل حزمة المشروع من بطاقة الوكيل.</p></div></section>
        <section id="history" className="agent-workspace-section"><History className="h-5 w-5" /><div><h2>سجل التجارب</h2><p>كل تشغيل وتقييم ومشاركة محفوظ داخل مساحة المشروع.</p></div></section>
        <section id="collaborators" className="agent-workspace-section"><Users className="h-5 w-5" /><div><h2>التعاون والصلاحيات</h2><p>أدر المتعاونين والأدوار من لوحة الوكيل عند توفر صلاحية الإدارة.</p></div></section>
      </main>
    </div>
  </div>;
}
