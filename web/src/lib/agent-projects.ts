import { fetchJSON } from "@/lib/api";

export type AgentProject = {
  id: string;
  name: string;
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

export type AgentCapability = { provider: string; configured: boolean; capabilities: string[] };

export const agentProjectsApi = {
  list: () => fetchJSON<{ projects: AgentProject[] }>("/api/agent-projects"),
  capabilities: () => fetchJSON<{ enabled: boolean; use_env_keys: boolean; providers: AgentCapability[] }>("/api/agent-capabilities"),
  create: (prompt: string, name?: string) => fetchJSON<AgentProject>("/api/agent-projects", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt, name }) }),
  get: (id: string) => fetchJSON<AgentProject>(`/api/agent-projects/${encodeURIComponent(id)}`),
  test: (id: string, force = false) => fetchJSON<{ project: AgentProject; test: AgentTest }>(`/api/agent-projects/${encodeURIComponent(id)}/test`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ force }) }),
};
