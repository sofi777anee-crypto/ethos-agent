import { describe, expect, it } from "vitest";

import {
  agentLifecycleReducer,
  initialAgentLifecycle,
  isAgentTaskActive,
  isAgentTaskTerminal,
} from "./agent-lifecycle";

describe("agent lifecycle reducer", () => {
  it("moves a task through running, stopping, and paused without losing connection state", () => {
    const running = agentLifecycleReducer(initialAgentLifecycle, { type: "task.started" });
    const stopping = agentLifecycleReducer(running, { type: "task.stopRequested" });
    const paused = agentLifecycleReducer(stopping, { type: "task.status", status: "paused" });

    expect(running).toMatchObject({ connection: "connecting", task: "running", stopPending: false });
    expect(stopping).toMatchObject({ task: "stopping", stopPending: true });
    expect(paused).toMatchObject({ task: "paused", stopPending: false });
    expect(isAgentTaskActive(stopping.task)).toBe(true);
    expect(isAgentTaskTerminal(paused.task)).toBe(true);
  });

  it("does not allow a second stop request while stopping", () => {
    const stopping = agentLifecycleReducer(
      agentLifecycleReducer(initialAgentLifecycle, { type: "task.started" }),
      { type: "task.stopRequested" },
    );

    expect(agentLifecycleReducer(stopping, { type: "task.stopRequested" })).toEqual(stopping);
  });

  it("returns to running when stop confirmation fails", () => {
    const running = agentLifecycleReducer(initialAgentLifecycle, { type: "task.started" });
    const stopping = agentLifecycleReducer(running, { type: "task.stopRequested" });

    expect(agentLifecycleReducer(stopping, { type: "task.stopFailed" })).toMatchObject({
      task: "running",
      stopPending: false,
    });
  });

  it("preserves an error or successful terminal state", () => {
    const failed = agentLifecycleReducer(initialAgentLifecycle, { type: "task.status", status: "failed" });
    const completed = agentLifecycleReducer(initialAgentLifecycle, { type: "task.status", status: "completed" });

    expect(failed).toMatchObject({ task: "failed", stopPending: false });
    expect(completed).toMatchObject({ task: "completed", stopPending: false });
    expect(isAgentTaskTerminal(failed.task)).toBe(true);
    expect(isAgentTaskTerminal(completed.task)).toBe(true);
  });
});
