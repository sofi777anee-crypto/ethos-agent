import { fetchJSON } from "@/lib/api";

export type TaskStatus =
  | "queued"
  | "planning"
  | "executing"
  | "waiting_approval"
  | "verifying"
  | "repairing"
  | "paused"
  | "stopping"
  | "completed"
  | "failed"
  | "cancelled"
  | "timeout";

export type TaskEvent = {
  id: number;
  task_id: string;
  event_type: string;
  phase?: string | null;
  message: string;
  details?: Record<string, unknown> | null;
  created_at: number;
};

export type TaskStep = {
  id: number;
  task_id: string;
  step_key: string;
  position: number;
  title: string;
  status: "pending" | "running" | "paused" | "completed" | "failed";
  phase: string;
  progress: number;
  error?: string | null;
  evidence?: Record<string, unknown> | null;
  depends_on?: string[] | null;
  attempt: number;
  max_attempts: number;
  completion_contract?: Record<string, unknown> | null;
  checkpoint?: Record<string, unknown> | null;
  created_at: number;
  updated_at: number;
};

export type TaskRecord = {
  id: string;
  owner_id: string;
  source: string;
  source_id: string;
  kind: string;
  title: string;
  status: TaskStatus;
  phase: string;
  progress: number;
  error?: string | null;
  created_at: number;
  updated_at: number;
  last_event_at?: number | null;
  metadata: Record<string, unknown>;
  is_active: boolean;
  is_terminal: boolean;
  events?: TaskEvent[];
  steps?: TaskStep[];
};

export const taskRuntimeApi = {
  list: (status?: TaskStatus) => fetchJSON<{ tasks: TaskRecord[] }>(`/api/tasks${status ? `?status=${encodeURIComponent(status)}` : ""}`),
  get: (id: string) => fetchJSON<TaskRecord>(`/api/tasks/${encodeURIComponent(id)}`),
  events: (id: string) => fetchJSON<{ task_id: string; events: TaskEvent[] }>(`/api/tasks/${encodeURIComponent(id)}/events`),
  control: (id: string, action: "pause" | "resume" | "cancel") => fetchJSON<TaskRecord>(`/api/tasks/${encodeURIComponent(id)}/${action}`, { method: "POST" }),
};
