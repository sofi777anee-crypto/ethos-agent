export type ToolActivity = {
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

export function recoveryHint(error: string): string {
  const normalized = error.toLowerCase();
  if (normalized.includes("timeout") || normalized.includes("timed out")) return "The previous attempt timed out. Reduce scope, continue from the last verified step, and avoid repeating completed work.";
  if (normalized.includes("permission") || normalized.includes("denied") || normalized.includes("forbidden")) return "The previous attempt hit a permission problem. Re-check permissions and ask for approval instead of repeating the blocked action.";
  if (normalized.includes("schema") || normalized.includes("invalid_request")) return "The previous request had an incompatible schema. Use the simplest compatible tool call and validate arguments before retrying.";
  if (normalized.includes("test") || normalized.includes("check") || normalized.includes("build")) return "A verification step failed. Inspect the exact failure, make the smallest corrective change, and rerun only the relevant check.";
  return "The previous attempt failed. Inspect its last result, preserve completed work, choose a different safe approach, and verify before reporting completion.";
}

export function downloadablePaths(content: string): string[] {
  const extensions = "zip|tar|gz|tgz|pdf|docx?|xlsx?|pptx?|csv|json|md|txt|png|jpe?g|webp|mp3|mp4";
  const absolute = content.match(new RegExp(`(?:\\/[A-Za-z0-9._~:@%+\\-]+)+(?:\\.(?:${extensions}))(?:\\b|$)`, "gi")) ?? [];
  const relativeArtifact = content.match(new RegExp(`(?:workspace|workspaces|output|outputs|artifacts|downloads|generated)[\\/][A-Za-z0-9._~:@%+\\-/]+\\.(?:${extensions})(?:\\b|$)`, "gi")) ?? [];
  const named = content.match(new RegExp(`(?<![\\w/-])[A-Za-z0-9][A-Za-z0-9._-]*\\.(?:${extensions})(?:\\b|$)`, "gi")) ?? [];
  const qualified = [...absolute, ...relativeArtifact];
  const qualifiedNames = new Set(qualified.map((path) => path.split(/[\\/]/).pop()?.toLowerCase()).filter(Boolean));
  const aliases = named.filter((path) => !qualifiedNames.has(path.toLowerCase()));
  return [...new Set([...qualified, ...aliases])];
}

export function isPreviewablePath(filePath: string): boolean {
  return /\.(?:pdf|png|jpe?g|webp|gif|svg|mp3|mp4|wav)$/i.test(filePath);
}

export function formatFileSize(bytes: number | null): string {
  if (bytes == null || !Number.isFinite(bytes)) return "الحجم غير متاح";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(1)} GB`;
}

export function fileKind(filePath: string, mimeType: string): string {
  if (mimeType.startsWith("image/")) return "صورة";
  if (mimeType === "application/pdf") return "PDF";
  if (mimeType.startsWith("audio/")) return "صوت";
  if (mimeType.startsWith("video/")) return "فيديو";
  return filePath.split(".").pop()?.toUpperCase() || "ملف";
}

export function formatDuration(durationMs?: number, startedAt?: number): string {
  const elapsed = durationMs ?? (startedAt ? Math.max(0, Date.now() - startedAt) : undefined);
  if (elapsed == null) return "جارٍ الآن";
  if (elapsed < 1000) return `${elapsed}ms`;
  return `${(elapsed / 1000).toFixed(elapsed >= 10000 ? 0 : 1)}s`;
}

export function toolGlyph(tool: ToolActivity): string {
  const source = `${tool.name} ${tool.preview ?? ""}`;
  if (/browser|navigate|web|search/i.test(source)) return "⌕";
  if (/read|file|cat|grep|rg|find/i.test(source)) return "▤";
  if (/edit|write|patch|create|modify/i.test(source)) return "✎";
  if (/git|commit|branch|diff|status/i.test(source)) return "↔";
  if (/todo|plan|task/i.test(source)) return "☷";
  return ">_";
}

export function arabicToolDescription(tool: ToolActivity): string {
  const source = [tool.name, tool.description, tool.preview, tool.result]
    .map((value) => (value ?? "").replace(/\s+/g, " ").trim())
    .filter(Boolean).join(" ");
  const paths = [...new Set((source.match(/(?:\/home\/ubuntu\/)?(?:workspace|src|web|docs|taskflow)\/[A-Za-z0-9._/-]+/gi) ?? []))];
  const url = source.match(/https?:\/\/[^\s"'}]+/i)?.[0];
  const command = source.match(/(?:npm|pnpm|yarn|python|node|uv|git|curl)\s+[A-Za-z0-9_./:@=-]+(?:\s+[A-Za-z0-9_./:@=-]+)*/i)?.[0];
  const technical = paths[0] || url || command;
  const arabic = [tool.description, tool.preview]
    .find((value) => /[\u0600-\u06ff]/.test(value ?? ""))
    ?.replace(/\s+/g, " ").trim();
  if (arabic) return arabic;
  const live = [tool.description, tool.preview, tool.result]
    .map((value) => (value ?? "").replace(/\s+/g, " ").trim())
    .find(Boolean);
  if (live) return live.length > 180 ? `${live.slice(0, 177)}…` : live;
  return technical ? `\`${technical}\`` : tool.name.trim();
}

