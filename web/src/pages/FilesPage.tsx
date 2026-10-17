import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Archive,
  AudioLines,
  BookOpen,
  ChevronDown,
  Code2,
  Download,
  File,
  FileText,
  FolderOpen,
  Grid2X2,
  Image as ImageIcon,
  List,
  MoreHorizontal,
  Presentation,
  RefreshCw,
  Search,
  Table2,
  Video,
  X,
} from "lucide-react";
import { Button } from "@nous-research/ui/ui/components/button";
import { Input } from "@nous-research/ui/ui/components/input";
import { Spinner } from "@nous-research/ui/ui/components/spinner";
import { Toast } from "@nous-research/ui/ui/components/toast";
import { useToast } from "@nous-research/ui/hooks/use-toast";
import { useNavigate } from "react-router";
import { usePageHeader } from "@/contexts/usePageHeader";
import { api, type SessionInfo, type SessionMessage } from "@/lib/api";

const DATE_FORMAT = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
type Category = "All" | "Slides" | "Websites" | "Documents" | "Spreadsheets" | "Images" | "Audio & Video" | "Others";
type Artifact = { id: string; name: string; path?: string; url?: string; category: Category; kind: string; size?: string; createdAt: number; sessionId: string };
type LibraryGroup = { session: SessionInfo; artifacts: Artifact[] };

