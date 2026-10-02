import { authedFetch, fetchJSON } from "@/lib/api";
import { useEffect, useState } from "react";

type AgentPreviewTicket = { ticket: string; ttl_seconds: number };

export function useAgentPreviewTicket(projectId: string | null | undefined, enabled = true): string | null {
  const [ticket, setTicket] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    let timer: number | undefined;
    const refresh = async () => {
      if (!projectId || !enabled) {
        if (alive) setTicket(null);
        return;
      }
      try {
        const result = await agentProjectsApi.getPreviewTicket(projectId);
        if (!alive) return;
        setTicket(result.ticket);
        timer = window.setTimeout(() => void refresh(), Math.max(10, Math.floor(result.ttl_seconds * 0.6)) * 1000);
      } catch {
        if (alive) {
          setTicket(null);
          timer = window.setTimeout(() => void refresh(), 5000);
        }
      }
    };
    void refresh();
    return () => {
      alive = false;
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [projectId, enabled]);
  return ticket;
}

export type AgentProject = {
  id: string;
  name: string;
  access_role?: "owner" | "viewer" | "runner" | "editor";
  prompt: string;
  status: "generating" | "ready" | "failed";
  created_at: number;
  updated_at: number;
  last_error?: string | null;
  manifest?: {
    name: string;
    description: string;
    entrypoint: string;
    required_capabilities: string[];
    test_command: string;
  } | null;
  files?: string[];
  test?: AgentTest | null;
};

export type AgentTest = {
  status: "passed" | "failed" | "blocked";
  provider?: string | null;
  model?: string | null;
  capabilities?: string[];
  reason?: string;
  stdout?: string;
  stderr?: string;
  exit_code?: number;
};

export type AgentRunResult = {
  status: "running" | "passed" | "failed" | "blocked" | "approval_required";
  run_id?: string;
  required_capabilities?: string[];
  session_id?: string;
  provider?: string | null;
  reason?: string;
  stdout?: string;
  stderr?: string;
  exit_code?: number;
  duration_ms?: number;
};
export type AgentAttachmentInput = { name: string; content_base64: string; mime_type?: string; size?: number };
export type AgentRunHistory = AgentRunResult & { input: string; output?: string; created_at: number; attachment_names?: string[]; rating?: number; evaluation_note?: string };
export type AgentRunShareTicket = { ticket: string; ttl_seconds: number };
export type AgentCollaborator = { user_id: string; role: "viewer" | "runner" | "editor"; added_at: number; added_by?: string };

export type AgentCapability = { provider: string; configured: boolean; capabilities: string[] };

export const agentProjectsApi = {
  list: () => fetchJSON<{ projects: AgentProject[] }>("/api/agent-projects"),
  capabilities: () => fetchJSON<{ enabled: boolean; use_env_keys: boolean; providers: AgentCapability[] }>("/api/agent-capabilities"),
  create: (prompt: string, name?: string) => fetchJSON<AgentProject>("/api/agent-projects", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt, name }) }),
  get: (id: string) => fetchJSON<AgentProject>(`/api/agent-projects/${encodeURIComponent(id)}`),
  collaborators: (id: string) => fetchJSON<{ owner_id: string; collaborators: AgentCollaborator[] }>(`/api/agent-projects/${encodeURIComponent(id)}/collaborators`),
  upsertCollaborator: (id: string, userId: string, role: AgentCollaborator["role"]) => fetchJSON<{ collaborators: AgentCollaborator[] }>(`/api/agent-projects/${encodeURIComponent(id)}/collaborators`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ user_id: userId, role }) }),
  removeCollaborator: (id: string, userId: string) => fetchJSON<{ collaborators: AgentCollaborator[] }>(`/api/agent-projects/${encodeURIComponent(id)}/collaborators/${encodeURIComponent(userId)}`, { method: "DELETE" }),
  test: (id: string, force = false) => fetchJSON<{ project: AgentProject; test: AgentTest }>(`/api/agent-projects/${encodeURIComponent(id)}/test`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ force }) }),
  run: (id: string, input: string) => fetchJSON<AgentRunResult>(`/api/agent-projects/${encodeURIComponent(id)}/run`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ input }) }),
  history: (id: string) => fetchJSON<{ runs: AgentRunHistory[] }>(`/api/agent-projects/${encodeURIComponent(id)}/runs`),
  evaluate: (id: string, runId: string, rating: number, note = "") => fetchJSON<AgentRunHistory>(`/api/agent-projects/${encodeURIComponent(id)}/runs/${encodeURIComponent(runId)}/evaluation`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rating, note }) }),
  getRunShareTicket: (projectId: string, runId: string) => fetchJSON<AgentRunShareTicket>("/api/auth/agent-run-share-ticket", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ project_id: projectId, run_id: runId }) }),
  revokeRunShare: (projectId: string, runId: string, ticket: string) => fetchJSON<{ revoked: boolean }>("/api/auth/agent-run-share-revoke", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ project_id: projectId, run_id: runId, ticket }) }),
  runStream: (id: string, input: string, sessionId?: string | null, signal?: AbortSignal, approvedCapabilities: string[] = [], attachments: AgentAttachmentInput[] = []) => authedFetch(`/api/agent-projects/${encodeURIComponent(id)}/run/stream`, { method: "POST", headers: { "Content-Type": "application/json", Accept: "text/event-stream" }, body: JSON.stringify({ input, session_id: sessionId || undefined, approved_capabilities: approvedCapabilities, attachments }), signal }),
  getPreviewTicket: (projectId: string) => fetchJSON<AgentPreviewTicket>("/api/auth/agent-preview-ticket", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ project_id: projectId }) }),
  previewPageUrl: (projectId: string, ticket: string) => `/api/agent-projects/${encodeURIComponent(projectId)}/preview?ticket=${encodeURIComponent(ticket)}`,
  archiveUrl: (projectId: string, ticket: string) => `/api/agent-projects/${encodeURIComponent(projectId)}/preview/archive.zip?ticket=${encodeURIComponent(ticket)}`,
  previewUrl: (projectId: string, path: string, ticket: string) => `/api/agent-projects/${encodeURIComponent(projectId)}/preview/${path.split("/").map(encodeURIComponent).join("/")}?ticket=${encodeURIComponent(ticket)}`,
};
