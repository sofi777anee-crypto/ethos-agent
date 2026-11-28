import { useMemo, useState, type ReactNode } from "react";
import { Bot, Check, ChevronDown, Copy, RotateCw, User } from "lucide-react";
import { cn } from "@/lib/utils";
import { friendlyError, isTechnicalProviderError } from "@/lib/user-facing-errors";
import { downloadablePaths, localizedToolStep, type StepLanguage, type ToolActivity } from "@/lib/bubble-chat-utils";
import type { ChatMessage } from "@/lib/bubble-chat-types";
import { ToolActivityTimeline } from "@/components/ToolActivityTimeline";

type BubbleMessageProps = {
  message: ChatMessage;
  onCopy: (content: string) => void;
  onRetry: () => void;
  statusText?: string;
  renderAssistantContent: (content: string) => ReactNode;
  renderFileOutput: (filePath: string) => ReactNode;
  toolLanguage?: StepLanguage;
};

export function BubbleMessage({ message, onCopy, onRetry, statusText, renderAssistantContent, renderFileOutput, toolLanguage = "ar" }: BubbleMessageProps) {
  const isUser = message.role === "user";
  const isSystem = message.role === "system";
  const displayContent = !isUser && !isSystem && isTechnicalProviderError(message.content)
    ? friendlyError(message.content).message
    : message.content;
  const outputPaths = !isUser && !isSystem ? downloadablePaths(displayContent) : [];
  const [timelineOpen, setTimelineOpen] = useState(message.status === "streaming");
  const hasFailedTool = (message.tools ?? []).some((tool) => tool.status === "failed");
  const runningTool = [...(message.tools ?? [])].reverse().find((tool) => tool.status === "running");
  const liveStep = runningTool ? localizedToolStep(runningTool, toolLanguage) : statusText?.trim() || "يحلل الطلب ويجهز الخطوة التالية…";
  const toolSummary = useMemo(() => {
    const tools = message.tools ?? [];
    const reads = tools.filter((tool) => /read|file|cat|grep|rg/i.test(`${tool.name} ${tool.preview}`)).length;
    const commands = tools.filter((tool) => /terminal|exec|shell|command|browser/i.test(`${tool.name} ${tool.preview}`)).length;
    const parts: string[] = [];
    if (reads) parts.push(`قراءة ${reads} ${reads === 1 ? "ملف" : "ملفات"}`);
    if (commands) parts.push(`تنفيذ ${commands === 1 ? "أمر" : "أوامر"}`);
    return parts.join(" · ");
  }, [message.tools]);
  const renderTimeline = (tools: ToolActivity[]) => <div className="mt-2"><ToolActivityTimeline tools={tools} onRetryFailed={onRetry} language={toolLanguage} /></div>;
  return (
    <article className={cn("ethos-message-row flex gap-3", isUser && "is-user flex-row-reverse", isSystem && "is-system")}>
      <div className={cn("ethos-message-avatar mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full border", isUser ? "is-user border-midground/20 bg-midground/10 text-midground" : isSystem ? "is-system border-emerald-300/20 bg-emerald-300/10 text-emerald-200" : "is-agent border-slate-300/20 bg-slate-300/10 text-slate-300")}>{isUser ? <User className="h-4 w-4" /> : isSystem ? <Check className="h-4 w-4" /> : <Bot className="h-4 w-4" />}</div>
      <div className={cn("ethos-message-column max-w-[min(760px,86%)]", isUser && "items-end")}>
        <div className={cn("ethos-message-card rounded-2xl border px-4 py-3 shadow-sm", isUser ? "is-user rounded-tr-md border-midground/20 bg-midground/10 text-midground" : isSystem ? "is-system rounded-tl-md border-emerald-300/20 bg-emerald-300/[0.06] text-midground" : "is-agent rounded-tl-md border-border bg-card text-midground")}>
          <div className="mb-2 flex items-center gap-2 text-[0.66rem] font-semibold uppercase tracking-[0.14em] text-text-tertiary"><span>{isUser ? "You" : isSystem ? "Workspace update" : "Ethos"}</span>{!isUser && !isSystem && message.status === "streaming" && <><span className="ethos-live-pill">Working</span><span className="ethos-live-indicator" role="status" aria-label="Ethos is thinking"><span className="ethos-thinking-orb" aria-hidden="true" /></span></>}</div>
          {!isUser && !isSystem && message.plan && <div className="ethos-plan-message mb-3" dir="ltr"><p className="ethos-plan-label">خطة العمل</p><div className="text-[0.95rem] leading-7 text-midground">{renderAssistantContent(message.plan)}</div></div>}
          {!isUser && !isSystem && message.status === "complete" && (message.progress?.length ?? 0) > 0 && <details className="ethos-progress-history mb-3" dir="ltr"><summary>سجل مراحل التنفيذ ({message.progress?.length})</summary><ol>{message.progress?.map((step, index) => <li key={`${step.at}-${index}`}><span>{step.text}</span><time dateTime={new Date(step.at).toISOString()}>{new Date(step.at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}</time></li>)}</ol></details>}
          {message.status === "complete" && message.tools && message.tools.length > 0 && <div className="ethos-tool-activity mb-4 border-b border-border pb-3"><button type="button" className="flex w-full items-center gap-2 text-[0.68rem] text-text-tertiary hover:text-midground" onClick={() => setTimelineOpen((value) => !value)}><span>{toolSummary || "Agent activity"}</span><span className="ms-auto">{message.tools.length} خطوات</span><ChevronDown className={cn("h-3.5 w-3.5 transition-transform", timelineOpen && "rotate-180")} /></button>{timelineOpen && renderTimeline(message.tools)}</div>}
          {displayContent ? <div dir="auto" className={cn(message.status !== "complete" && message.tools && message.tools.length > 0 && "mt-4 border-t border-border pt-4")}>{isUser ? <p dir="auto" className="whitespace-pre-wrap text-[0.95rem] leading-7">{displayContent}</p> : renderAssistantContent(displayContent)}{outputPaths.length > 0 && <div className="mt-3 grid gap-2 border-t border-border pt-3">{outputPaths.map((filePath) => <span key={filePath}>{renderFileOutput(filePath)}</span>)}</div>}{!isUser && !isSystem && message.status === "streaming" && <div className="ethos-working-status" role="status" aria-live="polite"><span dir="ltr">{liveStep}</span><span className="ethos-working-dots" aria-hidden="true"><i /><i /><i /></span></div>}</div> : message.status === "streaming" ? <div className="ethos-working-status ethos-working-status-empty" role="status" aria-live="polite"><span dir="ltr">{liveStep}</span><span className="ethos-working-dots" aria-hidden="true"><i /><i /><i /></span></div> : null}
          {message.status !== "complete" && message.tools && message.tools.length > 0 && <div className="ethos-tool-activity mt-4 border-t border-border pt-3"><button type="button" className="flex w-full items-center gap-2 text-[0.68rem] text-text-tertiary hover:text-midground" onClick={() => setTimelineOpen((value) => !value)}><span>{toolSummary || "Agent activity"}</span><span className="ms-auto">{message.tools.length} خطوات</span><ChevronDown className={cn("h-3.5 w-3.5 transition-transform", timelineOpen && "rotate-180")} /></button>{timelineOpen && renderTimeline(message.tools)}</div>}
          {!isUser && !isSystem && message.status === "complete" && (message.tools?.length ?? 0) > 0 && <div className="ethos-task-complete"><span><Check className="h-3.5 w-3.5" /> اكتملت المهمة</span><button type="button" onClick={() => onCopy(displayContent)} aria-label="نسخ الرد"><Copy className="h-3.5 w-3.5" /></button><button type="button" onClick={onRetry} aria-label="إعادة المحاولة"><RotateCw className="h-3.5 w-3.5" /></button></div>}
        </div>
        <div className={cn("mt-1 flex items-center gap-2 text-[0.68rem] text-text-tertiary", isUser && "justify-end")}><span>{message.time}</span>{!isUser && <><button type="button" onClick={() => onCopy(displayContent)} className="rounded p-1 hover:text-midground" aria-label="Copy response" title="Copy response"><Copy className="h-3 w-3" /></button>{(message.status === "error" || hasFailedTool) && <button type="button" onClick={onRetry} className="inline-flex items-center gap-1 rounded px-2 py-1 text-red-200 hover:bg-red-300/10" title="Retry task">إعادة المحاولة</button>}</>}</div>
      </div>
    </article>
  );
}