export function toolTechnicalToken(tool: ToolActivity): string {
  const source = [tool.name, tool.description, tool.preview, tool.result].filter(Boolean).join(" ");
  return source.match(/(?:\/home\/ubuntu\/)?(?:workspace|src|web|docs|taskflow)\/[A-Za-z0-9._/-]+/i)?.[0]
    || source.match(/https?:\/\/[^\s"'}]+/i)?.[0]
    || source.match(/(?:npm|pnpm|yarn|python|node|uv|git|curl)\s+[A-Za-z0-9_./:@=-]+(?:\s+[A-Za-z0-9_./:@=-]+)*/i)?.[0]
    || "";
}

export function toolResultSummary(result?: string): string {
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

export function toolResultFailed(payload: Record<string, unknown>, result: string): boolean {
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

export type StepLanguage = "ar" | "en";

export function detectStepLanguage(text: string): StepLanguage {
  const arabic = (text.match(/[\u0600-\u06ff]/g) ?? []).length;
  const latin = (text.match(/[A-Za-z]/g) ?? []).length;
  if (arabic > 0 && arabic >= latin) return "ar";
  if (latin > 0) return "en";
  return "ar";
}

// Language of the turn: the nearest user message before the given index.
export function turnLanguage(messages: { role: string; content: string }[], index: number): StepLanguage {
  for (let i = index - 1; i >= 0; i -= 1) {
    if (messages[i]?.role === "user") return detectStepLanguage(messages[i].content ?? "");
  }
  return "ar";
}

const STEP_TEMPLATES: { match: RegExp; ar: string; en: string }[] = [
  { match: /^(terminal|execute_code|browser_exec|process_manage)$/i, ar: "تشغيل أمر", en: "Running command" },
  { match: /^read_file$/i, ar: "قراءة ملف", en: "Reading file" },
  { match: /^(write_file|patch)$/i, ar: "تعديل ملف", en: "Editing file" },
  { match: /^search_files$/i, ar: "البحث في الملفات", en: "Searching files" },
  { match: /^(web_search|x_search)$/i, ar: "البحث على الويب", en: "Searching the web" },
  { match: /^web_extract$/i, ar: "قراءة محتوى صفحة", en: "Reading web page" },
  { match: /^browser_/i, ar: "تصفح الصفحة", en: "Browsing page" },
  { match: /^image_generate$/i, ar: "توليد صورة", en: "Generating image" },
  { match: /^video_generate$/i, ar: "توليد فيديو", en: "Generating video" },
  { match: /^(vision_analyze|video_analyze)$/i, ar: "تحليل الوسائط", en: "Analyzing media" },
  { match: /^todo_list$/i, ar: "تحديث قائمة المهام", en: "Updating task list" },
  { match: /^delegate_task$/i, ar: "تفويض مهمة فرعية", en: "Delegating subtask" },
];

function clipStep(value: string, max = 180): string {
  return value.length > max ? `${value.slice(0, max - 3)}…` : value;
}

// Step text in the user's language. The agent's own description is used only when it is already
// in that language; otherwise a template is built from the tool kind and its argument preview.
export function localizedToolStep(tool: ToolActivity, language: StepLanguage): string {
  const own = (tool.description ?? "").replace(/\s+/g, " ").trim();
  if (own && detectStepLanguage(own) === language) return clipStep(own);
  const template = STEP_TEMPLATES.find((item) => item.match.test(tool.name ?? ""));
  const label = template ? template[language] : language === "ar" ? "تنفيذ خطوة" : "Running step";
  const target = (tool.preview ?? "").replace(/\s+/g, " ").trim();
  return target ? `${label}: ${clipStep(target, 120)}` : label;
}
