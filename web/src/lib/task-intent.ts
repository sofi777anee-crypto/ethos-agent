import { fetchJSON } from "@/lib/api";

export type TaskIntent = {
  route: "chat" | "website" | "apk" | "agent" | "video" | "clarify";
  confidence: number;
  intent_kind: "conversation" | "information" | "action" | "ambiguous";
  goal: string;
  capabilities: string[];
  pipeline: string;
  execution_mode: "plan_only" | "execute";
  clarification_question: string;
};

export type VideoPreflight = {
  pipeline: string;
  status: "ready" | "needs_configuration" | "degraded";
  checks: Array<{ name: string; status: "ready" | "missing" | "optional"; detail: string }>;
  available_providers: string[];
  estimated_cost: string;
  approval_required: boolean;
  next_steps: string[];
};

export type VideoGenerationProof = {
  valid: boolean;
  artifact?: string;
  durationSeconds?: number;
  provider?: string;
  blocker?: string;
};

export type IntentContextMessage = {
  role: "user" | "assistant";
  content: string;
};

const MAX_INTENT_CONTEXT_MESSAGES = 6;
const MAX_INTENT_CONTEXT_CHARS = 1_500;

export function buildIntentContext(
  messages: readonly { role: string; content: string; status?: string }[],
): IntentContextMessage[] {
  const context: IntentContextMessage[] = [];
  for (const message of messages) {
    if (message.role !== "user" && message.role !== "assistant") continue;
    if (message.status && message.status !== "complete") continue;
    const content = message.content.trim();
    if (!content) continue;
    context.push({ role: message.role, content: content.slice(-MAX_INTENT_CONTEXT_CHARS) });
  }
  return context.slice(-MAX_INTENT_CONTEXT_MESSAGES);
}

const ARABIC_SCRIPT = /[\u0600-\u06FF]/;
const EXPLICIT_LANGUAGE_SWITCH = /\b(?:answer|reply|respond|write|speak)(?:\s+to\s+me)?\s+in\s+english\b|\bplease\s+use\s+english\b|بالإنجليزية|بالانجليزية|باللغة\s+الإنجليزية|باللغة\s+الانجليزية/i;

export function buildConversationLanguageInstruction(
  text: string,
  context: readonly IntentContextMessage[],
): string {
  const trimmed = text.trim();
  const isBriefReply = trimmed.length > 0 && trimmed.length <= 48 && trimmed.split(/\s+/).length <= 4;
  const ArabicConversation = ARABIC_SCRIPT.test(trimmed) || context.some(({ content }) => ARABIC_SCRIPT.test(content));
  if (!isBriefReply || !ArabicConversation || EXPLICIT_LANGUAGE_SWITCH.test(trimmed)) return "";
  return "\n\nConversation-language continuity: The surrounding conversation is in Arabic. Keep responding in Arabic, including any clarification questions. A short Latin-script answer such as \"pdf\" is a file-format token, not a request to switch to English. Change languages only if the user explicitly asks.";
}

type WorkflowGuidance = {
  stages: string;
  review: string;
};

const DEFAULT_WORKFLOW_GUIDANCE: WorkflowGuidance = {
  stages: "intake -> source/media review -> concept and treatment -> plan/script -> assets -> edit/compose -> QA -> delivery",
  review: "Check that the result matches the brief, all source assets are accounted for, timing is coherent, and the final files are playable and correctly delivered.",
};

