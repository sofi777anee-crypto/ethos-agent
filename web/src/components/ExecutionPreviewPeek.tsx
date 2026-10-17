import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";
import type { PreviewState } from "@/lib/bubble-chat-types";

type ExecutionPreviewPeekProps = {
  preview: PreviewState;
  onOpen: () => void;
};

export function ExecutionPreviewPeek({ preview, onOpen }: ExecutionPreviewPeekProps) {
  const thumbnail = preview.liveFrame || preview.screenshotUrl;
  const detail = preview.browserMetadata?.title || preview.filePath || preview.lines.at(-1) || "Executing step";
  const toolLabel = preview.kind === "browser" ? "Browser" : preview.kind === "file" ? "File" : "MCP";
  return <div className="ethos-execution-preview" dir="ltr">
    <div className="ethos-execution-tool-card" aria-label={`تفاصيل أداة ${preview.title}`}>
      <div className="ethos-execution-tool-top"><span className="ethos-execution-tool-badge">{toolLabel}</span><span className="ethos-execution-tool-name">{preview.title}</span></div>
      <div className="ethos-execution-tool-body">{thumbnail && <img className="ethos-execution-tool-thumb" src={thumbnail} alt="معاينة حية" />}<code className="ethos-execution-tool-args">{detail}</code></div>
      <div className="ethos-execution-tool-result"><span>Result</span><strong>{preview.live ? "Running" : "Completed"}</strong></div>
    </div>
    <button type="button" className="ethos-execution-working" onClick={onOpen} aria-label={`فتح معاينة التنفيذ: ${preview.title}`} title="فتح معاينة التنفيذ">
      <span className={cn("ethos-execution-orb", preview.live && "is-live")} aria-hidden="true"><span className="ethos-execution-orb-core" />{thumbnail ? <img src={thumbnail} alt="" /> : null}</span>
      <span className="ethos-execution-working-copy"><strong>{preview.live ? "Working" : "Completed"}</strong><span>{preview.live ? "Ethos is executing this task" : "Click to open execution details"}</span></span>
      <ChevronDown className="ethos-execution-open h-4 w-4" aria-hidden="true" />
    </button>
  </div>;
}
