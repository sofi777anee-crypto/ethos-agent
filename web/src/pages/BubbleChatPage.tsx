import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Terminal as XtermTerminal } from "@xterm/xterm";
import { FitAddon } from "@xterm/addon-fit";
import "@xterm/xterm/css/xterm.css";
import {
  ArrowUp,
  CircleStop,
  Bot,
  Check,
  ChevronDown,
  Clock3,
  Copy,
  ClipboardPaste,
  Download,
  Eye,
  FileText,
  FolderOpen,
  GripVertical,
  Loader2,
  Monitor,
  MoreHorizontal,
  Paperclip,
  PanelRight,
  Search,
  Sparkles,
  Terminal,
  User,
  X,
} from "lucide-react";
import { Button } from "@nous-research/ui/ui/components/button";
import { cn } from "@/lib/utils";
import { GatewayClient, type GatewayEvent } from "@/lib/gatewayClient";
import { api, authedFetch, type SessionInfo } from "@/lib/api";
import { copyTextToClipboard } from "@/lib/clipboard";
import { ModelPickerDialog } from "@/components/ModelPickerDialog";

type ToolActivity = {
  id: string;
  name: string;
  preview?: string;
  result?: string;
  diff?: string;
  startedAt: number;
  durationMs?: number;
  status: "running" | "complete" | "failed";
};

type UserFacingError = {
  message: string;
  technical?: string;
};

type Message = {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  time: string;
  tools?: ToolActivity[];
  status?: "streaming" | "complete" | "error";
};

type SessionCreateResponse = {
  session_id?: string;
  messages?: Array<{ role?: string; content?: unknown; id?: string | number }>;
  info?: { model?: string; provider?: string; cwd?: string };
};

type EventPayload = Record<string, unknown>;

type ApprovalRequest = {
  requestId: string;
  description: string;
  command?: string;
  choices: string[];
};

type BlockingPrompt = {
  kind: "clarify" | "sudo" | "secret";
  requestId: string;
  question: string;
};

type ChatSetupKind = "integration" | "schedule";

type ChatSetup = {
  kind: ChatSetupKind;
  service: string;
  task: string;
  timing: string;
  botToken?: string;
  telegramUserId?: string;
};

type PreviewState = {
  kind: "status" | "terminal" | "browser" | "file";
  title: string;
  lines: string[];
  live: boolean;
  url?: string;
  screenshotUrl?: string;
  filePath?: string;
};

const PREVIEW_LINE_LIMIT = 120;
const ANSI_RESET = "\x1b[0m";

