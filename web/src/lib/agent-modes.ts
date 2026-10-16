export type AgentMode = "lite" | "standard" | "max";

export const AGENT_MODE_PROFILES: Record<AgentMode, {
  label: string;
  description: string;
  reasoningEffort: "low" | "medium" | "high";
  instruction: string;
}> = {
  lite: {
    label: "Lite",
    description: "Lighter and faster for everyday tasks; video generation is unavailable.",
    reasoningEffort: "low",
    instruction: "Agent mode: Lite. Prefer a concise answer and the minimum sufficient steps for straightforward work. Avoid unnecessary exploration or over-planning.",
  },
  standard: {
    label: "Standard",
    description: "Balances speed and depth for most tasks.",
    reasoningEffort: "medium",
    instruction: "Agent mode: Standard. Balance depth, clarity, and execution effort for the user's request.",
  },
  max: {
    label: "Max",
    description: "Deeper reasoning for complex, multi-step tasks.",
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
    return "Video generation is unavailable while using Flex (Beta), even with Max or Standard. No generation started and no file was created. Disable Flex in settings to return to the default model, or ask for a plan or script.";
  }
  if (mode === "lite") {
    return "Video generation is not supported in Lite mode. No generation started and no file was created. Switch to Standard or Max at the top of the chat, or ask for a plan or script.";
  }
  return "Video generation is unavailable in this mode. No generation started and no file was created.";
}
