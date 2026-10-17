import { describe, expect, it } from "vitest";
import { projectEventsToToolActivities } from "@/lib/project-timeline";

describe("projectEventsToToolActivities", () => {
  it("merges running and terminal events for a single project step", () => {
    const events = [
      { id: 1, created_at: 10, details: { timeline: { id: "build-1", name: "Build website", description: "Started", status: "running", started_at_ms: 10_000 } } },
      { id: 2, created_at: 12, details: { timeline: { id: "build-1", name: "Build website", description: "Completed", status: "complete", started_at_ms: 10_000, duration_ms: 2_000 } } },
    ];

    expect(projectEventsToToolActivities(events)).toEqual([
      { id: "build-1", name: "Build website", description: "Completed", preview: undefined, startedAt: 10_000, durationMs: 2_000, status: "complete" },
    ]);
  });

  it("keeps independent tool calls ordered and ignores non-timeline events", () => {
    const events = [
      { id: 1, created_at: 12, details: { timeline: { id: "tool-2", name: "write", status: "complete", started_at_ms: 12_000 } } },
      { id: 2, created_at: 11, details: { timeline: { id: "tool-1", name: "read", status: "complete", started_at_ms: 11_000 } } },
      { id: 3, created_at: 13, details: { note: "ordinary job event" } },
    ];

    expect(projectEventsToToolActivities(events).map((item) => item.id)).toEqual(["tool-1", "tool-2"]);
  });
});
