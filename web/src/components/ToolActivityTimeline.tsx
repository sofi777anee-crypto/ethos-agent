import { PenLine, Search, SquareTerminal, FileText, ListChecks, GitCompare } from "lucide-react";
import { cn } from "@/lib/utils";
import {
  detectStepLanguage,
  localizedToolStep,
  toolResultSummary,
  type StepLanguage,
  type ToolActivity,
} from "@/lib/bubble-chat-utils";

type ToolActivityTimelineProps = {
  tools: ToolActivity[];
  onRetryFailed?: (tool: ToolActivity) => void;
  language?: StepLanguage;
};

const COPY = {
  ar: {
    raw: "عرض البيانات الخام",
    diff: "عرض تغييرات الملفات",
    result: "النتيجة المختصرة:",
    retry: "إعادة محاولة المهمة من هذه الخطوة",
    region: "خطوات التنفيذ",
  },
  en: {
    raw: "Show raw output",
    diff: "Show file changes",
    result: "Summary:",
    retry: "Retry the task from this step",
    region: "Execution steps",
  },
} as const;

// Icon by kind, matching the reference list: pen for edits, magnifier for search, >_ for commands.
function StepIcon({ tool }: { tool: ToolActivity }) {
  const source = `${tool.name} ${tool.preview ?? ""}`;
  let Icon = SquareTerminal;
  if (/browser|navigate|web|search/i.test(source)) Icon = Search;
  else if (/read|file|cat|grep|rg|find/i.test(source)) Icon = FileText;
  else if (/edit|write|patch|create|modify/i.test(source)) Icon = PenLine;
  else if (/git|commit|branch|diff|status/i.test(source)) Icon = GitCompare;
  else if (/todo|plan|task/i.test(source)) Icon = ListChecks;
  return <span aria-hidden="true" className="inline-grid h-[14px] w-[14px] shrink-0 place-items-center rounded-[3px] border border-[#9a9a9a] bg-[#f4f4f4] text-[#777]"><Icon style={{ width: 9, height: 9 }} strokeWidth={2.2} /></span>;
}

export function ToolActivityTimeline({ tools, onRetryFailed, language }: ToolActivityTimelineProps) {
  const lang: StepLanguage = language ?? detectStepLanguage(tools.map((tool) => `${tool.description ?? ""} ${tool.preview ?? ""}`).join(" "));
  const t = COPY[lang];
  const dir = lang === "ar" ? "rtl" : "ltr";

  return <div className="flex flex-col" dir="ltr" aria-label={t.region}>
    {tools.map((tool) => {
      const failedStep = tool.status === "failed";
      const step = localizedToolStep(tool, lang);
      const expandable = Boolean((tool.status === "complete" || failedStep) && (tool.result || tool.diff || (failedStep && onRetryFailed)));
      const row = <>
        <StepIcon tool={tool} />
        <span dir={dir} className="min-w-0 flex-1 truncate text-start" style={{ color: "#777", fontSize: 13, lineHeight: "28px" }}>{step}</span>
      </>;
      const rowClass = cn("flex min-h-[28px] w-full items-center gap-2", lang === "ar" ? "flex-row" : "flex-row-reverse");
      if (!expandable) return <div key={tool.id} className={rowClass} dir={dir}>{row}</div>;
      return <details key={tool.id} className="group" dir={dir}>
        <summary className={cn(rowClass, "cursor-pointer list-none [&::-webkit-details-marker]:hidden")}>{row}</summary>
        <div className="ps-6 pb-2 text-[12px] leading-5 text-[#777]" dir={dir}>
          {tool.result && <p className="mt-1 font-medium" dir={dir}>{t.result} {toolResultSummary(tool.result)}</p>}
          {tool.result && <details className="mt-1"><summary className="cursor-pointer" dir={dir}>{t.raw}</summary><pre className="whitespace-pre-wrap break-words" dir="ltr">{tool.result}</pre></details>}
          {tool.status === "complete" && tool.diff && <details className="mt-1"><summary className="cursor-pointer" dir={dir}>{t.diff}</summary><pre className="whitespace-pre-wrap break-words" dir="ltr">{tool.diff}</pre></details>}
          {failedStep && onRetryFailed && <button type="button" className="mt-1 underline" onClick={() => onRetryFailed(tool)} aria-label={`${t.retry}: ${step}`} dir={dir}>{t.retry}</button>}
        </div>
      </details>;
    })}
  </div>;
}