const WORKFLOW_GUIDANCE: Record<string, WorkflowGuidance> = {
  "cinematic": {
    stages: "source-media review -> mood/research -> treatment options -> shot/beat plan -> edit -> color and sound pass -> rough cut review -> final master",
    review: "Prioritize emotional arc, source-footage continuity, pacing, color consistency, music/dialogue balance, and an honest delivery promise.",
  },
  "animated-explainer": {
    stages: "research brief -> concept options -> approved script -> scene plan -> narration and visual assets -> edit -> compose and mix -> review -> delivery",
    review: "Check factual grounding, narrative clarity, script duration, visual variety, narration coverage, subtitle correctness, and asset consistency.",
  },
  "screen-demo": {
    stages: "product/task intake -> screen-flow review -> demo outline -> capture plan -> clean capture -> edit and callouts -> captions -> usability QA -> delivery",
    review: "Check that every interaction is legible, the flow has no unexplained gaps, sensitive data is hidden, cursor emphasis is useful, and captions match the action.",
  },
  "podcast-repurpose": {
    stages: "audio/transcript review -> highlight discovery -> clip strategy -> selected excerpts -> captions and visual treatment -> audio cleanup -> platform exports -> QA",
    review: "Check quote fidelity, hook strength, speech intelligibility, caption timing, vertical/square framing where requested, and that excerpts retain context.",
  },
  "talking-head": {
    stages: "footage and speaker review -> editorial angle -> script or selects -> performance/audio cleanup -> edit -> captions and framing -> review -> delivery",
    review: "Check speaker continuity, natural cuts, eye-line and framing, voice intelligibility, caption accuracy, and that edits do not change meaning.",
  },
  "avatar-spokesperson": {
    stages: "brief and audience -> spokesperson treatment -> script and performance plan -> avatar/voice assets -> edit -> captions and brand pass -> approval review -> delivery",
    review: "Check pronunciation, lip-sync or performance quality, brand safety, factual claims, pacing, captions, and disclosure requirements where applicable.",
  },
  "animation": {
    stages: "concept intake -> visual language -> storyboard -> animatic -> designed assets -> animation pass -> sound/compose -> review -> delivery",
    review: "Check readable motion, timing, visual hierarchy, continuity between scenes, easing quality, sound synchronization, and render stability.",
  },
  "character-animation": {
    stages: "character and world brief -> design/rig plan -> storyboard -> pose and action plan -> animation -> lighting/compose -> performance review -> delivery",
    review: "Check character consistency, readable poses, motion arcs, scene continuity, camera intent, and that the chosen fidelity matches the approved scope.",
  },
  "documentary-montage": {
    stages: "source and archive review -> research and fact map -> editorial angle -> sequence/beat plan -> selects and edit -> sound and color -> fact/rights QA -> delivery",
    review: "Check source provenance, factual accuracy, chronology, narrative balance, rights-sensitive material, audio clarity, and attribution requirements.",
  },
  "clip-factory": {
    stages: "source batch inventory -> selection rules -> highlight extraction -> per-clip treatment -> captions and reframing -> batch render -> sample QA -> delivery",
    review: "Check every output against the selection rules, avoid duplicate or empty clips, preserve speech context, validate filenames/metadata, and sample the batch before delivery.",
  },
  "localization-dub": {
    stages: "source and dialogue review -> translation/adaptation brief -> localized script -> voice selection and recording -> timing/lip-sync -> subtitles -> language QA -> delivery",
    review: "Check meaning preservation, cultural adaptation, pronunciation, timing, subtitle alignment, mixed-language artifacts, and per-language exports.",
  },
  "hybrid": {
    stages: "source-media review -> gap analysis -> hybrid treatment -> source and generated asset plan -> edit/compose -> continuity and sound pass -> review -> delivery",
    review: "Keep supplied media primary where appropriate, make generated inserts stylistically coherent, preserve continuity, and label uncertainty or substitutions honestly.",
  },
};

const WORKFLOW_TOOLS: Record<string, string> = {
  "cinematic": "video_analyze, terminal/file tools, video_generate when gap-filling is approved, and available audio/compose tools",
  "animated-explainer": "web_search, image_generate, text_to_speech, video_generate when approved, terminal/file tools, and vision_analyze for QA",
  "screen-demo": "browser/terminal capture tools, video_analyze, terminal/file tools, and compose tools",
  "podcast-repurpose": "audio/transcription tools, video_analyze, terminal/file tools, text_to_speech only when dubbing is requested, and compose tools",
  "talking-head": "video_analyze, terminal/file tools, text_to_speech only for replacement narration, and compose tools",
  "avatar-spokesperson": "text_to_speech, video_generate when configured, image_generate when needed, terminal/file tools, and vision_analyze",
  "animation": "image_generate, video_generate when configured, terminal/file tools, and vision_analyze for motion QA",
  "character-animation": "image_generate, video_generate when configured, terminal/file tools, and vision_analyze for continuity QA",
  "documentary-montage": "web_search, video_analyze, terminal/file tools, and available audio/compose tools",
  "clip-factory": "video_analyze, terminal/file tools, and compose tools; use video_generate only for explicitly approved inserts",
  "localization-dub": "video_analyze, audio/transcription tools, text_to_speech, terminal/file tools, and compose tools",
  "hybrid": "video_analyze, image_generate or video_generate for approved gaps, terminal/file tools, and compose tools",
};

/**
 * Hidden execution guidance for video-production turns. The user never sees
 * this label or chooses a pipeline; the semantic router has already decided
 * that the requested deliverable needs a production workflow.
 */
