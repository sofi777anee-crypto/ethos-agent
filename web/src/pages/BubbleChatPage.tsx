import { type ElementType, type ReactNode, useCallback, useContext, useEffect, useMemo, useReducer, useRef, useState } from "react";
import type { Terminal as XtermTerminal } from "@xterm/xterm";
import {
  ArrowUp,
  Bot,
  Check,
  Clock3,
  ChevronDown,
  Copy,
  Download,
  Eye,
  FileText,
  Github,
  Globe,
  FolderOpen,
  GripVertical,
  Loader2,
  Maximize2,
  MessageCircle,
  MoreHorizontal,
  Mic,
  MousePointer2,
  Monitor,
  RefreshCw,
  RotateCw,
  Share2,
  Paperclip,
  PanelRight,
  Plus,
  Pause,
  Sparkles,
  Terminal,
  Minimize2,
  User,
  X,
} from "lucide-react";
import { Button } from "@nous-research/ui/ui/components/button";
import { useSearchParams } from "react-router";
import { cn } from "@/lib/utils";
import { GatewayClient, type GatewayEvent } from "@/lib/gatewayClient";
import { api, authedFetch, buildWsUrl, fetchJSON, type SessionInfo } from "@/lib/api";
import { copyTextToClipboard } from "@/lib/clipboard";
import { friendlyError, isTechnicalProviderError, type UserFacingError } from "@/lib/user-facing-errors";
import { safeMarkdownUrl } from "@/lib/security";
import { websiteProjectsApi, type WebsiteProject } from "@/lib/website-projects";
import { apkProjectsApi, type ApkProject } from "@/lib/apk-projects";
import { agentProjectsApi, type AgentAttachmentInput, type AgentCollaborator, type AgentProject, type AgentRunHistory, type AgentRunResult, useAgentPreviewTicket } from "@/lib/agent-projects";
import { buildOpenMontageVideoInstruction, checkVideoPreflight, classifyTaskIntent, executionModeForTurn, intentAllowsExecution, validateVideoGenerationResult, videoExecutionPreflightBlocker, videoToolIsAvailable, type TaskIntent, type VideoPreflight, type VideoGenerationProof } from "@/lib/task-intent";
import { AGENT_MODE_PROFILES, agentModeFromReasoningEffort, resolveAgentMode, videoExecutionBlocker, videoExecutionIsRestricted, type AgentMode } from "@/lib/agent-modes";
import { WebsiteProjectResultCard, type WebsiteProjectAction } from "@/components/WebsiteProjectResultCard";
import { ApkProjectResultCard } from "@/components/ApkProjectResultCard";
import { AgentModePicker } from "@/components/AgentModePicker";
import { FlexBetaDialog } from "@/components/FlexBetaDialog";
import { useTheme } from "@/themes";
import { ProfileContext } from "@/contexts/profile-context";
import { agentLifecycleReducer, initialAgentLifecycle, isAgentTaskActive, type AgentConnectionState, type AgentTaskStatus } from "@/lib/agent-lifecycle";
import { disconnectGitHub, getGitHubConnectionStatus, getGitHubRepositories, startGitHubOAuth, type GitHubRepository } from "@/lib/github-connections";

type ToolActivity = {
  id: string;
  name: string;
  description?: string;
  preview?: string;
  result?: string;
  diff?: string;
  startedAt: number;
  durationMs?: number;
  status: "running" | "complete" | "failed";
};
type PendingToolStart = {
  id: string;
  name: string;
  description: string;
  context: string;
  kind: PreviewState["kind"];
  url?: string;
  filePath?: string;
};

type Message = {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  time: string;
  tools?: ToolActivity[];
  plan?: string;
  status?: "streaming" | "complete" | "error";
  progress?: Array<{ text: string; at: number }>;
};

type SessionCreateResponse = {
  session_id?: string;
  messages?: Array<{ role?: string; text?: unknown; content?: unknown; id?: string | number; tools?: unknown[]; tool_calls?: unknown[] }>;
  info?: { cwd?: string; reasoning_effort?: string };
};

type EventPayload = Record<string, unknown>;
type TaskStatus = AgentTaskStatus;

type ApprovalRequest = {
  requestId: string;
  description: string;
  command?: string;
  tool?: string;
  risk?: "low" | "medium" | "high" | "critical";
  scope?: string;
  resources?: string[];
  choices: string[];
};

type BlockingPrompt = {
  kind: "clarify" | "sudo" | "secret";
  requestId: string;
  question: string;
  choices?: string[];
};

function arabicBlockingQuestion(prompt: BlockingPrompt): string {
  if (prompt.kind === "clarify") return `ما الذي تريد من Ethos أن يفعله تحديدًا؟\n\nتفاصيل الوكيل: ${prompt.question}`;
  if (prompt.kind === "sudo") return `هل تريد منح Ethos الصلاحية الإدارية المطلوبة لإكمال المهمة؟\n\nالتفاصيل: ${prompt.question}`;
  return `يرجى إدخال المعلومة السرية المطلوبة حتى يتمكن Ethos من المتابعة.\n\nالتفاصيل: ${prompt.question}`;
}

function approvalRiskLabel(risk: ApprovalRequest["risk"]): string {
  if (risk === "critical") return "خطورة حرجة";
  if (risk === "high") return "خطورة مرتفعة";
  if (risk === "medium") return "خطورة متوسطة";
  return "طلب يحتاج مراجعة";
}

function approvalChoiceLabel(choice: string): string {
  if (choice === "once") return "موافقة مرة واحدة";
  if (choice === "session") return "السماح لهذه الجلسة";
  if (choice === "always") return "السماح دائمًا لهذا النوع";
  if (choice === "deny") return "رفض الطلب";
  return choice;
}

function approvalChoiceHint(choice: string): string {
  if (choice === "once") return "ينفّذ هذه العملية فقط.";
  if (choice === "session") return "يسمح بالعمليات المطابقة حتى نهاية الجلسة.";
  if (choice === "always") return "يحفظ قاعدة سماح مستقبلية لهذا النوع من العمليات.";
  if (choice === "deny") return "لا ينفّذ العملية ويعيد القرار إلى الوكيل.";
  return "";
}

function taskStatusFromEvent(payload: EventPayload): TaskStatus | null {
  const value = textOf(payload.task_state || payload.status || payload.kind || payload.text).toLowerCase();
  if (/timeout|timed out|deadline|مهلة|انتهت المهلة/.test(value)) return "timeout";
  if (/paused|pause|مؤقت|إيقاف مؤقت/.test(value)) return "paused";
  if (/stopped|stop|cancelled|canceled|interrupted|إيقاف|متوقف|ملغى|مقاطع/.test(value)) return "stopped";
  if (/failed|error|failure|فشل|خطأ/.test(value)) return "failed";
  if (/completed|complete|success|نجح|اكتمل|مكتمل/.test(value)) return "completed";
  if (/running|working|starting|started|queued|جار|يعمل|يبدأ/.test(value)) return "running";
  return null;
}

function taskStatusLabel(status: TaskStatus): string {
  if (status === "running") return "جارٍ التنفيذ";
  if (status === "stopping") return "جارٍ إيقاف المهمة…";
  if (status === "paused") return "المهمة متوقفة مؤقتًا";
  if (status === "timeout") return "انتهت المهلة وتم إيقاف المهمة";
  if (status === "stopped") return "تم إيقاف المهمة";
  if (status === "failed") return "فشلت المهمة";
  if (status === "completed") return "اكتملت المهمة";
  return "جاهز";
}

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
  liveFrame?: string;
  streamState?: "live" | "unavailable" | "stopped";
  browserMetadata?: { url?: string; title?: string; event?: string; timestamp?: number };
  browserAction?: string;
  filePath?: string;
};

type BrowserTab = { id: string; title: string; url: string };

type SpeechRecognitionLike = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  start: () => void;
  stop: () => void;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onend: (() => void) | null;
  onerror: (() => void) | null;
};

type UploadedAttachment = {
  name: string;
  path: string;
  size: number;
};

type TaskCheckpoint = {
  text: string;
  startedAt: number;
  updatedAt: number;
  autoRepair: boolean;
  retryCount: number;
  status: "running" | "failed" | "paused";
  lastStep?: string;
  lastError?: string;
  videoPipeline?: string;
  videoStage?: string;
  videoPreflightStatus?: string;
  videoArtifacts?: string[];
  videoQaStatus?: "pending" | "passed" | "blocked";
};

const PREVIEW_LINE_LIMIT = 120;

