import { useEffect, useState } from "react";
import { Bot, CheckCircle2, LoaderCircle, Play, ShieldCheck, Sparkles, XCircle } from "lucide-react";
import { Button } from "@nous-research/ui/ui/components/button";
import { agentProjectsApi, type AgentCapability, type AgentProject, type AgentTest } from "@/lib/agent-projects";

function TestResult({ result }: { result: AgentTest | null | undefined }) {
  if (!result) return null;
  const passed = result.status === "passed";
  const blocked = result.status === "blocked";
  return (
    <div className={`mt-4 rounded-xl border p-4 text-sm ${passed ? "border-emerald-200 bg-emerald-50" : blocked ? "border-amber-200 bg-amber-50" : "border-red-200 bg-red-50"}`} role="status">
      <div className="flex items-center gap-2 font-semibold">
        {passed ? <CheckCircle2 className="h-4 w-4 text-emerald-600" /> : <XCircle className="h-4 w-4 text-red-600" />}
        {passed ? "اكتمل اختبار الوكيل بنجاح" : blocked ? "تعذر بدء الاختبار" : "فشل اختبار الوكيل"}
      </div>
      <p className="mt-2 text-muted-foreground">{result.reason || `المزود: ${result.provider || "غير محدد"} · النموذج: ${result.model || "غير محدد"}`}</p>
      {result.stdout ? <pre className="mt-3 max-h-40 overflow-auto rounded-lg bg-black/5 p-3 text-xs whitespace-pre-wrap">{result.stdout}</pre> : null}
      {result.stderr ? <pre className="mt-3 max-h-40 overflow-auto rounded-lg bg-red-950/5 p-3 text-xs whitespace-pre-wrap">{result.stderr}</pre> : null}
    </div>
  );
}

export default function AgentBuilderPage() {
  const [prompt, setPrompt] = useState("");
  const [project, setProject] = useState<AgentProject | null>(null);
  const [capabilities, setCapabilities] = useState<AgentCapability[]>([]);
  const [busy, setBusy] = useState<"create" | "test" | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { void agentProjectsApi.capabilities().then((result) => setCapabilities(result.providers)).catch(() => setCapabilities([])); }, []);

  const create = async () => {
    if (!prompt.trim() || busy) return;
    setBusy("create"); setError(null);
    try {
      setProject(await agentProjectsApi.create(prompt.trim()));
    } catch (err) { setError(err instanceof Error ? err.message : "تعذر إنشاء مشروع الوكيل"); }
    finally { setBusy(null); }
  };
  const test = async () => {
    if (!project || busy) return;
    setBusy("test"); setError(null);
    try { const result = await agentProjectsApi.test(project.id, true); setProject(result.project); }
    catch (err) { setError(err instanceof Error ? err.message : "تعذر اختبار الوكيل"); }
    finally { setBusy(null); }
  };
  const configured = capabilities.filter((item) => item.configured);

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-5 p-4 lg:p-8">
      <header className="rounded-2xl border border-border/60 bg-card p-6 shadow-sm">
        <div className="flex items-start gap-3"><div className="rounded-xl bg-blue-100 p-3 text-blue-700"><Bot className="h-6 w-6" /></div><div><h1 className="text-2xl font-semibold">إنشاء وكيل AI ديناميكي</h1><p className="mt-1 text-sm text-muted-foreground">اكتب ما تريده بحرية. سيبني الوكيل المشروع والأدوات والاختبارات حسب طلبك، دون قالب ثابت.</p></div></div>
        <textarea value={prompt} onChange={(event) => setPrompt(event.target.value)} placeholder="أنشئ مساعدًا لإدارة متجر إلكتروني يقرأ المنتجات ويحسب الخصومات ويستخدم أداة الشحن، ثم اختبره فعليًا…" className="mt-5 min-h-36 w-full resize-y rounded-xl border border-border bg-background p-4 text-sm outline-none focus:ring-2 focus:ring-blue-500" />
        <div className="mt-3 flex items-center justify-between gap-3"><p className="text-xs text-muted-foreground">لن تُعرض قيم المفاتيح أو تُكتب داخل المشروع. يحقن الاعتماد مؤقتًا أثناء الاختبار فقط.</p><Button onClick={() => void create()} disabled={!prompt.trim() || busy !== null}>{busy === "create" ? <LoaderCircle className="me-2 h-4 w-4 animate-spin" /> : <Sparkles className="me-2 h-4 w-4" />}إنشاء الوكيل</Button></div>
      </header>

      <section className="rounded-2xl border border-border/60 bg-card p-5 shadow-sm"><div className="flex items-center gap-2 font-semibold"><ShieldCheck className="h-5 w-5 text-emerald-600" />اعتمادات الاختبار المتاحة</div><p className="mt-1 text-sm text-muted-foreground">يعرض الأسماء والحالة فقط. لا يتم كشف أي قيمة سرية.</p><div className="mt-3 flex flex-wrap gap-2">{configured.length ? configured.map((item) => <span key={item.provider} className="rounded-full bg-emerald-100 px-3 py-1 text-xs text-emerald-700">{item.provider} · متاح</span>) : <span className="rounded-full bg-amber-100 px-3 py-1 text-xs text-amber-700">لا يوجد اعتماد مفعّل للاختبار</span>}</div></section>

      {error ? <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700" role="alert">{error}</div> : null}
      {project ? <section className="rounded-2xl border border-border/60 bg-card p-5 shadow-sm"><div className="flex flex-wrap items-start justify-between gap-3"><div><h2 className="text-xl font-semibold">{project.name}</h2><p className="mt-1 text-sm text-muted-foreground">{project.manifest?.description || project.prompt}</p></div><Button onClick={() => void test()} disabled={busy !== null || project.status !== "ready"}>{busy === "test" ? <LoaderCircle className="me-2 h-4 w-4 animate-spin" /> : <Play className="me-2 h-4 w-4" />}اختبار الوكيل</Button></div><div className="mt-4 grid gap-3 sm:grid-cols-3"><div className="rounded-lg bg-muted/40 p-3 text-sm"><strong>الحالة</strong><p className="mt-1 text-muted-foreground">{project.status}</p></div><div className="rounded-lg bg-muted/40 p-3 text-sm"><strong>القدرات</strong><p className="mt-1 text-muted-foreground">{project.manifest?.required_capabilities?.join("، ") || "حسب الطلب"}</p></div><div className="rounded-lg bg-muted/40 p-3 text-sm"><strong>الملفات</strong><p className="mt-1 text-muted-foreground">{project.files?.length || 0} ملف</p></div></div>{project.manifest?.test_command ? <p className="mt-4 rounded-lg bg-muted/30 p-3 font-mono text-xs">اختبار: {project.manifest.test_command}</p> : null}<TestResult result={project.test} /></section> : null}
    </main>
  );
}
