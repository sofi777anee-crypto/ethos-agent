export type AgentMode = "lite" | "standard" | "max";

export const AGENT_MODE_PROFILES: Record<AgentMode, {
  label: string;
  description: string;
  reasoningEffort: "low" | "medium" | "high";
  instruction: string;
}> = {
  lite: {
    label: "Lite",
    description: "أخف وأسرع للمهام اليومية؛ إنشاء الفيديو غير متاح.",
    reasoningEffort: "low",
    instruction: "Agent mode: Lite. Prefer a concise answer and the minimum sufficient steps for straightforward work. Avoid unnecessary exploration or over-planning.",
  },
  standard: {
    label: "Standard",
    description: "توازن بين السرعة والعمق لمعظم المهام.",
    reasoningEffort: "medium",
    instruction: "Agent mode: Standard. Balance depth, clarity, and execution effort for the user's request.",
  },
  max: {
    label: "Max",
    description: "استدلال أعمق للمهام المركبة ومتعددة الخطوات.",
    reasoningEffort: "high",
    instruction: "Agent mode: Max. For complex or multi-step work, plan carefully, inspect relevant state, verify important results, and report uncertainty rather than guessing.",
  },
};

export function agentModeFromReasoningEffort(value: unknown): AgentMode | null {
  if (typeof value !== "string") return null;
  const effort = value.trim().toLowerCase();
  if (effort === "low" || effort === "none" || effort === "minimal") return "lite";
  if (effort === "high" || effort === "xhigh" || effort === "maximum") return "max";
  if (effort === "medium" || effort === "default") return "standard";
  return null;
}

export function resolveAgentMode(options: {
  savedMode: AgentMode | null;
  reportedEffort: unknown;
  preferredMode: AgentMode | null;
  isResuming: boolean;
}): { mode: AgentMode; applyToSession: boolean } {
  const reportedMode = agentModeFromReasoningEffort(options.reportedEffort);
  const mode = options.savedMode
    ?? (options.isResuming
      ? reportedMode ?? options.preferredMode
      : options.preferredMode ?? reportedMode)
    ?? "standard";
  const applyToSession = Boolean(
    options.savedMode
    || !reportedMode
    || (!options.isResuming && options.preferredMode && options.preferredMode !== reportedMode),
  );
  return { mode, applyToSession };
}

/** Flex is a user-supplied model runtime, not a capability tier. */
export function videoExecutionIsRestricted(mode: AgentMode, flexActive: boolean): boolean {
  return mode === "lite" || flexActive;
}

export function videoExecutionBlocker(mode: AgentMode, flexActive: boolean): string {
  if (flexActive) {
    return "إنشاء الفيديو غير متاح أثناء استخدام Flex (Beta)، حتى لو اخترت Max أو Standard. لم يبدأ أي توليد ولم يُنشأ ملف. أوقف Flex من لوحة الإعداد للعودة إلى النموذج الافتراضي، أو اطلب مني إعداد خطة أو سيناريو نصي.";
  }
  if (mode === "lite") {
    return "إنشاء الفيديو غير مدعوم في وضع Lite. لم يبدأ أي توليد ولم يُنشأ ملف. يمكنك التبديل إلى Standard أو Max من أعلى المحادثة، أو طلب خطة أو سيناريو نصي.";
  }
  return "إنشاء الفيديو غير متاح في هذا الوضع. لم يبدأ أي توليد ولم يُنشأ ملف.";
}