const HOME_SUGGESTIONS = [
  { title: "Create concept arts for unique worlds", draft: "Create concept art for a unique world" },
  { title: "Redesign rooms from existing photos", draft: "Redesign rooms from existing photos" },
  { title: "Build apps from simple dream concepts", draft: "Build an app from a simple dream concept" },
  { title: "Learn a new skill with a personalized plan", draft: "Create a personalized learning plan for a new skill" },
  { title: "Restore old damaged photos", draft: "Restore and enhance an old damaged photo" },
  { title: "Animate original ideas and logos", draft: "Animate an original idea or logo" },
] as const;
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
  if (/^\s*(?:https?:\/\/|\/home\/|\.\.?\/(?:\/|$))/.test(trimmed)) return `\x1b[92m${line}${ANSI_RESET}`;
  if (/[{}()[\];=]|=>|\b(?:const|let|var|function|return|import|from|class|if|else|for|while|async|await|def|print|true|false|null|None|undefined|interface|type)\b/.test(line)) {
    return line.replace(/(\/\/.*|#.*|\/\*(?:.|\n)*?\*\/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\b(?:const|let|var|function|return|import|from|class|if|else|for|while|async|await|def|print|true|false|null|None|undefined|interface|type)\b|\b\d+(?:\.\d+)?\b)/g, (token) => {
      if (/^(\/\/|#|\/\*)/.test(token)) return `\x1b[90m${token}${ANSI_RESET}`;
      if (/^["'`]/.test(token)) return `\x1b[92m${token}${ANSI_RESET}`;
      if (/^\d/.test(token)) return `\x1b[93m${token}${ANSI_RESET}`;
      return `\x1b[95m${token}${ANSI_RESET}`;
    });
  }
  return line;
}

function colorizePreviewOutput(lines: string[]): string {
  return lines.map(colorizePreviewLine).join("\r\n");
}

function fileLineTokens(line: string): Array<{ token: string; className: string }> {
  return line.split(/("(?:\\.|[^"\\])*")+|\b\d+(?:\.\d+)?\b|\b(?:true|false|null|undefined)\b/g).filter(Boolean).map((token) => {
    if (/^"/.test(token)) return { token, className: "is-string" };
    if (/^\d/.test(token)) return { token, className: "is-number" };
    if (/^(?:true|false|null|undefined)$/.test(token)) return { token, className: "is-boolean" };
    if (/^[{}[\],:]/.test(token.trim())) return { token, className: "is-punctuation" };
    return { token, className: "is-keyword" };
  });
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

const AGENT_MODE_PREFERENCE_KEY = "hermes.bubbles.agent-mode";
const sessionModeKey = (id: string) => `hermes.bubbles.agent-mode.${id}`;
const sessionFlexKey = (id: string) => `hermes.bubbles.flex-active.${id}`;
const sessionFlexBaseKey = (id: string) => `hermes.bubbles.flex-base.${id}`;

function readAgentModeValue(key: string): AgentMode | null {
  try {
    const value = window.localStorage.getItem(key);
    return value === "lite" || value === "standard" || value === "max" ? value : null;
  } catch { return null; }
}

function readSessionFlexActive(id: string): boolean {
  try { return window.localStorage.getItem(sessionFlexKey(id)) === "1"; } catch { return false; }
}

function readFlexBaseRuntime(id: string): { model: string; provider: string } | null {
  try {
    const value = JSON.parse(window.localStorage.getItem(sessionFlexBaseKey(id)) || "null") as unknown;
    if (!value || typeof value !== "object") return null;
    const record = value as { model?: unknown; provider?: unknown };
    return typeof record.model === "string" && typeof record.provider === "string"
      ? { model: record.model, provider: record.provider }
      : null;
  } catch { return null; }
}

function textOf(value: unknown): string {
  if (typeof value === "string") return value;
  if (value == null) return "";
  try { return JSON.stringify(value, null, 2); } catch { return String(value); }
}

function sessionMessageText(item: { text?: unknown; content?: unknown }): string {
  const value = item.text ?? item.content;
  if (typeof value === "string") return value;
  if (Array.isArray(value)) {
    return value.map((part) => {
      if (typeof part === "string") return part;
      if (part && typeof part === "object") {
        const block = part as { text?: unknown; content?: unknown };
        return textOf(block.text ?? block.content ?? part);
      }
      return textOf(part);
    }).filter(Boolean).join("\n");
  }
  if (value && typeof value === "object") {
    const block = value as { text?: unknown; content?: unknown };
    if (block.text !== undefined || block.content !== undefined) {
      return textOf(block.text ?? block.content);
    }
  }
  return textOf(value);
}

function sessionMessageTools(item: { tools?: unknown[]; tool_calls?: unknown[] }): ToolActivity[] {
  const rawTools = item.tools ?? item.tool_calls ?? [];
  if (!Array.isArray(rawTools)) return [];
  return rawTools.map((raw, index) => {
    const value = raw && typeof raw === "object" ? raw as Record<string, unknown> : {};
    const fn = value.function && typeof value.function === "object" ? value.function as Record<string, unknown> : {};
    const name = textOf(value.name ?? fn.name) || "Tool";
    const description = textOf(value.description ?? value.label ?? value.title);
    const preview = textOf(value.preview ?? value.context ?? value.args_text ?? fn.arguments);
    const result = textOf(value.result ?? value.result_text ?? value.output ?? value.summary);
    const status = /fail|error/i.test(textOf(value.status ?? value.error)) ? "failed" : "complete";
    return { id: textOf(value.id ?? value.tool_id) || `history-tool-${index}`, name, description, preview, result, startedAt: Date.now(), status };
  });
}

function recoveryHint(error: string): string {
  const normalized = error.toLowerCase();
  if (normalized.includes("timeout") || normalized.includes("timed out")) return "The previous attempt timed out. Reduce scope, continue from the last verified step, and avoid repeating completed work.";
  if (normalized.includes("permission") || normalized.includes("denied") || normalized.includes("forbidden")) return "The previous attempt hit a permission problem. Re-check permissions and ask for approval instead of repeating the blocked action.";
  if (normalized.includes("schema") || normalized.includes("invalid_request")) return "The previous request had an incompatible schema. Use the simplest compatible tool call and validate arguments before retrying.";
  if (normalized.includes("test") || normalized.includes("check") || normalized.includes("build")) return "A verification step failed. Inspect the exact failure, make the smallest corrective change, and rerun only the relevant check.";
  return "The previous attempt failed. Inspect its last result, preserve completed work, choose a different safe approach, and verify before reporting completion.";
}

function downloadablePaths(content: string): string[] {
  const extensions = "zip|tar|gz|tgz|pdf|docx?|xlsx?|pptx?|csv|json|md|txt|png|jpe?g|webp|mp3|mp4";
  const absolute = content.match(new RegExp(`(?:\\/[A-Za-z0-9._~:@%+\\-]+)+(?:\\.(?:${extensions}))(?:\\b|$)`, "gi")) ?? [];
  const relativeArtifact = content.match(new RegExp(`(?:workspace|workspaces|output|outputs|artifacts|downloads|generated)[\\/][A-Za-z0-9._~:@%+\\-/]+\\.(?:${extensions})(?:\\b|$)`, "gi")) ?? [];
  const named = content.match(new RegExp(`(?<![\\w/-])[A-Za-z0-9][A-Za-z0-9._-]*\\.(?:${extensions})(?:\\b|$)`, "gi")) ?? [];
  const qualified = [...absolute, ...relativeArtifact];
  const qualifiedNames = new Set(qualified.map((path) => path.split(/[\\/]/).pop()?.toLowerCase()).filter(Boolean));
  const aliases = named.filter((path) => !qualifiedNames.has(path.toLowerCase()));
  return [...new Set([...qualified, ...aliases])];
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
  const endpoint = preview ? "/api/files/preview" : "/api/files/download";
  const response = await authedFetch(`${endpoint}?path=${encodeURIComponent(filePath)}`);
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
    void authedFetch(`/api/files/preview?path=${encodeURIComponent(filePath)}`, { method: "HEAD" }).then((response) => {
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

function formatDuration(durationMs?: number, startedAt?: number): string {
  const elapsed = durationMs ?? (startedAt ? Math.max(0, Date.now() - startedAt) : undefined);
  if (elapsed == null) return "جارٍ الآن";
  if (elapsed < 1000) return `${elapsed}ms`;
  return `${(elapsed / 1000).toFixed(elapsed >= 10000 ? 0 : 1)}s`;
}

function toolGlyph(tool: ToolActivity): string {
  const source = `${tool.name} ${tool.preview ?? ""}`;
  if (/browser|navigate|web|search/i.test(source)) return "⌕";
  if (/read|file|cat|grep|rg|find/i.test(source)) return "▤";
  if (/edit|write|patch|create|modify/i.test(source)) return "✎";
  if (/git|commit|branch|diff|status/i.test(source)) return "↔";
  if (/todo|plan|task/i.test(source)) return "☷";
  return ">_";
}

function liveToolText(tool: ToolActivity): string {
  // Keep the sentence Arabic, but preserve the live technical nouns exactly as
  // received: filenames, URLs, commands, and tool names are never translated.
  const source = [tool.name, tool.description, tool.preview, tool.result]
    .map((value) => (value ?? "").replace(/\s+/g, " ").trim())
    .filter(Boolean).join(" ");
  const paths = [...new Set((source.match(/(?:\/home\/ubuntu\/)?(?:workspace|src|web|docs|taskflow)\/[A-Za-z0-9._/-]+/gi) ?? []))];
  const url = source.match(/https?:\/\/[^\s"'}]+/i)?.[0];
  const command = source.match(/(?:npm|pnpm|yarn|python|node|uv|git|curl)\s+[A-Za-z0-9_./:@=-]+(?:\s+[A-Za-z0-9_./:@=-]+)*/i)?.[0];
  const technical = paths[0] || url || command;
  const name = tool.name.trim();
  const arabic = [tool.description, tool.preview]
    .find((value) => /[\u0600-\u06ff]/.test(value ?? ""))
    ?.replace(/\s+/g, " ").trim();
  // Preserve the model/gateway sentence verbatim. The technical token is
  // rendered separately by the timeline to avoid bidi corruption.
  if (arabic) {
    return arabic;
  }
  const live = [tool.description, tool.preview, tool.result]
    .map((value) => (value ?? "").replace(/\s+/g, " ").trim())
    .find(Boolean);
  if (live) return live.length > 180 ? `${live.slice(0, 177)}…` : live;
  return technical ? `\`${technical}\`` : name;
}

function arabicToolDescription(tool: ToolActivity): string {
  return liveToolText(tool);
}
function toolTechnicalToken(tool: ToolActivity): string {
  const source = [tool.name, tool.description, tool.preview, tool.result].filter(Boolean).join(" ");
  return source.match(/(?:\/home\/ubuntu\/)?(?:workspace|src|web|docs|taskflow)\/[A-Za-z0-9._/-]+/i)?.[0]
    || source.match(/https?:\/\/[^\s"'}]+/i)?.[0]
    || source.match(/(?:npm|pnpm|yarn|python|node|uv|git|curl)\s+[A-Za-z0-9_./:@=-]+(?:\s+[A-Za-z0-9_./:@=-]+)*/i)?.[0]
    || "";
}

function toolResultSummary(result?: string): string {
  const value = (result ?? "").replace(/\s+/g, " ").trim();
  if (!value) return "";
  try {
    const parsed = JSON.parse(value) as Record<string, unknown>;
    if (typeof parsed.total_count === "number") return `تم العثور على ${parsed.total_count} نتيجة`;
    if (Array.isArray(parsed.files)) return `تم العثور على ${parsed.files.length} ملفًا`;
    if (typeof parsed.count === "number") return `تمت معالجة ${parsed.count} عنصر`;
    if (typeof parsed.summary === "string") return parsed.summary;
    if (typeof parsed.message === "string") return parsed.message;
    if (parsed.success === true) return "اكتمل التنفيذ بنجاح";
    if (typeof parsed.error === "string") return `خطأ: ${parsed.error}`;
  } catch {
    // Plain-text tool results are summarized below.
  }
  return value.length > 220 ? `${value.slice(0, 217)}…` : value;
}

function inlineMarkdown(value: string): ReactNode[] {
  const token = /(`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|\*[^*]+\*|_[^_]+_|\[[^\]]+\]\([^\s)]+\))/g;
  const parts = value.split(token);
  return parts.filter(Boolean).map((part, index) => {
    if (part.startsWith("[") && part.endsWith(")")) {
      const match = part.match(/^\[([^\]]+)\]\(([^\s)]+)\)$/);
      const href = match ? safeMarkdownUrl(match[2]) : null;
      if (match && href) return <a key={index} href={href} target={href.startsWith("http") ? "_blank" : undefined} rel={href.startsWith("http") ? "noreferrer" : undefined} className="text-blue-300 underline decoration-blue-300/40 underline-offset-2 hover:text-blue-200">{match[1]}</a>;
    }
    if (part.startsWith("`") && part.endsWith("`")) return <code key={index} className="rounded bg-black/25 px-1.5 py-0.5 font-mono text-[0.82em] text-cyan-200">{part.slice(1, -1)}</code>;
    if ((part.startsWith("**") && part.endsWith("**")) || (part.startsWith("__") && part.endsWith("__"))) return <strong key={index} className="font-semibold text-midground">{part.slice(2, -2)}</strong>;
    if ((part.startsWith("*") && part.endsWith("*")) || (part.startsWith("_") && part.endsWith("_"))) return <em key={index}>{part.slice(1, -1)}</em>;
    return <span key={index}>{part}</span>;
  });
}

function markdownTable(lines: string[], start: number): { node: ReactNode; next: number } | null {
  if (start + 1 >= lines.length || !lines[start].includes("|") || !/^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(lines[start + 1])) return null;
  const cells = (line: string) => line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
  const headers = cells(lines[start]);
  const rows: string[][] = [];
  let next = start + 2;
  while (next < lines.length && lines[next].includes("|") && lines[next].trim()) { rows.push(cells(lines[next])); next += 1; }
  return { next, node: <div className="my-3 overflow-x-auto rounded-xl border border-border"><table className="hermes-markdown-table w-full border-collapse text-start text-[0.84rem]"><thead><tr>{headers.map((header, index) => <th key={index} className="border-b border-border bg-white/[0.04] px-3 py-2 text-start font-semibold text-midground">{inlineMarkdown(header)}</th>)}</tr></thead><tbody>{rows.map((row, rowIndex) => <tr key={rowIndex} className="even:bg-white/[0.025]">{headers.map((_, cellIndex) => <td key={cellIndex} className="border-b border-border/60 px-3 py-2 align-top text-text-secondary">{inlineMarkdown(row[cellIndex] ?? "")}</td>)}</tr>)}</tbody></table></div> };
}

function AssistantContent({ content }: { content: string }) {
  const lines = content.replace(/\r\n?/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) { index += 1; continue; }
    const fence = line.match(/^\s*```\s*([\w+-]*)\s*$/);
    if (fence) {
      const code: string[] = []; index += 1;
      while (index < lines.length && !/^\s*```\s*$/.test(lines[index])) { code.push(lines[index]); index += 1; }
      if (index < lines.length) index += 1;
      blocks.push(<pre key={`code-${index}`} className="my-3 overflow-x-auto rounded-xl border border-slate-300/15 bg-black/30 p-3 text-[0.78rem] leading-6 text-slate-200"><code>{code.join("\n")}</code></pre>);
      continue;
    }
    const table = markdownTable(lines, index);
    if (table) { blocks.push(<div key={`table-${index}`}>{table.node}</div>); index = table.next; continue; }
    const heading = line.match(/^\s*(#{1,6})\s+(.+?)\s*#*\s*$/);
    if (heading) { const Tag = `h${heading[1].length}` as ElementType; blocks.push(<Tag key={`heading-${index}`} className={cn("hermes-markdown-heading", heading[1].length <= 2 ? "text-xl font-semibold" : "text-base font-semibold")}>{inlineMarkdown(heading[2])}</Tag>); index += 1; continue; }
    if (/^\s*(---+|\*\s*\*\s*\*|___+)\s*$/.test(line)) { blocks.push(<hr key={`hr-${index}`} className="my-4 border-border" />); index += 1; continue; }
    if (/^\s*>/.test(line)) { const quote: string[] = []; while (index < lines.length && /^\s*>/.test(lines[index])) { quote.push(lines[index].replace(/^\s*>\s?/, "")); index += 1; } blocks.push(<blockquote key={`quote-${index}`} className="my-3 border-s-2 border-blue-300/50 ps-3 text-text-secondary">{quote.map((part, quoteIndex) => <p key={quoteIndex}>{inlineMarkdown(part)}</p>)}</blockquote>); continue; }
    if (/^\s*([-*+] |\d+\. )/.test(line)) {
      const ordered = /^\s*\d+\. /.test(line); const items: string[] = [];
      while (index < lines.length && new RegExp(`^\\s*${ordered ? "\\d+\\. " : "[-*+] "}`).test(lines[index])) { items.push(lines[index].replace(/^\s*(?:[-*+] |\d+\. )/, "")); index += 1; }
      const List = ordered ? "ol" : "ul"; blocks.push(<List key={`list-${index}`} className={cn("my-2 space-y-1 ps-6 text-[0.95rem] leading-7", ordered ? "list-decimal" : "list-disc")}>{items.map((item, itemIndex) => <li key={itemIndex}>{inlineMarkdown(item)}</li>)}</List>); continue;
    }
    const paragraph: string[] = [line]; index += 1;
    while (index < lines.length && lines[index].trim() && !/^\s*(#{1,6})\s+|^\s*```|^\s*>|^\s*([-*+] |\d+\. )/.test(lines[index]) && !markdownTable(lines, index)) { paragraph.push(lines[index]); index += 1; }
    blocks.push(<p key={`paragraph-${index}`} className="my-2 whitespace-pre-wrap text-[0.95rem] leading-7">{inlineMarkdown(paragraph.join("\n"))}</p>);
  }
  return <div className="hermes-markdown-content space-y-1">{blocks}</div>;
}

function AgentRichOutput({ content }: { content: string }) {
  let parsed: unknown;
  try {
    parsed = JSON.parse(content);
  } catch {
    return <AssistantContent content={content} />;
  }
  return <pre className="agent-run-json">{JSON.stringify(parsed, null, 2)}</pre>;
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

function ToolActivityTimeline({ tools, onRetryFailed }: { tools: ToolActivity[]; onRetryFailed?: (tool: ToolActivity) => void }) {
  const completed = tools.filter((tool) => tool.status === "complete").length;
  const failed = tools.filter((tool) => tool.status === "failed").length;
  const active = tools.filter((tool) => tool.status === "running").length;
  return <div className="ethos-execution-timeline-wrap" dir="rtl" aria-label="خطوات تنفيذ الوكيل">
    <div className="ethos-timeline-overview"><strong>خط زمني للتنفيذ</strong><span>{completed}/{tools.length} مكتملة</span>{active > 0 && <span className="is-live">{active} قيد التنفيذ</span>}{failed > 0 && <span className="is-failed">{failed} فاشلة</span>}</div>
    <div className="ethos-execution-timeline">
    {tools.map((tool, index) => {
      const done = tool.status === "complete";
      const failed = tool.status === "failed";
      const technical = toolTechnicalToken(tool);
      const statusLabel = failed ? "فشلت الخطوة" : done ? "اكتملت" : "قيد التنفيذ";
      const StateIcon = failed ? X : done ? Check : Loader2;
      return <div key={tool.id} className={cn("ethos-timeline-step", done && "is-done", failed && "is-failed", !done && !failed && "is-active")}>
        <div className="ethos-timeline-rail" aria-hidden="true"><span className="ethos-timeline-node"><StateIcon className={cn("h-3.5 w-3.5", !done && !failed && "animate-spin")} /></span>{index < tools.length - 1 && <span className="ethos-timeline-connector" />}</div>
        <details className="ethos-timeline-card" open={!done && !failed}>
          <summary className="ethos-timeline-summary list-none [&::-webkit-details-marker]:hidden">
            <span className="ethos-timeline-index">{String(index + 1).padStart(2, "0")}</span>
            <span className="ethos-timeline-copy"><strong dir="rtl">{arabicToolDescription(tool)}</strong><em dir="ltr" className="ethos-timeline-english">{tool.name}</em>{technical && <code dir="ltr" className="ethos-timeline-technical">{technical}</code>}<small>{statusLabel} / {done ? "Completed" : failed ? "Failed" : "Running"} · {formatDuration(tool.durationMs, tool.startedAt)}</small></span>
            <span className="ethos-timeline-kind">{toolGlyph(tool)}</span>
            <ChevronDown className="ethos-timeline-chevron h-4 w-4" />
          </summary>
          <div className="ethos-timeline-details">
            <p dir="rtl">{arabicToolDescription(tool)}</p>
            {(done || failed) && tool.result && <><p className="mt-2 font-medium text-slate-700" dir="rtl">النتيجة المختصرة: {toolResultSummary(tool.result)}</p><details className="mt-2"><summary className="cursor-pointer text-xs text-blue-700">عرض البيانات الخام</summary><pre>{tool.result}</pre></details></>}
            {done && tool.diff && <details className="ethos-timeline-diff"><summary>عرض تغييرات الملفات</summary><pre>{tool.diff}</pre></details>}
            {failed && onRetryFailed && <button type="button" className="ethos-timeline-retry" onClick={() => onRetryFailed(tool)} aria-label={`إعادة محاولة ${tool.name}`}>إعادة محاولة المهمة من هذه الخطوة</button>}
          </div>
        </details>
      </div>;
    })}
    </div>
  </div>;
}

function Bubble({ message, onCopy, onRetry, statusText }: { message: Message; onCopy: (content: string) => void; onRetry: () => void; statusText?: string }) {
  const isUser = message.role === "user";
  const isSystem = message.role === "system";
  const displayContent = !isUser && !isSystem && isTechnicalProviderError(message.content)
    ? friendlyError(message.content).message
    : message.content;
  const outputPaths = !isUser && !isSystem ? downloadablePaths(displayContent) : [];
  const [timelineOpen, setTimelineOpen] = useState(message.status === "streaming");
  const hasFailedTool = (message.tools ?? []).some((tool) => tool.status === "failed");
  const runningTool = [...(message.tools ?? [])].reverse().find((tool) => tool.status === "running");
  const liveStep = runningTool ? arabicToolDescription(runningTool) : statusText?.trim() || "يحلل الطلب ويجهز الخطوة التالية…";
  const toolSummary = useMemo(() => {
    const tools = message.tools ?? [];
    const reads = tools.filter((tool) => /read|file|cat|grep|rg/i.test(`${tool.name} ${tool.preview}`)).length;
    const commands = tools.filter((tool) => /terminal|exec|shell|command|browser/i.test(`${tool.name} ${tool.preview}`)).length;
    const parts: string[] = [];
    if (reads) parts.push(`قراءة ${reads} ${reads === 1 ? "ملف" : "ملفات"}`);
    if (commands) parts.push(`تنفيذ ${commands === 1 ? "أمر" : "أوامر"}`);
    return parts.join(" · ");
  }, [message.tools]);
  return (
    <article className={cn("hermes-message-row flex gap-3", isUser && "is-user flex-row-reverse", isSystem && "is-system")}>
      <div className={cn("hermes-message-avatar mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full border", isUser ? "is-user border-midground/20 bg-midground/10 text-midground" : isSystem ? "is-system border-emerald-300/20 bg-emerald-300/10 text-emerald-200" : "is-agent border-slate-300/20 bg-slate-300/10 text-slate-300")}>
        {isUser ? <User className="h-4 w-4" /> : isSystem ? <Check className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
      </div>
      <div className={cn("hermes-message-column max-w-[min(760px,86%)]", isUser && "items-end")}>
          <div className={cn("hermes-message-card rounded-2xl border px-4 py-3 shadow-sm", isUser ? "is-user rounded-tr-md border-midground/20 bg-midground/10 text-midground" : isSystem ? "is-system rounded-tl-md border-emerald-300/20 bg-emerald-300/[0.06] text-midground" : "is-agent rounded-tl-md border-border bg-card text-midground")}>
          <div className="mb-2 flex items-center gap-2 text-[0.66rem] font-semibold uppercase tracking-[0.14em] text-text-tertiary"><span>{isUser ? "You" : isSystem ? "Workspace update" : "Ethos"}</span>{!isUser && !isSystem && message.status === "streaming" && <><span className="hermes-live-pill">Working</span><span className="hermes-live-indicator" role="status" aria-label="Ethos is thinking"><span className="ethos-thinking-orb" aria-hidden="true" /></span></>}</div>
          {!isUser && !isSystem && message.plan && <div className="hermes-plan-message mb-3" dir="rtl"><p className="hermes-plan-label">خطة العمل</p><div className="text-[0.95rem] leading-7 text-midground"><AssistantContent content={message.plan} /></div></div>}
          {!isUser && !isSystem && message.status === "complete" && (message.progress?.length ?? 0) > 0 && <details className="hermes-progress-history mb-3" dir="rtl"><summary>سجل مراحل التنفيذ ({message.progress?.length})</summary><ol>{message.progress?.map((step, index) => <li key={`${step.at}-${index}`}><span>{step.text}</span><time dateTime={new Date(step.at).toISOString()}>{new Date(step.at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}</time></li>)}</ol></details>}
          {message.status === "complete" && message.tools && message.tools.length > 0 && <div className="hermes-tool-activity mb-4 border-b border-border pb-3">
            <button type="button" className="flex w-full items-center gap-2 text-[0.68rem] text-text-tertiary hover:text-midground" onClick={() => setTimelineOpen((value) => !value)}><span>{toolSummary || "نشاط الوكيل"}</span><span className="ms-auto">{message.tools.length} خطوات</span><ChevronDown className={cn("h-3.5 w-3.5 transition-transform", timelineOpen && "rotate-180")} /></button>
            {timelineOpen && <div className="mt-2"><ToolActivityTimeline tools={message.tools} onRetryFailed={onRetry} /></div>}
          </div>}
          {displayContent ? <div dir="auto" className={cn(message.status !== "complete" && message.tools && message.tools.length > 0 && "mt-4 border-t border-border pt-4")}>
            {isUser ? <p dir="auto" className="whitespace-pre-wrap text-[0.95rem] leading-7">{displayContent}</p> : <AssistantContent content={displayContent} />}
            {outputPaths.length > 0 && <div className="mt-3 grid gap-2 border-t border-border pt-3">
              {outputPaths.map((filePath) => <FileOutputCard key={filePath} filePath={filePath} />)}
            </div>}
            {!isUser && !isSystem && message.status === "streaming" && <div className="ethos-working-status" role="status" aria-live="polite"><span dir="rtl">{liveStep}</span><span className="ethos-working-dots" aria-hidden="true"><i /><i /><i /></span></div>}
          </div> : message.status === "streaming" ? <div className="ethos-working-status ethos-working-status-empty" role="status" aria-live="polite"><span dir="rtl">{liveStep}</span><span className="ethos-working-dots" aria-hidden="true"><i /><i /><i /></span></div> : null}
          {message.status !== "complete" && message.tools && message.tools.length > 0 && <div className="hermes-tool-activity mt-4 border-t border-border pt-3">
            <button type="button" className="flex w-full items-center gap-2 text-[0.68rem] text-text-tertiary hover:text-midground" onClick={() => setTimelineOpen((value) => !value)}><span>{toolSummary || "نشاط الوكيل"}</span><span className="ms-auto">{message.tools.length} خطوات</span><ChevronDown className={cn("h-3.5 w-3.5 transition-transform", timelineOpen && "rotate-180")} /></button>
            {timelineOpen && <div className="mt-2"><ToolActivityTimeline tools={message.tools} onRetryFailed={onRetry} /></div>}
          </div>}
          {!isUser && !isSystem && message.status === "complete" && (message.tools?.length ?? 0) > 0 && <div className="hermes-task-complete"><span><Check className="h-3.5 w-3.5" /> اكتملت المهمة</span><button type="button" onClick={() => onCopy(displayContent)} aria-label="نسخ الرد"><Copy className="h-3.5 w-3.5" /></button><button type="button" onClick={onRetry} aria-label="إعادة المحاولة"><RotateCw className="h-3.5 w-3.5" /></button></div>}
        </div>
        <div className={cn("mt-1 flex items-center gap-2 text-[0.68rem] text-text-tertiary", isUser && "justify-end")}><span>{message.time}</span>{!isUser && <><button type="button" onClick={() => onCopy(displayContent)} className="rounded p-1 hover:text-midground" aria-label="Copy response" title="Copy response"><Copy className="h-3 w-3" /></button>{(message.status === "error" || hasFailedTool) && <button type="button" onClick={onRetry} className="inline-flex items-center gap-1 rounded px-2 py-1 text-red-200 hover:bg-red-300/10" title="Retry task">إعادة المحاولة</button>}</>}</div>
      </div>
    </article>
  );
}

function DetailPanel({ messages, mode, cwd, statusText, onClose }: { messages: Message[]; mode: AgentMode; cwd: string; statusText: string; onClose: () => void }) {
  const tools = messages.flatMap((message) => message.tools ?? []);
  const progress = messages.flatMap((message) => message.progress ?? []).slice(-16);
  const plan = [...messages].reverse().find((message) => message.plan)?.plan;
  const running = tools.some((tool) => tool.status === "running") || Boolean(statusText);
  return (
    <>
      <button type="button" className="fixed inset-0 z-20 bg-black/50 xl:hidden" onClick={onClose} aria-label="Close task details" />
      <aside className="ethos-agent-detail-panel fixed inset-y-0 right-0 z-50 w-[min(90vw,360px)] overflow-y-auto border-s border-border bg-background shadow-2xl xl:block xl:w-[310px]">
      <div className="ethos-agent-panel-header flex items-center justify-between border-b border-border px-4 py-3"><div className="flex items-center gap-2"><span className="ethos-agent-panel-icon"><PanelRight className="h-4 w-4" /></span><div><p className="text-xs font-semibold text-midground">Task details</p><p className="mt-0.5 text-[0.68rem] text-text-tertiary">Live agent activity</p></div></div><Button ghost size="icon" className="h-11 w-11 xl:hidden" onClick={onClose} aria-label="إغلاق تفاصيل المهمة" title="إغلاق تفاصيل المهمة"><X className="h-4 w-4" /></Button></div>
      <div className="ethos-agent-panel-body space-y-5 p-4">
        <div className={cn("rounded-xl border p-3", running ? "border-amber-300/25 bg-amber-300/[0.06]" : "border-blue-300/20 bg-blue-300/[0.06]")}><div className="flex items-center gap-2 text-xs text-blue-200"><span className={cn("h-2 w-2 rounded-full", running ? "animate-pulse bg-amber-300" : "bg-blue-300")} />{running ? "Working" : "Ready"}</div><p className="mt-2 text-sm leading-6 text-midground">{statusText || (running ? "Ethos is executing the task" : "Send a message to start a task")}</p></div>
        <div><p className="mb-3 text-[0.68rem] uppercase tracking-[0.16em] text-text-tertiary">Session</p><div className="space-y-2 text-xs text-text-secondary"><div className="flex items-center gap-2"><Sparkles className="h-3.5 w-3.5" /> مستوى الوكيل: {AGENT_MODE_PROFILES[mode].label}</div><div className="flex items-center gap-2"><FolderOpen className="h-3.5 w-3.5" /> {cwd || "No workspace"}</div><div className="flex items-center gap-2"><Terminal className="h-3.5 w-3.5" /> {messages.length} messages</div></div></div>
        {plan && <div dir="rtl" className="rounded-xl border border-violet-200/60 bg-violet-50/60 p-3"><p className="mb-2 text-[0.68rem] font-semibold uppercase tracking-[0.12em] text-violet-700">خطة الوكيل</p><p className="whitespace-pre-wrap text-xs leading-6 text-slate-700">{plan}</p></div>}
        {progress.length > 0 && <div dir="rtl"><p className="mb-3 text-[0.68rem] font-semibold uppercase tracking-[0.12em] text-text-tertiary">خطوات التنفيذ الفعلية</p><ol className="relative ms-2 space-y-3 border-s border-slate-200 ps-4">{progress.map((step, index) => <li key={`${step.at}-${index}`} className="relative text-right"><span className="absolute -start-[1.34rem] top-0.5 grid h-4 w-4 place-items-center rounded-full border border-sky-200 bg-sky-50 text-[0.55rem] font-bold text-sky-700">{index + 1}</span><p className="text-xs leading-5 text-slate-700">{step.text}</p><time className="text-[0.6rem] text-slate-400">{new Date(step.at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" })}</time></li>)}</ol></div>}
        {tools.length > 0 && <div><p className="mb-3 text-[0.68rem] uppercase tracking-[0.16em] text-text-tertiary">أدوات الوكيل</p><ToolActivityTimeline tools={tools.slice(-8)} /></div>}
        <div className="flex items-center gap-2 border-t border-border pt-4 text-[0.68rem] text-text-tertiary"><FileText className="h-3.5 w-3.5" /> Results stay in this session</div>
      </div>
      </aside>
    </>
  );
}

function CompactExecutionPreview({ preview, onOpen }: { preview: PreviewState; onOpen: () => void }) {
  const kindLabel = preview.kind === "browser" ? "Browser" : preview.kind === "file" ? "Files" : preview.kind === "terminal" ? "Terminal" : "Activity";
  const Icon = preview.kind === "browser" ? Monitor : preview.kind === "file" ? FileText : Terminal;
  const argumentsText = preview.lines[0] || preview.title;
  const resultText = preview.live ? "Running" : preview.lines.at(-1) || "Completed";
  return (
    <button type="button" className="ethos-preview-mini" onClick={onOpen} aria-label={`فتح المعاينة الكاملة: ${preview.title}`} title="فتح المعاينة الكاملة">
      <span className="ethos-preview-mini-heading">
        <span className="ethos-preview-mini-kind"><Icon className="h-3 w-3" />{kindLabel}</span>
        <code dir="ltr" className="ethos-preview-mini-tool">{preview.title}</code>
        <Maximize2 className="ethos-preview-mini-expand h-3 w-3" aria-hidden="true" />
      </span>
      <span className="ethos-preview-mini-label">Arguments</span>
      <span dir="ltr" className="ethos-preview-mini-value" title={argumentsText}>{argumentsText}</span>
      <span className="ethos-preview-mini-label">Result</span>
      <span dir="ltr" className={cn("ethos-preview-mini-value", preview.live && "is-running")} title={resultText}>{resultText}</span>
    </button>
  );
}

function PreviewPanel({ preview, width, onWidthChange, onClose }: { preview: PreviewState; width: number; onWidthChange: (width: number) => void; onClose: () => void }) {
  const { themeName } = useTheme();
  const isLightTheme = themeName === "nous-blue";
  const label = preview.kind === "browser" ? "Browser" : preview.kind === "file" ? "Files" : preview.kind === "terminal" ? "Terminal" : "Agent activity";
  const [fileContent, setFileContent] = useState<string | null>(null);
  const activeFile = preview.filePath || (preview.kind === "file" ? preview.title : "");
  const activeFileName = activeFile.split(/[\\/]/).pop() || activeFile || "Untitled output";
  const computerAction = preview.kind === "file" ? `${preview.live ? "Creating file" : "Updated file"} ${activeFileName}` : preview.kind === "terminal" ? `${preview.live ? "Running" : "Completed"} terminal command` : `${preview.live ? "Working in" : "Finished with"} ${label}`;
  const filePreviewLines = (fileContent ?? preview.lines.join("\n")).split(/\r?\n/);
  const modeLabel = preview.kind === "file" ? "Editor" : preview.kind === "terminal" ? "Terminal" : preview.kind === "browser" ? "Browser" : "Activity";
  const ModeIcon = preview.kind === "file" ? FileText : preview.kind === "terminal" ? Terminal : Monitor;
  const terminalHostRef = useRef<HTMLDivElement | null>(null);
  const previewScrollRef = useRef<HTMLDivElement | null>(null);
  const terminalRef = useRef<XtermTerminal | null>(null);
  const resizingRef = useRef(false);
  const [browserFrameFailed, setBrowserFrameFailed] = useState(false);
  const [browserImageSrc, setBrowserImageSrc] = useState<string | null>(null);
  const [browserTabs, setBrowserTabs] = useState<BrowserTab[]>([]);
  const [previewExpanded, setPreviewExpanded] = useState(false);
  const [manualControlOpen, setManualControlOpen] = useState(false);
  const [operatorConnected, setOperatorConnected] = useState(false);
  const [operatorBusy, setOperatorBusy] = useState(false);
  const [operatorStatusMessage, setOperatorStatusMessage] = useState("");
  const [operatorFrame, setOperatorFrame] = useState<string | null>(null);
  const [operatorStreamState, setOperatorStreamState] = useState<"connecting" | "live" | "reconnecting" | "closed">("closed");
  useEffect(() => {
    if (!window.matchMedia("(max-width: 1279px)").matches) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = previousOverflow; };
  }, []);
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
    let cancelled = false;
    let disposeTerminal = () => {};
    void Promise.all([
      import("@xterm/xterm"),
      import("@xterm/addon-fit"),
      import("@xterm/xterm/css/xterm.css"),
    ]).then(([{ Terminal }, { FitAddon: Fit }]) => {
      if (cancelled || !terminalHostRef.current) return;
      const fit = new Fit();
      const terminal = new Terminal({ convertEol: true, disableStdin: true, cursorBlink: false, fontSize: 12, scrollback: PREVIEW_LINE_LIMIT, theme: { background: "#ffffff", foreground: "#334155", black: "#334155", red: "#b91c1c", green: "#15803d", yellow: "#a16207", blue: "#1d4ed8", magenta: "#7e22ce", cyan: "#0e7490", white: "#f8fafc", brightBlack: "#64748b", brightRed: "#dc2626", brightGreen: "#16a34a", brightYellow: "#ca8a04", brightBlue: "#2563eb", brightMagenta: "#9333ea", brightCyan: "#0891b2", brightWhite: "#0f172a" } });
      terminal.loadAddon(fit);
      terminal.open(terminalHostRef.current);
      const fitTerminal = () => { if (terminalHostRef.current?.clientWidth) fit.fit(); };
      fitTerminal();
      terminal.write(colorizePreviewOutput(preview.lines.slice(-PREVIEW_LINE_LIMIT)));
      terminal.scrollToBottom();
      const resizeObserver = new ResizeObserver(fitTerminal);
      resizeObserver.observe(terminalHostRef.current);
      terminalRef.current = terminal;
      disposeTerminal = () => { resizeObserver.disconnect(); terminal.dispose(); terminalRef.current = null; };
    }).catch(() => { /* The text fallback remains available if the optional chunk fails. */ });
    return () => { cancelled = true; disposeTerminal(); };
  }, [isLightTheme, preview.kind, preview.lines.join("\n")]);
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
  const activeBrowserFrame = preview.liveFrame || operatorFrame || browserImageSrc;
  const browserCanEmbed = browserUrl ? (() => { try { const parsed = new URL(browserUrl); return parsed.origin === window.location.origin || ["localhost", "127.0.0.1"].includes(parsed.hostname); } catch { return false; } })() : false;
  const browserTabLabel = browserUrl ? (() => { try { return new URL(browserUrl).hostname.replace(/^www\./, ""); } catch { return "Browser tab"; } })() : "New tab";
  useEffect(() => { setBrowserFrameFailed(false); }, [browserUrl]);
  useEffect(() => {
    if (preview.kind !== "browser") { setBrowserTabs([]); return; }
    let cancelled = false;
    const loadTabs = async () => {
      try {
        const response = await authedFetch("/api/browser/tabs");
        if (!response.ok) return;
        const payload = await response.json() as { tabs?: BrowserTab[] };
        if (!cancelled && Array.isArray(payload.tabs)) setBrowserTabs(payload.tabs.filter((tab) => tab.url));
      } catch { /* CDP may be temporarily unavailable while the browser starts */ }
    };
    void loadTabs();
    const interval = window.setInterval(loadTabs, 1500);
    return () => { cancelled = true; window.clearInterval(interval); };
  }, [preview.kind]);
  useEffect(() => {
    if (preview.kind !== "browser") { setOperatorConnected(false); setOperatorStatusMessage(""); return; }
    let cancelled = false;
    const check = async () => {
      try {
        const response = await authedFetch("/api/browser-operator/status");
        const payload = await response.json() as { connected?: boolean; message?: string };
        if (!cancelled) {
          setOperatorConnected(Boolean(payload.connected));
          setOperatorStatusMessage(payload.message || "");
        }
      } catch {
        if (!cancelled) {
          setOperatorConnected(false);
          setOperatorStatusMessage("Browser Operator bridge unavailable");
        }
      }
    };
    void check();
    const interval = window.setInterval(check, 2000);
    return () => { cancelled = true; window.clearInterval(interval); };
  }, [preview.kind]);
  useEffect(() => {
    if (preview.kind !== "browser" || !operatorConnected) {
      setOperatorFrame(null);
      setOperatorStreamState("closed");
      return;
    }
    let cancelled = false;
    let socket: WebSocket | null = null;
    let retryTimer: number | null = null;
    let attempts = 0;
    const connect = async () => {
      if (cancelled) return;
      setOperatorStreamState(attempts ? "reconnecting" : "connecting");
      try {
        const url = await buildWsUrl("/api/browser-operator/stream");
        if (cancelled) return;
        socket = new WebSocket(url);
        socket.onopen = () => { attempts = 0; setOperatorStreamState("live"); };
        socket.onmessage = (event) => {
          try {
            const message = JSON.parse(event.data) as { type?: string; data?: string; mime?: string };
            if (message.type === "operator.frame" && message.data) setOperatorFrame(`data:${message.mime || "image/jpeg"};base64,${message.data}`);
          } catch { /* ignore malformed operator frames */ }
        };
        socket.onerror = () => socket?.close();
        socket.onclose = () => {
          if (cancelled) return;
          setOperatorStreamState("reconnecting");
          const delay = Math.min(5000, 250 * 2 ** Math.min(attempts++, 4));
          retryTimer = window.setTimeout(() => { retryTimer = null; void connect(); }, delay);
        };
      } catch {
        if (!cancelled) {
          setOperatorStreamState("reconnecting");
          retryTimer = window.setTimeout(() => { retryTimer = null; void connect(); }, 1000);
        }
      }
    };
    void connect();
    return () => { cancelled = true; if (retryTimer !== null) window.clearTimeout(retryTimer); socket?.close(); };
  }, [operatorConnected, preview.kind]);
  useEffect(() => {
    if (!browserScreenshotUrl) { setBrowserImageSrc(null); return; }
    let cancelled = false;
    let objectUrl: string | null = null;
    const screenshotHeaders: HeadersInit = {};
    if (window.__HERMES_SESSION_TOKEN__) screenshotHeaders["X-Ethos-Session-Token"] = window.__HERMES_SESSION_TOKEN__;
    void fetch(`${browserScreenshotUrl}&t=${encodeURIComponent(preview.lines.length)}`, { credentials: "include", headers: screenshotHeaders })
      .then((response) => { if (!response.ok) throw new Error(`Screenshot request failed: ${response.status}`); return response.blob(); })
      .then((blob) => { if (!cancelled) { objectUrl = URL.createObjectURL(blob); setBrowserImageSrc(objectUrl); } })
      .catch(() => { if (!cancelled) setBrowserImageSrc(null); });
    return () => { cancelled = true; if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [browserScreenshotUrl, preview.lines.length]);
  useEffect(() => {
    if (preview.kind !== "file" || !activeFile) { setFileContent(null); return; }
    let cancelled = false;
    setFileContent(null);
    void authedFetch(`/api/files/read?path=${encodeURIComponent(activeFile)}`)
      .then(async (response) => {
        if (!response.ok) throw new Error("File preview unavailable");
        const payload = await response.json() as { data_url?: string };
        if (!payload.data_url) throw new Error("File content unavailable");
        return fetch(payload.data_url).then((dataResponse) => dataResponse.text());
      })
      .then((text) => { if (!cancelled) setFileContent(text.split(/\r?\n/).slice(0, 1200).join("\n")); })
      .catch(() => { if (!cancelled) setFileContent(null); });
    return () => { cancelled = true; };
  }, [activeFile, preview.kind]);
  const sendOperatorCommand = async (path: string, nextManual: boolean) => {
    setOperatorBusy(true);
    try {
      const response = await authedFetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: browserUrl }) });
      if (!response.ok) throw new Error("Browser Operator bridge is unavailable");
      setManualControlOpen(nextManual);
    } catch { setManualControlOpen(false); }
    finally { setOperatorBusy(false); }
  };
  const authorizeOperator = async () => {
    setOperatorBusy(true);
    try { const response = await authedFetch("/api/browser-operator/authorize", { method: "POST" }); if (!response.ok) throw new Error("unavailable"); } catch { /* status polling explains unavailable state */ } finally { setOperatorBusy(false); }
  };
  return (
    <aside style={previewExpanded ? undefined : { width }} className={cn("ethos-preview-panel ethos-agent-computer-panel fixed inset-y-0 end-0 z-50 flex min-w-0 shrink-0 flex-col border-s border-gray-200 bg-white shadow-[-8px_0_24px_rgba(15,23,42,0.08)]", `is-${preview.kind}`, isLightTheme ? "is-light" : "is-dark", previewExpanded && "is-expanded") }>
      {!previewExpanded && <button type="button" aria-label="Resize preview" title="Drag to resize preview" onPointerDown={(event) => { resizingRef.current = true; event.currentTarget.setPointerCapture?.(event.pointerId); document.body.style.cursor = "col-resize"; document.body.style.userSelect = "none"; }} className="ethos-preview-resize-handle group absolute -start-2 top-0 z-10 flex h-full w-4 cursor-col-resize items-center justify-center bg-transparent"><span className="flex h-16 w-1 items-center justify-center rounded-full bg-gray-300 opacity-0 transition group-hover:opacity-100 group-active:opacity-100"><GripVertical className="h-4 w-4 text-gray-500" /></span></button>}
      <div className={cn("manus-computer-header ethos-agent-panel-header flex items-center justify-between gap-3 border-b border-gray-200 bg-white px-4 py-3", preview.kind === "browser" && "is-browser")}>
        <div className="flex min-w-0 items-center gap-2">
          <ModeIcon className="h-4 w-4 shrink-0 text-gray-600" />
          <div className="ethos-computer-title-block min-w-0"><p className="truncate text-sm font-semibold text-gray-900">Ethos's computer</p><div className="ethos-computer-action"><span className={cn("ethos-computer-action-dot", preview.live && "is-live")} /> <span className="truncate">{modeLabel} · {preview.kind === "browser" ? (preview.browserAction || (preview.streamState === "live" ? "Live browser stream" : preview.live ? "Ethos is using Browser" : "Browser task completed")) : computerAction}</span></div>{preview.kind === "browser" && preview.browserMetadata?.title && <p className="truncate text-[0.68rem] text-gray-500" title={preview.browserMetadata.title}>{preview.browserMetadata.title}</p>}{activeFile && <p className="ethos-computer-file truncate" title={activeFile}>{activeFileName}<span> · {activeFile}</span></p>}</div>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <button type="button" onClick={() => setPreviewExpanded((current) => !current)} className="ethos-preview-header-action rounded-lg text-gray-500 hover:bg-gray-100 hover:text-gray-900" aria-label={previewExpanded ? "Restore preview" : "Expand preview"} title={previewExpanded ? "Restore preview" : "Expand preview"}>{previewExpanded ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}</button>
          {browserUrl && <>{!operatorConnected && <button type="button" onClick={authorizeOperator} disabled={operatorBusy} className="ethos-preview-header-action rounded-lg text-gray-500 hover:bg-gray-100 hover:text-gray-900" aria-label="السماح بإضافة المتصفح" title="Authorize the Ethos browser extension"><Monitor className="h-4 w-4" /></button>}<button type="button" onClick={() => void sendOperatorCommand(manualControlOpen ? "/api/browser-operator/return-control" : "/api/browser-operator/takeover", !manualControlOpen)} disabled={operatorBusy || !operatorConnected} className={cn("ethos-preview-header-action inline-flex items-center justify-center rounded-lg", manualControlOpen ? "bg-amber-50 text-amber-700" : "text-gray-500 hover:bg-gray-100 hover:text-gray-900", (!operatorConnected || operatorBusy) && "cursor-not-allowed opacity-50")} aria-label={manualControlOpen ? "إعادة التحكم إلى الوكيل" : "التحكم بالمتصفح"} title={operatorConnected ? (manualControlOpen ? "Return control to Ethos" : "Take over browser manually") : operatorStatusMessage || "Load the Ethos Browser Operator extension and connect it first"}><MousePointer2 className="h-4 w-4" /></button></>}
          <button type="button" onClick={onClose} className="ethos-preview-header-action rounded-lg text-gray-500 hover:bg-gray-100 hover:text-gray-900" aria-label="إغلاق المعاينة" title="إغلاق المعاينة"><X className="h-4 w-4" /></button>
        </div>
      </div>
      {manualControlOpen && browserUrl && <div className="flex shrink-0 items-center justify-between gap-3 border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-800"><span className="flex min-w-0 items-center gap-2"><MousePointer2 className="h-3.5 w-3.5 shrink-0" />تحكم يدوي مفعل عبر Browser Operator. يمكنك التفاعل مع التبويب الحقيقي الآن.</span><button type="button" onClick={() => void sendOperatorCommand("/api/browser-operator/return-control", false)} disabled={operatorBusy} className="ethos-preview-header-action shrink-0 rounded-md bg-white text-amber-800 shadow-sm hover:bg-amber-100" aria-label="عودة للتحكم الآلي" title="عودة للتحكم الآلي"><RotateCw className="h-4 w-4" /></button></div>}
      {preview.kind === "browser" && browserUrl && !operatorConnected && !manualControlOpen && <div className="flex shrink-0 items-center gap-2 border-b border-gray-200 bg-gray-50 px-4 py-2 text-[0.68rem] text-gray-500"><MousePointer2 className="h-3.5 w-3.5 shrink-0" /><span>{operatorStatusMessage || "Connect the Browser Operator extension to enable manual takeover."}</span></div>}
      {preview.kind === "browser" && <div className="flex shrink-0 items-end gap-1 overflow-x-auto border-b border-gray-200 bg-gray-100 px-3 pt-2" role="tablist" aria-label="Browser tabs">
        <div className="flex min-w-[132px] max-w-[190px] items-center gap-2 rounded-t-lg border border-b-0 border-gray-200 bg-white px-3 py-2 text-xs font-medium text-gray-800 shadow-sm" role="tab" aria-selected="false">
          <Monitor className="h-3.5 w-3.5 shrink-0 text-gray-500" />
          <span className="truncate">Ethos AI</span>

        </div>
        {(browserTabs.length > 0 ? browserTabs : (browserUrl ? [{ id: browserUrl, title: browserTabLabel, url: browserUrl }] : [])).map((tab) => {
          const active = Boolean(browserUrl && tab.url === browserUrl);
          return <a key={tab.id || tab.url} href={tab.url} target="_blank" rel="noreferrer" className={cn("flex min-w-[132px] max-w-[220px] items-center gap-2 rounded-t-lg border border-b-0 border-gray-200 px-3 py-2 text-xs shadow-sm", active ? "bg-white font-semibold text-gray-900" : "bg-gray-50 font-medium text-gray-600")} role="tab" aria-selected={active}>
            <span className={cn("h-2 w-2 shrink-0 rounded-full", active ? "bg-sky-500" : "bg-slate-300")} aria-hidden="true" />
            <span className="truncate">{tab.title || new URL(tab.url).hostname.replace(/^www\./, "")}</span>

          </a>;
        })}

      </div>}
      <div ref={previewScrollRef} className={cn("min-h-0 flex-1 overflow-hidden bg-white p-3", preview.kind === "browser" && "manus-computer-stage")}>
        {preview.kind === "terminal" ? <div className="ethos-terminal-workbench"><div className="ethos-terminal-meta"><div className="ethos-terminal-file"><span className="ethos-terminal-live-dot" /><div><strong>Terminal output</strong><span>{activeFile || "Session output"}</span></div></div></div><div ref={terminalHostRef} className="ethos-terminal-host h-full min-h-0 rounded-lg border border-gray-200 bg-white p-2" /></div> : preview.kind === "browser" && (activeBrowserFrame || (browserScreenshotUrl && browserImageSrc)) ? <div className="manus-browser-window flex h-full min-h-0 flex-col overflow-hidden rounded-lg border border-gray-200 bg-gray-50 p-1"><div className="manus-browser-chrome"><span className="manus-browser-dot" /><span className="manus-browser-dot" /><span className="manus-browser-dot" /><span className="manus-browser-address">{browserUrl || preview.browserMetadata?.url || "about:blank"}</span></div><img src={activeBrowserFrame || undefined} alt="Live browser preview" className="min-h-0 flex-1 rounded-md border border-gray-200 bg-white object-contain" /><div className="flex shrink-0 items-center justify-between gap-2 px-2 pt-2 text-xs text-gray-500"><span>{operatorStreamState === "live" ? "Operator live stream" : preview.streamState === "live" ? "Live browser stream" : `Browser screenshot · ${preview.live ? "Live" : "Completed"}`}</span>{(browserUrl || preview.browserMetadata?.url) && <a href={browserUrl || preview.browserMetadata?.url} target="_blank" rel="noreferrer" className="font-medium text-gray-700 underline underline-offset-2">Open page</a>}</div></div> : preview.kind === "browser" && browserUrl && browserCanEmbed && !browserFrameFailed ? <iframe title="Live browser preview" src={browserUrl} onError={() => setBrowserFrameFailed(true)} className="h-full min-h-0 w-full rounded-lg border border-gray-200 bg-white" sandbox="allow-scripts" /> : preview.kind === "browser" && browserUrl ? <div className="flex h-full min-h-0 flex-col items-center justify-center rounded-lg border border-gray-200 bg-gray-50 p-6 text-center"><Monitor className="mb-3 h-8 w-8 text-gray-400" /><p className="text-sm font-semibold text-gray-800">الموقع لا يسمح بالعرض داخل لوحة مضمّنة</p><p className="mt-2 max-w-sm text-xs leading-5 text-gray-500">التصفح والتحليل نجحا، لكن سياسة الموقع تمنع تضمينه داخل لوحة أخرى.</p><a href={browserUrl} target="_blank" rel="noreferrer" className="mt-4 rounded-lg bg-gray-900 px-3 py-2 text-xs font-medium text-white hover:bg-gray-700">فتح الموقع في تبويب جديد</a><pre className="mt-5 max-h-40 w-full overflow-auto whitespace-pre-wrap break-words rounded-lg border border-gray-200 bg-white p-3 text-start font-mono text-[0.7rem] leading-5 text-gray-700">{preview.lines.join("\n")}</pre></div> : <pre className="ethos-file-code h-full min-h-0 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-gray-200 bg-white p-3 font-mono text-[0.72rem] leading-5 text-gray-700"><code>{(filePreviewLines.length ? filePreviewLines : ["Waiting for live output…"]).map((line, lineIndex) => <span className="ethos-file-code-line" key={`${lineIndex}-${line}`}>{fileLineTokens(line).map((part, tokenIndex) => <span className={part.className} key={`${lineIndex}-${tokenIndex}`}>{part.token}</span>)}{"\n"}</span>)}</code></pre>}
      </div>
      {preview.kind === "browser" ? <div className="manus-computer-controls"><div className="manus-control-buttons"><span className="manus-progress"><span /></span><span className="manus-live-dot" aria-hidden="true" /><span>Live</span></div><button type="button" onClick={jumpToLive} className="manus-agent-status ethos-preview-jump-button" aria-label="انتقال إلى الأحدث" title="انتقال إلى الأحدث"><ChevronDown className="h-4 w-4" /></button></div> : <div className="flex items-center justify-between border-t border-gray-200 bg-white px-3 py-2 text-[0.68rem] text-gray-500"><span>{preview.live ? "Updating live" : "Latest output"}</span><button type="button" onClick={jumpToLive} className="ethos-preview-jump-button rounded hover:bg-gray-100 hover:text-gray-900" aria-label="انتقال إلى الأحدث" title="انتقال إلى الأحدث"><ChevronDown className="h-4 w-4" /></button></div>}
    </aside>
  );
}

export function AgentProjectResultCard({ project }: { project: AgentProject }) {
  const [shareCopied, setShareCopied] = useState(false);
  const [runInput, setRunInput] = useState("");
  const [runBusy, setRunBusy] = useState(false);
  const [runResult, setRunResult] = useState<AgentRunResult | null>(null);
  const [runOutput, setRunOutput] = useState("");
  const [runSessionId, setRunSessionId] = useState<string | null>(null);
  const [runTurns, setRunTurns] = useState<Array<{ input: string; output: string; status: AgentRunResult["status"] }>>([]);
  const [approvedCapabilities, setApprovedCapabilities] = useState<string[]>([]);
  const [pendingCapabilities, setPendingCapabilities] = useState<string[]>([]);
  const [runAttachments, setRunAttachments] = useState<AgentAttachmentInput[]>([]);
  const [attachmentError, setAttachmentError] = useState("");
  const [runHistory, setRunHistory] = useState<AgentRunHistory[]>([]);
  const [runShareLinks, setRunShareLinks] = useState<Record<string, { ticket: string; url: string }>>({});
  const [shareError, setShareError] = useState("");
  const [collaborators, setCollaborators] = useState<AgentCollaborator[]>([]);
  const [collaboratorId, setCollaboratorId] = useState("");
  const [collaboratorRole, setCollaboratorRole] = useState<AgentCollaborator["role"]>("viewer");
  const [collaboratorError, setCollaboratorError] = useState("");
  const runAbortRef = useRef<AbortController | null>(null);
  const ticket = useAgentPreviewTicket(project.id, project.status === "ready");
  const previewUrl = ticket ? agentProjectsApi.previewPageUrl(project.id, ticket) : "";
  const archiveUrl = ticket ? agentProjectsApi.archiveUrl(project.id, ticket) : "";
  const shareUrl = previewUrl && typeof window !== "undefined" ? new URL(previewUrl, window.location.origin).toString() : "";
  useEffect(() => {
    if (project.status !== "ready") return;
    void agentProjectsApi.history(project.id).then((result) => setRunHistory(result.runs)).catch(() => setRunHistory([]));
    void agentProjectsApi.collaborators(project.id).then((result) => setCollaborators(result.collaborators)).catch(() => setCollaborators([]));
  }, [project.id, project.status]);
  async function copyShareLink() {
    if (!shareUrl) return;
    if (await copyTextToClipboard(shareUrl)) {
      setShareCopied(true);
      window.setTimeout(() => setShareCopied(false), 2200);
    }
  }
  async function runAgent(approvals = approvedCapabilities) {
    if (runBusy) return;
    setRunBusy(true);
    setRunOutput("");
    setRunResult({ status: "running" });
    const currentInput = runInput;
    setRunTurns((turns) => [...turns, { input: currentInput, output: "", status: "running" }]);
    const controller = new AbortController();
    runAbortRef.current = controller;
    try {
      const response = await agentProjectsApi.runStream(project.id, currentInput, runSessionId, controller.signal, approvals, runAttachments);
      if (!response.ok || !response.body) throw new Error(`تعذر فتح بث التجربة (${response.status}).`);
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let completed = false;
      const consume = (block: string) => {
        const data = block.split("\n").find((line) => line.startsWith("data: "))?.slice(6);
        if (!data) return;
        const payload = JSON.parse(data) as AgentRunResult & { text?: string };
        if (payload.text) {
          setRunOutput((current) => current + payload.text);
          setRunTurns((turns) => turns.map((turn, index) => index === turns.length - 1 ? { ...turn, output: turn.output + payload.text } : turn));
        }
        if (payload.session_id) setRunSessionId(payload.session_id);
        if (payload.status && payload.status !== "running") {
          setRunResult(payload);
          if (payload.status === "approval_required") setPendingCapabilities(payload.required_capabilities || []);
          setRunTurns((turns) => turns.map((turn, index) => index === turns.length - 1 ? { ...turn, status: payload.status } : turn));
          void agentProjectsApi.history(project.id).then((result) => setRunHistory(result.runs)).catch(() => undefined);
          completed = true;
        }
      };
      while (true) {
        const chunk = await reader.read();
        buffer += decoder.decode(chunk.value || new Uint8Array(), { stream: !chunk.done });
        const blocks = buffer.split("\n\n");
        buffer = blocks.pop() || "";
        blocks.forEach(consume);
        if (chunk.done) break;
      }
      if (buffer.trim()) consume(buffer);
      if (!completed) setRunResult({ status: "failed", reason: "انتهى البث دون نتيجة نهائية." });
    } catch (error) {
      if (controller.signal.aborted) {
        setRunResult({ status: "failed", reason: "تم إيقاف التجربة." });
      } else {
        setRunResult({ status: "failed", reason: error instanceof Error ? error.message : "تعذر تشغيل التجربة." });
      }
    } finally {
      if (runAbortRef.current === controller) runAbortRef.current = null;
      setRunBusy(false);
    }
  }
  function stopAgent() {
    runAbortRef.current?.abort();
    setRunResult({ status: "failed", reason: "تم إيقاف التجربة." });
  }
  function newRunSession() {
    if (runBusy) return;
    setRunSessionId(null);
    setRunTurns([]);
    setRunOutput("");
    setRunResult(null);
    setPendingCapabilities([]);
    setRunAttachments([]);
  }
  async function handleAttachments(files: FileList | null) {
    if (!files) return;
    setAttachmentError("");
    try {
      const selected = Array.from(files).slice(0, 4);
      const attachments = await Promise.all(selected.map(async (file) => {
        if (file.size > 2 * 1024 * 1024) throw new Error(`${file.name}: الحد الأقصى 2MB.`);
        const bytes = new Uint8Array(await file.arrayBuffer());
        let binary = "";
        for (let index = 0; index < bytes.length; index += 0x8000) binary += String.fromCharCode(...bytes.subarray(index, index + 0x8000));
        return { name: file.name, content_base64: btoa(binary), mime_type: file.type, size: file.size };
      }));
      setRunAttachments(attachments);
    } catch (error) {
      setRunAttachments([]);
      setAttachmentError(error instanceof Error ? error.message : "تعذر قراءة المرفق.");
    }
  }
  function removeAttachment(name: string) {
    setRunAttachments((items) => items.filter((item) => item.name !== name));
  }
  async function evaluateRun(runId: string, rating: number) {
    try {
      const updated = await agentProjectsApi.evaluate(project.id, runId, rating);
      setRunHistory((items) => items.map((item) => item.run_id === runId ? updated : item));
    } catch {
      // Keep the local history unchanged when the evaluation request fails.
    }
  }
  async function shareRun(runId: string) {
    try {
      setShareError("");
      const result = await agentProjectsApi.getRunShareTicket(project.id, runId);
      const url = new URL(`/api/agent-projects/${encodeURIComponent(project.id)}/runs/${encodeURIComponent(runId)}/share?ticket=${encodeURIComponent(result.ticket)}`, window.location.origin).toString();
      setRunShareLinks((items) => ({ ...items, [runId]: { ticket: result.ticket, url } }));
      await copyTextToClipboard(url);
    } catch (error) {
      setShareError(error instanceof Error ? error.message : "تعذر إنشاء رابط المشاركة.");
    }
  }
  async function revokeRunShare(runId: string) {
    const share = runShareLinks[runId];
    if (!share) return;
    try {
      await agentProjectsApi.revokeRunShare(project.id, runId, share.ticket);
      setRunShareLinks((items) => { const next = { ...items }; delete next[runId]; return next; });
    } catch (error) {
      setShareError(error instanceof Error ? error.message : "تعذر إبطال الرابط.");
    }
  }
  async function saveCollaborator() {
    if (!collaboratorId.trim()) return;
    try {
      const result = await agentProjectsApi.upsertCollaborator(project.id, collaboratorId.trim(), collaboratorRole);
      setCollaborators(result.collaborators);
      setCollaboratorId("");
      setCollaboratorError("");
    } catch (error) {
      setCollaboratorError(error instanceof Error ? error.message : "تعذر حفظ المتعاون.");
    }
  }
  async function removeCollaborator(userId: string) {
    try {
      const result = await agentProjectsApi.removeCollaborator(project.id, userId);
      setCollaborators(result.collaborators);
    } catch (error) {
      setCollaboratorError(error instanceof Error ? error.message : "تعذر إزالة المتعاون.");
    }
  }
  function approveCapabilities() {
    const next = Array.from(new Set([...approvedCapabilities, ...pendingCapabilities]));
    setApprovedCapabilities(next);
    setPendingCapabilities([]);
    void runAgent(next);
  }
  return <section className="website-result-card" aria-label={`نتيجة إنشاء الوكيل: ${project.name}`}>
    <header className="website-result-header"><div className="website-result-brand"><div className="website-result-icon" aria-hidden="true"><Bot className="h-5 w-5" /></div><div><strong>{project.name}</strong><span>{project.manifest?.description || "وكيل مخصص حسب طلبك"}</span></div></div><div className="agent-project-header-actions"><span className="website-result-status"><span className="website-status-dot" />{project.test?.status === "passed" ? "اختبار ناجح" : project.test?.status === "blocked" ? "بانتظار اعتماد" : project.test?.status === "failed" ? "فشل الاختبار" : project.status}</span>{previewUrl ? <a href={previewUrl} target="_blank" rel="noreferrer" className="agent-project-header-action" aria-label="عرض ملفات المهمة" title="عرض كل ملفات هذه المهمة"><Eye className="h-3.5 w-3.5" />الملفات</a> : null}{project.status === "ready" ? <button type="button" className="agent-project-header-action" onClick={() => void copyShareLink()} disabled={!shareUrl} aria-label="مشاركة المهمة" title="مشاركة المهمة"><Share2 className="h-3.5 w-3.5" />{shareCopied ? "تم النسخ" : "مشاركة"}</button> : null}</div></header>
    <div className="website-result-toolbar"><span>القدرات: {project.manifest?.required_capabilities?.join("، ") || "حسب الطلب"}</span><span>{project.files?.length || 0} ملف</span></div>
    {project.test && <div className="website-result-hint">{project.test.status === "passed" ? `تم استخدام ${project.test.provider || "مزود متاح"} للاختبار فقط؛ لم يتم حفظ المفتاح داخل المشروع.` : project.test.reason || project.test.stderr || "راجع نتيجة الاختبار."}</div>}
    {project.status === "ready" ? <div className="agent-run-panel"><div className="agent-run-heading"><strong>تجربة الوكيل</strong>{runTurns.length ? <button type="button" className="agent-run-new" onClick={newRunSession} disabled={runBusy}>جلسة جديدة</button> : null}</div>{runTurns.length ? <div className="agent-run-history">{runTurns.map((turn, index) => <div className="agent-run-turn" key={`${index}-${turn.input.slice(0, 12)}`}><span className="agent-run-user">أنت: {turn.input}</span>{turn.output ? <AgentRichOutput content={turn.output} /> : <small>{turn.status === "running" ? "جارٍ التنفيذ…" : "لا توجد مخرجات"}</small>}</div>)}</div> : null}{pendingCapabilities.length ? <div className="agent-run-approval"><strong>موافقتك مطلوبة قبل التشغيل</strong><span>سيستخدم الوكيل: {pendingCapabilities.join("، ")}</span><button type="button" onClick={approveCapabilities}>السماح بهذه القدرات</button></div> : null}{runHistory.length ? <details className="agent-run-history-log"><summary>سجل التجارب ({runHistory.length})</summary>{runHistory.slice().reverse().slice(0, 8).map((run) => <div className="agent-run-history-entry" key={run.run_id}><span>{run.status} · {new Date(run.created_at * 1000).toLocaleString()}</span><small>{run.input.slice(0, 120)}</small><span>{run.duration_ms ? `${run.duration_ms}ms` : "—"}</span><span className="agent-run-stars">{[1, 2, 3, 4, 5].map((star) => <button type="button" key={star} aria-label={`تقييم ${star} من 5`} className={star <= (run.rating || 0) ? "selected" : ""} onClick={() => run.run_id && void evaluateRun(run.run_id, star)}>★</button>)}</span>{run.run_id ? <>{runShareLinks[run.run_id] ? <><a className="agent-run-share-link" href={runShareLinks[run.run_id].url} target="_blank" rel="noreferrer">فتح الرابط</a><button type="button" className="agent-run-revoke" onClick={() => void revokeRunShare(run.run_id!)}>إبطال</button></> : <button type="button" className="agent-run-share" onClick={() => void shareRun(run.run_id!)}>نسخ رابط القراءة فقط</button>}</> : null}</div>)}</details> : null}{(project.access_role === "owner" || project.access_role === "editor" || !project.access_role) ? <details className="agent-collaborators"><summary>التعاون والصلاحيات ({collaborators.length})</summary><div className="agent-collaborator-form"><input value={collaboratorId} onChange={(event) => setCollaboratorId(event.target.value)} placeholder="معرف المستخدم" aria-label="معرف المتعاون" /><select value={collaboratorRole} onChange={(event) => setCollaboratorRole(event.target.value as AgentCollaborator["role"])} aria-label="دور المتعاون"><option value="viewer">مشاهدة</option><option value="runner">تشغيل</option><option value="editor">تعديل وإدارة</option></select><button type="button" onClick={() => void saveCollaborator()}>إضافة</button></div>{collaborators.map((item) => <div className="agent-collaborator-row" key={item.user_id}><span>{item.user_id}</span><strong>{item.role}</strong><button type="button" onClick={() => void removeCollaborator(item.user_id)}>إزالة</button></div>)}{collaboratorError ? <small>{collaboratorError}</small> : null}</details> : null}{shareError ? <small className="agent-run-share-error">{shareError}</small> : null}<div className="agent-run-attachments"><label>مرفقات التجربة <input type="file" multiple accept=".txt,.md,.markdown,.json,.csv,.tsv,.py,.js,.tsx,.jsx,.png,.jpg,.jpeg,.webp" onChange={(event) => { void handleAttachments(event.target.files); event.currentTarget.value = ""; }} /></label>{runAttachments.length ? <div>{runAttachments.map((item) => <button type="button" key={item.name} onClick={() => removeAttachment(item.name)}>{item.name} ×</button>)}</div> : null}{attachmentError ? <small>{attachmentError}</small> : null}</div><textarea value={runInput} onChange={(event) => setRunInput(event.target.value)} maxLength={4000} placeholder="اكتب طلبًا لتجربة الوكيل…" aria-label="مدخل تجربة الوكيل" /><div className="agent-run-controls"><button type="button" onClick={() => void runAgent()} disabled={runBusy}>{runBusy ? "جارٍ التشغيل…" : "تشغيل التجربة"}</button>{runBusy ? <button type="button" className="agent-run-stop" onClick={stopAgent}>إيقاف التجربة</button> : null}</div>{runResult ? <div className={cn("agent-run-result", runResult.status)}><strong>{runResult.status === "running" ? "جارٍ بث المخرجات…" : runResult.status === "passed" ? "نجحت التجربة" : runResult.status === "blocked" ? "التجربة محجوبة" : runResult.status === "approval_required" ? "بانتظار الموافقة" : "فشلت التجربة"}{runResult.duration_ms ? ` · ${runResult.duration_ms}ms` : ""}</strong>{runResult.reason ? <span>{runResult.reason}</span> : null}{runOutput ? <AgentRichOutput content={runOutput} /> : null}</div> : null}</div> : null}
    <details className="agent-project-chat-center"><summary><Bot className="h-4 w-4" />كل تفاصيل الوكيل داخل المحادثة</summary><div className="agent-project-chat-grid"><div><strong>ملخص التنفيذ</strong><div className="agent-project-chat-timeline"><span className="is-done">✓ تعريف المشروع جاهز</span><span className={project.test?.status === "passed" ? "is-done" : ""}>{project.test?.status === "passed" ? "✓ فحص البيئة ناجح" : "• فحص البيئة"}</span><span>• التجربة التفاعلية متاحة أعلاه</span></div></div><div><strong>المخرجات والملفات</strong><div className="agent-project-chat-files">{project.files?.length ? project.files.slice(0, 8).map((file) => <a key={file} href={ticket ? agentProjectsApi.previewUrl(project.id, file, ticket) : previewUrl || undefined} target="_blank" rel="noreferrer"><FileText className="h-3.5 w-3.5" />{file}</a>) : <span>ستظهر الملفات بعد اكتمال التشغيل.</span>}</div></div></div><div className="agent-project-chat-metrics"><span>{runHistory.length} تجربة محفوظة</span><span>{collaborators.length} متعاون</span><span>{project.files?.length || 0} ملف ناتج</span><span>روابط آمنة لمدة 20 دقيقة</span></div></details>
    <footer className="website-result-footer"><div className="website-result-actions">
      {archiveUrl ? <a href={archiveUrl} className="website-result-action"><Download className="h-4 w-4" />تنزيل ZIP</a> : null}
    </div><span className="website-result-hint">الرابط يعرض الملفات المسموح بها لمدة 20 دقيقة، مع تنزيل ZIP، ولا يشغّل كود الوكيل للعامة.</span></footer>
  </section>;
}

export default function BubbleChatPage() {
  const [searchParams] = useSearchParams();
  const { profile: scopedProfile } = useContext(ProfileContext);
  const resumeParam = searchParams.get("resume");
  const newTaskParam = searchParams.get("new") === "1";
  const draftParam = searchParams.get("draft");
  const initialDraftStorageKey = `hermes.bubbles.draft.${resumeParam ?? draftParam ?? "unassigned"}`;
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState(() => {
    try { return window.localStorage.getItem(initialDraftStorageKey) ?? ""; } catch { return ""; }
  });
  // Keep the conversation as the primary surface, like modern AI assistants;
  // task details remain available through the header toggle when needed.
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [connectedRepository, setConnectedRepository] = useState<GitHubRepository | null>(null);
  const [connectionsOpen, setConnectionsOpen] = useState(false);
  const [githubRepositories, setGithubRepositories] = useState<GitHubRepository[]>([]);
  const [githubConfigured, setGithubConfigured] = useState(false);
  const [githubConnected, setGithubConnected] = useState(false);
  const [githubLogin, setGithubLogin] = useState("");
  const [githubBusy, setGithubBusy] = useState(false);
  const [githubMessage, setGithubMessage] = useState("");
  const draftStorageKey = `hermes.bubbles.draft.${resumeParam ?? draftParam ?? sessionId ?? "unassigned"}`;
  useEffect(() => {
    setConnectedRepository(null);
    let active = true;
    void getGitHubConnectionStatus().then((status) => {
      if (!active) return;
      setGithubConfigured(status.configured);
      setGithubConnected(status.connected);
      setGithubLogin(status.login);
    }).catch(() => {
      if (!active) return;
      setGithubConfigured(false);
      setGithubConnected(false);
      setGithubLogin("");
    });
    return () => { active = false; };
  }, [sessionId]);
  const [agentMode, setAgentMode] = useState<AgentMode>(() => readAgentModeValue(AGENT_MODE_PREFERENCE_KEY) ?? "standard");
  const agentModeRef = useRef<AgentMode>(agentMode);
  const [flexActive, setFlexActive] = useState(false);
  const flexActiveRef = useRef(false);
  const updateAgentMode = useCallback((mode: AgentMode) => { agentModeRef.current = mode; setAgentMode(mode); }, []);
  const updateFlexActive = useCallback((active: boolean) => { flexActiveRef.current = active; setFlexActive(active); }, []);
  const [cwd, setCwd] = useState("");
  const [lifecycle, dispatchLifecycle] = useReducer(agentLifecycleReducer, initialAgentLifecycle);
  const connection = lifecycle.connection;
  const taskStatus = lifecycle.task;
  const stopPending = lifecycle.stopPending;
  const setConnection = useCallback((state: AgentConnectionState) => dispatchLifecycle({ type: "connection.changed", state }), []);
  const startTask = useCallback(() => dispatchLifecycle({ type: "task.started" }), []);
  const setTaskStatus = useCallback((status: TaskStatus) => dispatchLifecycle({ type: "task.status", status }), []);
  const [, setReconnectAttempts] = useState(0);
  const [reconnectBusy, setReconnectBusy] = useState(false);
  const [error, setError] = useState<UserFacingError | null>(null);
  const [statusText, setStatusText] = useState("");
  const [modePickerOpen, setModePickerOpen] = useState(false);
  const [flexDialogOpen, setFlexDialogOpen] = useState(false);
  const [intentRouting, setIntentRouting] = useState(false);
  const modeButtonRef = useRef<HTMLButtonElement>(null);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [actionsOpen, setActionsOpen] = useState(false);
  const [topbarActionsOpen, setTopbarActionsOpen] = useState(false);
  const [chatSetup, setChatSetup] = useState<ChatSetup | null>(null);
  const [toast, setToast] = useState("");
  const [composerFocused, setComposerFocused] = useState(false);
  const [suggestionsVisible, setSuggestionsVisible] = useState(true);
  const [suggestionSeed, setSuggestionSeed] = useState(0);
  const [approval, setApproval] = useState<ApprovalRequest | null>(null);
  const [approvalBusy, setApprovalBusy] = useState<string | null>(null);
  const [approvalError, setApprovalError] = useState("");
  const [blockingPrompt, setBlockingPrompt] = useState<BlockingPrompt | null>(null);
  const [promptAnswer, setPromptAnswer] = useState("");
  const [activeGateway, setActiveGateway] = useState<GatewayClient | null>(null);
  const [preview, setPreview] = useState<PreviewState | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewWidth, setPreviewWidth] = useState(528);
  const [attachments, setAttachments] = useState<UploadedAttachment[]>([]);
  const [attachmentUpload, setAttachmentUpload] = useState<{ name: string; progress: number } | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [websiteProject, setWebsiteProject] = useState<WebsiteProject | null>(null);
  const [websiteBusy, setWebsiteBusy] = useState<WebsiteProjectAction>(null);
  const [websiteProgress, setWebsiteProgress] = useState<string | null>(null);
  const [apkProject, setApkProject] = useState<ApkProject | null>(null);
  const [apkBusy, setApkBusy] = useState(false);
  const [agentProject, setAgentProject] = useState<AgentProject | null>(null);
  const [agentBusy, setAgentBusy] = useState(false);
  const [voiceListening, setVoiceListening] = useState(false);
  const autoRepair = true;
  const [resumableTask, setResumableTask] = useState(false);
  const [checkpoint, setCheckpoint] = useState<TaskCheckpoint | null>(null);
  const gatewayRef = useRef<GatewayClient | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const transcriptRef = useRef<HTMLDivElement | null>(null);
  const stickToBottomRef = useRef(true);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const composerTextareaRef = useRef<HTMLTextAreaElement | null>(null);
  const draftHydratingRef = useRef(false);
  const assistantIdRef = useRef<string | null>(null);
  const assistantContentRef = useRef("");
  const pendingToolStartsRef = useRef<PendingToolStart[]>([]);
  const pendingToolResultsRef = useRef(new Map<string, { result: string; failed: boolean; diff?: string }>());
  const pendingToolDescriptionRef = useRef<string | null>(null);
  const casualRequestRef = useRef(false);
  const videoProductionInstructionRef = useRef("");
  const videoExecutionRequestedRef = useRef(false);
  const videoWorkflowRef = useRef<{ pipeline: string; stage: string; preflightStatus: string } | null>(null);
  const videoGenerationProofRef = useRef<Promise<VideoGenerationProof> | null>(null);
  const lastRequestRef = useRef<{ text: string; attachmentContext: string } | null>(null);
  const discardCheckpointOnCompletionRef = useRef(false);
  const autoRetryCountRef = useRef(0);
  const toolStartTimersRef = useRef<ReturnType<typeof setTimeout>[]>([]);
  const speechRecognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const progressEventsRef = useRef<Array<{ text: string; at: number }>>([]);
  const canSend = (draft.trim().length > 0 || attachments.length > 0) && connection === "ready" && !!sessionId && !attachmentUpload;
  const websiteProjectKey = (id: string) => `hermes.bubbles.website-project.${id}`;
  const websiteSessionKey = (id: string) => `hermes.bubbles.website-session.${id}`;
  const persistWebsiteProject = useCallback((project: WebsiteProject) => {
    setWebsiteProject(project);
    try {
      window.localStorage.setItem(websiteProjectKey(project.id), JSON.stringify(project));
      if (sessionId) window.localStorage.setItem(websiteSessionKey(sessionId), project.id);
    } catch { /* persistence is optional */ }
  }, [sessionId]);

  useEffect(() => {
    if (!sessionId || websiteProject) return;
    let cancelled = false;
    void (async () => {
      try {
        let restored: WebsiteProject | null = null;
        try {
          const savedId = window.localStorage.getItem(websiteSessionKey(sessionId));
          if (savedId) restored = await websiteProjectsApi.get(savedId);
        } catch { /* a session may not have a website project */ }
        if (!cancelled && restored) persistWebsiteProject(restored);
      } catch { /* a website project is optional for ordinary conversations */ }
    })();
    return () => { cancelled = true; };
  }, [sessionId, websiteProject, persistWebsiteProject]);

  useEffect(() => {
    const project = websiteProject;
    if (!project || !project.job_id || !["Generating", "Building", "Deploying"].includes(project.status)) {
      if (project?.status === "Preview ready" || project?.status === "Published" || project?.status === "Failed") setWebsiteProgress(null);
      return;
    }
    let cancelled = false;
    const labels: Record<string, string> = { Generating: "ينشئ الملفات ويطبق طلبك…", Building: "يبني الموقع ويتحقق من المعاينة…", Deploying: "ينشر الموقع ويتحقق من الرابط…" };
    setWebsiteProgress(labels[project.status] || "ينفذ المهمة…");
    const poll = async () => {
      try {
        const job = await websiteProjectsApi.getJob(project.id, project.job_id!);
        if (cancelled) return;
        if (job.status === "running") setWebsiteProgress(labels[project.status] || "ينفذ المهمة…");
        const next = await websiteProjectsApi.get(project.id);
        if (!cancelled) persistWebsiteProject(next);
      } catch { /* retain the current status and retry on the next interval */ }
    };
    void poll();
    const timer = window.setInterval(() => void poll(), 1200);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [websiteProject, persistWebsiteProject]);
  useEffect(() => {
    if (!apkProject || !["Generating", "Building", "Signing"].includes(apkProject.status)) return undefined;
    let cancelled = false;
    const poll = async () => {
      try { const next = await apkProjectsApi.get(apkProject.id); if (!cancelled) setApkProject(next); }
      catch { /* retain the current card during a transient worker restart */ }
    };
    void poll();
    const timer = window.setInterval(() => void poll(), 1200);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [apkProject]);
  const checkpointKey = (id: string) => `hermes.bubbles.checkpoint.${id}`;
  const persistCheckpoint = useCallback((id: string, next: TaskCheckpoint | null) => {
    try {
      if (next) window.localStorage.setItem(checkpointKey(id), JSON.stringify(next));
      else window.localStorage.removeItem(checkpointKey(id));
    } catch { /* persistence is optional */ }
    void authedFetch(`/api/ops/task-checkpoints/${encodeURIComponent(id)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: id, checkpoint: next }),
    }).catch(() => { /* localStorage remains the offline fallback */ });
    setCheckpoint(next);
    setResumableTask(Boolean(next));
  }, []);
  const readCheckpoint = useCallback((id: string): TaskCheckpoint | null => {
    try {
      const parsed = JSON.parse(window.localStorage.getItem(checkpointKey(id)) || "null");
      if (!parsed || typeof parsed.text !== "string" || !parsed.text.trim()) return null;
      return { text: parsed.text, startedAt: Number(parsed.startedAt) || Date.now(), updatedAt: Number(parsed.updatedAt) || Date.now(), autoRepair: parsed.autoRepair !== false, retryCount: Number(parsed.retryCount) || 0, status: parsed.status === "failed" ? "failed" : parsed.status === "paused" ? "paused" : "running", lastStep: typeof parsed.lastStep === "string" ? parsed.lastStep : undefined, lastError: typeof parsed.lastError === "string" ? parsed.lastError : undefined, videoPipeline: typeof parsed.videoPipeline === "string" ? parsed.videoPipeline : undefined, videoStage: typeof parsed.videoStage === "string" ? parsed.videoStage : undefined, videoPreflightStatus: typeof parsed.videoPreflightStatus === "string" ? parsed.videoPreflightStatus : undefined, videoArtifacts: Array.isArray(parsed.videoArtifacts) ? parsed.videoArtifacts.filter((item: unknown): item is string => typeof item === "string").slice(-20) : undefined, videoQaStatus: parsed.videoQaStatus === "passed" || parsed.videoQaStatus === "blocked" ? parsed.videoQaStatus : parsed.videoQaStatus === "pending" ? "pending" : undefined };
    } catch { return null; }
  }, []);
  const visibleSuggestions = useMemo(() => HOME_SUGGESTIONS
    .map((_, index) => HOME_SUGGESTIONS[(index + suggestionSeed) % HOME_SUGGESTIONS.length])
    .slice(0, 3), [suggestionSeed]);
  const visibleMessages = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    const filtered = !query ? messages : messages.filter((message) => message.content.toLowerCase().includes(query) || (message.tools ?? []).some((tool) => `${tool.name} ${tool.preview ?? ""} ${tool.result ?? ""}`.toLowerCase().includes(query)));
    // The gateway can emit a normal completion and a second completion carrying
    // the tool timeline. Render one assistant message, not a duplicate “answer
    // inside activity” card; preserve the timeline by merging it into the first.
    const merged: Message[] = [];
    const normalize = (value: string) => value.replace(/\s+/g, " ").trim();
    const genericStatus = "سأبدأ الآن بتنفيذ طلبك، وسأعرض لك التقدم أثناء العمل.";
    const isDuplicateAssistant = (left: Message, right: Message) => {
      const a = normalize(left.content);
      const b = normalize(right.content);
      if (!a || !b) return false;
      if (a === b || a.includes(b) || b.includes(a)) return Math.min(a.length, b.length) >= 48;
      // Some gateway turns split the work brief and final answer differently.
      // Treat them as one response when their substantial result paragraphs overlap.
      const resultMarker = /ما تغيّر|ما تم اختباره|النتيجة|تم إنشاء|تم تنفيذ|نجاح|completed/i;
      return resultMarker.test(a) && resultMarker.test(b) && (a.slice(-180) === b.slice(-180) || a.includes(b.slice(-120)) || b.includes(a.slice(-120)));
    };
    for (const originalMessage of filtered) {
      let message = originalMessage;
      if (message.role === "assistant") {
        const cleaned = message.content.replace(genericStatus, "").trim();
        // Keep an empty streaming bubble: Bubble renders the thinking orb while
        // the first visible text/tool event is still pending.
        if (!cleaned && !message.tools?.length && !message.plan && message.status !== "streaming") continue;
        if (cleaned !== message.content) message = { ...message, content: cleaned };
      }
      if (message.role !== "assistant" || !message.content.trim()) {
        merged.push(message);
        continue;
      }
      // Only coalesce an adjacent duplicate completion. Searching the whole
      // transcript lets a fresh short reply (for example "نعم، أسمعك") get
      // swallowed into an older, similar assistant response.
      const candidate = merged.at(-1);
      const previous = candidate?.role === "assistant" && isDuplicateAssistant(candidate, message) ? candidate : undefined;
      if (!previous) {
        merged.push({ ...message, tools: message.tools ? [...message.tools] : message.tools });
        continue;
      }
      const seenTools = new Set((previous.tools ?? []).map((tool) => tool.id));
      previous.tools = [...(previous.tools ?? []), ...(message.tools ?? []).filter((tool) => !seenTools.has(tool.id))];
      previous.plan = previous.plan || message.plan;
      previous.progress = [...(previous.progress ?? []), ...(message.progress ?? [])].slice(-40);
      previous.status = previous.status === "error" ? previous.status : message.status;
    }
    return merged;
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

    const offState = gateway.onState((state) => {
      if (state === "open") {
        setConnection("ready");
        setReconnectBusy(false);
        // A brief ticket/WebSocket hiccup during startup is not an actionable
        // chat error. Clear that transient banner once the first session opens.
        if (!sessionIdRef.current) setError(null);
      } else if (state === "error") {
        setReconnectBusy(false);
        // Do not flash a frightening disconnect banner before session.create /
        // session.resume has completed. The connection promise below still
        // records a real failure and the retry action remains available.
        if (sessionIdRef.current) setConnection("error");
        else setConnection("connecting");
      }
    });
    const offError = on<EventPayload>("error", (event) => {
      setTaskStatus("failed");
      const failure = friendlyError(textOf(event.payload?.message), "تعذر تنفيذ خطوة الوكيل.");
      setError(failure);
      updateAssistant((message) => ({
        ...message,
        content: isTechnicalProviderError(message.content)
          ? friendlyError(message.content, failure.message).message
          : message.content || failure.message,
        status: "error",
      }));
      assistantIdRef.current = null;
      setStatusText("");
      const failedId = sessionIdRef.current;
      if (failedId) {
        const current = readCheckpoint(failedId);
        const failureDetail = failure.technical || failure.message;
        const failedCheckpoint: TaskCheckpoint = { ...(current || { text: lastRequestRef.current?.text || "", startedAt: Date.now(), autoRepair }), updatedAt: Date.now(), retryCount: autoRetryCountRef.current, status: "failed", lastError: failureDetail };
        if (failedCheckpoint.text) persistCheckpoint(failedId, failedCheckpoint);
        if (autoRepair && autoRetryCountRef.current < 2 && lastRequestRef.current?.text) {
          autoRetryCountRef.current += 1;
          window.setTimeout(() => void sendMessage(lastRequestRef.current?.text, { suppressUserBubble: true, isAutoRetry: true, recoveryHint: recoveryHint(failureDetail) }), 350);
        }
      }
    });
    const offStart = on<EventPayload>("message.start", () => {
      startTask();
      if (videoExecutionRequestedRef.current) videoGenerationProofRef.current = null;
      const existing = assistantIdRef.current;
      const id = existing || `assistant-${Date.now()}`;
      assistantIdRef.current = id;
      assistantContentRef.current = "";
      pendingToolStartsRef.current = [];
      pendingToolResultsRef.current.clear();
      progressEventsRef.current = [];
      setMessages((current) => existing
        ? current.map((message) => message.id === existing ? { ...message, status: "streaming" as const } : message)
        : [...current, { id, role: "assistant", content: "", time: nowLabel(), status: "streaming", tools: [], progress: [] }]);
      setStatusText("Ethos is working…");
      // Do not carry a previous execution preview into a text-only reply.
      // An actual tool.start event opens the panel again when execution begins.
      setPreviewOpen(false);
      setPreview({ kind: "status", title: "Ethos is working", lines: ["Preparing response…"], live: true });
    });
    const saveProgress = (text: string) => {
      const session = sessionIdRef.current;
      if (!session || !text.trim()) return;
      const event = { text: text.trim(), at: Date.now() };
      if (progressEventsRef.current.at(-1)?.text === event.text) return;
      progressEventsRef.current = [...progressEventsRef.current, event].slice(-200);
      void authedFetch(`/api/ops/task-progress/${encodeURIComponent(session)}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: session, events: progressEventsRef.current }),
      }).catch(() => { /* local history remains the fallback */ });
    };
    const ensureAssistant = () => {
      if (assistantIdRef.current) return;
      const id = `assistant-${Date.now()}`;
      assistantIdRef.current = id;
      assistantContentRef.current = "";
      setMessages((current) => [...current, { id, role: "assistant" as const, content: "", time: nowLabel(), status: "streaming" as const, tools: [] }]);
    };
    const offDelta = on<EventPayload>("message.delta", (event) => {
      ensureAssistant();
      const text = textOf(event.payload?.text);
      assistantContentRef.current += text;
      updateAssistant((message) => ({ ...message, content: message.content + text }));
    });
    const offComplete = on<EventPayload>("message.complete", async (event) => {
      let completedStatus = taskStatusFromEvent(event.payload ?? {}) || "completed";
      let completedText = textOf(event.payload?.text) || assistantContentRef.current || (event.payload?.status === "error" ? "تعذر إكمال الرد." : "");
      if (videoExecutionRequestedRef.current && completedStatus === "completed") {
        const proof = await videoGenerationProofRef.current;
        if (!proof?.valid) {
          completedStatus = "failed";
          completedText = proof?.blocker || "توقّف تنفيذ الفيديو: لم يثبت استدعاء video_generate بنجاح مع مخرج قابل للتحقق. لم تكتمل المهمة.";
          setStatusText(completedText);
          videoWorkflowRef.current = videoWorkflowRef.current ? { ...videoWorkflowRef.current, stage: "blocked" } : null;
          const failedSessionId = sessionIdRef.current;
          if (failedSessionId) {
            const current = readCheckpoint(failedSessionId);
            const text = current?.text || lastRequestRef.current?.text || "";
            if (text) persistCheckpoint(failedSessionId, {
              ...(current || { text, startedAt: Date.now(), autoRepair, retryCount: autoRetryCountRef.current }),
              updatedAt: Date.now(), status: "failed", lastError: completedText,
              videoStage: "blocked", videoQaStatus: "blocked",
            });
          }
        } else if (sessionIdRef.current) {
          if (proof.artifact && !completedText.includes(proof.artifact)) {
            const outputLink = /^https:\/\//i.test(proof.artifact)
              ? `[فتح الفيديو المتحقق](${proof.artifact})`
              : `\`${proof.artifact}\``;
            completedText = `${completedText}${completedText.trim() ? "\n\n" : ""}مخرج الفيديو المتحقق (${proof.durationSeconds} ثانية): ${outputLink}`;
          }
          const current = readCheckpoint(sessionIdRef.current);
          if (current) persistCheckpoint(sessionIdRef.current, {
            ...current, updatedAt: Date.now(), videoStage: "verified",
            videoArtifacts: [...new Set([...(current.videoArtifacts || []), proof.artifact || ""])].filter(Boolean).slice(-20),
            videoQaStatus: "passed",
          });
        }
      }
      setTaskStatus(completedStatus);
      updateAssistant((message) => ({
        ...message,
        content: completedText || message.content,
        status: completedStatus === "failed" || completedStatus === "timeout" ? "error" : "complete",
      }));
      assistantContentRef.current = completedText;
      assistantIdRef.current = null;
      setStatusText("");
      if (discardCheckpointOnCompletionRef.current) {
        discardCheckpointOnCompletionRef.current = false;
        if (sessionIdRef.current) persistCheckpoint(sessionIdRef.current, null);
      } else if (sessionIdRef.current && ["stopped", "timeout", "failed"].includes(completedStatus)) {
        const current = readCheckpoint(sessionIdRef.current);
        const text = current?.text || lastRequestRef.current?.text || "";
        if (text) {
          persistCheckpoint(sessionIdRef.current, {
            ...(current || { text, startedAt: Date.now(), autoRepair, retryCount: autoRetryCountRef.current }),
            updatedAt: Date.now(),
            status: completedStatus === "failed" ? "failed" : "paused",
            lastError: completedStatus === "timeout" ? "انتهت مهلة تنفيذ المهمة." : current?.lastError,
          });
        }
      } else if (sessionIdRef.current) {
        persistCheckpoint(sessionIdRef.current, null);
      }
      setPreview((current) => current ? { ...current, live: false, lines: [...current.lines, "Response completed."] } : current);
    });
      const offStatus = on<EventPayload>("status.update", (event) => {
        const text = textOf(event.payload?.text);
        const nextTaskStatus = taskStatusFromEvent(event.payload ?? {});
        if (nextTaskStatus) setTaskStatus(nextTaskStatus);
        setStatusText(text);
        if (text) {
          saveProgress(text);
          updateAssistant((message) => {
            const previous = message.progress ?? [];
            if (previous.at(-1)?.text === text) return message;
            return { ...message, progress: [...previous, { text, at: Date.now() }].slice(-40) };
          });
          setPreview((current) => current ? { ...current, lines: [...current.lines, text].slice(-PREVIEW_LINE_LIMIT), live: true } : current);
        }
      });
    const offReasoning = on<EventPayload>("reasoning.available", () => {
      const text = "جارٍ التنفيذ";
      setStatusText(text);
      setPreview((current) => current ? { ...current, lines: [...current.lines, text].slice(-PREVIEW_LINE_LIMIT) } : current);
    });
    const offInterim = on<EventPayload>("message.interim", (event) => {
      const text = textOf(event.payload?.text).replace(/\s+/g, " ").trim();
      if (!text) return;
      if (casualRequestRef.current) return;
      // Older gateways did not set `planning: true` consistently. Recognize the
      // user-facing work brief by its content as well, so it is rendered as a
      // normal assistant message before the tool timeline rather than becoming
      // a tool description (or disappearing behind the generic “starting” status).
      const looksLikeWorkBrief = /خطة العمل|خطة التنفيذ|النتيجة المتوقعة|النجاح يعني|افتراض أمني|سأ(?:نشئ|تحقق|قرأ|فحص|تأكد).*(?:ثم|وإ|أن)/.test(text);
      if (event.payload?.planning !== true && !looksLikeWorkBrief) {
        pendingToolDescriptionRef.current = text;
        return;
      }
      ensureAssistant();
      const opening = (text
        .split(/\n\s*(?:(?:خطة(?: العمل| التنفيذ)?)|\d+[.)]|[-*•])\s*/i)[0] || text)
        .split(/\n+/)
        .map((line) => line.trim())
        .find(Boolean)
        ?.replace(/^(?:الافتتاحية|سأبدأ التنفيذ)\s*[:：-]\s*/i, "") || text;
      const hadContent = assistantContentRef.current.trim().length > 0;
      updateAssistant((message) => {
        if (message.content.trim()) return message;
        assistantContentRef.current = opening;
        return { ...message, content: opening };
      });
      if (!hadContent) {
        const queued = pendingToolStartsRef.current.splice(0);
        queued.forEach((tool) => publishToolStart(tool));
      }
    });
    const publishToolStart = (tool: PendingToolStart) => {
      const deferred = pendingToolResultsRef.current.get(tool.id);
      pendingToolResultsRef.current.delete(tool.id);
      setPreview({ kind: tool.kind, title: tool.name, lines: [tool.context || `Running ${tool.name}…`], live: !deferred, url: tool.url, filePath: tool.filePath });
      updateAssistant((message) => ({ ...message, tools: [...(message.tools ?? []), { id: tool.id, name: tool.name, description: tool.description, preview: tool.context, startedAt: Date.now(), status: deferred ? (deferred.failed ? "failed" : "complete") : "running", ...(deferred ? { result: deferred.result, diff: deferred.diff, durationMs: 0 } : {}) }] }));
    };
    const offToolStart = on<EventPayload>("tool.start", (event) => {
      const name = textOf(event.payload?.name) || "Tool";
      const description = textOf(event.payload?.description || event.payload?.label || event.payload?.title) || pendingToolDescriptionRef.current || "";
      pendingToolDescriptionRef.current = null;
      const context = textOf(event.payload?.context || event.payload?.args_text);
      const lower = `${name} ${context}`.toLowerCase();
      const kind: PendingToolStart["kind"] = lower.includes("browser") || lower.includes("web") ? "browser" : lower.includes("file") || lower.includes("edit") || lower.includes("code") ? "file" : "terminal";
      const candidateUrl = extractPreviewUrl(textOf(event.payload?.url || event.payload?.target_url || event.payload?.page_url) || JSON.stringify(event.payload ?? {}));
      const toolId = textOf(event.payload?.tool_id) || `tool-${Date.now()}`;
      const tool = { id: toolId, name, description, context, kind, url: candidateUrl, filePath: extractPreviewPath(context) || extractPreviewPath(textOf(event.payload?.path || event.payload?.file)) };
      setPreview({ kind, title: name, lines: [context || `Running ${name}…`], live: true, url: candidateUrl, filePath: tool.filePath });
      const stepText = `${name}${context ? ` — ${context}` : description ? ` — ${description}` : ""}`.replace(/\s+/g, " ").trim();
      saveProgress(`تشغيل الأداة: ${stepText}`);
      updateAssistant((message) => ({ ...message, progress: [...(message.progress ?? []), { text: `تشغيل الأداة: ${stepText}`, at: Date.now() }].slice(-40) }));
      if (assistantContentRef.current.trim()) publishToolStart(tool);
      else pendingToolStartsRef.current.push(tool);
    });
    const offToolComplete = on<EventPayload>("tool.complete", (event) => {
      const result = textOf(event.payload?.summary || event.payload?.result_text || event.payload?.result);
      const failed = toolResultFailed(event.payload ?? {}, result);
      const resultPayload = JSON.stringify(event.payload ?? {});
      const resultUrl = extractPreviewUrl(result) || extractPreviewUrl(resultPayload);
      const screenshotUrl = extractScreenshotUrl(result) || extractScreenshotUrl(resultPayload);
      const resultPath = extractPreviewPath(result) || extractPreviewPath(resultPayload);
      const toolId = textOf(event.payload?.tool_id);
      const completedName = textOf(event.payload?.name) || "الأداة";
      if (videoExecutionRequestedRef.current && completedName.trim().toLowerCase() === "video_generate") {
        const requestText = lastRequestRef.current?.text || "";
        videoGenerationProofRef.current = validateVideoGenerationResult(result, requestText, async (path) => {
          try {
            const response = await authedFetch(`/api/files/preview?path=${encodeURIComponent(path)}`, { method: "HEAD" });
            if (!response.ok) return false;
            const size = Number(response.headers.get("content-length")) || 0;
            const mime = (response.headers.get("content-type") || "").split(";")[0].toLowerCase();
            const extension = path.match(/\.(mp4|webm)$/i)?.[1]?.toLowerCase();
            return size > 0 && (mime === "video/mp4" || mime === "video/webm" || (mime === "application/octet-stream" && Boolean(extension)));
          } catch { return false; }
        });
        if (failed) videoGenerationProofRef.current = Promise.resolve({ valid: false, blocker: "فشل استدعاء video_generate؛ لم يُعتمد أي مخرج." });
      }
      const completionText = `${completedName}: ${toolResultSummary(result) || (failed ? "فشل التنفيذ" : "اكتمل التنفيذ")}`.replace(/\s+/g, " ").trim();
      saveProgress(`نتيجة الأداة: ${completionText}`);
      updateAssistant((message) => ({ ...message, progress: [...(message.progress ?? []), { text: `نتيجة الأداة: ${completionText}`, at: Date.now() }].slice(-40) }));
      pendingToolResultsRef.current.set(toolId, { result, failed, diff: textOf(event.payload?.inline_diff) || undefined });
      setPreview((current) => current ? { ...current, kind: resultUrl || screenshotUrl ? "browser" : resultPath ? "file" : current.kind, url: resultUrl || current.url, screenshotUrl: screenshotUrl || current.screenshotUrl, filePath: resultPath || current.filePath, lines: [...current.lines, result || (failed ? "Tool failed." : "Tool completed.")].slice(-PREVIEW_LINE_LIMIT), live: false } : current);
      if (sessionIdRef.current) {
        const current = readCheckpoint(sessionIdRef.current);
        const completedStep = textOf(event.payload?.name) || current?.lastStep;
        if (current) {
          const artifact = resultPath || resultUrl;
          const artifacts = artifact ? [...new Set([...(current.videoArtifacts || []), artifact])].slice(-20) : current.videoArtifacts;
          persistCheckpoint(sessionIdRef.current, { ...current, updatedAt: Date.now(), lastStep: completedStep, status: "running", videoStage: videoWorkflowRef.current ? completedStep : current.videoStage, videoArtifacts: artifacts, videoQaStatus: videoWorkflowRef.current && (completedName.toLowerCase().includes("qa") || completedName.toLowerCase().includes("verify")) ? (failed ? "blocked" : "passed") : current.videoQaStatus });
        }
      }
      updateAssistant((message) => ({ ...message, tools: (message.tools ?? []).map((tool) => {
        if (tool.id !== toolId) return tool;
        return { ...tool, status: failed ? "failed" : "complete", result, durationMs: Date.now() - tool.startedAt, diff: textOf(event.payload?.inline_diff) || undefined };
      }) }));
    });
    const offBrowserStreamStatus = on<EventPayload>("browser.stream.status", (event) => {
      const state = textOf(event.payload?.state) as PreviewState["streamState"];
      setPreview((current) => current ? {
        ...current,
        kind: "browser",
        live: state === "live",
        streamState: state,
        browserMetadata: {
          ...current.browserMetadata,
          url: textOf(event.payload?.url) || current.browserMetadata?.url,
          title: textOf(event.payload?.title) || current.browserMetadata?.title,
        },
      } : current);
    });
    const offBrowserStreamMetadata = on<EventPayload>("browser.stream.metadata", (event) => {
      setPreview((current) => current ? {
        ...current,
        kind: "browser",
        browserMetadata: {
          ...current.browserMetadata,
          url: textOf(event.payload?.url) || current.browserMetadata?.url,
          title: textOf(event.payload?.title) || current.browserMetadata?.title,
          event: textOf(event.payload?.event) || current.browserMetadata?.event,
          timestamp: Number(event.payload?.timestamp) || Date.now() / 1000,
        },
      } : current);
    });
    const offBrowserStreamFrame = on<EventPayload>("browser.stream.frame", (event) => {
      const data = textOf(event.payload?.data);
      if (!data) return;
      const mime = textOf(event.payload?.mime) || "image/jpeg";
      setPreview((current) => current ? {
        ...current,
        kind: "browser",
        live: true,
        streamState: "live",
        liveFrame: `data:${mime};base64,${data}`,
      } : current);
    });
    const offBrowserStreamAction = on<EventPayload>("browser.stream.action", (event) => {
      const action = textOf(event.payload?.action);
      if (!action) return;
      const labels: Record<string, string> = {
        navigate: "Agent is navigating",
        click: "Agent is clicking",
        type: "Agent is typing",
        press: "Agent is pressing a key",
        scroll: "Agent is scrolling",
        select: "Agent is selecting",
        hover: "Agent is moving the pointer",
        drag: "Agent is dragging",
      };
      setPreview((current) => current ? { ...current, kind: "browser", live: true, browserAction: labels[action] || `Agent is using ${action}` } : current);
    });
    const offBackground = on<EventPayload>("background.complete", (event) => setMessages((current) => [...current, { id: `background-${Date.now()}`, role: "system", content: textOf(event.payload?.text || event.payload?.summary) || "Background task completed", time: nowLabel(), status: "complete" }]));
    const offInfo = on<EventPayload>("session.info", (event) => {
      const payload = event.payload ?? {};
      setCwd(textOf(payload.cwd));
      const currentId = sessionIdRef.current;
      const savedMode = currentId ? readAgentModeValue(sessionModeKey(currentId)) : null;
      const reportedMode = agentModeFromReasoningEffort(payload.reasoning_effort);
      if (savedMode) updateAgentMode(savedMode);
      else if (reportedMode) updateAgentMode(reportedMode);
      if (currentId && readSessionFlexActive(currentId)) updateFlexActive(true);
    });
    const offApproval = on<EventPayload>("approval.request", (event) => {
      const payload = event.payload ?? {};
      const rawRisk = textOf(payload.risk || payload.severity).toLowerCase();
      const risk = ["low", "medium", "high", "critical"].includes(rawRisk)
        ? rawRisk as ApprovalRequest["risk"]
        : undefined;
      const rawResources = payload.resources || payload.files || payload.paths || payload.urls;
      const resources = Array.isArray(rawResources) ? rawResources.map(textOf).filter(Boolean).slice(0, 12) : [];
      setApproval({
        requestId: textOf(payload.request_id),
        description: textOf(payload.description) || "Ethos needs your approval before continuing.",
        command: textOf(payload.command) || undefined,
        tool: textOf(payload.tool || payload.name) || undefined,
        risk,
        scope: textOf(payload.scope || payload.context) || undefined,
        resources,
        choices: Array.isArray(payload.choices) ? payload.choices.map(textOf) : ["once", "session", "always", "deny"],
      });
      setApprovalBusy(null);
      setApprovalError("");
    });
    const makeBlockingPrompt = (kind: BlockingPrompt["kind"]) => (event: GatewayEvent<EventPayload>) => {
      const payload = event.payload ?? {};
      setBlockingPrompt({ kind, requestId: textOf(payload.request_id), question: textOf(payload.question || payload.prompt || payload.message) || "Ethos needs additional information to continue.", choices: Array.isArray(payload.choices) ? payload.choices.map(textOf).filter(Boolean) : undefined });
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
      const requestedSessionId = newTaskParam ? null : (resumeParam || storedSessionId);
      if (requestedSessionId) {
        try {
          response = await gateway.request<SessionCreateResponse>("session.resume", { session_id: requestedSessionId, profile: scopedProfile || "default", defer_history: false });
        } catch (reason) {
          if (requestedSessionId) throw reason;
          response = await gateway.request<SessionCreateResponse>("session.create", { source: "web-bubbles", close_on_disconnect: true, profile: scopedProfile || "default" });
        }
      } else {
        response = await gateway.request<SessionCreateResponse>("session.create", { source: "web-bubbles", close_on_disconnect: true, profile: scopedProfile || "default" });
      }
      if (cancelled) return;
      const id = response.session_id || null;
      sessionIdRef.current = id;
      setSessionId(id);
      const savedCheckpoint = id ? readCheckpoint(id) : null;
      setCheckpoint(savedCheckpoint);
      setResumableTask(Boolean(savedCheckpoint));
      if (id) {
        void authedFetch(`/api/ops/task-checkpoints/${encodeURIComponent(id)}`)
          .then((response) => response.ok ? response.json() as Promise<{ checkpoint?: TaskCheckpoint | null }> : null)
          .then((payload) => {
            const remote = payload?.checkpoint;
            if (remote?.text) {
              persistCheckpoint(id, remote);
            }
          })
          .catch(() => { /* server checkpoint is optional during upgrades */ });
      }
      autoRetryCountRef.current = savedCheckpoint?.retryCount ?? 0;
      try { if (id) window.localStorage.setItem("hermes.bubbles.session", id); } catch { /* storage may be unavailable */ }
      const savedMode = id ? readAgentModeValue(sessionModeKey(id)) : null;
      const preferredMode = readAgentModeValue(AGENT_MODE_PREFERENCE_KEY);
      const modeResolution = resolveAgentMode({
        savedMode,
        reportedEffort: response.info?.reasoning_effort,
        preferredMode,
        isResuming: Boolean(requestedSessionId),
      });
      updateAgentMode(modeResolution.mode);
      updateFlexActive(id ? readSessionFlexActive(id) : false);
      if (id && modeResolution.applyToSession) {
        try {
          await gateway.request("config.set", {
            session_id: id,
            key: "reasoning",
            value: AGENT_MODE_PROFILES[modeResolution.mode].reasoningEffort,
          });
        } catch { /* preserve access to chat if an older gateway cannot set a session mode */ }
      }
      setCwd(response.info?.cwd || "");
      let historySource = response.messages ?? [];
      const hasVisibleHistory = historySource.some((item) =>
        (item.role === "user" || item.role === "assistant") && sessionMessageText(item).trim(),
      );
      if (requestedSessionId && !hasVisibleHistory) {
        try {
          const stored = await api.getSessionMessages(requestedSessionId, scopedProfile || "default");
          historySource = stored.messages;
        } catch {
          // Older server builds may not expose the REST fallback.
        }
      }
      const history = historySource
        .filter((item) => item.role === "user" || item.role === "assistant")
        .map((item, index) => ({
          id: `history-${item.id ?? index}`,
          role: item.role as "user" | "assistant",
          content: sessionMessageText(item),
          time: "",
          status: "complete" as const,
          tools: sessionMessageTools(item),
          progress: [],
        }));
      let restoredHistory = history;
      if (requestedSessionId && !history.some((message) => (message.tools ?? []).length > 0 || (message.progress ?? []).length > 0)) {
        try {
          const cached = JSON.parse(window.localStorage.getItem(`hermes.bubbles.history.${requestedSessionId}`) || "null");
          if (Array.isArray(cached) && cached.some((message) => (Array.isArray(message?.tools) && message.tools.length > 0) || (Array.isArray(message?.progress) && message.progress.length > 0))) {
            restoredHistory = cached
              .filter((message) => message && (message.role === "user" || message.role === "assistant"))
              .map((message, index) => ({
                id: String(message.id ?? `cached-${index}`),
                role: message.role as "user" | "assistant",
                content: String(message.content ?? ""),
                time: String(message.time ?? ""),
                status: "complete" as const,
                tools: Array.isArray(message.tools) ? message.tools as ToolActivity[] : [],
                progress: Array.isArray(message.progress) ? message.progress.filter((item: unknown): item is { text: string; at: number } => Boolean(item && typeof item === "object" && typeof (item as { text?: unknown }).text === "string")) : [],
              }));
          }
        } catch { /* cached history is optional */ }
      }
      setMessages(restoredHistory);
      if (id) {
        void authedFetch(`/api/ops/task-progress/${encodeURIComponent(id)}`)
          .then((response) => response.ok ? response.json() as Promise<{ events?: Array<{ text?: unknown; at?: unknown }> }> : null)
          .then((payload) => {
            const events = (payload?.events ?? []).filter((event): event is { text: string; at: number } => typeof event?.text === "string").map((event) => ({ text: event.text, at: Number(event.at) || Date.now() }));
            if (!events.length) return;
            progressEventsRef.current = events;
            setMessages((current) => {
              const index = [...current].map((message) => message.role).lastIndexOf("assistant");
              if (index < 0) return current;
              return current.map((message, messageIndex) => messageIndex === index ? { ...message, progress: [...(message.progress ?? []), ...events].slice(-200) } : message);
            });
          })
          .catch(() => { /* local history remains available */ });
      }
    }).catch((reason: unknown) => {
      if (!cancelled) {
        const detail = reason instanceof Error ? reason.message : textOf(reason);
        // Initial connection failures are kept quiet until a session exists;
        // this prevents a transient startup race from looking like a chat
        // failure. A user can still retry from a real post-session failure.
        setConnection("connecting");
        if (sessionIdRef.current) setError({ message: detail || "تعذر الاتصال بـ Ethos حاليًا." });
        else setError(null);
      }
    });

    return () => { cancelled = true; toolStartTimersRef.current.forEach(clearTimeout); toolStartTimersRef.current = []; offState(); offError(); offStart(); offDelta(); offComplete(); offStatus(); offReasoning(); offInterim(); offToolStart(); offToolComplete(); offBrowserStreamStatus(); offBrowserStreamMetadata(); offBrowserStreamFrame(); offBrowserStreamAction(); offBackground(); offInfo(); offApproval(); offClarify(); offSudo(); offSecret(); gateway.close(); gatewayRef.current = null; setActiveGateway(null); };
  }, [newTaskParam, resumeParam, scopedProfile, updateAssistant, updateAgentMode, updateFlexActive, autoRepair, persistCheckpoint, readCheckpoint, setConnection, setTaskStatus, startTask]);

  useEffect(() => {
    if (!sessionId || !messages.some((message) => (message.tools ?? []).length > 0 || (message.progress ?? []).length > 0)) return;
    try { window.localStorage.setItem(`hermes.bubbles.history.${sessionId}`, JSON.stringify(messages.slice(-40))); } catch { /* local history is optional */ }
  }, [messages, sessionId]);

  useEffect(() => {
    if (!stickToBottomRef.current) return;
    const transcript = transcriptRef.current;
    if (!transcript) return;
    window.requestAnimationFrame(() => { transcript.scrollTop = transcript.scrollHeight; });
  }, [messages]);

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
      ? `Help me connect Ethos to ${chatSetup.service || "Telegram"}. Ask me for any credentials or permissions you need, and do not finalize the connection without my approval.`
      : `Create a scheduled task${chatSetup.task ? ` to ${chatSetup.task}` : ""}${chatSetup.timing ? `, running ${chatSetup.timing}` : ""}. Show me the final schedule and ask for approval before activating it.`;
    setDraft(text);
    setChatSetup(null);
  }

  async function attachFile(file: File) {
    if (!sessionId || connection !== "ready") return;
    const maxBytes = 25 * 1024 * 1024;
    if (file.size > maxBytes) {
      setError({ message: `حجم ${file.name} أكبر من الحد المسموح (25 MB).` });
      return;
    }
    setAttachmentUpload({ name: file.name, progress: 8 });
    try {
      const dataUrl = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ""));
        reader.onerror = () => reject(reader.error || new Error("Could not read file"));
        reader.readAsDataURL(file);
      });
      setAttachmentUpload({ name: file.name, progress: 55 });
      const safeName = file.name.replace(/[^A-Za-z0-9._-]+/g, "_").replace(/^\.+/, "") || "attachment";
      const uploadPath = `${cwd || "/home/ubuntu/hermes-agent"}/.hermes-uploads/${Date.now()}-${safeName}`;
      const result = await fetchJSON<{ path?: string; entry?: { size?: number } }>("/api/files/upload", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: uploadPath, data_url: dataUrl, overwrite: true }),
      });
      setAttachmentUpload({ name: file.name, progress: 92 });
      const storedPath = result.path || uploadPath;
      setAttachments((current) => [...current, { name: file.name, path: storedPath, size: result.entry?.size ?? file.size }]);
      setError(null);
    } catch (reason: unknown) {
      setError(friendlyError(reason, "تعذر إرفاق الملف."));
    } finally {
      setAttachmentUpload(null);
    }
  }
  async function attachFiles(files: FileList | File[]) {
    const selected = Array.from(files).slice(0, 8);
    if (Array.from(files).length > selected.length) setError({ message: "يمكن إرفاق 8 ملفات كحد أقصى في المرة الواحدة." });
    for (const file of selected) await attachFile(file);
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
  async function waitForWebsiteProject(project: WebsiteProject, progress: string): Promise<WebsiteProject> {
    let current = project;
    // Keep the client-side cap aligned with the server's 30-minute OpenCode
    // timeout; otherwise the UI reports a timeout while the worker is still
    // creating files.
    for (let attempt = 0; attempt < 1800; attempt += 1) {
      if (["Preview ready", "Published"].includes(current.status)) return current;
      // Generation intentionally produces a Draft first; the caller then starts
      // the separate build stage. Do not wait for a preview that generation does
      // not create itself.
      if (current.status === "Draft" && progress.includes("ينشئ الملفات")) return current;
      // A paused job is a deliberate user action, not an in-flight state.
      // Return immediately so callers do not keep polling for two minutes and
      // accidentally start the next pipeline stage while the user is paused.
      if (current.status === "Paused") return current;
      if (current.status === "Failed") throw new Error(current.last_error || "Website task failed");
      setWebsiteProgress(progress);
      await new Promise((resolve) => window.setTimeout(resolve, 1000));
      current = await websiteProjectsApi.get(project.id);
      persistWebsiteProject(current);
    }
    throw new Error("انتهت مهلة تنفيذ مهمة الموقع. يمكنك إعادة المحاولة.");
  }
  async function runWebsiteBuilderRequest(instruction: string) {
    if (websiteBusy || !instruction.trim()) return;
    const createNewProject = !websiteProject;
    const userId = `website-user-${Date.now()}`;
    const assistantId = `website-assistant-${Date.now()}`;
    setWebsiteBusy("refresh");
    setWebsiteProgress("يبدأ الوكيل تنفيذ طلبك…");
    setError(null);
    setMessages((current) => [...current,
      { id: userId, role: "user", content: instruction, time: nowLabel(), status: "complete" },
      { id: assistantId, role: "assistant", content: "سأبني الموقع داخل هذه المحادثة، ثم أجهز المعاينة لك.", time: nowLabel(), status: "streaming" },
    ]);
    try {
      // A fresh creation request must never mutate the previous card's project.
      // Only non-creation instructions (explicit follow-up edits) reuse it.
      const draftProject = !createNewProject && websiteProject
        ? await websiteProjectsApi.agentEdit(websiteProject.id, instruction, true)
        : await websiteProjectsApi.generate((await websiteProjectsApi.create(instruction)).id, instruction, true);
      persistWebsiteProject(draftProject);
      const generated = await waitForWebsiteProject(draftProject, "ينشئ الملفات ويجهز البناء…");
      if (generated.status === "Paused") {
        setMessages((current) => current.map((message) => message.id === assistantId
          ? { ...message, content: "أوقفت مهمة الموقع مؤقتًا. اضغط Resume للمتابعة من المرحلة الحالية.", status: "complete" }
          : message));
        return;
      }
      const building = await websiteProjectsApi.build(generated.id, false);
      persistWebsiteProject(building);
      const built = await waitForWebsiteProject(building, "يبني الموقع ويتحقق من المعاينة…");
      if (built.status === "Paused") {
        setMessages((current) => current.map((message) => message.id === assistantId
          ? { ...message, content: "أوقفت مهمة الموقع مؤقتًا أثناء البناء. اضغط Resume للمتابعة.", status: "complete" }
          : message));
        return;
      }
      setWebsiteProgress(null);
      const completionMessage = built.generation_fallback
        ? `تعذر الوصول إلى مولّد المواقع، لذلك جهزت معاينة احتياطية مرتبطة بطلبك باسم ${built.name}. لم أعتبرها إنشاءً نهائيًا؛ أعد المحاولة عندما تتوفر خدمة التوليد أو اطلب تعديل المعاينة الحالية. رابط المعاينة المؤقت متاح للنسخ من البطاقة أدناه.`
        : `تم إنشاء الموقع وتجهيز المعاينة: ${built.name}. رابط المعاينة المؤقت متاح للنسخ من البطاقة أدناه، وتستمر صلاحيته 20 دقيقة. يمكنك طلب أي تعديل هنا مباشرة.`;
      setMessages((current) => current.map((message) => message.id === assistantId
        ? { ...message, content: completionMessage, status: "complete" }
        : message));
    } catch (reason: unknown) {
      const message = reason instanceof Error ? reason.message : "تعذر إنشاء الموقع";
      setError({ message });
      setMessages((current) => current.map((item) => item.id === assistantId
        ? { ...item, content: `تعذر إنشاء الموقع: ${message}`, status: "error" }
        : item));
    } finally {
      setWebsiteBusy(null);
    }
  }
  async function refreshWebsiteProject() {
    if (!websiteProject || websiteBusy) return;
    setWebsiteBusy("refresh");
    try {
      persistWebsiteProject(await websiteProjectsApi.get(websiteProject.id));
      setError(null);
    } catch (reason: unknown) {
      setError(friendlyError(reason, "تعذر تحديث حالة الموقع."));
    } finally {
      setWebsiteBusy(null);
    }
  }
  async function buildWebsiteProject() {
    if (!websiteProject || websiteBusy) return;
    setWebsiteBusy("refresh");
    setWebsiteProgress("يبني الموقع ويتحقق من المعاينة…");
    try {
      // Building is bounded and the user explicitly requested a preview. Keep this
      // action synchronous so the card receives Preview ready instead of a stale
      // Draft/Building snapshot from the process-local queue.
      const built = await websiteProjectsApi.build(websiteProject.id, false);
      persistWebsiteProject(built);
      setWebsiteProgress(null);
      setError(null);
    }
    catch (reason: unknown) { setError(friendlyError(reason, "تعذر بناء المعاينة.")); }
    finally { setWebsiteBusy(null); }
  }
  async function publishWebsiteProject() {
    if (!websiteProject || websiteBusy || websiteProject.published_url) return;
    setWebsiteBusy("publish");
    setWebsiteProgress("ينشر الموقع ويتحقق من الرابط…");
    try {
      persistWebsiteProject(await websiteProjectsApi.deploy(websiteProject.id));
      setWebsiteProgress(null);
      setError(null);
    } catch (reason: unknown) {
      setError(friendlyError(reason, "تعذر نشر الموقع."));
    } finally {
      setWebsiteBusy(null);
    }
  }
  async function retryWebsiteProject() {
    if (!websiteProject || websiteBusy) return;
    if (websiteProject.job_id && ["Failed", "Paused"].includes(websiteProject.status)) {
      setWebsiteBusy("retry");
      try { persistWebsiteProject(await websiteProjectsApi.retryJob(websiteProject.id, websiteProject.job_id)); setWebsiteProgress("أعيد تشغيل المرحلة المتوقفة…"); }
      catch (reason: unknown) { setError(friendlyError(reason, "تعذر إعادة تشغيل المهمة.")); }
      finally { setWebsiteBusy(null); }
      return;
    }
    await runWebsiteBuilderRequest(websiteProject.prompt || "حسّن الموقع مع الحفاظ على الملفات الحالية");
  }
  async function pauseWebsiteProject() {
    if (!websiteProject?.job_id || websiteBusy) return;
    setWebsiteBusy("pause");
    try { persistWebsiteProject(await websiteProjectsApi.pauseJob(websiteProject.id, websiteProject.job_id)); setWebsiteProgress("تم إيقاف المهمة مؤقتًا."); }
    catch (reason: unknown) { setError(friendlyError(reason, "تعذر إيقاف المهمة.")); }
    finally { setWebsiteBusy(null); }
  }
  async function cancelWebsiteProject() {
    if (!websiteProject?.job_id || websiteBusy) return;
    setWebsiteBusy("cancel");
    try { persistWebsiteProject(await websiteProjectsApi.cancelJob(websiteProject.id, websiteProject.job_id)); setWebsiteProgress("تم إلغاء المهمة وإيقاف العامل."); }
    catch (reason: unknown) { setError(friendlyError(reason, "تعذر إلغاء المهمة.")); }
    finally { setWebsiteBusy(null); }
  }
  async function resumeWebsiteProject() {
    if (!websiteProject?.job_id || websiteBusy) return;
    setWebsiteBusy("resume");
    try { persistWebsiteProject(await websiteProjectsApi.resumeJob(websiteProject.id, websiteProject.job_id)); setWebsiteProgress("استؤنفت المهمة…"); }
    catch (reason: unknown) { setError(friendlyError(reason, "تعذر استئناف المهمة.")); }
    finally { setWebsiteBusy(null); }
  }
  async function rollbackWebsiteProject(version: string) {
    if (!websiteProject || websiteBusy) return;
    setWebsiteBusy("refresh");
    try {
      persistWebsiteProject(await websiteProjectsApi.rollback(websiteProject.id, version));
      setError(null);
    } catch (reason: unknown) {
      setError(friendlyError(reason, "تعذر التراجع إلى الإصدار المحدد."));
    } finally {
      setWebsiteBusy(null);
    }
  }
  function requestWebsiteEdit() {
    setDraft("أضف صفحة أسعار واجعل التصميم أكثر فخامة");
    setComposerFocused(true);
  }
  async function runApkBuilderRequest(instruction: string) {
    if (apkBusy || !instruction.trim()) return;
    const userId = `apk-user-${Date.now()}`;
    const assistantId = `apk-assistant-${Date.now()}`;
    setApkBusy(true);
    setError(null);
    setMessages((current) => [...current,
      { id: userId, role: "user", content: instruction, time: nowLabel(), status: "complete" },
      { id: assistantId, role: "assistant", content: "سأحوّل طلبك إلى تطبيق Android، وسيقوم OpenCode بإنشاء المشروع قبل البناء والمعاينة.", time: nowLabel(), status: "streaming" },
    ]);
    try {
      const created = await apkProjectsApi.create(instruction);
      setApkProject(created);
      const generated = await apkProjectsApi.generate(created.id);
      setApkProject(generated);
      setMessages((current) => current.map((message) => message.id === assistantId
        ? { ...message, content: "اكتمل إنشاء مشروع Android بواسطة OpenCode. أبدأ الآن بناء Debug APK…", status: "streaming" }
        : message));
      let current = generated;
      for (let attempt = 0; attempt < 1800 && ["Generating"].includes(current.status); attempt += 1) {
        await new Promise((resolve) => window.setTimeout(resolve, 1000));
        current = await apkProjectsApi.get(created.id);
        setApkProject(current);
      }
      if (current.status === "Failed") throw new Error(current.last_error || "فشل توليد مشروع Android");
      const building = await apkProjectsApi.build(created.id);
      setApkProject(building);
      current = building;
      for (let attempt = 0; attempt < 900 && current.status === "Building"; attempt += 1) {
        await new Promise((resolve) => window.setTimeout(resolve, 1000));
        current = await apkProjectsApi.get(created.id);
        setApkProject(current);
      }
      if (current.status === "Failed") throw new Error(current.last_error || "فشل بناء APK");
      setMessages((messages) => messages.map((message) => message.id === assistantId
        ? { ...message, content: `تم تجهيز Debug APK للتطبيق ${current.name}. يمكنك مراجعة المعاينة أو تنزيل الملف من البطاقة أدناه.`, status: "complete" }
        : message));
    } catch (reason: unknown) {
      const message = reason instanceof Error ? reason.message : "تعذر إنشاء تطبيق Android";
      setError({ message });
      setMessages((messages) => messages.map((item) => item.id === assistantId
        ? { ...item, content: `تعذر إنشاء تطبيق Android: ${message}`, status: "error" }
        : item));
    } finally {
      setApkBusy(false);
    }
  }
  async function refreshApkProject() {
    if (!apkProject || apkBusy) return;
    try { setApkProject(await apkProjectsApi.get(apkProject.id)); setError(null); }
    catch (reason: unknown) { setError(friendlyError(reason, "تعذر تحديث حالة تطبيق Android.")); }
  }
  async function buildApkProject() {
    if (!apkProject || apkBusy) return;
    setApkBusy(true);
    try { setApkProject(await apkProjectsApi.build(apkProject.id)); }
    catch (reason: unknown) { setError(friendlyError(reason, "تعذر بدء بناء APK.")); }
    finally { setApkBusy(false); }
  }
  async function retryApkProject() {
    if (!apkProject || apkBusy) return;
    if (apkProject.status === "Failed") {
      setApkBusy(true);
      try { setApkProject(await apkProjectsApi.generate(apkProject.id)); }
      catch (reason: unknown) { setError(friendlyError(reason, "تعذر إعادة توليد تطبيق Android.")); }
      finally { setApkBusy(false); }
    }
  }
  async function releaseApkProject() {
    if (!apkProject || apkBusy || apkProject.status !== "Ready") return;
    setApkBusy(true);
    try { setApkProject(await apkProjectsApi.release(apkProject.id, "1.0.0")); }
    catch (reason: unknown) { setError(friendlyError(reason, "تعذر بدء توقيع Release APK.")); }
    finally { setApkBusy(false); }
  }
  function toggleVoiceInput() {
    if (voiceListening) {
      speechRecognitionRef.current?.stop();
      setVoiceListening(false);
      return;
    }
    const speechWindow = window as typeof window & { SpeechRecognition?: new () => SpeechRecognitionLike; webkitSpeechRecognition?: new () => SpeechRecognitionLike };
    const Recognition = speechWindow.SpeechRecognition || speechWindow.webkitSpeechRecognition;
    if (!Recognition) {
      setToast("الإدخال الصوتي غير مدعوم في هذا المتصفح");
      return;
    }
    const recognition = new Recognition();
    recognition.lang = document.documentElement.lang?.startsWith("ar") ? "ar-SA" : "en-US";
    recognition.interimResults = false;
    recognition.continuous = false;
    recognition.onresult = (event) => {
      const transcript = Array.from(event.results).map((result) => result[0]?.transcript || "").join(" ").trim();
      if (transcript) setDraft((current) => `${current}${current.trim() ? " " : ""}${transcript}`);
    };
    recognition.onend = () => { setVoiceListening(false); speechRecognitionRef.current = null; };
    recognition.onerror = () => { setVoiceListening(false); speechRecognitionRef.current = null; setToast("تعذر التقاط الصوت. تحقق من إذن الميكروفون وحاول مرة أخرى."); };
    speechRecognitionRef.current = recognition;
    setVoiceListening(true);
    recognition.start();
  }
  async function runAgentBuilderRequest(instruction: string) {
    if (agentBusy || !instruction.trim()) return;
    const userId = `agent-user-${Date.now()}`;
    const assistantId = `agent-assistant-${Date.now()}`;
    setAgentBusy(true);
    setError(null);
    setMessages((current) => [...current,
      { id: userId, role: "user", content: instruction, time: nowLabel(), status: "complete" },
      { id: assistantId, role: "assistant", content: "سأحوّل طلبك إلى وكيل مخصص، ثم أشغله وأختبره باستخدام اعتماد متاح في بيئة التشغيل إن وُجد.", time: nowLabel(), status: "streaming" },
    ]);
    try {
      const created = await agentProjectsApi.create(instruction);
      setAgentProject(created);
      setMessages((current) => current.map((message) => message.id === assistantId
        ? { ...message, content: `تم إنشاء مشروع الوكيل ${created.name}. أختبر الآن نقطة التشغيل والأدوات المطلوبة…`, status: "streaming" }
        : message));
      const tested = await agentProjectsApi.test(created.id, true);
      setAgentProject(tested.project);
      const result = tested.test;
      const completion = result.status === "passed"
        ? `اكتمل إنشاء واختبار الوكيل ${tested.project.name} بنجاح. استخدمت اعتماد ${result.provider || "متاح"} للاختبار فقط، ولم يتم حفظ المفتاح داخل المشروع.`
        : result.status === "blocked"
          ? `تم إنشاء الوكيل ${tested.project.name}، لكن لم أجد اعتمادًا مناسبًا ومصرحًا به في بيئة التشغيل، لذلك لم أبدأ اختبارًا وهميًا.`
          : `تم إنشاء الوكيل ${tested.project.name}، لكن فشل الاختبار: ${result.reason || result.stderr || "راجع نتيجة الاختبار في بطاقة الوكيل."}`;
      setMessages((current) => current.map((message) => message.id === assistantId
        ? { ...message, content: completion, status: result.status === "failed" ? "error" : "complete" }
        : message));
    } catch (reason: unknown) {
      const message = reason instanceof Error ? reason.message : "تعذر إنشاء الوكيل";
      setError({ message });
      setMessages((current) => current.map((item) => item.id === assistantId
        ? { ...item, content: `تعذر إنشاء الوكيل: ${message}`, status: "error" }
        : item));
    } finally {
      setAgentBusy(false);
    }
  }

  function reportVideoBlocker(text: string, blocker: string, intent: TaskIntent, suppressUserBubble = false, preflightStatus = "blocked") {
    if (!suppressUserBubble) {
      setMessages((current) => [...current,
        { id: `user-${Date.now()}`, role: "user", content: text, time: nowLabel(), status: "complete" },
        { id: `video-blocked-${Date.now()}`, role: "assistant", content: blocker, time: nowLabel(), status: "error" },
      ]);
    } else {
      setMessages((current) => [...current, { id: `video-blocked-${Date.now()}`, role: "assistant", content: blocker, time: nowLabel(), status: "error" }]);
    }
    setDraft("");
    setTaskStatus("failed");
    setStatusText(blocker);
    setError({ message: blocker });
    videoExecutionRequestedRef.current = false;
    videoWorkflowRef.current = { pipeline: intent.pipeline || "auto", stage: "blocked", preflightStatus };
    videoProductionInstructionRef.current = "";
    if (sessionId) {
      const current = readCheckpoint(sessionId);
      persistCheckpoint(sessionId, {
        ...(current || { text, startedAt: Date.now(), autoRepair, retryCount: autoRetryCountRef.current }),
        text, updatedAt: Date.now(), status: "failed", lastError: blocker,
        videoPipeline: intent.pipeline || "auto", videoStage: "blocked", videoPreflightStatus: preflightStatus, videoQaStatus: "blocked",
      });
    }
  }

  async function selectAgentMode(mode: AgentMode) {
    const gateway = activeGateway ?? gatewayRef.current;
    const id = sessionId;
    if (!gateway || !id || turnRunning) return;
    try {
      await gateway.request("config.set", {
        session_id: id,
        key: "reasoning",
        value: AGENT_MODE_PROFILES[mode].reasoningEffort,
      });
      updateAgentMode(mode);
      try {
        window.localStorage.setItem(sessionModeKey(id), mode);
        window.localStorage.setItem(AGENT_MODE_PREFERENCE_KEY, mode);
      } catch { /* the gateway session setting remains authoritative for this conversation */ }
      setModePickerOpen(false);
      setError(null);
    } catch (reason: unknown) {
      setError({ message: friendlyError(reason, "تعذر تطبيق مستوى الوكيل على هذه المحادثة.").message });
    }
  }

  function markFlexApplied(previous: { model: string; provider: string }) {
    const id = sessionId;
    if (!id) throw new Error("لا توجد محادثة نشطة لتفعيل Flex.");
    try {
      if (!flexActiveRef.current && previous.model.trim()) {
        window.localStorage.setItem(sessionFlexBaseKey(id), JSON.stringify({ model: previous.model, provider: previous.provider }));
      }
      window.localStorage.setItem(sessionFlexKey(id), "1");
    } catch {
      // Keep the current session fail-closed even if local persistence is unavailable.
      setError({ message: "تم تفعيل Flex لهذه الجلسة، لكن تعذر حفظ حالته محلياً؛ سيظل إنشاء الفيديو محظوراً حتى إعادة تحميل الصفحة." });
    }
    updateFlexActive(true);
    setFlexDialogOpen(false);
  }

  async function resetFlexRuntime() {
    const gateway = activeGateway ?? gatewayRef.current;
    const id = sessionId;
    if (!gateway || !id) throw new Error("لا توجد محادثة نشطة.");
    const previous = readFlexBaseRuntime(id);
    if (!previous?.model.trim()) throw new Error("لم يُحفظ نموذج افتراضي يمكن الرجوع إليه لهذه المحادثة.");
    const value = previous.provider.trim() ? `${previous.model} --provider ${previous.provider}` : previous.model;
    const result = await gateway.request<{ confirm_required?: boolean }>("config.set", {
      session_id: id,
      key: "model",
      value,
      confirm_expensive_model: true,
    });
    if (result.confirm_required) throw new Error("تعذر تأكيد الرجوع إلى الإعداد الافتراضي.");
    try {
      window.localStorage.removeItem(sessionFlexKey(id));
      window.localStorage.removeItem(sessionFlexBaseKey(id));
    } catch { /* returning to the base model still takes effect for this session */ }
    updateFlexActive(false);
    setError(null);
  }

  async function inspectVideoReadiness(gateway: GatewayClient, currentSessionId: string, intent: TaskIntent): Promise<{ preflight: VideoPreflight | null; blocker: string | null }> {
    try {
      const preflight = await checkVideoPreflight(intent);
      const videoCheck = preflight.checks.find((check) => check.name === "video_generation");
      if (!videoCheck || videoCheck.status !== "ready" || preflight.status === "needs_configuration") {
        return { preflight, blocker: videoExecutionPreflightBlocker(preflight, false) };
      }
      await gateway.connect();
      const tools = await gateway.request<{ sections?: Array<{ tools?: Array<{ name?: string }> }> }>("tools.show", { session_id: currentSessionId });
      const toolAvailable = videoToolIsAvailable(tools);
      return { preflight, blocker: videoExecutionPreflightBlocker(preflight, toolAvailable) };
    } catch {
      return { preflight: null, blocker: "توقّف التنفيذ قبل البدء: تعذّر التحقق من مزوّد الفيديو وأداة video_generate. لم أبدأ التوليد ولم أنشئ ملفًا." };
    }
  }

  async function toggleConnections() {
    const opening = !connectionsOpen;
    setConnectionsOpen(opening);
    if (!opening) return;
    setGithubBusy(true);
    setGithubMessage("");
    try {
      const status = await getGitHubConnectionStatus();
      setGithubConfigured(status.configured);
      setGithubConnected(status.connected);
      setGithubLogin(status.login);
      if (!status.configured) {
        setGithubMessage("يلزم إعداد تطبيق GitHub OAuth على خادم Hermes. لن نستخدم حساب GitHub مشتركًا على الخادم.");
        setGithubRepositories([]);
      } else if (!status.connected) {
        setGithubMessage("اربط حساب GitHub الخاص بك لعرض مستودعاتك وحدك.");
        setGithubRepositories([]);
      } else {
        setGithubRepositories(await getGitHubRepositories());
      }
    } catch (error) {
      const authFailed = error instanceof Error && error.message.startsWith("401:");
      setGithubMessage(authFailed
        ? "تعذر التحقق من جلسة Hermes. لن نسجّل خروجك تلقائيًا؛ أعد تسجيل الدخول يدويًا ثم حاول مرة أخرى."
        : "تعذر تحميل مستودعات GitHub. تحقق من اتصال الخادم ثم أعد المحاولة.");
      setGithubRepositories([]);
    } finally {
      setGithubBusy(false);
    }
  }

  function selectGitHubRepository(repository: GitHubRepository) {
    setConnectedRepository(repository);
    setConnectionsOpen(false);
    setGithubMessage("");
  }

  function disconnectGitHubRepository() {
    setConnectedRepository(null);
  }

  async function connectGitHubAccount() {
    if (!githubConfigured || githubBusy) return;
    setGithubBusy(true);
    setGithubMessage("");
    try {
      const authorizationUrl = await startGitHubOAuth(`${window.location.pathname}${window.location.search}`);
      window.location.assign(authorizationUrl);
    } catch {
      setGithubMessage("تعذر بدء تسجيل الدخول إلى GitHub. أعد المحاولة بعد قليل.");
      setGithubBusy(false);
    }
  }

  async function disconnectGitHubAccount() {
    setGithubBusy(true);
    setGithubMessage("");
    try {
      await disconnectGitHub();
      setGithubConnected(false);
      setGithubLogin("");
      setGithubRepositories([]);
      setConnectedRepository(null);
    } catch {
      setGithubMessage("تعذر إلغاء ربط حساب GitHub.");
    } finally {
      setGithubBusy(false);
    }
  }

  async function sendMessage(textOverride?: string, options: { suppressUserBubble?: boolean; isAutoRetry?: boolean; isResume?: boolean; recoveryHint?: string } = {}) {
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
    if ((!text && attachments.length === 0) || !gateway || !sessionId) return;
    setIntentRouting(true);
    const restrictedVideoMode = videoExecutionIsRestricted(agentModeRef.current, flexActiveRef.current);
    if (options.isResume && checkpoint?.videoPipeline && restrictedVideoMode) {
      const resumeIntent: TaskIntent = { route: "video", confidence: 1, intent_kind: "action", goal: text, capabilities: [], pipeline: checkpoint.videoPipeline, execution_mode: "execute", clarification_question: "" };
      reportVideoBlocker(text, videoExecutionBlocker(agentModeRef.current, flexActiveRef.current), resumeIntent, true, "mode_restricted");
      setIntentRouting(false);
      return;
    }
    let turnIntent: TaskIntent = { route: "chat", confidence: 0, intent_kind: "ambiguous", goal: "", capabilities: [], pipeline: "auto", execution_mode: "plan_only", clarification_question: "" };
    if (text && !options.isResume) {
      try { turnIntent = await classifyTaskIntent(text); } catch { /* fail closed: do not infer execution when routing is unavailable */ }
    }
    const planOnlyVideo = turnIntent.route === "video" && turnIntent.execution_mode === "plan_only";
    const requestsVideoExecution = turnIntent.route === "video" && intentAllowsExecution(turnIntent);
    if (!options.isResume && restrictedVideoMode && !planOnlyVideo && requestsVideoExecution) {
      const blockedIntent = turnIntent.route === "video"
        ? turnIntent
        : { route: "video" as const, confidence: 1, intent_kind: "action" as const, goal: text, capabilities: [], pipeline: "auto", execution_mode: "execute" as const, clarification_question: "" };
      reportVideoBlocker(text, videoExecutionBlocker(agentModeRef.current, flexActiveRef.current), blockedIntent, options.suppressUserBubble, "mode_restricted");
      setIntentRouting(false);
      return;
    }
    if (options.isResume && checkpoint?.videoPipeline && !videoProductionInstructionRef.current) {
      videoWorkflowRef.current = { pipeline: checkpoint.videoPipeline, stage: checkpoint.videoStage || checkpoint.lastStep || "resume", preflightStatus: checkpoint.videoPreflightStatus || "previously_checked" };
      videoExecutionRequestedRef.current = true;
      videoProductionInstructionRef.current = buildOpenMontageVideoInstruction({ route: "video", confidence: 1, intent_kind: "action", goal: text, capabilities: [], pipeline: checkpoint.videoPipeline, execution_mode: "execute", clarification_question: "" });
    }
    if (!textOverride && text) {
      videoProductionInstructionRef.current = "";
      videoWorkflowRef.current = null;
      videoExecutionRequestedRef.current = false;
      const intent = turnIntent;
      if (intent.confidence >= 0.65 && intent.route === "clarify" && intent.clarification_question.trim()) {
        setIntentRouting(false);
        setDraft("");
        setMessages((current) => [...current,
          { id: `user-${Date.now()}`, role: "user", content: text, time: nowLabel(), status: "complete" },
          { id: `clarify-${Date.now()}`, role: "assistant", content: intent.clarification_question, time: nowLabel(), status: "complete" },
        ]);
        return;
      }
      if (intent.confidence >= 0.65 && intentAllowsExecution(intent) && intent.route === "agent") {
        setIntentRouting(false);
        setDraft("");
        void runAgentBuilderRequest(text);
        return;
      }
      if (intent.confidence >= 0.65 && intentAllowsExecution(intent) && intent.route === "apk") {
        setIntentRouting(false);
        setDraft("");
        void runApkBuilderRequest(text);
        return;
      }
      if (intent.confidence >= 0.65 && intentAllowsExecution(intent) && intent.route === "website") {
        setIntentRouting(false);
        setDraft("");
        void runWebsiteBuilderRequest(text);
        return;
      }
      if (intent.confidence >= 0.65 && intent.route === "video") {
        if (!intentAllowsExecution(intent)) {
          videoExecutionRequestedRef.current = false;
          videoWorkflowRef.current = null;
          videoProductionInstructionRef.current = buildOpenMontageVideoInstruction(intent);
        } else {
          const readiness = await inspectVideoReadiness(gateway, sessionId, intent);
          if (readiness.blocker) {
            reportVideoBlocker(text, readiness.blocker, intent, options.suppressUserBubble, readiness.preflight?.status || "unavailable");
            setIntentRouting(false);
            return;
          }
          const preflight = readiness.preflight!;
          videoExecutionRequestedRef.current = true;
          videoWorkflowRef.current = { pipeline: intent.pipeline || "auto", stage: "preflight", preflightStatus: preflight.status };
          videoProductionInstructionRef.current = buildOpenMontageVideoInstruction(intent, preflight);
        }
      }
    }
    if (options.isResume && videoExecutionRequestedRef.current && videoWorkflowRef.current) {
      const resumeIntent: TaskIntent = { route: "video", confidence: 1, intent_kind: "action", goal: text, capabilities: [], pipeline: videoWorkflowRef.current.pipeline, execution_mode: "execute", clarification_question: "" };
      const readiness = await inspectVideoReadiness(gateway, sessionId, resumeIntent);
      if (readiness.blocker) {
        reportVideoBlocker(text, readiness.blocker, resumeIntent, true, readiness.preflight?.status || "unavailable");
        return;
      }
      if (readiness.preflight) {
        videoWorkflowRef.current.preflightStatus = readiness.preflight.status;
        videoProductionInstructionRef.current = buildOpenMontageVideoInstruction(resumeIntent, readiness.preflight);
      }
    }
    setIntentRouting(false);
    pendingToolDescriptionRef.current = null;
    const turnExecutionMode = options.isResume || attachments.length > 0 ? "execute" : executionModeForTurn(turnIntent);
    const executionTask = videoExecutionRequestedRef.current || turnExecutionMode === "execute" || attachments.length > 0;
    casualRequestRef.current = !executionTask;
    startTask();
    setError(null);
    const attachmentContext = attachments.length > 0
      ? `\n\nAttached files (already uploaded and available to inspect):\n${attachments.map((attachment) => `- ${attachment.path}`).join("\n")}`
      : "";
    const visibleText = `${text}${attachments.length > 0 && !text ? "Please inspect the attached file(s)." : ""}${attachments.length > 0 ? `\n\nAttached: ${attachments.map((attachment) => attachment.name).join(", ")}` : ""}`.trim();
    stickToBottomRef.current = true;
    assistantIdRef.current = null;
    assistantContentRef.current = "";
    if (!options.suppressUserBubble) {
      autoRetryCountRef.current = 0;
      setMessages((current) => [...current, { id: `user-${Date.now()}`, role: "user", content: visibleText, time: nowLabel(), status: "complete" }]);
      persistCheckpoint(sessionId, { text: visibleText, startedAt: Date.now(), updatedAt: Date.now(), autoRepair, retryCount: 0, status: "running", videoPipeline: videoWorkflowRef.current?.pipeline, videoStage: videoWorkflowRef.current?.stage, videoPreflightStatus: videoWorkflowRef.current?.preflightStatus, videoQaStatus: videoWorkflowRef.current ? "pending" : undefined });
    } else {
      const current = readCheckpoint(sessionId);
      if (current) persistCheckpoint(sessionId, { ...current, updatedAt: Date.now(), retryCount: autoRetryCountRef.current, status: "running" });
    }
    lastRequestRef.current = { text: visibleText, attachmentContext };
    if (!textOverride) setDraft("");
    try {
      // A REST upload can succeed while the long-lived gateway socket has
      // briefly dropped. Reconnect before submitting so an attachment never
      // turns into the misleading generic "Ethos unavailable" error.
      await gateway.connect();
      const languageInstruction = executionTask
        ? "\n\nExecution-language preference: Write the execution plan and progress steps primarily in Arabic. Use English only when it is the correct technical term, such as tool names, commands, file paths, code, URLs, test output, or unavoidable API/status labels. Do not force-translate technical tokens, and do not change the language of the final answer unless the user asks."
        : "";
      const repairInstruction = autoRepair && executionTask
        ? "\n\nWork autonomously: after making changes, run the relevant checks or tests, inspect failures, fix them, and repeat verification before reporting completion. Do not stop at the first error."
        : "";
      const modeInstruction = executionTask ? `\n\n${AGENT_MODE_PROFILES[agentModeRef.current].instruction}` : "";
      const repositoryInstruction = executionTask && connectedRepository
        ? `\n\nGitHub repository selected by the user: ${connectedRepository.name} (${connectedRepository.url}). Treat this repository as the target for this task. Use the authenticated GitHub CLI to inspect or clone it into the active workspace if it is not already available, and make requested changes only in that repository. Never push, publish, or create a pull request unless the user explicitly asks.`
        : "";
      const routeInstruction = videoProductionInstructionRef.current
        ? `\n\n${videoProductionInstructionRef.current}`
        : executionTask ? "\n\nTool selection policy: infer the smallest relevant toolset from the user's intended outcome, and verify results before reporting completion." : "";
      const casualInstruction = !executionTask && !videoProductionInstructionRef.current
        ? "\n\nIntent policy: interpret the user's actual meaning and respond naturally in the same language. When the message is conversational or informational, address it directly instead of describing a hypothetical action or execution plan. Do not call tools, create or modify files, browse externally, generate media, or claim an action was performed."
        : "";
      const retryInstruction = options.isAutoRetry && executionTask ? `\n\nThis is an automatic recovery attempt. ${options.recoveryHint || "Inspect the previous failure, choose a different safe approach, and verify the result."}` : "";
      const resumeInstruction = options.isResume && executionTask ? `\n\nResume from the saved checkpoint${checkpoint?.lastStep ? ` after step: ${checkpoint.lastStep}` : ""}${checkpoint?.videoPipeline ? `; video workflow=${checkpoint.videoPipeline}; recorded video stage=${checkpoint.videoStage || "unknown"}` : ""}. Inspect the current session state first; preserve completed work and continue only from the last verified state. Do not repeat completed media generation.` : "";
      await gateway.request("prompt.submit", { session_id: sessionId, surface: "dashboard", execution_mode: turnExecutionMode, text: `${text || "Please inspect the attached file(s)."}${repositoryInstruction}${languageInstruction}${attachmentContext}${routeInstruction}${casualInstruction}${modeInstruction}${repairInstruction}${retryInstruction}${resumeInstruction}` });
      setAttachments([]);
    }
    catch (reason: unknown) { setError(friendlyError(reason, "تعذر إرسال الرسالة.")); }
  }

  async function respondToApproval(choice: string) {
    const gateway = gatewayRef.current;
    if (!gateway || !sessionId || !approval || approvalBusy) return;
    setApprovalBusy(choice);
    setApprovalError("");
    try {
      await gateway.request("approval.respond", { session_id: sessionId, request_id: approval.requestId, choice });
      setApproval(null);
      setApprovalBusy(null);
    } catch (reason: unknown) {
      setApprovalBusy(null);
      setApprovalError(friendlyError(reason, "تعذر تسجيل الموافقة. يمكنك المحاولة مرة أخرى." ).message);
      setError(friendlyError(reason, "تعذر تسجيل الموافقة."));
    }
  }

  async function respondToPrompt(answerOverride?: string) {
    const gateway = gatewayRef.current;
    const answer = (answerOverride ?? promptAnswer).trim();
    if (!gateway || !sessionId || !blockingPrompt || !answer) return;
    const key = blockingPrompt.kind === "clarify" ? "answer" : blockingPrompt.kind === "sudo" ? "password" : "value";
    try {
      await gateway.request(`${blockingPrompt.kind}.respond`, { session_id: sessionId, request_id: blockingPrompt.requestId, [key]: answer });
      setBlockingPrompt(null);
      setPromptAnswer("");
    } catch (reason: unknown) {
      setError(friendlyError(reason, "تعذر إرسال الإجابة."));
    }
  }

  const sessionMeta = useMemo(() => connection === "ready" ? `${messages.length} messages · ${AGENT_MODE_PROFILES[agentMode].label}` : connection === "error" ? "Connection error" : "Connecting to Ethos…", [connection, messages.length, agentMode]);
  const reconnectGateway = useCallback(async () => {
    const gateway = gatewayRef.current;
    if (!gateway || reconnectBusy) return;
    setReconnectBusy(true);
    setReconnectAttempts((value) => value + 1);
    setConnection("connecting");
    setError(null);
    try {
      await gateway.connect();

      setConnection("ready");
    } catch (reason: unknown) {
      setConnection("error");
      setError(friendlyError(reason, "تعذر إعادة الاتصال بـ Ethos."));
    } finally {
      setReconnectBusy(false);
    }
  }, [reconnectBusy, setConnection]);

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
  const interruptTask = async (mode: "pause" | "cancel") => {
    if (!activeGateway || !sessionId || !isAgentTaskActive(taskStatus) || stopPending) return;
    dispatchLifecycle({ type: "task.stopRequested" });
    try {
      await activeGateway.request("session.interrupt", { session_id: sessionId });
      if (mode === "cancel") {
        discardCheckpointOnCompletionRef.current = true;
        persistCheckpoint(sessionId, null);
        setTaskStatus("stopped");
        setStatusText("تم إنهاء المهمة نهائيًا. يمكنك بدء مهمة جديدة.");
      } else {
        setTaskStatus("paused");
        setStatusText("تم إيقاف المهمة مؤقتًا. يمكنك استئنافها من آخر خطوة.");
        const current = readCheckpoint(sessionId);
        const text = current?.text || lastRequestRef.current?.text || "";
        if (text) {
          persistCheckpoint(sessionId, {
            ...(current || { text, startedAt: Date.now(), autoRepair, retryCount: autoRetryCountRef.current }),
            updatedAt: Date.now(),
            status: "paused",
            lastError: undefined,
          });
        }
      }
    } catch (reason: unknown) {
      dispatchLifecycle({ type: "task.stopFailed" });
      setError(friendlyError(reason, "تعذر إيقاف المهمة."));
    }
  };
  const pauseTask = () => void interruptTask("pause");
  const cancelTask = () => void interruptTask("cancel");
  const copyConversation = () => {
    const transcript = messages.map((message) => `${message.role === "user" ? "You" : "Ethos"}: ${message.content}`).join("\n\n");
    void copyText(transcript);
    setActionsOpen(false);
  };
  const turnRunning = isAgentTaskActive(taskStatus) || messages.some((message) => message.status === "streaming" || (message.tools ?? []).some((tool) => tool.status === "running"));
  useEffect(() => {
    if (!sessionId || resumeParam || draftParam) return;
    const sessionDraftKey = `hermes.bubbles.draft.${sessionId}`;
    try {
      const sessionDraft = window.localStorage.getItem(sessionDraftKey);
      draftHydratingRef.current = true;
      if (sessionDraft !== null) {
        setDraft(sessionDraft);
      }
      window.localStorage.removeItem("hermes.bubbles.draft.pending");
      window.localStorage.removeItem("hermes.bubbles.draft.new");
    } catch { /* storage may be unavailable */ }
  }, [sessionId, resumeParam, draftParam]);
  useEffect(() => {
    if (draftHydratingRef.current) {
      draftHydratingRef.current = false;
      return;
    }
    try {
      if (draft.trim()) window.localStorage.setItem(draftStorageKey, draft);
      else window.localStorage.removeItem(draftStorageKey);
    } catch { /* storage may be unavailable */ }
  }, [draft, draftStorageKey]);
  useEffect(() => {
    const textarea = composerTextareaRef.current;
    if (!textarea) return;
    const resizeTextarea = () => {
      const mobile = window.innerWidth <= 640;
      textarea.style.height = "auto";
      textarea.style.height = `${Math.min(Math.max(textarea.scrollHeight, mobile ? 96 : 144), mobile ? 160 : 240)}px`;
    };
    resizeTextarea();
    window.addEventListener("resize", resizeTextarea);
    return () => window.removeEventListener("resize", resizeTextarea);
  }, [draft]);
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const commandKey = event.metaKey || event.ctrlKey;
      if (commandKey && event.shiftKey && event.key.toLowerCase() === "p") {
        event.preventDefault();
        setModePickerOpen(true);
      } else if (event.key === "Escape") {
        setModePickerOpen(false);
        setFlexDialogOpen(false);
        setDetailsOpen(false);
        setActionsOpen(false);
        setPreviewOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);
  useEffect(() => {
    if (!sessionId) return;
    const key = `hermes.bubbles.running.${sessionId}`;
    try { window.localStorage.setItem(key, String(turnRunning)); } catch { /* storage may be unavailable */ }
    window.dispatchEvent(new Event("hermes-task-state"));
    return () => {
      try { window.localStorage.setItem(key, "false"); } catch { /* storage may be unavailable */ }
      window.dispatchEvent(new Event("hermes-task-state"));
    };
  }, [sessionId, turnRunning]);
	  void SessionRail;
	  void createNewSession;
	  void searchOpen;
	  void setSearchOpen;
	  void setSearchQuery;
		  void toast;
	  void pasteIntoChatSetup;
	  void respondToApproval;
	  void respondToPrompt;
	  void sessionMeta;
	  void selectSession;
	  void copyConversation;

		  return (
    <div className={cn("ethos-workspace", preview && previewOpen && "has-preview", preview && preview.kind !== "status" && "has-execution-preview") }>
      <main className="ethos-main">
        <section className="ethos-canvas">
          <div className="ethos-chat-header" dir="ltr">
            <button ref={modeButtonRef} type="button" className="ethos-model-chip" onClick={() => setModePickerOpen(true)} aria-label="Change agent mode" title="Change model">
              <span>{AGENT_MODE_PROFILES[agentMode].label}{flexActive ? " · Flex" : ""}</span><ChevronDown className="h-3.5 w-3.5" />
            </button>
            <div className="ethos-topbar-actions" aria-label="Conversation actions">
              <button type="button" className="ethos-topbar-upgrade" onClick={() => setDraft("Help me understand the available plans")} aria-label="الخطط المتاحة" title="الخطط المتاحة"><Sparkles className="h-3.5 w-3.5" /><span className="ethos-topbar-label">Upgrade</span></button>
              <button type="button" className="ethos-topbar-action ethos-topbar-share" onClick={copyConversation} aria-label="Share conversation" title="Share"><Share2 className="h-3.5 w-3.5" /><span className="ethos-topbar-label">Share</span></button>
              <button type="button" className="ethos-topbar-action" onClick={copyConversation} aria-label="Copy conversation" title="Copy conversation"><Copy className="h-3.5 w-3.5" /></button>
              <div className="relative">
                <button type="button" className={cn("ethos-topbar-action", topbarActionsOpen && "is-active")} onClick={() => setTopbarActionsOpen((value) => !value)} aria-haspopup="menu" aria-expanded={topbarActionsOpen} aria-label="More actions" title="More actions"><MoreHorizontal className="h-4 w-4" /></button>
                {topbarActionsOpen && <div className="ethos-topbar-menu" role="menu"><button type="button" role="menuitem" onClick={() => { copyConversation(); setTopbarActionsOpen(false); }} aria-label="نسخ المحادثة" title="نسخ المحادثة"><Copy className="h-4 w-4" /><span className="ethos-topbar-menu-label">Copy conversation</span></button><button type="button" role="menuitem" onClick={() => { setSuggestionsVisible((value) => !value); setTopbarActionsOpen(false); }} aria-label={suggestionsVisible ? "إخفاء الاقتراحات" : "إظهار الاقتراحات"} title={suggestionsVisible ? "إخفاء الاقتراحات" : "إظهار الاقتراحات"}><Eye className="h-4 w-4" /><span className="ethos-topbar-menu-label">{suggestionsVisible ? "Hide suggestions" : "Show suggestions"}</span></button></div>}
              </div>
            </div>
          </div>
          <div ref={transcriptRef} className="ethos-transcript" onScroll={(event) => {
            const element = event.currentTarget;
            stickToBottomRef.current = element.scrollHeight - element.scrollTop - element.clientHeight < 96;
          }}>
          {messages.length === 0 ? <div className="ethos-empty-state"><div className="ethos-plan-pill"><span>Free plan</span><button type="button" onClick={() => setDraft("Help me understand the available plans")}>Upgrade</button></div><span className="ethos-eyebrow">YOUR PRIVATE AI WORKSPACE</span><h1>What can I do for you?</h1><p>Describe a task, ask a question, or let Ethos take the next step. You will see the work unfold here.</p>{suggestionsVisible && <><div className="ethos-suggestions-heading"><strong>Suggested for you</strong><span><button type="button" onClick={() => setSuggestionSeed((seed) => (seed + 3) % HOME_SUGGESTIONS.length)} aria-label="Refresh suggestions" title="Refresh suggestions"><RefreshCw className="h-3.5 w-3.5" /></button><button type="button" onClick={() => setSuggestionsVisible(false)} aria-label="Close suggestions">×</button></span></div><div className="ethos-suggestions">{visibleSuggestions.map((suggestion) => <button type="button" key={suggestion.title} onClick={() => setDraft(suggestion.draft)}><MessageCircle /><strong>{suggestion.title}</strong><span>↗</span></button>)}</div></>}<div className="ethos-home-actions"><button type="button" onClick={() => setDraft("Create a presentation about ")}><span>▣</span>Create slides</button><button type="button" onClick={() => setDraft("أنشئ موقعًا ")}><span>▤</span>Build website</button><button type="button" onClick={() => setDraft("Design ")}><span>⌁</span>Design</button><button type="button" onClick={() => setDraft("Create a browser game about ")}><span>⌾</span>Create games</button><button type="button" onClick={() => setSuggestionSeed((seed) => (seed + 3) % HOME_SUGGESTIONS.length)}>More</button></div></div> : <div className="ethos-message-stream">{visibleMessages.map((message) => <Bubble key={message.id} message={message} onCopy={(content) => void copyText(content)} onRetry={retryLastRequest} statusText={statusText} />)}{websiteProject && <WebsiteProjectResultCard project={websiteProject} busy={websiteBusy} progress={websiteProgress} onRefresh={() => void refreshWebsiteProject()} onBuild={() => void buildWebsiteProject()} onPublish={() => void publishWebsiteProject()} onEdit={requestWebsiteEdit} onRetry={() => void retryWebsiteProject()} onPause={() => void pauseWebsiteProject()} onCancel={() => void cancelWebsiteProject()} onResume={() => void resumeWebsiteProject()} onRollback={(version) => void rollbackWebsiteProject(version)} />}{apkProject && <ApkProjectResultCard project={apkProject} onRefresh={() => void refreshApkProject()} onBuild={() => void buildApkProject()} onRelease={() => void releaseApkProject()} onRetry={() => void retryApkProject()} />}{agentProject && <AgentProjectResultCard project={agentProject} />}<div ref={bottomRef} /></div>}
          </div>
          {taskStatus !== "idle" && <div className={cn("ethos-task-state", `is-${taskStatus}`)} role="status" aria-live="polite" dir="rtl"><span className="ethos-task-state-dot" aria-hidden="true" /><strong>{taskStatusLabel(taskStatus)}</strong>{statusText && ["running", "stopping", "paused"].includes(taskStatus) && <span>{statusText}</span>}{(taskStatus === "timeout" || taskStatus === "stopped" || taskStatus === "failed") && <button type="button" onClick={retryLastRequest}>إعادة المحاولة</button>}</div>}
          {approval && <div className="ethos-approval-prompt" role="dialog" aria-live="assertive" aria-label="طلب موافقة" dir="rtl"><div className="ethos-approval-header"><div><strong>يحتاج Ethos إلى موافقتك</strong><span className={cn("ethos-approval-risk", approval.risk || "unknown")}>{approvalRiskLabel(approval.risk)}</span></div><span className="ethos-approval-lock">لا يُنفّذ قبل قرارك</span></div><div className="ethos-approval-details"><p className="whitespace-pre-wrap">{approval.description}</p>{approval.tool && <div><b>الأداة:</b> {approval.tool}</div>}{approval.scope && <div><b>النطاق:</b> {approval.scope}</div>}{approval.command && <pre>{approval.command}</pre>}{approval.resources && approval.resources.length > 0 && <div><b>الموارد:</b><ul>{approval.resources.map((resource) => <li key={resource}>{resource}</li>)}</ul></div>}</div>{approvalError && <div className="ethos-approval-error" role="alert">{approvalError}</div>}<div className="ethos-blocking-choices" aria-label="خيارات الموافقة">{approval.choices.map((choice) => <button type="button" key={choice} className={cn(choice === "deny" && "is-deny", approvalBusy === choice && "is-busy")} disabled={Boolean(approvalBusy)} onClick={() => void respondToApproval(choice)}><span>{approvalBusy === choice ? "جارٍ التسجيل…" : approvalChoiceLabel(choice)}</span><small>{approvalChoiceHint(choice)}</small></button>)}</div></div>}
          {blockingPrompt && <div className="ethos-blocking-prompt" role="dialog" aria-live="assertive" dir="rtl"><div className="ethos-blocking-prompt-copy"><strong>{blockingPrompt.kind === "clarify" ? "يحتاج Ethos إلى توضيح" : blockingPrompt.kind === "sudo" ? "يحتاج Ethos إلى صلاحية" : "يحتاج Ethos إلى معلومة سرية"}</strong><span className="whitespace-pre-wrap">{arabicBlockingQuestion(blockingPrompt)}</span></div>{blockingPrompt.choices && blockingPrompt.choices.length > 0 && <div className="ethos-blocking-choices">{blockingPrompt.choices.map((choice) => <button type="button" key={choice} onClick={() => { setPromptAnswer(choice); void respondToPrompt(choice); }}>{choice}</button>)}</div>}<div className="ethos-blocking-form"><input value={promptAnswer} onChange={(event) => setPromptAnswer(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && promptAnswer.trim()) { event.preventDefault(); void respondToPrompt(); } }} placeholder="اكتب الإجابة هنا…" autoFocus /><button type="button" onClick={() => void respondToPrompt()} disabled={!promptAnswer.trim()}>إرسال الإجابة</button></div></div>}
          {resumableTask && !turnRunning && checkpoint && <div className="ethos-resume-banner" role="status" dir="rtl"><span>مهمة محفوظة: {checkpoint.status === "failed" ? "توقفت بعد خطأ ويمكن إصلاحها" : "يمكن استئنافها من آخر حالة"}{checkpoint.lastStep && ` · آخر خطوة: ${checkpoint.lastStep}`}{checkpoint.retryCount > 0 && ` · محاولات الاسترداد: ${checkpoint.retryCount}`}</span><button type="button" onClick={() => { setResumableTask(false); void sendMessage(checkpoint.text, { isResume: true }); }}>استئناف المهمة</button></div>}
          {error && (sessionId || connection !== "error") && <div className="ethos-error" role="alert"><span>{error.message}</span>{connection === "error" && <button type="button" onClick={() => void reconnectGateway()} disabled={reconnectBusy} aria-label="إعادة الاتصال بـ Ethos">{reconnectBusy ? "جارٍ إعادة الاتصال…" : "إعادة الاتصال"}</button>}<button type="button" onClick={() => setError(null)}>Dismiss</button></div>}
          {chatSetup && <div className="ethos-setup"><strong>{chatSetup.kind === "schedule" ? "Create a scheduled task" : "Connect a service"}</strong><span>Review the request in the composer before sending it.</span><button type="button" onClick={() => void applyChatSetup()}>Use in message</button><button type="button" onClick={() => setChatSetup(null)}>Cancel</button></div>}
          <div className="ethos-composer-wrap">{preview && preview.kind !== "status" && <div className="ethos-execution-hud" dir="ltr">{!previewOpen && <CompactExecutionPreview preview={preview} onOpen={() => setPreviewOpen(true)} />}<div className={cn("ethos-execution-work-status", `is-${taskStatus}`)} role="status" aria-live="polite" aria-label="حالة التنفيذ"><span className="ethos-execution-orb" aria-hidden="true" /><strong>{turnRunning ? "Working" : taskStatusLabel(taskStatus)}</strong>{(taskStatus === "timeout" || taskStatus === "stopped" || taskStatus === "failed") && <button type="button" onClick={retryLastRequest}>إعادة المحاولة</button>}</div></div>}<div className={cn("ethos-composer", (composerFocused || draft.trim() || attachments.length > 0) && "is-focused", dragActive && "is-dragging")} onDragEnter={(event) => { event.preventDefault(); if (!attachmentUpload) setDragActive(true); }} onDragOver={(event) => event.preventDefault()} onDragLeave={(event) => { if (event.currentTarget === event.target) setDragActive(false); }} onDrop={(event) => { event.preventDefault(); setDragActive(false); if (!attachmentUpload) void attachFiles(event.dataTransfer.files); }}>{attachmentUpload && <div className="ethos-upload-status" role="status" aria-live="polite"><span>جارٍ رفع {attachmentUpload.name}</span><span>{attachmentUpload.progress}%</span><div className="ethos-upload-progress" aria-hidden="true"><i style={{ width: `${attachmentUpload.progress}%` }} /></div></div>}{dragActive && !attachmentUpload && <div className="ethos-drop-hint" role="status">أفلت الملفات هنا لإرفاقها</div>}{attachments.length > 0 && <div className="ethos-attachment-list" aria-label="المرفقات"><span className="ethos-attachment-label">مرفقات جاهزة للإرسال</span>{attachments.map((attachment) => <span className="ethos-attachment-chip" key={attachment.path}><FileText className="h-3.5 w-3.5" /><span title={attachment.name}>{attachment.name}</span><button type="button" onClick={() => setAttachments((current) => current.filter((item) => item.path !== attachment.path))} aria-label={`إزالة ${attachment.name}`}><X className="h-3.5 w-3.5" /></button></span>)}</div>}<textarea ref={composerTextareaRef} aria-label="رسالة الوكيل" aria-describedby="ethos-composer-help" value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void sendMessage(); } }} onFocus={() => setComposerFocused(true)} onBlur={() => setComposerFocused(false)} placeholder={connection === "ready" ? "اكتب مهمتك أو اسأل Ethos…" : "جارٍ الاتصال بـ Ethos…"} disabled={!sessionId || connection !== "ready"} rows={3} /><div className="ethos-composer-toolbar"><div className="ethos-composer-tools"><div className="relative"><button type="button" className={cn("ethos-connection-button", githubConnected && "is-connected")} onClick={() => void toggleConnections()} aria-haspopup="dialog" aria-expanded={connectionsOpen} aria-label={githubConnected ? `GitHub متصل${githubLogin ? ` بحساب ${githubLogin}` : ""}` : "ربط حساب GitHub"} title={githubConnected ? `GitHub متصل${githubLogin ? ` · ${githubLogin}` : ""}` : "ربط حساب GitHub"}><Github className="h-4 w-4" />{githubConnected ? <span className="ethos-connection-dot" aria-hidden="true" /> : null}</button>{connectionsOpen && <div className="ethos-connections-popover absolute bottom-full right-0 z-50 mb-3 max-h-[min(70vh,32rem)] w-[min(22rem,calc(100vw-2rem))] overflow-y-auto rounded-2xl border border-white/10 bg-slate-950 p-3 text-right text-slate-100 shadow-2xl" role="dialog" aria-label="اتصالات الوكيل" dir="rtl"><div className="mb-3 flex items-center justify-between"><div><strong className="block text-sm">الاتصالات</strong><span className="text-xs text-slate-300">اختر اتصالًا للوكيل</span></div><button type="button" className="rounded-lg p-1 text-slate-300 hover:bg-white/10" onClick={() => setConnectionsOpen(false)} aria-label="إغلاق الاتصالات"><X className="h-4 w-4" /></button></div><div className="rounded-xl border border-white/10 bg-white/[0.04] p-3"><div className="flex items-center gap-2"><Github className="h-4 w-4 text-white" /><strong className="text-sm">GitHub</strong><span className="mr-auto text-xs text-slate-400">اتصال خاص بحسابك</span></div>{githubConnected ? <><div className="mt-3 flex items-center justify-between gap-2 rounded-lg bg-emerald-400/10 p-2"><span className="min-w-0 flex-1 truncate text-xs">متصل بحساب @{githubLogin}</span><span className="shrink-0 text-xs text-emerald-300">متصل</span></div>{connectedRepository ? <div className="mt-2 flex items-center gap-2 rounded-lg border border-white/10 p-2"><span className="min-w-0 flex-1 truncate text-xs" title={connectedRepository.name}>محادثة: {connectedRepository.name}</span><button type="button" className="shrink-0 text-xs text-slate-300 underline hover:text-white" onClick={disconnectGitHubRepository}>إزالة</button></div> : null}{githubBusy ? <p className="mt-3 text-xs text-slate-300" role="status">جارٍ تحميل مستودعات GitHub…</p> : null}{githubMessage ? <p className="mt-3 whitespace-pre-wrap text-xs leading-5 text-amber-200" role="status">{githubMessage}</p> : null}{!githubBusy && !githubMessage && githubRepositories.length ? <div className="mt-3 max-h-64 space-y-1 overflow-y-auto" aria-label="مستودعات GitHub">{githubRepositories.map((repository) => <button type="button" key={repository.name} className={cn("flex w-full items-center gap-2 rounded-lg px-2 py-2 text-right text-xs hover:bg-white/10", connectedRepository?.name === repository.name && "bg-emerald-400/10")} onClick={() => selectGitHubRepository(repository)}><span className="min-w-0 flex-1 truncate">{repository.name}</span><span className="shrink-0 text-slate-300">{repository.is_private ? "خاص" : "عام"}</span></button>)}</div> : null}{!githubBusy && !githubMessage && !githubRepositories.length ? <p className="mt-3 text-xs text-slate-300">لا توجد مستودعات متاحة لهذا الحساب.</p> : null}<button type="button" className="mt-3 w-full rounded-lg border border-white/10 px-3 py-2 text-xs text-slate-300 hover:bg-white/10" disabled={githubBusy} onClick={() => void disconnectGitHubAccount()}>إلغاء ربط حساب GitHub</button></> : <><button type="button" className="mt-3 flex w-full items-center justify-center gap-2 rounded-lg bg-white px-3 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-slate-200 disabled:cursor-not-allowed disabled:opacity-50" disabled={!githubConfigured || githubBusy} onClick={() => void connectGitHubAccount()}><Github className="h-4 w-4" />{githubConfigured ? "ربط حساب GitHub" : "الربط غير مهيأ"}</button>{githubMessage ? <p className="mt-3 whitespace-pre-wrap text-xs leading-5 text-amber-200" role="status">{githubMessage}</p> : <p className="mt-3 text-xs leading-5 text-slate-300">سيطلب GitHub صلاحية repo للوصول إلى مستودعاتك الخاصة (قراءة وكتابة). لا نستخدم اعتمادًا مشتركًا، ولن ندفع تغييرات دون طلبك.</p>}</>}</div></div>}</div><input ref={fileInputRef} type="file" className="hidden" multiple accept="image/*,.pdf,.txt,.md,.csv,.json,.doc,.docx,.xls,.xlsx" onChange={(event) => { if (event.target.files?.length) void attachFiles(event.target.files); event.currentTarget.value = ""; }} /><div className="relative">