export function buildOpenMontageVideoInstruction(intent: TaskIntent, preflight?: VideoPreflight): string {
  const goal = intent.goal.trim() || "the requested video deliverable";
  const capabilities = intent.capabilities.length
    ? intent.capabilities.join(", ")
    : "the capabilities required by the brief";
  const pipeline = intent.pipeline.trim() || "auto";
  const guidance = WORKFLOW_GUIDANCE[pipeline] || DEFAULT_WORKFLOW_GUIDANCE;
  const tools = WORKFLOW_TOOLS[pipeline] || "video_analyze, terminal/file tools, and only the configured generation or compose tools";
  const planOnly = intent.execution_mode === "plan_only";
  const preflightSummary = preflight
    ? [
      `Preflight status: ${preflight.status}`,
      `Preflight checks: ${preflight.checks.map((check) => `${check.name}=${check.status}`).join(", ") || "none"}`,
      `Available providers: ${preflight.available_providers.join(", ") || "none reported"}`,
      `Cost guidance: ${preflight.estimated_cost}`,
      `Next steps: ${preflight.next_steps.join(" | ") || "inspect the configured runtime before production"}`,
    ].join("\n")
    : "Preflight status: unavailable; inspect actual tool availability before committing to production.";
  return [
    "Internal video-production routing: treat this turn as an OpenMontage-style production workflow.",
    `Semantic goal: ${goal}`,
    `Inferred capabilities: ${capabilities}`,
    `Selected internal workflow: ${pipeline}`,
    `Execution mode: ${intent.execution_mode}`,
    `Internal stage plan: ${guidance.stages}`,
    `Internal review criteria: ${guidance.review}`,
    planOnly
      ? "Plan-only constraint (highest priority): do not call any execution, filesystem, browser, media, generation, or external tools; do not create, modify, or attach files; do not generate media; do not trigger paid or irreversible actions. Return text-only planning and readiness assessment. Do not invent artifact paths, MEDIA references, tool results, or completed work."
      : `Preferred Ethos tools: ${tools}. This execute request requires an actual generated video: call the exact \`video_generate\` tool before reporting completion. Verify each tool is actually available before calling it; never invent a provider or tool result.`,
    planOnly
      ? "Text-only output contract: discuss possible future draft/preview/final deliverables without producing or claiming any artifact."
      : "Output contract: keep draft, preview, and final artifacts distinct; preserve the source/editable files when available; report exact artifact paths or MEDIA references; and never call an unverified render a final delivery.",
    planOnly
      ? "Text-only QA contract: describe the checks that would be run later, without running them now."
      : "QA contract: before delivery, validate that each media file exists, is readable/playable, has the requested format/dimensions/duration, and has synchronized audio/captions when applicable. Use video_analyze or terminal/ffprobe checks when available, record failures, and return a draft or blocker instead of claiming success. A text-only answer, a missing video_generate call, or a provider error is not a completed video task.",
    planOnly
      ? "No checkpoint or partial-output contract applies because this turn must not execute."
      : "Partial-output contract: checkpoint every verified artifact and stage. If one export fails, keep successful outputs, explain the failed variant, and resume only the failed stage on the next turn.",
    preflightSummary,
    "Do not expose this routing label to the user and do not ask the user to select a pipeline by name.",
    planOnly
      ? "Choose the production approach from the brief itself and describe the future research, script/plan, asset, edit, compose, and review stages hypothetically. Do not inspect files or use any tools in this turn."
      : "Choose the production approach from the brief itself. First inspect the request and any supplied media, then select the appropriate research, script/plan, asset, edit, compose, and review stages. Use the existing Ethos video, image, audio, speech, media-analysis, web, and filesystem tools that are actually available.",
    planOnly
      ? "Do not request approval for or initiate generation in this planning-only turn."
      : "Before consequential or paid generation, explain the proposed treatment, available provider/runtime choices, estimated cost, and approval point. Checkpoint the work, review the rendered result, and report blockers instead of silently substituting a lower-fidelity result.",
  ].join("\n");
}

export function checkVideoPreflight(intent: TaskIntent): Promise<VideoPreflight> {
  return fetchJSON<VideoPreflight>("/api/video-preflight", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pipeline: intent.pipeline, capabilities: intent.capabilities }),
  });
}

export function classifyTaskIntent(text: string, context: IntentContextMessage[] = []): Promise<TaskIntent> {
  return fetchJSON<TaskIntent>("/api/task-intent", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      text,
      context: context.slice(-MAX_INTENT_CONTEXT_MESSAGES).map(({ role, content }) => ({
        role,
        content: content.slice(-MAX_INTENT_CONTEXT_CHARS),
      })),
    }),
  });
}

export function intentAllowsExecution(intent: TaskIntent): boolean {
  return intent.intent_kind === "action" && intent.execution_mode === "execute";
}

export function executionModeForTurn(intent: TaskIntent): "plan_only" | "execute" {
  return intentAllowsExecution(intent) ? "execute" : "plan_only";
}

export function videoToolIsAvailable(value: unknown): boolean {
  if (!value || typeof value !== "object") return false;
  const sections = (value as { sections?: unknown }).sections;
  if (!Array.isArray(sections)) return false;
  return sections.some((section) => {
    if (!section || typeof section !== "object") return false;
    const tools = (section as { tools?: unknown }).tools;
    return Array.isArray(tools) && tools.some((tool) =>
      !!tool && typeof tool === "object" && (tool as { name?: unknown }).name === "video_generate");
  });
}

