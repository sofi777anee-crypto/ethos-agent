import type { ReactNode } from "react";
import { Bot, Check, Copy, RotateCw, User } from "lucide-react";
import { cn } from "@/lib/utils";
import { friendlyError, isTechnicalProviderError } from "@/lib/user-facing-errors";
import { downloadablePaths, dropRepeatedLines, localizedToolStep, stripOpening, type StepLanguage } from "@/lib/bubble-chat-utils";
import type { ChatMessage } from "@/lib/bubble-chat-types";
import type { ToolActivity } from "@/lib/bubble-chat-utils";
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

function normalizeForMatch(text: string): string {
  return text.replace(/\s+/g, " ").trim().toLowerCase();
}

/**
 * A summary is dropped when it only restates a step (its label or description), or when it is the
 * final answer itself: those would show the same wording twice.
 */
/** A future-tense announcement of the next action ("سأنشئ…", "Let me read…") is a plan, not a phase summary. */
export function isPlanningNote(text: string): boolean {
  const value = text.trim();
  return /^(سأ|سوف\s|سنقوم|سنبدأ|سنبدا|دعني|دعنا|الآن\s+سأ|أولاً\s+سأ|i('|’)ll\b|i will\b|let me\b|now i\b|next,?\s+i\b)/i.test(value);
}

export function visibleCheckpoints(
  checkpoints: Array<{ afterTools: number; text: string }>,
  tools: ToolActivity[],
  finalText: string,
  language: StepLanguage,
): Array<{ afterTools: number; text: string }> {
  const labels = tools
    .flatMap((tool) => [localizedToolStep(tool, language), tool.description, tool.preview])
    .map((label) => normalizeForMatch(label ?? ""))
    .filter((label) => label.length >= 8);
  const finalKey = normalizeForMatch(finalText);
  return checkpoints.filter((checkpoint) => {
    const key = normalizeForMatch(checkpoint.text);
    if (!key || isPlanningNote(checkpoint.text)) return false;
    if (finalKey && key === finalKey) return false;
    return !labels.some((label) => key === label || key.includes(label) || label.includes(key));
  });
}

export function BubbleMessage({ message, onCopy, onRetry, statusText, renderAssistantContent, renderFileOutput, toolLanguage = "ar" }: BubbleMessageProps) {
  const isUser = message.role === "user";
  const isSystem = message.role === "system";
  const isAgent = !isUser && !isSystem;
  const rawContent = isAgent && isTechnicalProviderError(message.content)
    ? friendlyError(message.content).message
    : message.content;
  const opening = isAgent ? (message.opening ?? "").trim() : "";
  // The streamed body can repeat the opening sentence; drop every copy so it only shows above the steps.
  const withoutOpening = stripOpening(rawContent, opening);
  const displayContent = isAgent ? dropRepeatedLines(withoutOpening) : message.content;
  const outputPaths = isAgent ? downloadablePaths(displayContent) : [];
  const hasFailedTool = (message.tools ?? []).some((tool) => tool.status === "failed");
  const runningTool = [...(message.tools ?? [])].reverse().find((tool) => tool.status === "running");
  const rawLiveStep = (runningTool ? localizedToolStep(runningTool, toolLanguage) : "") || statusText?.trim() || "";
  // Do not repeat in the live line what the message already says.
  const liveStep = rawLiveStep && !displayContent.includes(rawLiveStep) ? rawLiveStep : "";
  const hasSteps = isAgent && (message.tools?.length ?? 0) > 0;
  const tools = message.tools ?? [];
  const checkpoints = isAgent ? visibleCheckpoints(message.checkpoints ?? [], tools, displayContent, toolLanguage) : [];
  // Step groups are split at each summary so the summary sits between the phases it describes.
  const stepGroups: ReactNode[] = [];
  let cursor = 0;
  checkpoints.forEach((checkpoint, index) => {
    const end = Math.min(Math.max(checkpoint.afterTools, cursor), tools.length);
    if (end > cursor) stepGroups.push(<div key={`steps-${index}`} className="ethos-message-steps" dir="ltr"><ToolActivityTimeline tools={tools.slice(cursor, end)} onRetryFailed={onRetry} language={toolLanguage} /></div>);
    cursor = end;
    stepGroups.push(<div key={`checkpoint-${index}`} className="ethos-message-opening ethos-message-checkpoint">{renderAssistantContent(checkpoint.text)}</div>);
  });
  if (cursor < tools.length) stepGroups.push(<div key="steps-last" className="ethos-message-steps" dir="ltr"><ToolActivityTimeline tools={tools.slice(cursor)} onRetryFailed={onRetry} language={toolLanguage} /></div>);
  return (
    <>
      {/* Execution steps sit between the user's message and the agent's reply. */}
      {hasSteps && opening && <div className="ethos-message-opening">{renderAssistantContent(opening)}</div>}
      {hasSteps && stepGroups}
      <article className={cn("ethos-message-row flex gap-3", isUser && "is-user flex-row-reverse", isSystem && "is-system")}>
        <div className={cn("ethos-message-avatar mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full border", isUser ? "is-user border-midground/20 bg-midground/10 text-midground" : isSystem ? "is-system border-emerald-300/20 bg-emerald-300/10 text-emerald-200" : "is-agent border-slate-300/20 bg-slate-300/10 text-slate-300")}>{isUser ? <User className="h-4 w-4" /> : isSystem ? <Check className="h-4 w-4" /> : <Bot className="h-4 w-4" />}</div>
        <div className={cn("ethos-message-column max-w-[min(760px,86%)]", isUser && "items-end")}>
          <div className={cn("ethos-message-card rounded-2xl border px-4 py-3 shadow-sm", isUser ? "is-user rounded-tr-md border-midground/20 bg-midground/10 text-midground" : isSystem ? "is-system rounded-tl-md border-emerald-300/20 bg-emerald-300/[0.06] text-midground" : "is-agent rounded-tl-md border-border bg-card text-midground")}>
            <div className="mb-2 flex items-center gap-2 text-[0.66rem] font-semibold uppercase tracking-[0.14em] text-text-tertiary"><span>{isUser ? "You" : isSystem ? "Workspace update" : "Ethos"}</span>{isAgent && message.status === "streaming" && <><span className="ethos-live-pill">Working</span><span className="ethos-live-indicator" role="status" aria-label="Ethos is thinking"><span className="ethos-thinking-orb" aria-hidden="true" /></span></>}</div>
            {isAgent && message.plan && <div className="ethos-plan-message mb-3" dir="ltr"><p className="ethos-plan-label">خطة العمل</p><div className="text-[0.95rem] leading-7 text-midground">{renderAssistantContent(message.plan)}</div></div>}
            {displayContent ? <div dir="auto">{isUser ? <p dir="auto" className="whitespace-pre-wrap text-[0.95rem] leading-7">{displayContent}</p> : renderAssistantContent(displayContent)}{outputPaths.length > 0 && <div className="mt-3 grid gap-2 border-t border-border pt-3">{outputPaths.map((filePath) => <div key={filePath} className="min-w-0 w-full">{renderFileOutput(filePath)}</div>)}</div>}{isAgent && message.status === "streaming" && liveStep && <div className="ethos-working-status" role="status" aria-live="polite"><span dir="ltr">{liveStep}</span><span className="ethos-working-dots" aria-hidden="true"><i /><i /><i /></span></div>}</div> : message.status === "streaming" ? <div className="ethos-working-status ethos-working-status-empty" role="status" aria-live="polite"><span dir="ltr">{liveStep}</span><span className="ethos-working-dots" aria-hidden="true"><i /><i /><i /></span></div> : null}
            {isAgent && message.status === "complete" && hasSteps && <div className="ethos-task-complete"><span><Check className="h-3.5 w-3.5" /> اكتملت المهمة</span><button type="button" onClick={() => onCopy(displayContent)} aria-label="نسخ الرد"><Copy className="h-3.5 w-3.5" /></button><button type="button" onClick={onRetry} aria-label="إعادة المحاولة"><RotateCw className="h-3.5 w-3.5" /></button></div>}
          </div>
          <div className={cn("mt-1 flex items-center gap-2 text-[0.68rem] text-text-tertiary", isUser && "justify-end")}><span>{message.time}</span>{!isUser && <><button type="button" onClick={() => onCopy(displayContent)} className="rounded p-1 hover:text-midground" aria-label="Copy response" title="Copy response"><Copy className="h-3 w-3" /></button>{(message.status === "error" || hasFailedTool) && <button type="button" onClick={onRetry} className="inline-flex items-center gap-1 rounded px-2 py-1 text-red-200 hover:bg-red-300/10" title="Retry task">إعادة المحاولة</button>}</>}</div>
        </div>
      </article>
    </>
  );
}
