import { fetchJSON } from "@/lib/api";

export type TaskIntent = {
  route: "chat" | "website" | "agent" | "clarify";
  confidence: number;
  goal: string;
  capabilities: string[];
  clarification_question: string;
};

export function classifyTaskIntent(text: string): Promise<TaskIntent> {
  return fetchJSON<TaskIntent>("/api/task-intent", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
}
