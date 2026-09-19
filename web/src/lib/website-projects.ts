import { fetchJSON, HERMES_BASE_PATH } from "@/lib/api";

export type WebsiteStatus = "Draft" | "Generating" | "Building" | "Paused" | "Preview ready" | "Deploying" | "Published" | "Failed";
export type WebsiteProjectManifest = { project_type: "static" | "source" | "node"; entry_file: string | null; build_command: string | null; output_directory: string; file_count: number };
export type WebsiteProject = { id: string; name: string; prompt: string; status: WebsiteStatus; created_at: number; updated_at: number; published_url?: string | null; versions: string[]; active_version?: string | null; last_good_version?: string | null; verification_comparison?: { status: string; base_version?: string | null; issues?: string[]; metrics?: Record<string, { before: number; after: number; change_percent: number }> } | null; last_good_deployment?: { version?: string | null; url?: string; deployment_id?: string } | null; queue_stats?: Record<string, number>; last_error?: string | null; agent_summary?: string | null; generation_fallback?: boolean; job_id?: string | null; job_status?: "queued" | "running" | "paused" | "cancelling" | "cancelled" | "succeeded" | "failed" | null; routing_engine?: string | null; project_manifest?: WebsiteProjectManifest | null; files?: string[] };
export type WebsiteJob = { id: string; project_id: string; owner_id: string; kind: string; status: "queued" | "running" | "paused" | "cancelling" | "cancelled" | "succeeded" | "failed"; error?: string | null; created_at: number; updated_at: number };
export type WebsiteJobEvent = { id: number; job_id: string; event_type: string; phase?: string | null; message: string; details?: Record<string, unknown> | null; created_at: number };
export type WebsiteVerificationReport = { status: "passed" | "failed" | "skipped"; url?: string; error?: string; failed_viewport?: string; report?: string; published?: WebsiteVerificationReport; layout?: Record<string, { status: string; scroll_width?: number; client_width?: number; outside_count?: number; errors?: string[] }>; performance?: { http_status?: number; ttfb_ms?: number; body_bytes?: number; request_count_estimate?: number; total_asset_bytes?: number; javascript_bytes?: number; css_bytes?: number; image_bytes?: number; file_count?: number; recommendations?: string[] }; viewports?: Record<string, { status: string; viewport: { width: number; height: number }; screenshot: string; dom_bytes: number; quality?: { errors: string[]; warnings: string[]; h1_count: number } }> };

export const websiteProjectsApi = {
  list: () => fetchJSON<{ projects: WebsiteProject[] }>("/api/website-projects"),
  create: (prompt: string, name?: string) => fetchJSON<WebsiteProject>("/api/website-projects", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt, name }) }),
  generate: (id: string, prompt: string, background = false) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/generate`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt, background }) }),
  agentEdit: (id: string, message: string, background = false) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/agent-edit`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message, background }) }),
  get: (id: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}`),
  getJob: (id: string, jobId: string) => fetchJSON<WebsiteJob>(`/api/website-projects/${encodeURIComponent(id)}/jobs/${encodeURIComponent(jobId)}`),
  getJobEvents: (id: string, jobId: string) => fetchJSON<{ job_id: string; events: WebsiteJobEvent[] }>(`/api/website-projects/${encodeURIComponent(id)}/jobs/${encodeURIComponent(jobId)}/events`),
  getVerificationReport: (id: string, version: string) => fetchJSON<WebsiteVerificationReport>(`/api/website-projects/${encodeURIComponent(id)}/versions/${encodeURIComponent(version)}/verification/report`),
  pauseJob: (id: string, jobId: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/jobs/${encodeURIComponent(jobId)}/pause`, { method: "POST" }),
  cancelJob: (id: string, jobId: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/jobs/${encodeURIComponent(jobId)}/cancel`, { method: "POST" }),
  resumeJob: (id: string, jobId: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/jobs/${encodeURIComponent(jobId)}/resume`, { method: "POST" }),
  retryJob: (id: string, jobId: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/jobs/${encodeURIComponent(jobId)}/retry`, { method: "POST" }),
  readFile: (id: string, path: string, version?: string) => fetchJSON<{ content: string }>(`/api/website-projects/${encodeURIComponent(id)}/files/${path.split("/").map(encodeURIComponent).join("/")}${version ? `?version=${encodeURIComponent(version)}` : ""}`),
  build: (id: string, background = false) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/build`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ background }) }),
  deploy: (id: string, background = false) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/deploy`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ background }) }),
  rollback: (id: string, version: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/rollback`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ version }) }),
  writeFile: (id: string, path: string, content: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/files/${path.split("/").map(encodeURIComponent).join("/")}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ content }) }),
  previewUrl: (id: string, path = "index.html", version?: string | null) => {
    const params = new URLSearchParams();
    if (version) params.set("version", version);
    const token = window.__HERMES_SESSION_TOKEN__;
    if (token) params.set("token", token);
    const query = params.toString();
    return `${HERMES_BASE_PATH}/api/website-projects/${encodeURIComponent(id)}/preview/${path.split("/").map(encodeURIComponent).join("/")}${query ? `?${query}` : ""}`;
  },
  verificationUrl: (id: string, version: string, assetPath: string) => {
    const token = window.__HERMES_SESSION_TOKEN__;
    const query = token ? `?token=${encodeURIComponent(token)}` : "";
    return `${HERMES_BASE_PATH}/api/website-projects/${encodeURIComponent(id)}/versions/${encodeURIComponent(version)}/verification/${assetPath.split("/").map(encodeURIComponent).join("/")}${query}`;
  },
};
