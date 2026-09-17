import { fetchJSON, HERMES_BASE_PATH } from "@/lib/api";

export type WebsiteStatus = "Draft" | "Generating" | "Building" | "Preview ready" | "Deploying" | "Published" | "Failed";
export type WebsiteProject = { id: string; name: string; prompt: string; status: WebsiteStatus; created_at: number; updated_at: number; published_url?: string | null; versions: string[]; active_version?: string | null; last_error?: string | null; agent_summary?: string | null; files?: string[] };

export const websiteProjectsApi = {
  list: () => fetchJSON<{ projects: WebsiteProject[] }>("/api/website-projects"),
  create: (prompt: string, name?: string) => fetchJSON<WebsiteProject>("/api/website-projects", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt, name }) }),
  generate: (id: string, prompt: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/generate`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt }) }),
  agentEdit: (id: string, message: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/agent-edit`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message }) }),
  get: (id: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}`),
  build: (id: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/build`, { method: "POST" }),
  deploy: (id: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/deploy`, { method: "POST" }),
  rollback: (id: string, version: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/rollback`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ version }) }),
  writeFile: (id: string, path: string, content: string) => fetchJSON<WebsiteProject>(`/api/website-projects/${encodeURIComponent(id)}/files/${path.split("/").map(encodeURIComponent).join("/")}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ content }) }),
  previewUrl: (id: string, path = "index.html", version?: string | null) => `${HERMES_BASE_PATH}/api/website-projects/${encodeURIComponent(id)}/preview/${path.split("/").map(encodeURIComponent).join("/")}${version ? `?version=${encodeURIComponent(version)}` : ""}`,
};
