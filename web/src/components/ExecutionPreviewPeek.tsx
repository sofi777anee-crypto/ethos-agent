import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";
import { localizedToolStep, type StepLanguage } from "@/lib/bubble-chat-utils";
import type { PreviewState } from "@/lib/bubble-chat-types";

type ExecutionPreviewPeekProps = {
  preview: PreviewState;
  onOpen: () => void;
  language?: StepLanguage;
};

const COPY = {
  ar: {
    browser: "متصفح", file: "ملف", tool: "أداة",
    result: "النتيجة", running: "قيد التنفيذ", completed: "اكتملت",
    working: "جارٍ العمل", executing: "الوكيل ينفذ هذه المهمة الآن", open: "اضغط لفتح تفاصيل التنفيذ",
    fallback: "تنفيذ خطوة", openLabel: "فتح معاينة التنفيذ", detailsLabel: "تفاصيل الخطوة",
  },
  en: {
    browser: "Browser", file: "File", tool: "Tool",
    result: "Result", running: "Running", completed: "Completed",
    working: "Working", executing: "Ethos is executing this task", open: "Click to open execution details",
    fallback: "Running step", openLabel: "Open execution preview", detailsLabel: "Step details",
  },
} as const;

export function ExecutionPreviewPeek({ preview, onOpen, language = "ar" }: ExecutionPreviewPeekProps) {
  const t = COPY[language];
  const dir = language === "ar" ? "rtl" : "ltr";
  const thumbnail = preview.liveFrame || preview.screenshotUrl;
  const rawDetail = preview.browserMetadata?.title || preview.filePath || preview.lines.at(-1) || "";
  const step = localizedToolStep({ id: "preview", name: preview.title, preview: rawDetail, startedAt: 0, status: preview.live ? "running" : "complete" }, language);
  const toolLabel = preview.kind === "browser" ? t.browser : preview.kind === "file" ? t.file : t.tool;
  return <div className="ethos-execution-preview" dir="ltr">
    <div className="ethos-execution-tool-card" aria-label={`${t.detailsLabel}: ${step}`}>
      <div className="ethos-execution-tool-top"><span className="ethos-execution-tool-badge">{toolLabel}</span><span className="ethos-execution-tool-name" dir={dir}>{step}</span></div>
      <div className="ethos-execution-tool-body">{thumbnail && <img className="ethos-execution-tool-thumb" src={thumbnail} alt={language === "ar" ? "معاينة حية" : "Live preview"} />}<code className="ethos-execution-tool-args">{rawDetail || t.fallback}</code></div>
      <div className="ethos-execution-tool-result"><span dir={dir}>{t.result}</span><strong dir={dir}>{preview.live ? t.running : t.completed}</strong></div>
    </div>
    <button type="button" className="ethos-execution-working" onClick={onOpen} aria-label={`${t.openLabel}: ${step}`} title={t.openLabel}>
      <span className={cn("ethos-execution-orb", preview.live && "is-live")} aria-hidden="true"><span className="ethos-execution-orb-core" />{thumbnail ? <img src={thumbnail} alt="" /> : null}</span>
      <span className="ethos-execution-working-copy" dir={dir}><strong>{preview.live ? t.working : t.completed}</strong><span>{preview.live ? t.executing : t.open}</span></span>
      <ChevronDown className="ethos-execution-open h-4 w-4" aria-hidden="true" />
    </button>
  </div>;
}
