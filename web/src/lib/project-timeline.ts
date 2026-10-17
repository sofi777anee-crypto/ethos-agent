import type { ToolActivity } from "@/lib/bubble-chat-utils";

type ProjectEvent = {
  id: number;
  created_at: number;
  details?: Record<string, unknown> | null;
};

type TimelinePayload = {
  id?: unknown;
  name?: unknown;
  description?: unknown;
  preview?: unknown;
  status?: unknown;
  started_at_ms?: unknown;
  duration_ms?: unknown;
};

function finiteNumber(value: unknown): number | undefined {
  return typeof value === "number" && Number.isFinite(value) ? value : undefined;
}

export function projectEventsToToolActivities(events: ProjectEvent[]): ToolActivity[] {
  const items = new Map<string, { activity: ToolActivity; order: number }>();

  for (const event of events) {
    const raw = event.details?.timeline;
    if (!raw || typeof raw !== "object") continue;
    const timeline = raw as TimelinePayload;
    const id = typeof timeline.id === "string" ? timeline.id : "";
    const name = typeof timeline.name === "string" ? timeline.name : "";
    const status = timeline.status;
    if (!id || !name || (status !== "running" && status !== "complete" && status !== "failed")) continue;

    const previous = items.get(id);
    const startedAt = finiteNumber(timeline.started_at_ms) ?? previous?.activity.startedAt ?? event.created_at * 1000;
    const description = typeof timeline.description === "string" ? timeline.description : previous?.activity.description;
    const preview = typeof timeline.preview === "string" ? timeline.preview : previous?.activity.preview;
    const durationMs = finiteNumber(timeline.duration_ms) ?? previous?.activity.durationMs;
    items.set(id, {
      order: previous?.order ?? event.id,
      activity: { id, name, description, preview, startedAt, durationMs, status },
    });
  }

  return [...items.values()]
    .sort((left, right) => left.activity.startedAt - right.activity.startedAt || left.order - right.order)
    .map(({ activity }) => activity);
}