<button type="button" className="ethos-composer-actions-trigger" onClick={() => setActionsOpen((value) => !value)} aria-haspopup="menu" aria-expanded={actionsOpen} aria-label="أدوات المحادثة" title="أدوات المحادثة"><Plus className="h-5 w-5" /></button>
{actionsOpen && <div className="ethos-composer-actions-menu absolute bottom-full start-0 z-50 mb-2 min-w-52 rounded-xl border border-gray-200 bg-white p-1.5 text-right shadow-xl" role="menu" aria-label="أدوات المحادثة" dir="rtl">
<button type="button" role="menuitem" onClick={() => { fileInputRef.current?.click(); setActionsOpen(false); }} disabled={!sessionId || connection !== "ready" || Boolean(attachmentUpload)} aria-label="إرفاق ملفات" title="إرفاق ملفات"><Paperclip className="h-4 w-4" /><span className="ethos-action-label">إرفاق ملفات</span></button>
<button type="button" role="menuitem" onClick={() => { setDraft("أنشئ موقعًا "); setActionsOpen(false); }} aria-label="إنشاء موقع" title="إنشاء موقع"><Globe className="h-4 w-4" /><span className="ethos-action-label">إنشاء موقع</span></button>
<button type="button" role="menuitem" onClick={() => { setChatSetup({ kind: "schedule", service: "", task: "", timing: "" }); setActionsOpen(false); }} aria-label="جدولة مهمة" title="جدولة مهمة"><Clock3 className="h-4 w-4" /><span className="ethos-action-label">جدولة مهمة</span></button>
<button type="button" role="menuitem" onClick={() => { setDetailsOpen((value) => !value); setActionsOpen(false); }} aria-pressed={detailsOpen} aria-label="نشاط الوكيل" title="نشاط الوكيل"><PanelRight className="h-4 w-4" /><span className="ethos-action-label">نشاط الوكيل</span></button>
<button type="button" role="menuitem" onClick={() => { setChatSetup({ kind: "integration", service: "", task: "", timing: "" }); setActionsOpen(false); }} aria-label="إضافة ملف أو تكامل" title="إضافة ملف أو تكامل"><Plus className="h-4 w-4" /><span className="ethos-action-label">إضافة ملف أو تكامل</span></button>
</div>}
</div></div><span className="ethos-send-hint">Enter to send · Shift+Enter for newline</span><button type="button" className={cn("ethos-voice-action", voiceListening && "is-listening")} aria-label={voiceListening ? "Stop voice input" : "Voice input"} title={voiceListening ? "إيقاف الإدخال الصوتي" : "الإدخال الصوتي"} onClick={toggleVoiceInput}><Mic className="h-4 w-4" /></button>{turnRunning ? <div className="flex items-center gap-1"><Button size="icon" className="ethos-send ethos-stop-send" onClick={pauseTask} disabled={stopPending || taskStatus === "paused"} aria-label="إيقاف المهمة مؤقتًا" title={stopPending ? "جارٍ إيقاف المهمة…" : "إيقاف المهمة مؤقتًا"}><Pause className="h-4 w-4" /></Button><Button size="icon" className="ethos-send border border-red-200 text-red-600 hover:bg-red-50" onClick={cancelTask} disabled={stopPending || taskStatus === "stopped" || taskStatus === "paused"} aria-label="إلغاء المهمة نهائيًا" title="إلغاء المهمة نهائيًا"><X className="h-4 w-4" /></Button></div> : <Button size="icon" className="ethos-send" disabled={!canSend} onClick={() => void sendMessage()} aria-label="Send message" title="إرسال الرسالة"><ArrowUp className="h-4 w-4" /></Button>}</div></div><p id="ethos-composer-help" className="ethos-disclaimer">Enter للإرسال، و Shift+Enter لسطر جديد. يمكنك أيضًا سحب الملفات إلى الصندوق. Ethos can make mistakes. Review important actions before approving important actions.</p></div>
        </section>
      </main>
      {preview && previewOpen && <button type="button" className="ethos-preview-backdrop" onClick={() => setPreviewOpen(false)} aria-label="إغلاق لوحة المعاينة" tabIndex={-1} />}{preview && previewOpen && <PreviewPanel preview={preview} width={previewWidth} onWidthChange={setPreviewWidth} onClose={() => setPreviewOpen(false)} />}
      {detailsOpen && <DetailPanel messages={messages} mode={agentMode} cwd={cwd} statusText={statusText} onClose={() => setDetailsOpen(false)} />}
      {modePickerOpen && <AgentModePicker anchor={modeButtonRef} currentMode={agentMode} flexActive={flexActive} disabled={turnRunning || intentRouting} onClose={() => setModePickerOpen(false)} onSelect={selectAgentMode} onOpenFlex={() => { setModePickerOpen(false); setFlexDialogOpen(true); }} />}
      {flexDialogOpen && activeGateway && sessionId && <FlexBetaDialog gw={activeGateway} sessionId={sessionId} flexActive={flexActive} onClose={() => setFlexDialogOpen(false)} onApplied={markFlexApplied} onResetFlex={resetFlexRuntime} />}
    </div>
  );
}
