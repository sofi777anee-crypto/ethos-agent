import { describe, expect, it } from "vitest";

import {
  AGENT_MODE_PROFILES,
  agentModeFromReasoningEffort,
  resolveAgentMode,
  videoExecutionBlocker,
  videoExecutionIsRestricted,
} from "./agent-modes";

describe("agent mode profiles", () => {
  it("maps each visible level to an actual session reasoning effort", () => {
    expect(AGENT_MODE_PROFILES.lite.reasoningEffort).toBe("low");
    expect(AGENT_MODE_PROFILES.standard.reasoningEffort).toBe("medium");
    expect(AGENT_MODE_PROFILES.max.reasoningEffort).toBe("high");
  });

  it("restores the visible mode from the session runtime effort", () => {
    expect(agentModeFromReasoningEffort("low")).toBe("lite");
    expect(agentModeFromReasoningEffort("medium")).toBe("standard");
    expect(agentModeFromReasoningEffort("xhigh")).toBe("max");
    expect(agentModeFromReasoningEffort("")).toBeNull();
  });

  it("applies the user's preferred mode to new sessions but preserves a resumed session's runtime", () => {
    expect(resolveAgentMode({ savedMode: null, reportedEffort: "medium", preferredMode: "max", isResuming: false }))
      .toEqual({ mode: "max", applyToSession: true });
    expect(resolveAgentMode({ savedMode: null, reportedEffort: "high", preferredMode: "lite", isResuming: true }))
      .toEqual({ mode: "max", applyToSession: false });
    expect(resolveAgentMode({ savedMode: "lite", reportedEffort: "high", preferredMode: "max", isResuming: true }))
      .toEqual({ mode: "lite", applyToSession: true });
  });

  it("blocks video only in Lite or while Flex is active", () => {
    expect(videoExecutionIsRestricted("lite", false)).toBe(true);
    expect(videoExecutionIsRestricted("standard", false)).toBe(false);
    expect(videoExecutionIsRestricted("max", false)).toBe(false);
    expect(videoExecutionIsRestricted("max", true)).toBe(true);
    expect(videoExecutionBlocker("max", true)).toContain("Flex");
    expect(videoExecutionBlocker("lite", false)).toContain("Lite");
  });
});
