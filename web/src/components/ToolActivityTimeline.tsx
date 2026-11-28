import { Check, ChevronDown, Loader2, X } from "lucide-react";
import { cn } from "@/lib/utils";
import {
  detectStepLanguage,
  formatDuration,
  localizedToolStep,
  toolGlyph,
  toolResultSummary,
  toolTechnicalToken,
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
    title: "خط زمني للتنفيذ",
    progress: (done: number, total: number) => `${done}/${total} مكتملة`,
    live: (count: number) => `${count} قيد التنفيذ`,
    failed: (count: number) => `${count} فاشلة`,
    done: "اكتملت",
    failedStep: "فشلت الخطوة",
    running: "قيد التنفيذ",
    result: "النتيجة المختصرة:",
    raw: "عرض البيانات الخام",
    diff: "عرض تغييرات الملفات",
    retry: "إعادة محاولة المهمة من هذه الخطوة",
    region: "خطوات التنفيذ",
  },
  en: {
    title: "Execution timeline",
    progress: (done: number, total: number) => `${done}/${total} completed`,
    live: (count: number) => `${count} running`,
    failed: (count: number) => `${count} failed`,
    done: "Completed",
    failedStep: "Failed",
    running: "Running",
    result: "Summary:",
    raw: "Show raw output",
    diff: "Show file changes",
    retry: "Retry the task from this step",
    region: "Execution steps",
  },
} as const;

export function ToolActivityTimeline({ tools, onRetryFailed, language }: ToolActivityTimelineProps) {
  const lang: StepLanguage = language ?? detectStepLanguage(tools.map((tool) => `${tool.description ?? ""} ${tool.preview ?? ""}`).join(" "));
  const t = COPY[lang];
  const dir = lang === "ar" ? "rtl" : "ltr";
  const completed = tools.filter((tool) => tool.status === "complete").length;
  const failed = tools.filter((tool) => tool.status === "failed").length;
  const active = tools.filter((tool) => tool.status === "running").length;

  return <div className="ethos-execution-timeline-wrap" dir="ltr" aria-label={t.region}>
    <div className="ethos-timeline-overview"><strong dir={dir}>{t.title}</strong><span dir={dir}>{t.progress(completed, tools.length)}</span>{active > 0 && <span className="is-live" dir={dir}>{t.live(active)}</span>}{failed > 0 && <span className="is-failed" dir={dir}>{t.failed(failed)}</span>}</div>
    <div className="ethos-execution-timeline">
      {tools.map((tool, index) => {
        const done = tool.status === "complete";
        const failedStep = tool.status === "failed";
        const technical = toolTechnicalToken(tool);
        const step = localizedToolStep(tool, lang);
        const statusLabel = failedStep ? t.failedStep : done ? t.done : t.running;
        const StateIcon = failedStep ? X : done ? Check : Loader2;
        return <div key={tool.id} className={cn("ethos-timeline-step", done && "is-done", failedStep && "is-failed", !done && !failedStep && "is-active")}>
          <div className="ethos-timeline-rail" aria-hidden="true"><span className="ethos-timeline-node"><StateIcon className={cn("h-3.5 w-3.5", !done && !failedStep && "animate-spin")} /></span>{index < tools.length - 1 && <span className="ethos-timeline-connector" />}</div>
          <details className="ethos-timeline-card" open={!done && !failedStep}>
            <summary className="ethos-timeline-summary list-none [&::-webkit-details-marker]:hidden">
              <span className="ethos-timeline-index">{String(index + 1).padStart(2, "0")}</span>
              <span className="ethos-timeline-copy"><strong dir={dir}>{step}</strong>{technical && <code dir="ltr" className="ethos-timeline-technical">{technical}</code>}<small dir={dir}>{statusLabel} · {formatDuration(tool.durationMs, tool.startedAt)}</small></span>
              <span className="ethos-timeline-kind">{toolGlyph(tool)}</span>
              <ChevronDown className="ethos-timeline-chevron h-4 w-4" />
            </summary>
            <div className="ethos-timeline-details">
              <p dir={dir}>{step}</p>
              {(done || failedStep) && tool.result && <><p className="mt-2 font-medium text-slate-700" dir={dir}>{t.result} {toolResultSummary(tool.result)}</p><details className="mt-2"><summary className="cursor-pointer text-xs text-blue-700" dir={dir}>{t.raw}</summary><pre>{tool.result}</pre></details></>}
              {done && tool.diff && <details className="ethos-timeline-diff"><summary dir={dir}>{t.diff}</summary><pre>{tool.diff}</pre></details>}
              {failedStep && onRetryFailed && <button type="button" className="ethos-timeline-retry" onClick={() => onRetryFailed(tool)} aria-label={`${t.retry}: ${step}`} dir={dir}>{t.retry}</button>}
            </div>
          </details>
        </div>;
      })}
    </div>
  </div>;
}