function colorizePreviewLine(line: string): string {
  const trimmed = line.trim();
  if (!trimmed) return line;
  if (/^(error|failed|fatal|traceback|exception)\b/i.test(trimmed) || /"error"\s*:/i.test(trimmed)) return `\x1b[91m${line}${ANSI_RESET}`;
  if (/^(warning|warn)\b/i.test(trimmed)) return `\x1b[93m${line}${ANSI_RESET}`;
  if (/^---/.test(trimmed) || /^(output|result|files?)\s*:/i.test(trimmed)) return `\x1b[96m${line}${ANSI_RESET}`;
  if (/^[>$#]\s|\$\s+(?:pwd|ls|cd|find|rg|grep|cat|python|npm|git)\b/.test(trimmed)) return `\x1b[93m${line}${ANSI_RESET}`;
  if (/^d[rwx-]{9}\s/.test(trimmed)) return `\x1b[94m${line}${ANSI_RESET}`;
  if (/^[-lrwx][rwx-]{9}\s/.test(trimmed)) return `\x1b[37m${line}${ANSI_RESET}`;
  if (/^\s*(?:https?:\/\/|\/home\/|\.\.?(?:\/|$))/.test(trimmed)) return `\x1b[92m${line}${ANSI_RESET}`;
  return line;
}

function colorizePreviewOutput(lines: string[]): string {
  return lines.map(colorizePreviewLine).join("\r\n");
}

function extractPreviewPath(value: string): string | undefined {
  return value.match(/(?:^|\s)((?:\.?\.?\/|\/|[A-Za-z]:\\)[^\s`"']+)/)?.[1];
}

function extractPreviewUrl(value: string): string | undefined {
  const normalized = value.replaceAll("\\/", "/");
  return normalized.match(/https?:\/\/[^\s"'<>\\]+/i)?.[0]?.replace(/[),.;]+$/, "");
}

function extractScreenshotUrl(value: string): string | undefined {
  const normalized = value.replaceAll("\\/", "/");
  const match = normalized.match(/(?:screenshot_path|screenshotPath)\s*[":=]+\s*["']?((?:\/|[A-Za-z]:\\)[^"'\s,}]+\.(?:png|jpe?g|webp))/i);
  return match?.[1] ? `/api/browser/screenshot?path=${encodeURIComponent(match[1])}` : undefined;
}

function inferChatSetup(text: string): ChatSetup | null {
  const normalized = text.trim().toLowerCase();
  if (!normalized) return null;
  const asksToConnect = /connect|integrat|link|ربط|تكامل|وصل|بوت/.test(normalized);
  const mentionsTelegram = /telegram|تيليجرام|تلغرام/.test(normalized);
  if (asksToConnect && mentionsTelegram) {
    return { kind: "integration", service: "Telegram", task: "", timing: "", botToken: "", telegramUserId: "" };
  }
  if (/(schedule|scheduled|cron|remind|جدول|مجدول|تذكير|يوميا|يوميًا|كل يوم)/.test(normalized)) {
    return { kind: "schedule", service: "", task: text.trim(), timing: "" };
  }
  return null;
}

function nowLabel() {
  return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function textOf(value: unknown): string {
  if (typeof value === "string") return value;
  if (value == null) return "";
  try { return JSON.stringify(value, null, 2); } catch { return String(value); }
}

function friendlyError(value: unknown, fallback = "حدثت مشكلة أثناء تنفيذ الطلب."): UserFacingError {
  const technical = value instanceof Error ? value.message : textOf(value);
  const normalized = technical.toLowerCase();
  let message = fallback;
  if (normalized.includes("youtube") || normalized.includes("transcript") || normalized.includes("subtitles")) {
    message = "تعذر الوصول إلى نص الفيديو من المصدر الحالي. يمكنك تجربة مصدر آخر أو لصق النص يدويًا.";
  } else if (normalized.includes("exa") || normalized.includes("search") || normalized.includes("api_key")) {
    message = "تعذر تنفيذ البحث الخارجي لأن خدمة البحث غير متاحة في بيئة التشغيل الحالية.";
  } else if (normalized.includes("timeout") || normalized.includes("timed out")) {
    message = "استغرق الطلب وقتًا أطول من المتوقع. تم إيقاف المحاولة ويمكنك إعادة الطلب لاحقًا.";
  } else if (normalized.includes("permission") || normalized.includes("denied") || normalized.includes("forbidden")) {
    message = "لا يملك الوكيل الإذن الكافي لتنفيذ هذه الخطوة. راجع الصلاحيات ثم أعد المحاولة.";
  } else if (normalized.includes("connect") || normalized.includes("websocket") || normalized.includes("gateway")) {
    message = "تعذر الاتصال بـ Hermes حاليًا. تحقق من تشغيل الخدمة ثم أعد المحاولة.";
  } else if (normalized.includes("attach") || normalized.includes("file")) {
    message = "تعذر قراءة الملف أو إرفاقه. تحقق من نوع الملف وحجمه ثم أعد المحاولة.";
  } else if (normalized.includes("copy")) {
    message = "تعذر نسخ النص إلى الحافظة. يمكنك تحديد النص ونسخه يدويًا.";
  } else if (normalized.includes("interrupt") || normalized.includes("stop")) {
    message = "تعذر إيقاف المهمة الآن. ستتوقف تلقائيًا عند انتهاء الخطوة الحالية.";
  }
  return { message, technical: technical && technical !== message ? technical : undefined };
}

function downloadablePaths(content: string): string[] {
  const extensions = "zip|tar|gz|tgz|pdf|docx?|xlsx?|pptx?|csv|json|md|txt|png|jpe?g|webp|mp3|mp4";
  const absolute = content.match(new RegExp(`(?:\\/[A-Za-z0-9._~:@%+\\-]+)+(?:\\.(?:${extensions}))(?:\\b|$)`, "gi")) ?? [];
  const named = content.match(new RegExp(`(?<![\\w/-])[A-Za-z0-9][A-Za-z0-9._-]*\\.(?:${extensions})(?:\\b|$)`, "gi")) ?? [];
  const matches = [...absolute, ...named];
  return [...new Set(matches)];
}

function isPreviewablePath(filePath: string): boolean {
  return /\.(?:pdf|png|jpe?g|webp|gif|svg|mp3|mp4|wav)$/i.test(filePath);
}

function formatFileSize(bytes: number | null): string {
  if (bytes == null || !Number.isFinite(bytes)) return "الحجم غير متاح";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(1)} GB`;
}

function fileKind(filePath: string, mimeType: string): string {
  if (mimeType.startsWith("image/")) return "صورة";
  if (mimeType === "application/pdf") return "PDF";
  if (mimeType.startsWith("audio/")) return "صوت";
  if (mimeType.startsWith("video/")) return "فيديو";
  return filePath.split(".").pop()?.toUpperCase() || "ملف";
}

async function openManagedFile(filePath: string, preview: boolean): Promise<void> {
  const response = await authedFetch(`/api/files/download?path=${encodeURIComponent(filePath)}`);
  if (!response.ok) throw new Error(`File download failed (${response.status})`);
  const objectUrl = URL.createObjectURL(await response.blob());
  if (preview) {
    const previewWindow = window.open(objectUrl, "_blank", "noopener,noreferrer");
    if (!previewWindow) window.location.assign(objectUrl);
  } else {
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = filePath.split("/").pop() || "download";
    document.body.appendChild(link);
    link.click();
    link.remove();
  }
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 60_000);
}

function FileOutputCard({ filePath }: { filePath: string }) {
  const [meta, setMeta] = useState<{ size: number | null; mimeType: string }>({ size: null, mimeType: "" });
  const [busy, setBusy] = useState<"preview" | "download" | null>(null);
  const [error, setError] = useState("");
  const previewable = isPreviewablePath(filePath);
  const name = filePath.split("/").pop() || filePath;

  useEffect(() => {
    let active = true;
    void authedFetch(`/api/files/download?path=${encodeURIComponent(filePath)}`, { method: "HEAD" }).then((response) => {
      if (!active || !response.ok) return;
      setMeta({ size: Number(response.headers.get("content-length")) || null, mimeType: response.headers.get("content-type") || "" });
    }).catch(() => undefined);
    return () => { active = false; };
  }, [filePath]);

  const handleFile = async (mode: "preview" | "download") => {
    setBusy(mode);
    setError("");
    try {
      await openManagedFile(filePath, mode === "preview");
    } catch {
      setError("تعذر الوصول إلى الملف");
    } finally {
      setBusy(null);
    }
  };

  return <div className="hermes-file-output-card group flex items-center gap-3 rounded-2xl border border-blue-300/20 bg-blue-300/[0.06] p-3">
    <div className="hermes-file-icon flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-blue-300/15 text-blue-200"><FileText className="h-5 w-5" /></div>
    <div className="min-w-0 flex-1"><button type="button" className="hermes-file-name max-w-full truncate text-start text-sm font-medium text-midground" title={filePath} onClick={() => void handleFile(previewable ? "preview" : "download")} disabled={busy !== null}>{name}</button><p className="mt-1 text-[0.68rem] text-text-tertiary">{fileKind(filePath, meta.mimeType)} · {formatFileSize(meta.size)}</p>{error && <p className="mt-1 text-[0.68rem] text-red-200">{error}</p>}</div>
    <div className="flex shrink-0 items-center gap-1">{previewable && <button type="button" onClick={() => void handleFile("preview")} disabled={busy !== null} className="rounded-lg p-2 text-blue-200 hover:bg-blue-300/15 disabled:opacity-50" title="فتح ومعاينة الملف" aria-label={`Preview ${name}`}>{busy === "preview" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Eye className="h-4 w-4" />}</button>}<button type="button" onClick={() => void handleFile("download")} disabled={busy !== null} className="rounded-lg p-2 text-blue-200 hover:bg-blue-300/15 disabled:opacity-50" title="رابط تحميل الملف" aria-label={`Download ${name}`}>{busy === "download" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />}</button></div>
  </div>;
}

function formatDuration(durationMs?: number): string {
  if (durationMs == null) return "جارٍ الآن";
  if (durationMs < 1000) return `${durationMs}ms`;
  return `${(durationMs / 1000).toFixed(durationMs >= 10000 ? 0 : 1)}s`;
}

function AssistantContent({ content }: { content: string }) {
  const parts = content.split(/```([^\n`]*)\n([\s\S]*?)```/g);
  return <div className="space-y-3">{parts.map((part, index) => {
    if (index % 3 === 1) return null;
    if (index % 3 === 2) return <pre key={index} className="overflow-x-auto rounded-xl border border-slate-300/15 bg-black/25 p-3 text-[0.78rem] leading-6 text-slate-200"><code>{part}</code></pre>;
    return part ? <p key={index} className="whitespace-pre-wrap text-[0.95rem] leading-7">{part}</p> : null;
  })}</div>;
}

function toolResultFailed(payload: EventPayload, result: string): boolean {
  if (payload.status === "error" || payload.success === false) return true;
  try {
    const parsed = JSON.parse(result) as Record<string, unknown>;
    if (parsed && typeof parsed === "object") {
      if ("success" in parsed && parsed.success === false) return true;
      if ("exit_code" in parsed && typeof parsed.exit_code === "number") return parsed.exit_code !== 0;
      if ("error" in parsed) return Boolean(parsed.error);
    }
    return false;
  } catch {
    return /\b(error|failed|exception|traceback)\b/i.test(result);
  }
}

function isEventForSession(event: GatewayEvent, sessionId: string | null) {
  return !event.session_id || !sessionId || event.session_id === sessionId;
}

function SessionRail({ currentId, onSelect, onNew }: { currentId: string | null; onSelect: (id: string) => void; onNew: () => void }) {
  const [sessions, setSessions] = useState<SessionInfo[]>([]);
  const [open, setOpen] = useState(true);
  useEffect(() => {
    let active = true;
    void api.getSessions(20, 0, { order: "recent" }).then((result) => { if (active) setSessions(result.sessions ?? []); }).catch(() => { if (active) setSessions([]); });
    return () => { active = false; };
  }, [currentId]);
  return <aside className={cn("hermes-session-rail hidden shrink-0 border-e border-white/10 bg-black/10 transition-all lg:block", open ? "w-60" : "w-12")}>
    <div className="hermes-rail-header flex items-center justify-between border-b border-white/10 p-3"><span className={cn("text-xs font-medium text-midground", !open && "sr-only")}>Conversations</span><Button ghost size="icon" className="h-7 w-7" onClick={() => setOpen((value) => !value)} aria-label="Toggle conversations"><PanelRight className="h-3.5 w-3.5" /></Button></div>
    {open && <div className="space-y-2 p-2"><Button size="sm" className="hermes-new-chat-button w-full justify-start" onClick={onNew}><Sparkles className="me-2 h-3.5 w-3.5" /> New conversation</Button><div className="hermes-session-list max-h-[calc(100vh-190px)] space-y-1 overflow-y-auto">{sessions.map((session) => <button key={session.id} onClick={() => onSelect(session.id)} className={cn("hermes-session-item w-full rounded-lg px-3 py-2 text-start transition-colors", currentId === session.id && "is-current")}><p className="truncate text-xs text-midground">{session.title || session.preview || "Untitled conversation"}</p><p className="mt-1 text-[0.62rem] text-text-tertiary">{session.message_count} messages</p></button>)}{sessions.length === 0 && <p className="px-2 py-4 text-center text-[0.68rem] text-text-tertiary">No previous conversations</p>}</div></div>}
  </aside>;
}

function ToolStep({ tool }: { tool: ToolActivity }) {
  const done = tool.status === "complete";
  const failed = tool.status === "failed";
  const isTodo = /(^|\.)todo(?:_|\.|$)/i.test(tool.name) || /agent todo/i.test(tool.name);
  const displayName = isTodo && done ? "Agent todo completed" : tool.name;
  return (
    <div className={cn("hermes-tool-step relative ps-6", done && "is-complete", failed && "is-failed", !done && !failed && "is-running")}>
      <span className={cn("hermes-tool-dot absolute start-0 top-3 flex h-3 w-3 items-center justify-center rounded-full ring-4 ring-background", done ? "bg-blue-300" : failed ? "bg-red-300" : "animate-pulse bg-amber-300")} />
      <div className={cn("hermes-tool-card rounded-xl border px-3 py-2.5 shadow-sm", failed ? "border-red-300/25 bg-red-300/[0.06]" : done ? "border-border bg-card/70" : "border-amber-300/25 bg-amber-300/[0.05]")}>
      <div className="flex items-center gap-2 text-xs text-text-secondary">
        {done ? <Check className="h-3.5 w-3.5 text-blue-300" /> : failed ? <X className="h-3.5 w-3.5 text-red-300" /> : <Loader2 className="h-3.5 w-3.5 animate-spin text-amber-300" />}
        <span className="font-medium text-midground">{displayName}</span>
        <span className="ms-auto text-[0.65rem] text-text-tertiary">{done ? "اكتملت" : failed ? "فشلت" : "جارٍ التنفيذ"} · {formatDuration(tool.durationMs)}</span>
      </div>
      {tool.preview && <p className="mt-1 line-clamp-2 text-[0.7rem] text-text-tertiary">{tool.preview}</p>}
      {(done || failed) && tool.result && <details className="mt-2 border-t border-border pt-2"><summary className="cursor-pointer text-[0.68rem] text-text-secondary">عرض النتيجة</summary><pre className="mt-2 max-h-32 overflow-auto whitespace-pre-wrap text-[0.68rem] text-text-secondary">{tool.result}</pre></details>}
      {done && tool.diff && <details className="mt-2 border-t border-border pt-2"><summary className="cursor-pointer text-[0.68rem] text-emerald-200">View file changes</summary><pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap text-[0.68rem] text-text-secondary">{tool.diff}</pre></details>}
    </div>
    </div>
  );
}

function Bubble({ message, onCopy, onRetry }: { message: Message; onCopy: (content: string) => void; onRetry: () => void }) {
  const isUser = message.role === "user";
  const isSystem = message.role === "system";
  const [timelineOpen, setTimelineOpen] = useState(message.status === "streaming" || (message.tools?.length ?? 0) > 0);
  const hasFailedTool = (message.tools ?? []).some((tool) => tool.status === "failed");
  const toolSummary = useMemo(() => {
    const tools = message.tools ?? [];
    const reads = tools.filter((tool) => /read|file|cat|grep|rg/i.test(`${tool.name} ${tool.preview}`)).length;
    const commands = tools.filter((tool) => /terminal|exec|shell|command|browser/i.test(`${tool.name} ${tool.preview}`)).length;
    const parts: string[] = [];
    if (reads) parts.push(`Read ${reads} ${reads === 1 ? "file" : "files"}`);
    if (commands) parts.push(`Ran ${commands === 1 ? "a command" : "commands"}`);
    return parts.join(" · ");
  }, [message.tools]);
  return (
    <article className={cn("hermes-message-row flex gap-3", isUser && "is-user flex-row-reverse")}>
      <div className={cn("hermes-message-avatar mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full border", isUser ? "is-user border-midground/20 bg-midground/10 text-midground" : isSystem ? "is-system border-emerald-300/20 bg-emerald-300/10 text-emerald-200" : "is-agent border-slate-300/20 bg-slate-300/10 text-slate-300")}>
        {isUser ? <User className="h-4 w-4" /> : isSystem ? <Check className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
      </div>
      <div className={cn("hermes-message-column max-w-[min(760px,86%)]", isUser && "items-end")}>
          <div className={cn("hermes-message-card rounded-2xl border px-4 py-3 shadow-sm", isUser ? "is-user rounded-tr-md border-midground/20 bg-midground/10 text-midground" : isSystem ? "is-system rounded-tl-md border-emerald-300/20 bg-emerald-300/[0.06] text-midground" : "is-agent rounded-tl-md border-border bg-card text-midground")}>
          <div className="mb-2 flex items-center gap-2 text-[0.66rem] font-semibold uppercase tracking-[0.14em] text-text-tertiary"><span>{isUser ? "You" : isSystem ? "Workspace update" : "Hermes"}</span>{!isUser && !isSystem && message.status === "streaming" && <span className="hermes-live-pill">Working</span>}</div>
          {message.content ? <>
            {isUser ? <p className="whitespace-pre-wrap text-[0.95rem] leading-7">{message.content}</p> : <AssistantContent content={message.content} />}
            {!isUser && downloadablePaths(message.content).length > 0 && <div className="mt-3 grid gap-2 border-t border-border pt-3">
              {downloadablePaths(message.content).map((filePath) => <FileOutputCard key={filePath} filePath={filePath} />)}
            </div>}
          </> : message.status === "streaming" && <span className="inline-flex items-center gap-1 text-text-tertiary"><span className="h-1.5 w-1.5 animate-bounce rounded-full bg-current" /><span className="h-1.5 w-1.5 animate-bounce rounded-full bg-current [animation-delay:120ms]" /><span className="h-1.5 w-1.5 animate-bounce rounded-full bg-current [animation-delay:240ms]" /></span>}
          {message.tools && message.tools.length > 0 && <div className="mt-4 border-t border-border pt-3">
            <div className="flex items-center gap-2 text-[0.68rem] text-text-tertiary"><Sparkles className="h-3 w-3" /><span>{toolSummary || `${message.tools.length} خطوات`}</span></div>
            <button type="button" className="mt-2 flex w-full items-center gap-2 text-[0.68rem] uppercase tracking-[0.16em] text-text-tertiary hover:text-midground" onClick={() => setTimelineOpen((value) => !value)}><span>Agent steps</span><span className="ms-auto normal-case tracking-normal">{message.tools.length} خطوات</span><ChevronDown className={cn("h-3.5 w-3.5 transition-transform", timelineOpen && "rotate-180")} /></button>
            {timelineOpen && <div className="relative mt-2 space-y-2 before:absolute before:bottom-3 before:start-[0.3rem] before:top-3 before:border-s before:border-border">{message.tools.map((tool) => <ToolStep key={tool.id} tool={tool} />)}</div>}
          </div>}
        </div>
        <div className={cn("mt-1 flex items-center gap-2 text-[0.68rem] text-text-tertiary", isUser && "justify-end")}><span>{message.time}</span>{!isUser && <><button type="button" onClick={() => onCopy(message.content)} className="rounded p-1 hover:text-midground" aria-label="Copy response" title="Copy response"><Copy className="h-3 w-3" /></button>{(message.status === "error" || hasFailedTool) && <button type="button" onClick={onRetry} className="inline-flex items-center gap-1 rounded px-2 py-1 text-red-200 hover:bg-red-300/10" title="Retry task">إعادة المحاولة</button>}</>}</div>
      </div>
    </article>
  );
}

function DetailPanel({ messages, model, cwd, statusText, onClose }: { messages: Message[]; model: string; cwd: string; statusText: string; onClose: () => void }) {
  const tools = messages.flatMap((message) => message.tools ?? []);
  const running = tools.some((tool) => tool.status === "running");
  return (
    <>
      <button type="button" className="fixed inset-0 z-20 bg-black/50 xl:hidden" onClick={onClose} aria-label="Close task details" />
      <aside className="fixed inset-y-0 right-0 z-30 w-[min(90vw,360px)] overflow-y-auto border-s border-border bg-background shadow-2xl xl:static xl:z-auto xl:block xl:w-[285px] xl:shadow-none">
      <div className="flex items-center justify-between border-b border-border px-4 py-3"><div><p className="text-xs font-medium text-midground">Task details</p><p className="mt-0.5 text-[0.68rem] text-text-tertiary">Live agent activity</p></div><Button ghost size="icon" className="h-7 w-7 xl:hidden" onClick={onClose} aria-label="Close details"><X className="h-4 w-4" /></Button></div>
      <div className="space-y-5 p-4">
        <div className={cn("rounded-xl border p-3", running ? "border-amber-300/25 bg-amber-300/[0.06]" : "border-blue-300/20 bg-blue-300/[0.06]")}><div className="flex items-center gap-2 text-xs text-blue-200"><span className={cn("h-2 w-2 rounded-full", running ? "animate-pulse bg-amber-300" : "bg-blue-300")} />{running ? "Working" : "Ready"}</div><p className="mt-2 text-sm leading-6 text-midground">{statusText || (running ? "Hermes is executing the task" : "Send a message to start a task")}</p></div>
        <div><p className="mb-3 text-[0.68rem] uppercase tracking-[0.16em] text-text-tertiary">Session</p><div className="space-y-2 text-xs text-text-secondary"><div className="flex items-center gap-2"><Sparkles className="h-3.5 w-3.5" /> {model || "Default model"}</div><div className="flex items-center gap-2"><FolderOpen className="h-3.5 w-3.5" /> {cwd || "No workspace"}</div><div className="flex items-center gap-2"><Terminal className="h-3.5 w-3.5" /> {messages.length} messages</div></div></div>
        {tools.length > 0 && <div><p className="mb-3 text-[0.68rem] uppercase tracking-[0.16em] text-text-tertiary">Timeline الوكيل</p><div className="relative space-y-2 before:absolute before:bottom-3 before:start-[0.3rem] before:top-3 before:border-s before:border-border">{tools.slice(-8).map((tool) => <ToolStep key={tool.id} tool={tool} />)}</div></div>}
        <div className="flex items-center gap-2 border-t border-border pt-4 text-[0.68rem] text-text-tertiary"><FileText className="h-3.5 w-3.5" /> Results stay in this session</div>
      </div>
      </aside>
    </>
  );
}

function PreviewPanel({ preview, width, onWidthChange, onClose }: { preview: PreviewState; width: number; onWidthChange: (width: number) => void; onClose: () => void }) {
  const label = preview.kind === "browser" ? "Browser" : preview.kind === "file" ? "Files" : preview.kind === "terminal" ? "Terminal" : "Agent activity";
  const terminalHostRef = useRef<HTMLDivElement | null>(null);
  const previewScrollRef = useRef<HTMLDivElement | null>(null);
  const terminalRef = useRef<XtermTerminal | null>(null);
  const resizingRef = useRef(false);
  const [browserFrameFailed, setBrowserFrameFailed] = useState(false);
  const [browserImageSrc, setBrowserImageSrc] = useState<string | null>(null);
  useEffect(() => {
    const move = (event: PointerEvent) => {
      if (!resizingRef.current) return;
      onWidthChange(Math.max(320, Math.min(780, window.innerWidth - event.clientX)));
    };
    const end = () => { resizingRef.current = false; document.body.style.cursor = ""; document.body.style.userSelect = ""; };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", end);
    return () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", end); };
  }, [onWidthChange]);
  useEffect(() => {
    if (preview.kind !== "terminal" || !terminalHostRef.current) return;
    const fit = new FitAddon();
    const terminal = new XtermTerminal({ convertEol: true, disableStdin: true, cursorBlink: false, fontSize: 12, scrollback: PREVIEW_LINE_LIMIT, theme: { background: "#ffffff", foreground: "#1f2937", black: "#111827", red: "#dc2626", green: "#15803d", yellow: "#a16207", blue: "#2563eb", magenta: "#9333ea", cyan: "#0e7490", white: "#6b7280", brightBlack: "#4b5563", brightRed: "#b91c1c", brightGreen: "#166534", brightYellow: "#854d0e", brightBlue: "#1d4ed8", brightMagenta: "#7e22ce", brightCyan: "#155e75", brightWhite: "#111827" } });
    terminal.loadAddon(fit);
    terminal.open(terminalHostRef.current);
    const fitTerminal = () => { if (terminalHostRef.current?.clientWidth) fit.fit(); };
    fitTerminal();
    terminal.write(colorizePreviewOutput(preview.lines.slice(-PREVIEW_LINE_LIMIT)));
    terminal.scrollToBottom();
    const resizeObserver = new ResizeObserver(fitTerminal);
    resizeObserver.observe(terminalHostRef.current);
    terminalRef.current = terminal;
    return () => { resizeObserver.disconnect(); terminal.dispose(); terminalRef.current = null; };
  }, [preview.kind, preview.lines.join("\n")]);
  useEffect(() => {
    if (preview.live) previewScrollRef.current?.scrollTo({ top: previewScrollRef.current.scrollHeight, behavior: "auto" });
    terminalRef.current?.scrollToBottom();
  }, [preview.live, preview.lines.join("\n")]);
  const jumpToLive = () => {
    previewScrollRef.current?.scrollTo({ top: previewScrollRef.current.scrollHeight, behavior: "smooth" });
    terminalRef.current?.scrollToBottom();
  };
  const browserUrl = preview.url && /^https?:\/\//i.test(preview.url) ? preview.url : null;
  const browserScreenshotUrl = preview.screenshotUrl;
  const browserCanEmbed = browserUrl ? (() => { try { const parsed = new URL(browserUrl); return parsed.origin === window.location.origin || ["localhost", "127.0.0.1"].includes(parsed.hostname); } catch { return false; } })() : false;
  useEffect(() => { setBrowserFrameFailed(false); }, [browserUrl]);
  useEffect(() => {
    if (!browserScreenshotUrl) { setBrowserImageSrc(null); return; }
    let cancelled = false;
    let objectUrl: string | null = null;
    const screenshotHeaders: HeadersInit = {};
    if (window.__HERMES_SESSION_TOKEN__) screenshotHeaders["X-Hermes-Session-Token"] = window.__HERMES_SESSION_TOKEN__;
    void fetch(`${browserScreenshotUrl}&t=${encodeURIComponent(preview.lines.length)}`, { credentials: "include", headers: screenshotHeaders })
      .then((response) => { if (!response.ok) throw new Error(`Screenshot request failed: ${response.status}`); return response.blob(); })
      .then((blob) => { if (!cancelled) { objectUrl = URL.createObjectURL(blob); setBrowserImageSrc(objectUrl); } })
      .catch(() => { if (!cancelled) setBrowserImageSrc(null); });
    return () => { cancelled = true; if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [browserScreenshotUrl, preview.lines.length]);
  return (
    <aside style={{ width }} className="fixed inset-y-0 end-0 z-40 hidden min-w-0 shrink-0 flex-col border-s border-gray-200 bg-white shadow-[-8px_0_24px_rgba(15,23,42,0.08)] xl:flex">
      <button type="button" aria-label="Resize preview" title="Drag to resize preview" onPointerDown={(event) => { resizingRef.current = true; event.currentTarget.setPointerCapture?.(event.pointerId); document.body.style.cursor = "col-resize"; document.body.style.userSelect = "none"; }} className="group absolute -start-2 top-0 z-10 flex h-full w-4 cursor-col-resize items-center justify-center bg-transparent"><span className="flex h-16 w-1 items-center justify-center rounded-full bg-gray-300 opacity-0 transition group-hover:opacity-100 group-active:opacity-100"><GripVertical className="h-4 w-4 text-gray-500" /></span></button>
      <div className="flex items-center justify-between gap-3 border-b border-gray-200 bg-white px-4 py-3">
        <div className="flex min-w-0 items-center gap-2">
          <Monitor className="h-4 w-4 shrink-0 text-gray-600" />
          <div className="min-w-0"><p className="truncate text-sm font-semibold text-gray-900">{preview.filePath || preview.title}</p><p className="truncate text-[0.68rem] text-gray-500">{label} · {preview.live ? "Live" : "Completed"}{preview.filePath && preview.title !== preview.filePath ? ` · ${preview.title}` : ""}</p></div>
        </div>
        <button type="button" onClick={onClose} className="rounded-lg px-2 py-1 text-xs text-gray-500 hover:bg-gray-100 hover:text-gray-900">Hide</button>
      </div>
      <div ref={previewScrollRef} className="min-h-0 flex-1 overflow-hidden bg-white p-3">
        {preview.kind === "terminal" ? <div ref={terminalHostRef} className="h-full min-h-0 rounded-lg border border-gray-200 bg-white p-2" /> : preview.kind === "browser" && browserScreenshotUrl && browserImageSrc ? <div className="flex h-full min-h-0 flex-col rounded-lg border border-gray-200 bg-gray-50 p-2"><img src={browserImageSrc} alt="Live browser preview" className="min-h-0 flex-1 rounded-md border border-gray-200 bg-white object-contain" /><div className="flex shrink-0 items-center justify-between gap-2 px-2 pt-2 text-xs text-gray-500"><span>Browser screenshot · {preview.live ? "Live" : "Completed"}</span>{browserUrl && <a href={browserUrl} target="_blank" rel="noreferrer" className="font-medium text-gray-700 underline underline-offset-2">Open page</a>}</div></div> : preview.kind === "browser" && browserUrl && browserCanEmbed && !browserFrameFailed ? <iframe title="Live browser preview" src={browserUrl} onError={() => setBrowserFrameFailed(true)} className="h-full min-h-0 w-full rounded-lg border border-gray-200 bg-white" sandbox="allow-scripts allow-same-origin" /> : preview.kind === "browser" && browserUrl ? <div className="flex h-full min-h-0 flex-col items-center justify-center rounded-lg border border-gray-200 bg-gray-50 p-6 text-center"><Monitor className="mb-3 h-8 w-8 text-gray-400" /><p className="text-sm font-semibold text-gray-800">الموقع لا يسمح بالعرض داخل لوحة مضمّنة</p><p className="mt-2 max-w-sm text-xs leading-5 text-gray-500">التصفح والتحليل نجحا، لكن سياسة الموقع تمنع تضمينه داخل لوحة أخرى.</p><a href={browserUrl} target="_blank" rel="noreferrer" className="mt-4 rounded-lg bg-gray-900 px-3 py-2 text-xs font-medium text-white hover:bg-gray-700">فتح الموقع في تبويب جديد</a><pre className="mt-5 max-h-40 w-full overflow-auto whitespace-pre-wrap break-words rounded-lg border border-gray-200 bg-white p-3 text-start font-mono text-[0.7rem] leading-5 text-gray-700">{preview.lines.join("\n")}</pre></div> : <pre className="h-full min-h-0 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-gray-200 bg-white p-3 font-mono text-[0.72rem] leading-5 text-gray-700">{preview.lines.join("\n") || "Waiting for live output…"}</pre>}
      </div>
      <div className="flex items-center justify-between border-t border-gray-200 bg-white px-3 py-2 text-[0.68rem] text-gray-500"><span>{preview.live ? "Updating live" : "Latest output"}</span><button type="button" onClick={jumpToLive} className="rounded px-2 py-1 hover:bg-gray-100 hover:text-gray-900">Jump to live</button></div>
    </aside>
  );
}

export default function BubbleChatPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  // Keep the conversation as the primary surface, like modern AI assistants;
  // task details remain available through the header toggle when needed.
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [model, setModel] = useState("");
  const [cwd, setCwd] = useState("");
  const [connection, setConnection] = useState<"connecting" | "ready" | "error">("connecting");
  const [error, setError] = useState<UserFacingError | null>(null);
  const [statusText, setStatusText] = useState("");
  const [modelPickerOpen, setModelPickerOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [actionsOpen, setActionsOpen] = useState(false);
  const [chatSetup, setChatSetup] = useState<ChatSetup | null>(null);
  const [toast, setToast] = useState("");
  const [composerFocused, setComposerFocused] = useState(false);
  const [approval, setApproval] = useState<ApprovalRequest | null>(null);
  const [blockingPrompt, setBlockingPrompt] = useState<BlockingPrompt | null>(null);
  const [promptAnswer, setPromptAnswer] = useState("");
  const [activeGateway, setActiveGateway] = useState<GatewayClient | null>(null);
  const [preview, setPreview] = useState<PreviewState | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewWidth, setPreviewWidth] = useState(440);
  const gatewayRef = useRef<GatewayClient | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const assistantIdRef = useRef<string | null>(null);
  const autoStopTriggeredRef = useRef(false);
  const canSend = draft.trim().length > 0 && connection === "ready" && !!sessionId;
  const visibleMessages = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    if (!query) return messages;
    return messages.filter((message) => message.content.toLowerCase().includes(query) || (message.tools ?? []).some((tool) => `${tool.name} ${tool.preview ?? ""} ${tool.result ?? ""}`.toLowerCase().includes(query)));
  }, [messages, searchQuery]);

  const updateAssistant = useCallback((updater: (message: Message) => Message) => {
    const id = assistantIdRef.current;
    if (!id) return;
    setMessages((current) => current.map((message) => message.id === id ? updater(message) : message));
  }, []);

  useEffect(() => {
    const gateway = new GatewayClient();
    gatewayRef.current = gateway;
    let cancelled = false;
    const on = <P extends EventPayload>(type: string, handler: (event: GatewayEvent<P>) => void) => gateway.on<P>(type, (event) => { if (!cancelled && isEventForSession(event, sessionIdRef.current)) handler(event); });
    const sessionIdRef = { current: null as string | null };

    const offState = gateway.onState((state) => { if (state === "open") setConnection("ready"); else if (state === "error") setConnection("error"); });
    const offError = on<EventPayload>("error", (event) => {
      const failure = friendlyError(textOf(event.payload?.message), "تعذر تنفيذ خطوة الوكيل.");
      setError(failure);
      updateAssistant((message) => ({
        ...message,
        content: message.content || failure.message,
        status: "error",
      }));
      assistantIdRef.current = null;
      setStatusText("");
    });
    const offStart = on<EventPayload>("message.start", () => {
      const id = `assistant-${Date.now()}`;
      assistantIdRef.current = id;
      setMessages((current) => [...current, { id, role: "assistant", content: "", time: nowLabel(), status: "streaming", tools: [] }]);
      setStatusText("Ethos is working…");
      setPreview({ kind: "status", title: "Ethos is working", lines: ["Preparing response…"], live: true });
      setPreviewOpen(true);
    });
    const offDelta = on<EventPayload>("message.delta", (event) => updateAssistant((message) => ({ ...message, content: message.content + textOf(event.payload?.text) })));
    const offComplete = on<EventPayload>("message.complete", (event) => {
      updateAssistant((message) => ({
        ...message,
        content: textOf(event.payload?.text) || message.content || (event.payload?.status === "error" ? "تعذر إكمال الرد." : ""),
        status: event.payload?.status === "error" ? "error" : "complete",
      }));
      assistantIdRef.current = null;
      setStatusText("");
      setPreview((current) => current ? { ...current, live: false, lines: [...current.lines, "Response completed."] } : current);
    });
    const offStatus = on<EventPayload>("status.update", (event) => {
      const text = textOf(event.payload?.text);
      setStatusText(text);
      if (text) setPreview((current) => current ? { ...current, lines: [...current.lines, text].slice(-PREVIEW_LINE_LIMIT), live: true } : current);
    });
    const offReasoning = on<EventPayload>("reasoning.available", () => {
      setStatusText("Ethos finished analyzing and is preparing the response");
      setPreview((current) => current ? { ...current, lines: [...current.lines, "Ethos finished analyzing and is preparing the response"].slice(-PREVIEW_LINE_LIMIT) } : current);
    });
    const offToolStart = on<EventPayload>("tool.start", (event) => {
      const name = textOf(event.payload?.name) || "Tool";
      const context = textOf(event.payload?.context || event.payload?.args_text);
      const lower = `${name} ${context}`.toLowerCase();
      const kind = lower.includes("browser") || lower.includes("web") ? "browser" : lower.includes("file") || lower.includes("edit") || lower.includes("code") ? "file" : "terminal";
      const candidateUrl = extractPreviewUrl(textOf(event.payload?.url || event.payload?.target_url || event.payload?.page_url) || JSON.stringify(event.payload ?? {}));
      setPreview({ kind, title: name, lines: [context || `Running ${name}…`], live: true, url: candidateUrl, filePath: extractPreviewPath(context) || extractPreviewPath(textOf(event.payload?.path || event.payload?.file)) });
      setPreviewOpen(true);
      updateAssistant((message) => ({ ...message, tools: [...(message.tools ?? []), { id: textOf(event.payload?.tool_id) || `tool-${Date.now()}`, name, preview: context, startedAt: Date.now(), status: "running" }] }))
    });
    const offToolComplete = on<EventPayload>("tool.complete", (event) => {
      const result = textOf(event.payload?.summary || event.payload?.result_text || event.payload?.result);
      const failed = toolResultFailed(event.payload ?? {}, result);
      const resultPayload = JSON.stringify(event.payload ?? {});
      const resultUrl = extractPreviewUrl(result) || extractPreviewUrl(resultPayload);
      const screenshotUrl = extractScreenshotUrl(result) || extractScreenshotUrl(resultPayload);
      setPreview((current) => current ? { ...current, kind: resultUrl || screenshotUrl ? "browser" : current.kind, url: resultUrl || current.url, screenshotUrl: screenshotUrl || current.screenshotUrl, lines: [...current.lines, result || (failed ? "Tool failed." : "Tool completed.")].slice(-PREVIEW_LINE_LIMIT), live: false } : current);
      updateAssistant((message) => ({ ...message, tools: (message.tools ?? []).map((tool) => {
        if (tool.id !== textOf(event.payload?.tool_id)) return tool;
        return { ...tool, status: failed ? "failed" : "complete", result, durationMs: Date.now() - tool.startedAt, diff: textOf(event.payload?.inline_diff) || undefined };
      }) }));
    });
    const offBackground = on<EventPayload>("background.complete", (event) => setMessages((current) => [...current, { id: `background-${Date.now()}`, role: "system", content: textOf(event.payload?.text || event.payload?.summary) || "Background task completed", time: nowLabel(), status: "complete" }]));
    const offInfo = on<EventPayload>("session.info", (event) => { setModel(textOf(event.payload?.model)); setCwd(textOf(event.payload?.cwd)); });
    const offApproval = on<EventPayload>("approval.request", (event) => {
      const payload = event.payload ?? {};
      setApproval({
        requestId: textOf(payload.request_id),
        description: textOf(payload.description) || "Hermes needs your approval before continuing.",
        command: textOf(payload.command) || undefined,
        choices: Array.isArray(payload.choices) ? payload.choices.map(textOf) : ["once", "session", "always", "deny"],
      });
    });
    const makeBlockingPrompt = (kind: BlockingPrompt["kind"]) => (event: GatewayEvent<EventPayload>) => {
      const payload = event.payload ?? {};
      setBlockingPrompt({ kind, requestId: textOf(payload.request_id), question: textOf(payload.question || payload.prompt || payload.message) || "Hermes needs additional information to continue." });
      setPromptAnswer("");
    };
    const offClarify = on<EventPayload>("clarify.request", makeBlockingPrompt("clarify"));
    const offSudo = on<EventPayload>("sudo.request", makeBlockingPrompt("sudo"));
    const offSecret = on<EventPayload>("secret.request", makeBlockingPrompt("secret"));

    void gateway.connect().then(async () => {
      if (cancelled) return;
      setActiveGateway(gateway);
      let storedSessionId: string | null = null;
      try { storedSessionId = window.localStorage.getItem("hermes.bubbles.session"); } catch { /* storage may be unavailable */ }
      let response: SessionCreateResponse;
      if (storedSessionId) {
        try {
          response = await gateway.request<SessionCreateResponse>("session.resume", { session_id: storedSessionId, lazy: true, defer_history: false });
        } catch {
          response = await gateway.request<SessionCreateResponse>("session.create", { source: "web-bubbles", close_on_disconnect: true });
        }
      } else {
        response = await gateway.request<SessionCreateResponse>("session.create", { source: "web-bubbles", close_on_disconnect: true });
      }
      if (cancelled) return;
      const id = response.session_id || null;
      sessionIdRef.current = id;
      setSessionId(id);
      try { if (id) window.localStorage.setItem("hermes.bubbles.session", id); } catch { /* storage may be unavailable */ }
      setModel(response.info?.model || "");
      setCwd(response.info?.cwd || "");
      const history = (response.messages ?? []).filter((item) => item.role === "user" || item.role === "assistant").map((item, index) => ({ id: `history-${item.id ?? index}`, role: item.role as "user" | "assistant", content: textOf(item.content), time: "", status: "complete" as const }));
      setMessages(history);
    }).catch((reason: unknown) => { if (!cancelled) { setConnection("error"); setError(friendlyError(reason, "تعذر الاتصال بـ Hermes حاليًا.")); } });

    return () => { cancelled = true; offState(); offError(); offStart(); offDelta(); offComplete(); offStatus(); offReasoning(); offToolStart(); offToolComplete(); offBackground(); offInfo(); offApproval(); offClarify(); offSudo(); offSecret(); gateway.close(); gatewayRef.current = null; setActiveGateway(null); };
  }, [updateAssistant]);

  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages]);

  async function applyChatSetup() {
    if (!chatSetup) return;
    if (chatSetup.kind === "integration" && chatSetup.service.toLowerCase() === "telegram") {
      const botToken = chatSetup.botToken?.trim() || "";
      const userId = chatSetup.telegramUserId?.trim() || "";
      if (!/^\d+:[A-Za-z0-9_-]{30,}$/.test(botToken)) {
        setError({ message: "أدخل توكن Telegram كاملًا من @BotFather." });
        return;
      }
      if (!/^\d+(,\s*\d+)*$/.test(userId)) {
        setError({ message: "أدخل معرف Telegram الرقمي، ويمكن فصل عدة معرفات بفواصل." });
        return;
      }
      try {
        setError(null);
        await api.updateMessagingPlatform("telegram", {
          enabled: true,
          env: { TELEGRAM_BOT_TOKEN: botToken, TELEGRAM_ALLOWED_USERS: userId },
        });
        setChatSetup(null);
        setToast("تم حفظ Telegram. جارٍ إعادة تشغيل البوابة…");
        setMessages((current) => [...current, {
          id: `system-${Date.now()}`, role: "system",
          content: "تم حفظ إعداد Telegram وإعادة تشغيل البوابة. لن يتم عرض التوكن داخل المحادثة.",
          time: nowLabel(), status: "complete",
        }]);
        try { await api.restartGateway(); } catch { /* backend may already restart automatically */ }
        window.setTimeout(() => setToast("Telegram جاهز للاستخدام بعد إعادة تشغيل البوابة."), 1800);
      } catch (reason: unknown) {
        setError(friendlyError(reason, "تعذر حفظ إعداد Telegram."));
      }
      return;
    }
    const text = chatSetup.kind === "integration"
      ? `Help me connect Hermes to ${chatSetup.service || "Telegram"}. Ask me for any credentials or permissions you need, and do not finalize the connection without my approval.`
      : `Create a scheduled task${chatSetup.task ? ` to ${chatSetup.task}` : ""}${chatSetup.timing ? `, running ${chatSetup.timing}` : ""}. Show me the final schedule and ask for approval before activating it.`;
    setDraft(text);
    setChatSetup(null);
  }

  async function attachFile(file: File) {
    const gateway = gatewayRef.current;
    if (!gateway || !sessionId) return;
    try {
      const dataUrl = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ""));
        reader.onerror = () => reject(reader.error || new Error("Could not read file"));
        reader.readAsDataURL(file);
      });
      const result = await gateway.request<{ ref_text?: string }>("file.attach", {
        session_id: sessionId,
        name: file.name,
        data_url: dataUrl,
      });
      if (result.ref_text) setDraft((current) => `${current}${current ? "\n" : ""}${result.ref_text}`);
    } catch (reason: unknown) {
      setError(friendlyError(reason, "تعذر إرفاق الملف."));
    }
  }

  async function pasteIntoChatSetup(field: "botToken" | "telegramUserId") {
    if (!chatSetup || chatSetup.kind !== "integration") return;
    try {
      const value = await navigator.clipboard.readText();
      if (!value) {
        throw new Error("clipboard-empty");
      }
      setChatSetup((current) => current && { ...current, [field]: value.trim() });
      setError(null);
    } catch {
      const placeholder = field === "botToken" ? "توكن البوت من @BotFather" : "مثال: 123456789";
      document.querySelector<HTMLInputElement>(`input[placeholder="${placeholder}"]`)?.focus();
      setError({ message: "اضغط Ctrl+V أو Cmd+V الآن للصق القيمة داخل الحقل المحدد. المتصفح لا يسمح باللصق التلقائي دون إجراء لوحة المفاتيح." });
    }
  }

  async function sendMessage(textOverride?: string) {
    const text = (textOverride ?? draft).trim();
    if (!textOverride) {
      const setup = inferChatSetup(text);
      if (setup) {
        setChatSetup(setup);
        setDraft("");
        return;
      }
    }
    const gateway = gatewayRef.current;
    if (!text || !gateway || !sessionId) return;
    setError(null);
    setMessages((current) => [...current, { id: `user-${Date.now()}`, role: "user", content: text, time: nowLabel(), status: "complete" }]);
    if (!textOverride) setDraft("");
    try { await gateway.request("prompt.submit", { session_id: sessionId, text }); }
    catch (reason: unknown) { setError(friendlyError(reason, "تعذر إرسال الرسالة.")); }
  }

  async function respondToApproval(choice: string) {
    const gateway = gatewayRef.current;
    if (!gateway || !sessionId || !approval) return;
    try {
      await gateway.request("approval.respond", { session_id: sessionId, request_id: approval.requestId, choice });
      setApproval(null);
    } catch (reason: unknown) {
      setError(friendlyError(reason, "تعذر تسجيل الموافقة."));
    }
  }

  async function respondToPrompt() {
    const gateway = gatewayRef.current;
    if (!gateway || !sessionId || !blockingPrompt || !promptAnswer.trim()) return;
    const key = blockingPrompt.kind === "clarify" ? "answer" : blockingPrompt.kind === "sudo" ? "password" : "value";
    try {
      await gateway.request(`${blockingPrompt.kind}.respond`, { session_id: sessionId, request_id: blockingPrompt.requestId, [key]: promptAnswer });
      setBlockingPrompt(null);
      setPromptAnswer("");
    } catch (reason: unknown) {
      setError(friendlyError(reason, "تعذر إرسال الإجابة."));
    }
  }

  const sessionMeta = useMemo(() => connection === "ready" ? `${messages.length} messages · ${model || "Ethos AI"}` : connection === "error" ? "Connection error" : "Connecting to Ethos…", [connection, messages.length, model]);

  const selectSession = (id: string) => {
    try { window.localStorage.setItem("hermes.bubbles.session", id); } catch { /* storage may be unavailable */ }
    window.location.reload();
  };
  const createNewSession = () => {
    try { window.localStorage.removeItem("hermes.bubbles.session"); } catch { /* storage may be unavailable */ }
    window.location.reload();
  };
  const copyText = async (content: string) => {
    if (!content.trim()) return;
    if (await copyTextToClipboard(content)) {
      setStatusText("Response copied to clipboard");
      setToast("تم نسخ الرد إلى الحافظة");
      window.setTimeout(() => setToast(""), 2200);
    } else {
      setError(friendlyError("copy failed", "تعذر نسخ الرد."));
    }
  };
  const retryLastRequest = () => {
    const lastUserMessage = [...messages].reverse().find((message) => message.role === "user");
    if (lastUserMessage) void sendMessage(lastUserMessage.content);
  };
  const copyConversation = () => {
    const transcript = messages.map((message) => `${message.role === "user" ? "You" : "Hermes"}: ${message.content}`).join("\n\n");
    void copyText(transcript);
    setActionsOpen(false);
  };
  const turnRunning = messages.some((message) => message.status === "streaming" || (message.tools ?? []).some((tool) => tool.status === "running"));
  const stopTurn = useCallback(async () => {
    if (!gatewayRef.current || !sessionId || !turnRunning) return;
    try {
      await gatewayRef.current.request("session.interrupt", { session_id: sessionId });
      updateAssistant((message) => ({
        ...message,
        content: message.content || "تم إيقاف المهمة بواسطة المستخدم.",
        status: "error",
        tools: (message.tools ?? []).map((tool) => tool.status === "running" ? { ...tool, status: "failed", result: "تم إيقاف المهمة." } : tool),
      }));
      setStatusText("Task stopped safely");
    } catch (reason: unknown) {
      setError(friendlyError(reason, "تعذر إيقاف المهمة."));
    }
  }, [sessionId, turnRunning]);
  useEffect(() => {
    if (!turnRunning) {
      autoStopTriggeredRef.current = false;
      return;
    }
    const failedTools = messages.flatMap((message) => message.tools ?? []).filter((tool) => tool.status === "failed").length;
    if (failedTools >= 5 && !autoStopTriggeredRef.current) {
      autoStopTriggeredRef.current = true;
      setStatusText("Repeated tool failures detected; stopping safely");
      void stopTurn();
    }
  }, [messages, stopTurn, turnRunning]);

	  return (
    <div style={previewOpen ? { paddingInlineEnd: previewWidth } : undefined} className="hermes-bubble-shell flex min-h-0 flex-1 overflow-hidden rounded-xl border border-border bg-background shadow-2xl transition-[padding] duration-150">
	      <SessionRail currentId={sessionId} onSelect={selectSession} onNew={createNewSession} />
	      <section className="flex min-w-0 flex-1 flex-col">
	        <header className="hermes-bubble-header relative flex items-center justify-between gap-3 border-b border-border px-4 py-3 sm:px-6"><div className="flex min-w-0 items-center gap-3"><div className="hermes-agent-mark flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl text-slate-100"><Sparkles className="h-4 w-4" /></div><div className="min-w-0"><button className="flex items-center gap-2 text-sm font-semibold tracking-tight text-midground hover:text-foreground" onClick={() => setModelPickerOpen(true)}><span>Ethos workspace</span><ChevronDown className="h-3.5 w-3.5 text-text-tertiary" /></button><div className="mt-1 flex min-w-0 items-center gap-2 text-[0.68rem] text-text-tertiary"><span className={cn("inline-block h-1.5 w-1.5 shrink-0 rounded-full", connection === "ready" ? "bg-emerald-300 shadow-[0_0_10px_rgba(110,231,183,0.8)]" : connection === "error" ? "bg-red-300" : "animate-pulse bg-amber-300")} /><span className="truncate">{sessionMeta}</span></div></div></div><div className="flex items-center gap-1">{preview && <Button ghost size="sm" className="h-8 gap-1.5 px-2" onClick={() => setPreviewOpen((value) => !value)} aria-label="Toggle live preview"><Monitor className="h-3.5 w-3.5" /><span className="hidden sm:inline">Preview</span></Button>}{turnRunning && <Button ghost size="sm" className="h-8 gap-1.5 px-2 text-red-300 hover:bg-red-300/10" onClick={() => void stopTurn()} aria-label="Stop task"><CircleStop className="h-3.5 w-3.5" /><span className="hidden sm:inline">Stop</span></Button>}<Button ghost size="icon" className="h-8 w-8" onClick={() => setSearchOpen((value) => !value)} aria-label="Search messages"><Search className="h-4 w-4" /></Button><Button ghost size="icon" className="h-8 w-8" onClick={() => setDetailsOpen((value) => !value)} aria-label="Toggle task details"><PanelRight className="h-4 w-4" /></Button><Button ghost size="icon" className="h-8 w-8" onClick={() => setActionsOpen((value) => !value)} aria-label="More actions"><MoreHorizontal className="h-4 w-4" /></Button></div>{searchOpen && <div className="absolute inset-x-4 top-full z-40 mt-2 flex items-center gap-2 rounded-xl border border-border bg-card p-2 shadow-xl sm:inset-x-auto sm:right-6 sm:w-80"><Search className="ms-2 h-4 w-4 text-text-tertiary" /><input autoFocus value={searchQuery} onChange={(event) => setSearchQuery(event.target.value)} onKeyDown={(event) => { if (event.key === "Escape") { setSearchQuery(""); setSearchOpen(false); } }} placeholder="Search this conversation…" className="min-w-0 flex-1 bg-transparent px-2 py-1.5 text-sm text-midground outline-none" /><span className="text-[0.65rem] text-text-tertiary">{searchQuery ? `${visibleMessages.length} found` : ""}</span></div>}{actionsOpen && <div className="absolute right-4 top-full z-40 mt-2 w-52 rounded-xl border border-border bg-card p-1 shadow-xl"><button type="button" className="w-full rounded-lg px-3 py-2 text-start text-xs text-midground hover:bg-accent disabled:opacity-50" onClick={copyConversation} disabled={messages.length === 0}>Copy conversation</button><button type="button" className="w-full rounded-lg px-3 py-2 text-start text-xs text-midground hover:bg-accent" onClick={() => { setSearchQuery(""); setSearchOpen(false); setActionsOpen(false); }}>Clear search</button><button type="button" className="w-full rounded-lg px-3 py-2 text-start text-xs text-midground hover:bg-accent" onClick={() => { setActionsOpen(false); window.location.assign("/files"); }}>فتح مدير الملفات</button><button type="button" className="w-full rounded-lg px-3 py-2 text-start text-xs text-red-300 hover:bg-red-300/[0.08]" onClick={createNewSession}>New conversation</button></div>}</header>
        {error && <div className="hermes-error-banner border-b border-red-300/20 bg-red-300/[0.06] px-4 py-2 text-xs text-red-100"><div className="flex items-start justify-between gap-3"><div className="flex min-w-0 items-start gap-2"><span className="hermes-state-glyph is-error mt-0.5">!</span><span>{error.message}</span></div><button type="button" className="shrink-0 text-red-200 underline-offset-2 hover:underline" onClick={() => setError(null)}>إخفاء</button></div>{error.technical && <details className="mt-1 ps-7"><summary className="cursor-pointer text-[0.68rem] text-red-200/80">عرض التفاصيل التقنية</summary><pre className="mt-2 max-h-24 overflow-auto whitespace-pre-wrap rounded bg-black/20 p-2 text-[0.68rem] text-red-100/80">{error.technical}</pre></details>}</div>}
	        <div className="hermes-bubble-transcript min-h-0 flex-1 overflow-y-auto px-4 py-6 sm:px-8 lg:px-12"><div className="mx-auto flex max-w-4xl flex-col gap-6">{messages.length === 0 && <div className="hermes-bubble-welcome mx-auto mt-10 w-full max-w-2xl"><div className="flex flex-col items-center text-center"><div className="hermes-welcome-orb mb-5 flex h-16 w-16 items-center justify-center rounded-3xl text-slate-100"><Sparkles className="h-7 w-7" /></div><p className="mb-2 text-[0.68rem] font-semibold uppercase tracking-[0.22em] text-blue-200/80">Your Ethos workspace</p><h1 className="text-3xl font-semibold tracking-tight text-midground sm:text-4xl">What are we building today?</h1><p className="mt-3 max-w-lg text-sm leading-7 text-text-secondary">Ethos AI understands tasks, analyzes information, plans, and takes appropriate actions independently. You will see every important step as it happens.</p></div><div className="mt-8 grid gap-2 sm:grid-cols-3"><button type="button" className="hermes-prompt-card" onClick={() => setDraft("Inspect this repository and summarize the architecture")}> <span className="text-lg">⌘</span><span>Understand a codebase</span></button><button type="button" className="hermes-prompt-card" onClick={() => setDraft("Help me plan and implement a feature")}> <span className="text-lg">✦</span><span>Plan a feature</span></button><button type="button" className="hermes-prompt-card" onClick={() => setDraft("Analyze the files in my workspace")}> <span className="text-lg">↗</span><span>Analyze files</span></button></div></div>}{messages.length > 0 && <div className="flex items-center justify-center gap-2 text-[0.68rem] uppercase tracking-[0.16em] text-text-tertiary"><Clock3 className="h-3 w-3" /> {searchQuery ? `${visibleMessages.length} matching messages` : "Current session"}</div>}{visibleMessages.length === 0 && searchQuery && <p className="py-12 text-center text-sm text-text-tertiary">No messages match “{searchQuery}”.</p>}{visibleMessages.map((message) => <Bubble key={message.id} message={message} onCopy={(content) => void copyText(content)} onRetry={retryLastRequest} />)}<div ref={bottomRef} /></div></div>
        {toast && <div className="pointer-events-none fixed bottom-24 start-1/2 z-50 -translate-x-1/2 rounded-full border border-emerald-300/25 bg-slate-950/90 px-4 py-2 text-xs text-emerald-100 shadow-xl">{toast}</div>}
        {(approval || blockingPrompt) && <div className="hermes-action-dock border-t border-amber-300/20 bg-amber-300/[0.06] p-3 sm:p-5"><div className="hermes-action-card mx-auto max-w-4xl rounded-xl border border-amber-300/20 bg-black/20 p-4"><div className="flex items-start gap-3"><div className="hermes-state-glyph is-waiting mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-amber-300/15 text-amber-200"><Sparkles className="h-4 w-4" /></div><div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><p className="text-sm font-medium text-amber-100">{approval ? "Approval required" : blockingPrompt?.kind === "sudo" ? "Authentication required" : blockingPrompt?.kind === "secret" ? "Secret required" : "Hermes needs your answer"}</p><span className="hermes-state-badge is-waiting">Waiting for you</span></div><p className="mt-1 text-xs leading-5 text-text-secondary">{approval?.description || blockingPrompt?.question}</p>{approval?.command && <pre className="mt-3 max-h-24 overflow-auto rounded-lg bg-black/20 p-2 text-[0.7rem] text-text-secondary">{approval.command}</pre>}{approval ? <div className="mt-4 flex flex-wrap gap-2">{approval.choices.map((choice) => <Button key={choice} size="sm" ghost={choice === "deny"} className={choice === "deny" ? "text-red-200" : ""} onClick={() => void respondToApproval(choice)}>{choice === "once" ? "Allow once" : choice === "session" ? "Allow for session" : choice === "always" ? "Always allow" : "Deny"}</Button>)}</div> : <div className="mt-4 flex gap-2"><input autoFocus type={blockingPrompt?.kind === "sudo" || blockingPrompt?.kind === "secret" ? "password" : "text"} value={promptAnswer} onChange={(event) => setPromptAnswer(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") void respondToPrompt(); }} placeholder="Enter your response…" className="min-w-0 flex-1 rounded-lg border border-border bg-background/60 px-3 py-2 text-sm text-midground outline-none focus:border-amber-200/50" /><Button size="sm" disabled={!promptAnswer.trim()} onClick={() => void respondToPrompt()}>Continue</Button></div>}</div></div></div></div>}
        {chatSetup && <div className="hermes-chat-setup border-t border-blue-300/20 bg-blue-300/[0.04] p-3 sm:p-5"><div className="mx-auto max-w-4xl rounded-2xl border border-blue-300/20 bg-card/70 p-4 shadow-lg"><div className="flex items-start justify-between gap-3"><div><p className="text-[0.68rem] font-semibold uppercase tracking-[0.16em] text-blue-200/80">Conversation setup</p><h2 className="mt-1 text-sm font-semibold text-midground">{chatSetup.kind === "integration" ? "Connect an integration" : "Create a scheduled task"}</h2><p className="mt-1 text-xs leading-5 text-text-secondary">Ethos will turn these details into a request you can review before sending.</p></div><button type="button" className="rounded-lg p-1.5 text-text-tertiary hover:bg-accent hover:text-midground" onClick={() => setChatSetup(null)} aria-label="Close setup"><X className="h-4 w-4" /></button></div>{chatSetup.kind === "integration" ? (chatSetup.service.toLowerCase() === "telegram" ? <div className="mt-4 space-y-3"><label className="block text-xs text-text-secondary">Telegram bot token<div className="mt-1.5 flex gap-2"><input type="text" autoComplete="off" spellCheck={false} value={chatSetup.botToken || ""} onPaste={() => setError(null)} onChange={(event) => setChatSetup((current) => current && { ...current, botToken: event.target.value })} placeholder="توكن البوت من @BotFather" className="min-w-0 flex-1 rounded-xl border border-border bg-background/60 px-3 py-2.5 text-sm text-midground outline-none focus:border-blue-300/50" /><button type="button" onClick={() => void pasteIntoChatSetup("botToken")} className="inline-flex shrink-0 items-center gap-1 rounded-xl border border-border px-3 text-xs text-text-secondary hover:bg-accent" title="لصق التوكن من الحافظة"><ClipboardPaste className="h-3.5 w-3.5" />لصق</button></div></label><label className="block text-xs text-text-secondary">Telegram user ID<div className="mt-1.5 flex gap-2"><input type="text" inputMode="numeric" autoComplete="off" spellCheck={false} value={chatSetup.telegramUserId || ""} onPaste={() => setError(null)} onChange={(event) => setChatSetup((current) => current && { ...current, telegramUserId: event.target.value })} placeholder="مثال: 123456789" className="min-w-0 flex-1 rounded-xl border border-border bg-background/60 px-3 py-2.5 text-sm text-midground outline-none focus:border-blue-300/50" /><button type="button" onClick={() => void pasteIntoChatSetup("telegramUserId")} className="inline-flex shrink-0 items-center gap-1 rounded-xl border border-border px-3 text-xs text-text-secondary hover:bg-accent" title="لصق المعرف من الحافظة"><ClipboardPaste className="h-3.5 w-3.5" />لصق</button></div></label><p className="text-[0.68rem] leading-5 text-text-tertiary">سيُحفظ التوكن في إعدادات Hermes ولا يظهر في نص المحادثة. يمكنك إدخال عدة معرفات مفصولة بفواصل.</p></div> : <label className="mt-4 block text-xs text-text-secondary">Service<input value={chatSetup.service} onChange={(event) => setChatSetup((current) => current && { ...current, service: event.target.value })} placeholder="Telegram, Slack, Discord…" className="mt-1.5 w-full rounded-xl border border-border bg-background/60 px-3 py-2.5 text-sm text-midground outline-none focus:border-blue-300/50" /></label>) : <div className="mt-4 grid gap-3 sm:grid-cols-2"><label className="block text-xs text-text-secondary">What should Ethos do?<input value={chatSetup.task} onChange={(event) => setChatSetup((current) => current && { ...current, task: event.target.value })} placeholder="send me a daily summary" className="mt-1.5 w-full rounded-xl border border-border bg-background/60 px-3 py-2.5 text-sm text-midground outline-none focus:border-blue-300/50" /></label><label className="block text-xs text-text-secondary">When should it run?<input value={chatSetup.timing} onChange={(event) => setChatSetup((current) => current && { ...current, timing: event.target.value })} placeholder="every day at 9:00 AM" className="mt-1.5 w-full rounded-xl border border-border bg-background/60 px-3 py-2.5 text-sm text-midground outline-none focus:border-blue-300/50" /></label></div>}<div className="mt-4 flex flex-wrap justify-end gap-2"><Button type="button" ghost onClick={() => setChatSetup(null)}>Cancel</Button><Button type="button" onClick={applyChatSetup}>Add to message</Button></div></div></div>}
        <div className="hermes-bubble-composer border-t border-border p-3 sm:p-5">
          <div className={cn("hermes-composer-frame mx-auto max-w-4xl rounded-2xl border border-border p-2 shadow-lg", (composerFocused || draft.trim()) && "is-active")}>
            <textarea
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  void sendMessage();
                }
              }}
              onFocus={() => setComposerFocused(true)}
              onBlur={() => setComposerFocused(false)}
              placeholder={connection === "ready" ? "Ask Ethos to do something…" : "Connecting…"}
              disabled={!sessionId || connection !== "ready"}
              rows={2}
              className="w-full resize-none bg-transparent px-3 py-2 text-sm leading-6 text-midground outline-none placeholder:text-text-tertiary disabled:cursor-not-allowed disabled:opacity-60"
            />
            <div className="hermes-chat-shortcuts flex flex-wrap items-center gap-1.5 px-1 pb-1 pt-1">
              <button type="button" className="hermes-chat-shortcut" onClick={() => setChatSetup({ kind: "integration", service: "Telegram", task: "", timing: "" })}>Connect Telegram</button>
              <button type="button" className="hermes-chat-shortcut" onClick={() => setChatSetup({ kind: "schedule", service: "", task: "", timing: "" })}>Schedule a task</button>
              <button type="button" className="hermes-chat-shortcut" onClick={() => setChatSetup({ kind: "integration", service: "", task: "", timing: "" })}>Connect a service</button>
            </div>
            <div className="flex items-center justify-between px-1 pt-1">
              <div className="flex items-center gap-1">
                <input
                  ref={fileInputRef}
                  type="file"
                  className="hidden"
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (file) void attachFile(file);
                    event.currentTarget.value = "";
                  }}
                />
                <Button
                  ghost
                  size="icon"
                  className="h-8 w-8"
                  aria-label="Attach file"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={!sessionId || connection !== "ready"}
                >
                  <Paperclip className="h-4 w-4" />
                </Button>
                <span className="hidden text-[0.68rem] text-text-tertiary sm:inline">Enter to send · Shift+Enter for newline</span>
              </div>
              <Button
                size="icon"
                className="h-8 w-8 rounded-xl"
                disabled={!canSend}
                onClick={() => void sendMessage()}
                aria-label="Send message"
              >
                <ArrowUp className="h-4 w-4" />
              </Button>
            </div>
          </div>
          <p className="mt-2 text-center text-[0.65rem] text-text-tertiary">Ethos can make mistakes. Review important actions before approving important actions.</p>
        </div>
      </section>
      {preview && previewOpen && <PreviewPanel preview={preview} width={previewWidth} onWidthChange={setPreviewWidth} onClose={() => setPreviewOpen(false)} />}
      {detailsOpen && <DetailPanel messages={messages} model={model} cwd={cwd} statusText={statusText} onClose={() => setDetailsOpen(false)} />}
      {modelPickerOpen && activeGateway && <ModelPickerDialog gw={activeGateway} sessionId={sessionId ?? undefined} onSubmit={(command) => { void activeGateway.request("slash.exec", { session_id: sessionId, command: command.replace(/^\/+/, "") }); setModelPickerOpen(false); }} onClose={() => setModelPickerOpen(false)} />}
    </div>
  );
}