const EXTENSIONS = /(?:^|[\s`"'(])((?:\/?[A-Za-z0-9._~:@%+-]+)+(?:\.[A-Za-z0-9][A-Za-z0-9._-]*))(?:[\s`"'),;]|$)/g;
const URLS = /https?:\/\/[^\s"'<>]+/gi;

function categoryFor(name: string, url = ""): Category {
  if (url || /\.(?:html?|css|js|jsx|ts|tsx|vue|svelte)$/i.test(name)) return "Websites";
  if (/\.(?:pptx?|odp)$/i.test(name)) return "Slides";
  if (/\.(?:docx?|odt|pdf|txt|md|rtf)$/i.test(name)) return "Documents";
  if (/\.(?:xlsx?|ods|csv|tsv)$/i.test(name)) return "Spreadsheets";
  if (/\.(?:png|jpe?g|webp|gif|svg|ico)$/i.test(name)) return "Images";
  if (/\.(?:mp3|wav|m4a|ogg|mp4|webm|mov)$/i.test(name)) return "Audio & Video";
  return "Others";
}

function ArtifactIcon({ category, className }: { category: Category; className: string }) {
  if (category === "Websites") return <Code2 className={className} />;
  if (category === "Slides") return <Presentation className={className} />;
  if (category === "Documents") return <FileText className={className} />;
  if (category === "Spreadsheets") return <Table2 className={className} />;
  if (category === "Images") return <ImageIcon className={className} />;
  if (category === "Audio & Video") return <Video className={className} />;
  return <File className={className} />;
}

function displayName(value: string): string {
  const clean = value.split(/[\\/]/).filter(Boolean).pop() || value;
  return clean.length > 48 ? `${clean.slice(0, 45)}…` : clean;
}

function collectArtifacts(session: SessionInfo, messages: SessionMessage[]): Artifact[] {
  const values = messages.flatMap((message) => [message.content ?? "", JSON.stringify(message.tool_calls ?? [])]);
  const found = new Map<string, Artifact>();
  for (const value of values) {
    for (const url of value.match(URLS) ?? []) {
      const clean = url.replace(/[),.;]+$/, "");
      found.set(`url:${clean}`, { id: `url:${clean}`, name: displayName(clean), url: clean, category: categoryFor(clean, clean), kind: "Website", createdAt: session.last_active, sessionId: session.id });
    }
    for (const match of value.matchAll(EXTENSIONS)) {
      const raw = match[1];
      if (!raw || raw.length < 3 || /^(?:https?|data):/i.test(raw) || /^(?:import|export|return|typeof)\./i.test(raw)) continue;
      const name = displayName(raw);
      const category = categoryFor(name);
      const key = raw.startsWith("/") ? raw : `${session.id}:${name}`;
      if (!found.has(key)) found.set(key, { id: key, name, path: raw.startsWith("/") ? raw : undefined, category, kind: category === "Websites" ? "Website" : category.slice(0, -1), createdAt: session.last_active, sessionId: session.id });
    }
  }
  return [...found.values()].slice(0, 24);
}

function sessionTitle(session: SessionInfo): string {
  return session.title?.trim() || session.preview?.trim() || "Untitled task";
}

function ArtifactCard({ artifact, onDownload }: { artifact: Artifact; onDownload: (artifact: Artifact) => void }) {
  return (
    <article className="library-artifact-card group rounded-xl border border-border/70 bg-card shadow-sm transition hover:-translate-y-0.5 hover:shadow-md">
      <div className="flex items-center justify-between border-b border-border/60 px-3 py-2">
        <div className="flex min-w-0 items-center gap-2"><span className="rounded-md bg-muted p-1.5"><ArtifactIcon category={artifact.category} className="h-4 w-4 text-text-secondary" /></span><span className="truncate text-xs text-text-secondary">{artifact.kind}</span></div>
        <button type="button" className="rounded p-1 text-text-tertiary hover:bg-muted hover:text-foreground" aria-label={`More actions for ${artifact.name}`}><MoreHorizontal className="h-4 w-4" /></button>
      </div>
      <div className="library-artifact-preview flex h-36 items-center justify-center overflow-hidden bg-background/70 p-4">
        {artifact.category === "Images" && artifact.path ? <img src={`/api/files/stream?path=${encodeURIComponent(artifact.path)}`} alt={artifact.name} className="max-h-full max-w-full rounded object-contain" onError={(event) => { event.currentTarget.style.display = "none"; }} /> : artifact.category === "Websites" ? <div className="flex flex-col items-center gap-2 text-text-tertiary"><GlobeIcon /><span className="max-w-[14rem] truncate text-xs">{artifact.url || artifact.name}</span></div> : <ArtifactIcon category={artifact.category} className="h-12 w-12 text-text-tertiary/60" />}
      </div>
      <div className="space-y-2 p-3"><h3 className="truncate text-sm font-medium" title={artifact.path || artifact.url || artifact.name}>{artifact.name}</h3><div className="flex items-center justify-between gap-2 text-[0.72rem] text-text-secondary"><span>{DATE_FORMAT.format(artifact.createdAt * 1000)}</span><button type="button" onClick={() => onDownload(artifact)} className="rounded p-1.5 hover:bg-muted hover:text-foreground" aria-label={`Download ${artifact.name}`}><Download className="h-4 w-4" /></button></div></div>
    </article>
  );
}

function GlobeIcon() { return <span className="rounded-full border border-current px-3 py-2 text-lg">⌘</span>; }

export default function FilesPage() {
  const { toast, showToast } = useToast();
  const { setAfterTitle, setEnd } = usePageHeader();
  const navigate = useNavigate();
  const [groups, setGroups] = useState<LibraryGroup[]>([]);
  const [loadedSessions, setLoadedSessions] = useState<Set<string>>(new Set());
  const [loadingSession, setLoadingSession] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState<Category>("All");
  const [view, setView] = useState<"grid" | "list">("grid");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      // Do not fan out one request per historical session: a busy profile can
      // contain hundreds of sessions and opening Library must remain instant.
      // Load only the lightweight session index here. Message histories can be
      // very large; they are fetched only when the user opens one conversation.
      const result = await api.getSessions(30, 0, { order: "recent" });
      setGroups(result.sessions.map((session) => ({ session, artifacts: [] })));
      setLoadedSessions(new Set());
    } catch (reason) { setError(String(reason)); }
    finally { setLoading(false); }
  }, []);

  const loadSessionOutputs = async (session: SessionInfo) => {
    if (loadedSessions.has(session.id) || loadingSession) return;
    setLoadingSession(session.id);
    try {
      const messages = await Promise.race([
        api.getSessionMessages(session.id, undefined, 40),
        new Promise<never>((_, reject) => window.setTimeout(() => reject(new Error("انتهت مهلة تحميل المخرجات")), 12_000)),
      ]);
      const artifacts = collectArtifacts(session, messages.messages);
      setGroups((current) => current.map((group) => group.session.id === session.id ? { ...group, artifacts } : group));
      setLoadedSessions((current) => new Set(current).add(session.id));
    } catch (reason) {
      showToast(`تعذر تحميل مخرجات الChat: ${reason}`, "error");
    } finally { setLoadingSession(null); }
  };

  useEffect(() => { void load(); }, [load]);
  useEffect(() => { setAfterTitle(null); setEnd(<Button ghost size="icon" type="button" onClick={() => void load()} disabled={loading} aria-label="Refresh library">{loading ? <Spinner /> : <RefreshCw />}</Button>); return () => { setAfterTitle(null); setEnd(null); }; }, [load, loading, setAfterTitle, setEnd]);

  const filteredGroups = useMemo(() => groups.map((group) => ({ ...group, artifacts: group.artifacts.filter((artifact) => (category === "All" || artifact.category === category) && (!query.trim() || `${artifact.name} ${sessionTitle(group.session)}`.toLowerCase().includes(query.toLowerCase()))) })).filter((group) => !query.trim() || sessionTitle(group.session).toLowerCase().includes(query.toLowerCase()) || group.artifacts.length > 0), [category, groups, query]);
  const counts = useMemo(() => { const all = groups.flatMap((group) => group.artifacts); return Object.fromEntries((["All", "Slides", "Websites", "Documents", "Spreadsheets", "Images", "Audio & Video", "Others"] as Category[]).map((key) => [key, key === "All" ? all.length : all.filter((item) => item.category === key).length])); }, [groups]);

  const downloadArtifact = async (artifact: Artifact) => {
    if (artifact.url) { window.open(artifact.url, "_blank", "noopener,noreferrer"); return; }
    if (!artifact.path) { navigate(`/chat-bubbles?resume=${encodeURIComponent(artifact.sessionId)}`); return; }
    try { const result = await api.readFile(artifact.path); const link = document.createElement("a"); link.href = result.data_url; link.download = result.name; link.click(); } catch { showToast("تعذر فتح المخرج؛ افتح المحادثة لمراجعته.", "error"); navigate(`/chat-bubbles?resume=${encodeURIComponent(artifact.sessionId)}`); }
  };

  const categories: Category[] = ["All", "Slides", "Websites", "Documents", "Spreadsheets", "Images", "Audio & Video", "Others"];
  return <div className="library-page flex min-w-0 flex-col gap-5"><Toast toast={toast} /><div className="flex flex-wrap items-center justify-between gap-3"><div><h1 className="text-2xl font-semibold tracking-tight">Library</h1><p className="mt-1 text-sm text-text-secondary">مخرجات الوكيل مرتبة حسب كل محادثة ومهمة.</p></div><div className="flex items-center gap-2"><div className="relative"><Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-text-tertiary" /><Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search files" aria-label="Search files" className="h-9 w-64 pl-9" />{query && <button type="button" onClick={() => setQuery("")} className="absolute right-2 top-1/2 -translate-y-1/2 text-text-tertiary" aria-label="Clear search"><X className="h-4 w-4" /></button>}</div><Button ghost size="icon" type="button" onClick={() => setView("grid")} aria-label="Grid view" className={view === "grid" ? "bg-muted" : ""}><Grid2X2 className="h-4 w-4" /></Button><Button ghost size="icon" type="button" onClick={() => setView("list")} aria-label="List view" className={view === "list" ? "bg-muted" : ""}><List className="h-4 w-4" /></Button></div></div><div className="flex flex-wrap items-center gap-2 border-b border-border/70 pb-3">{categories.map((item) => <button key={item} type="button" onClick={() => setCategory(item)} className={`rounded-lg px-3 py-1.5 text-sm transition ${category === item ? "bg-muted font-medium text-foreground" : "text-text-secondary hover:bg-muted/70"}`}>{item}{counts[item] ? <span className="ml-1.5 text-xs text-text-tertiary">{counts[item]}</span> : null}</button>)}</div>{loading ? <div className="flex justify-center py-20"><Spinner /></div> : error ? <div className="rounded-xl border border-destructive/30 bg-destructive/5 p-6 text-sm text-destructive">تعذر تحميل مكتبة المخرجات: {error}</div> : filteredGroups.length === 0 ? <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border py-20 text-center"><BookOpen className="mb-3 h-10 w-10 text-text-tertiary" /><h2 className="font-medium">لا توجد محادثات بعد</h2><p className="mt-1 text-sm text-text-secondary">ستظهر هنا كل محادثة، ويمكنك تحميل مخرجاتها عند الحاجة.</p></div> : <div className="space-y-8">{filteredGroups.map((group) => <section key={group.session.id}><div className="mb-3 flex items-center justify-between gap-3"><div className="min-w-0"><button type="button" onClick={() => navigate(`/chat-bubbles?resume=${encodeURIComponent(group.session.id)}`)} className="truncate text-left text-base font-semibold hover:underline">{sessionTitle(group.session)}</button><p className="mt-1 text-xs text-text-secondary">{DATE_FORMAT.format(group.session.last_active * 1000)} · {group.artifacts.length ? `${group.artifacts.length} مخرج` : "لم تُحمّل المخرجات بعد"}</p></div><div className="flex shrink-0 items-center gap-2"><Button type="button" size="sm" outlined onClick={() => void loadSessionOutputs(group.session)} disabled={loadingSession !== null}>{loadingSession === group.session.id ? <Spinner /> : <FolderOpen className="h-4 w-4" />} {loadedSessions.has(group.session.id) ? "Refresh outputs" : "Load outputs"}</Button><button type="button" onClick={() => navigate(`/chat-bubbles?resume=${encodeURIComponent(group.session.id)}`)} className="flex items-center gap-1 text-xs text-text-secondary hover:text-foreground">Open conversation <ChevronDown className="h-3.5 w-3.5 -rotate-90" /></button></div></div>{group.artifacts.length > 0 ? <div className={view === "grid" ? "grid gap-4 sm:grid-cols-2 xl:grid-cols-3" : "space-y-2"}>{group.artifacts.map((artifact) => <ArtifactCard key={artifact.id} artifact={artifact} onDownload={(item) => void downloadArtifact(item)} />)}</div> : <div className="rounded-xl border border-dashed border-border/80 p-5 text-sm text-text-secondary">اضغط <strong>Load outputs</strong> لقراءة الملفات والمواقع التي أنشأها Ethos في هذه المحادثة.</div>}</section>)}</div>}</div>;
}

void Archive;
void AudioLines;
void FolderOpen;
void File;
void ImageIcon;
void Video;
void Table2;
void Code2;
void Presentation;
void Download;
void MoreHorizontal;
void Grid2X2;
void List;
void RefreshCw;
void Search;
void X;
void ChevronDown;
void FileText;
