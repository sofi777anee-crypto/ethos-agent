import { fetchJSON } from "@/lib/api";

export type TaskIntent = {
  route: "chat" | "website" | "agent";
  confidence: number;
  goal: string;
  capabilities: string[];
};

export function classifyTaskIntent(text: string): Promise<TaskIntent> {
  return fetchJSON<TaskIntent>("/api/task-intent", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
}
