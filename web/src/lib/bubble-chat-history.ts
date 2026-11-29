import type { ChatMessage } from "@/lib/bubble-chat-types";
import { firstSentence, type ToolActivity } from "@/lib/bubble-chat-utils";

export type HistoryEntry = {
  id: string;
  role: "user" | "assistant";
  text: string;
  time: string;
  tools: ToolActivity[];
};

/**
 * Rebuild the live turn shape from stored rows. The store keeps one assistant row per model step:
 * the text written before its tool calls plus those calls. Consecutive rows after a user row are one turn,
 * so the reload matches the live bubble: first sentence as opening, later pre-tool text as checkpoints
 * (each anchored to the number of tools that ran before it), and the last text-only row as the final answer.
 */
export function groupHistoryTurns(entries: HistoryEntry[]): ChatMessage[] {
  const out: ChatMessage[] = [];
  let turn: ChatMessage | null = null;
  const flush = () => {
    if (turn) out.push(turn);
    turn = null;
  };
  for (const entry of entries) {
    if (entry.role === "user") {
      flush();
      out.push({ id: entry.id, role: "user", content: entry.text, time: entry.time, status: "complete", progress: [] });
      continue;
    }
    if (!entry.tools.length) {
      if (turn && (turn as ChatMessage).tools?.length) {
        (turn as ChatMessage).content = entry.text;
      } else {
        flush();
        out.push({ id: entry.id, role: "assistant", content: entry.text, time: entry.time, status: "complete", progress: [] });
      }
      continue;
    }
    if (!turn) {
      turn = { id: entry.id, role: "assistant", content: "", time: entry.time, tools: [], checkpoints: [], status: "complete", progress: [] };
    }
    const current = turn as ChatMessage;
    const checkpoints = current.checkpoints ?? [];
    if (current.content.trim()) {
      checkpoints.push({ afterTools: current.tools?.length ?? 0, text: current.content.trim() });
      current.content = "";
    }
    const pending = entry.text.trim();
    if (pending) {
      if (!current.tools?.length) {
        const opening = firstSentence(pending);
        current.opening = opening;
        const rest = pending.split(opening).join("").trim();
        if (rest) checkpoints.push({ afterTools: 0, text: rest });
      } else {
        checkpoints.push({ afterTools: current.tools.length, text: pending });
      }
    }
    current.checkpoints = checkpoints;
    current.tools = [...(current.tools ?? []), ...entry.tools];
  }
  flush();
  return out.map((message) => ({ ...message, checkpoints: message.checkpoints?.length ? message.checkpoints : undefined }));
}
