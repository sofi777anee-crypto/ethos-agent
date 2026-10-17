import { Check, ChevronDown, Loader2, X } from "lucide-react";
import { cn } from "@/lib/utils";
import {
  arabicToolDescription,
  formatDuration,
  toolGlyph,
  toolResultSummary,
  toolTechnicalToken,
  type ToolActivity,
} from "@/lib/bubble-chat-utils";

type ToolActivityTimelineProps = {
  tools: ToolActivity[];
  onRetryFailed?: (tool: ToolActivity) => void;
};

export function ToolActivityTimeline({ tools, onRetryFailed }: ToolActivityTimelineProps) {
  const completed = tools.filter((tool) => tool.status === "complete").length;
  const failed = tools.filter((tool) => tool.status === "failed").length;
  const active = tools.filter((tool) => tool.status === "running").length;

  return <div className="ethos-execution-timeline-wrap" dir="ltr" aria-label="خطوات Agent execution">
    <div className="ethos-timeline-overview"><strong>خط زمني للتنفيذ</strong><span>{completed}/{tools.length} مكتملة</span>{active > 0 && <span className="is-live">{active} قيد التنفيذ</span>}{failed > 0 && <span className="is-failed">{failed} فاشلة</span>}</div>
    <div className="ethos-execution-timeline">
      {tools.map((tool, index) => {
        const done = tool.status === "complete";
        const failed = tool.status === "failed";
        const technical = toolTechnicalToken(tool);
        const statusLabel = failed ? "Failedت الخطوة" : done ? "اكتملت" : "قيد التنفيذ";
        const StateIcon = failed ? X : done ? Check : Loader2;
        return <div key={tool.id} className={cn("ethos-timeline-step", done && "is-done", failed && "is-failed", !done && !failed && "is-active")}>
          <div className="ethos-timeline-rail" aria-hidden="true"><span className="ethos-timeline-node"><StateIcon className={cn("h-3.5 w-3.5", !done && !failed && "animate-spin")} /></span>{index < tools.length - 1 && <span className="ethos-timeline-connector" />}</div>
          <details className="ethos-timeline-card" open={!done && !failed}>
            <summary className="ethos-timeline-summary list-none [&::-webkit-details-marker]:hidden">
              <span className="ethos-timeline-index">{String(index + 1).padStart(2, "0")}</span>
              <span className="ethos-timeline-copy"><strong dir="ltr">{arabicToolDescription(tool)}</strong><em dir="ltr" className="ethos-timeline-english">{tool.name}</em>{technical && <code dir="ltr" className="ethos-timeline-technical">{technical}</code>}<small>{statusLabel} / {done ? "Completed" : failed ? "Failed" : "Running"} · {formatDuration(tool.durationMs, tool.startedAt)}</small></span>
              <span className="ethos-timeline-kind">{toolGlyph(tool)}</span>
              <ChevronDown className="ethos-timeline-chevron h-4 w-4" />
            </summary>
            <div className="ethos-timeline-details">
              <p dir="ltr">{arabicToolDescription(tool)}</p>
              {(done || failed) && tool.result && <><p className="mt-2 font-medium text-slate-700" dir="ltr">النتيجة المختصرة: {toolResultSummary(tool.result)}</p><details className="mt-2"><summary className="cursor-pointer text-xs text-blue-700">عرض البيانات الخام</summary><pre>{tool.result}</pre></details></>}
              {done && tool.diff && <details className="ethos-timeline-diff"><summary>عرض تغييرات الملفات</summary><pre>{tool.diff}</pre></details>}
              {failed && onRetryFailed && <button type="button" className="ethos-timeline-retry" onClick={() => onRetryFailed(tool)} aria-label={`إعادة محاولة ${tool.name}`}>إعادة محاولة المهمة من هذه الخطوة</button>}
            </div>
          </details>
        </div>;
      })}
    </div>
  </div>;
}
