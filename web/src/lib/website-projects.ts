import { useEffect, useState } from "react";
import { fetchJSON, ETHOS_BASE_PATH } from "@/lib/api";

export type WebsiteStatus = "Draft" | "Generating" | "Building" | "Paused" | "Preview ready" | "Deploying" | "Published" | "Failed";
export type WebsiteProjectManifest = { project_type: "static" | "source" | "node"; entry_file: string | null; build_command: string | null; output_directory: string; file_count: number };
export type WebsiteProject = { id: string; name: string; prompt: string; status: WebsiteStatus; created_at: number; updated_at: number; published_url?: string | null; versions: string[]; active_version?: string | null; last_good_version?: string | null; verification_comparison?: { status: string; base_version?: string | null; issues?: string[]; metrics?: Record<string, { before: number; after: number; change_percent: number }> } | null; last_good_deployment?: { version?: string | null; url?: string; deployment_id?: string } | null; queue_stats?: Record<string, number>; last_error?: string | null; agent_summary?: string | null; generation_fallback?: boolean; job_id?: string | null; job_status?: "queued" | "running" | "paused" | "cancelling" | "cancelled" | "succeeded" | "failed" | null; routing_engine?: string | null; project_manifest?: WebsiteProjectManifest | null; files?: string[] };
export type WebsiteJob = { id: string; project_id: string; owner_id: string; kind: string; status: "queued" | "running" | "paused" | "cancelling" | "cancelled" | "succeeded" | "failed"; error?: string | null; created_at: number; updated_at: number };
export type WebsiteJobEvent = { id: number; job_id: string; event_type: string; phase?: string | null; message: string; details?: Record<string, unknown> | null; created_at: number };
export type EthosCodeRuntimeStatus = { display_name: "Ethos Code"; ready: boolean; installable: boolean; installing?: boolean; requires_confirmation?: boolean; message?: string; error?: string };
export type RuntimeAgentQuestion = { title: string; question: string; decline_reply: string; choices: Array<{ value: "approve" | "decline"; label: string }> };
export type WebsiteVerificationReport = { status: "passed" | "failed" | "skipped"; url?: string; error?: string; failed_viewport?: string; report?: string; layout?: Record<string, { status: string; scroll_width?: number; client_width?: number; outside_count?: number; errors?: string[] }>; performance?: { http_status?: number; ttfb_ms?: number; body_bytes?: number; request_count_estimate?: number; total_asset_bytes?: number; javascript_bytes?: number; css_bytes?: number; image_bytes?: number; file_count?: number; recommendations?: string[] }; published?: WebsiteVerificationReport; viewports?: Record<string, { status: string; viewport: { width: number; height: number }; screenshot: string; dom_bytes: number; quality?: { errors: string[]; warnings: string[]; h1_count: number } }> };

type PreviewTicket = { ticket: string; ttl_seconds: number };

export function useWebsitePreviewTicket(projectId: string | null | undefined, enabled = true): string | null {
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
        const result = await websiteProjectsApi.getPreviewTicket(projectId);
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

export const websiteProjectsApi = {
  runtimeStatus: () => fetchJSON<EthosCodeRuntimeStatus>("/api/ethos-code/runtime"),
  runtimeQuestion: (goal: string, action: "create" | "edit" | "android_app") => fetchJSON<RuntimeAgentQuestion>("/api/ethos-code/runtime/question", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ goal, action }) }),
  installRuntime: async (approved: boolean): Promise<EthosCodeRuntimeStatus> => {
    let status = await fetchJSON<EthosCodeRuntimeStatus>("/api/ethos-code/runtime/install", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ approved }) });
    if (!approved || status.ready || !status.installing) return status;

    const deadline = Date.now() + 16 * 60_000;
    while (!status.ready && status.installing && Date.now() < deadline) {
      await new Promise((resolve) => window.setTimeout(resolve, 1000));
      status = await fetchJSON<EthosCodeRuntimeStatus>("/api/ethos-code/runtime");
    }
    if (!status.ready && status.installing) {
      return { ...status, error: status.error || "Ethos Code is still installing. Please retry shortly." };
    }
    return status;
  },
  list: () => fetchJSON<{ projects: WebsiteProject[] }>("/api/website-projects"),
  create: (prompt: string, name?: string) => fetchJSON<WebsiteProject>("/api/website-projects", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt, name }) }),
  generate: (id: string, prompt: string, background = false) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/generate`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt, background }) }),
  agentEdit: (id: string, message: string, background = false) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/agent-edit`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message, background }) }),
  get: (id: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}`),
  getJob: (id: string, jobId: string) => fetchJSON<WebsiteJob>(`/api/website-projects/${encodeURIComponent(id)}/jobs/${encodeURIComponent(jobId)}`),
  getJobEvents: (id: string, jobId: string) => fetchJSON<{ job_id: string; events: WebsiteJobEvent[] }>(`/api/website-projects/${encodeURIComponent(id)}/jobs/${encodeURIComponent(jobId)}/events`),
  getProjectEvents: (id: string) => fetchJSON<{ project_id: string; events: WebsiteJobEvent[] }>(`/api/website-projects/${encodeURIComponent(id)}/events`),
  getVerificationReport: (id: string, version: string) => fetchJSON<WebsiteVerificationReport>(`/api/website-projects/${encodeURIComponent(id)}/versions/${encodeURIComponent(version)}/verification/report`),
  getPreviewTicket: (projectId: string) => fetchJSON<PreviewTicket>("/api/auth/website-preview-ticket", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ project_id: projectId }) }),
  pauseJob: (id: string, jobId: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/jobs/${encodeURIComponent(jobId)}/pause`, { method: "POST" }),
  cancelJob: (id: string, jobId: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/jobs/${encodeURIComponent(jobId)}/cancel`, { method: "POST" }),
  resumeJob: (id: string, jobId: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/jobs/${encodeURIComponent(jobId)}/resume`, { method: "POST" }),
  retryJob: (id: string, jobId: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/jobs/${encodeURIComponent(jobId)}/retry`, { method: "POST" }),
  readFile: (id: string, path: string, version?: string) => fetchJSON<{ content: string }>(`/api/website-projects/${encodeURIComponent(id)}/files/${path.split("/").map(encodeURIComponent).join("/")}${version ? `?version=${encodeURIComponent(version)}` : ""}`),
  build: (id: string, background = false) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/build`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ background }) }),
  deploy: (id: string, background = false) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/deploy`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ background }) }),
  rollback: (id: string, version: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/rollback`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ version }) }),
  writeFile: (id: string, path: string, content: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/files/${path.split("/").map(encodeURIComponent).join("/")}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ content }) }),
  previewUrl: (id: string, path = "index.html", version?: string | null, ticket?: string | null) => {
    const params = new URLSearchParams();
    if (version) params.set("version", version);
    if (ticket) params.set("ticket", ticket);
    const query = params.toString();
    return `${ETHOS_BASE_PATH}/api/website-projects/${encodeURIComponent(id)}/preview/${path.split("/").map(encodeURIComponent).join("/")}${query ? `?${query}` : ""}`;
  },
  verificationUrl: (id: string, version: string, assetPath: string, ticket?: string | null) => {
    const query = ticket ? `?ticket=${encodeURIComponent(ticket)}` : "";
    return `${ETHOS_BASE_PATH}/api/website-projects/${encodeURIComponent(id)}/versions/${encodeURIComponent(version)}/verification/${assetPath.split("/").map(encodeURIComponent).join("/")}${query}`;
  },
};
