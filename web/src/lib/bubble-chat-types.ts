import type { AgentMode } from "@/lib/agent-modes";
import type { ToolActivity } from "@/lib/bubble-chat-utils";

export type ChatMessage = {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  time: string;
  tools?: ToolActivity[];
  plan?: string;
  /** Agent's opening sentence before execution; rendered above the step list. */
  opening?: string;
  /** Summary text written between execution phases; `afterTools` is how many tools ran before it. */
  checkpoints?: Array<{ afterTools: number; text: string }>;
  /** Short system notice (mode/Flex changes) rendered as a centered pill. */
  notice?: boolean;
  status?: "streaming" | "complete" | "error";
  progress?: Array<{ text: string; at: number }>;
};

export type PreviewState = {
  kind: "status" | "terminal" | "browser" | "file";
  title: string;
  lines: string[];
  live: boolean;
  url?: string;
  screenshotUrl?: string;
  liveFrame?: string;
  streamState?: "live" | "unavailable" | "stopped";
  browserMetadata?: { url?: string; title?: string; event?: string; timestamp?: number };
  browserAction?: string;
  filePath?: string;
};

export type BrowserTab = { id: string; title: string; url: string };
export type ChatAgentMode = AgentMode;