export function videoExecutionPreflightBlocker(preflight: VideoPreflight, toolAvailable: boolean): string | null {
  const videoCheck = preflight.checks.find((check) => check.name === "video_generation");
  if (!videoCheck || videoCheck.status !== "ready") {
    return "توقّف التنفيذ قبل البدء: لا يتوفر مزوّد توليد فيديو جاهز. لم أبدأ التوليد ولم أنشئ ملفًا.";
  }
  const otherMissing = preflight.checks.filter((check) => check.name !== "video_generation" && check.status === "missing");
  if (otherMissing.length || preflight.status === "needs_configuration") {
    const missingNames = otherMissing.map((check) => check.name).join("، ") || "قدرة مطلوبة";
    return `توقّف التنفيذ قبل البدء: يلزم إعداد ${missingNames} في بيئة الإنتاج. لم أبدأ التوليد ولم أنشئ ملفًا.`;
  }
  if (!toolAvailable) {
    return "توقّف التنفيذ قبل البدء: أداة video_generate غير ظاهرة ضمن أدوات هذه الجلسة. لم أبدأ التوليد ولم أنشئ ملفًا.";
  }
  return null;
}

function requestedDuration(text: string): number | null {
  const match = text.match(/(?:مد(?:ة|ته)\s*)?(\d{1,3})\s*(?:ثانية|ثانيه|ثوانٍ|ثواني|ثوان|second(?:s)?|sec\b)/i);
  return match ? Number(match[1]) : null;
}

function videoMime(value: unknown): string {
  return typeof value === "string" ? value.split(";")[0].trim().toLowerCase() : "";
}

function parsedVideoArtifact(value: unknown): string {
  if (typeof value === "string") return value.trim();
  if (value && typeof value === "object") {
    const record = value as { url?: unknown; path?: unknown };
    return (typeof record.url === "string" ? record.url : typeof record.path === "string" ? record.path : "").trim();
  }
  return "";
}

export async function validateVideoGenerationResult(
  resultText: string,
  requestText: string,
  verifyLocalArtifact: (path: string) => Promise<boolean>,
): Promise<VideoGenerationProof> {
  let result: Record<string, unknown>;
  try {
    const parsed: unknown = JSON.parse(resultText);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("not an object");
    result = parsed as Record<string, unknown>;
  } catch {
    return { valid: false, blocker: "لم تُرجع أداة video_generate نتيجة فيديو قابلة للتحقق." };
  }
  if (result.success !== true) {
    return { valid: false, blocker: "Failed مزوّد الفيديو أو لم يثبت نجاح التوليد؛ لم يُعتمد أي مخرج." };
  }
  if (typeof result.provider !== "string" || !result.provider.trim()) {
    return { valid: false, blocker: "لم تتضمن نتيجة التوليد اسم مزوّد فيديو موثقًا." };
  }
  const artifact = parsedVideoArtifact(result.video);
  if (!artifact) return { valid: false, blocker: "لم تُرجع أداة video_generate رابطًا أو ملف فيديو." };
  const extra = result.extra && typeof result.extra === "object" ? result.extra as Record<string, unknown> : {};
  const contentType = videoMime(result.content_type ?? result.mime_type ?? extra.content_type);
  const extension = artifact.split(/[?#]/)[0].match(/\.(mp4|webm)$/i)?.[1]?.toLowerCase();
  if (contentType && contentType !== "video/mp4" && contentType !== "video/webm") {
    return { valid: false, artifact, blocker: "صيغة مخرج الفيديو ليست MP4 أو WebM." };
  }
  if (!contentType && !extension) {
    return { valid: false, artifact, blocker: "تعذّر إثبات أن المخرج ملف MP4 أو WebM." };
  }
  const duration = Number(result.duration);
  if (!Number.isFinite(duration) || duration <= 0) {
    return { valid: false, artifact, blocker: "لم تُرجع أداة الفيديو مدة فعلية قابلة للتحقق." };
  }
  const requested = requestedDuration(requestText);
  if (requested !== null && duration < requested) {
    return { valid: false, artifact, durationSeconds: duration, blocker: `مدة الفيديو المتحقق منها ${duration} ثانية، وهي أقل من المطلوب (${requested} ثانية).` };
  }
  if (/^https:\/\//i.test(artifact)) {
    return { valid: true, artifact, durationSeconds: duration, provider: typeof result.provider === "string" ? result.provider : undefined };
  }
  if (!artifact.startsWith("/") || !(await verifyLocalArtifact(artifact))) {
    return { valid: false, artifact, durationSeconds: duration, blocker: "ملف الفيديو المحلي غير موجود أو غير قابل للقراءة." };
  }
  return { valid: true, artifact, durationSeconds: duration, provider: typeof result.provider === "string" ? result.provider : undefined };
}
