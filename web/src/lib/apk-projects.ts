import { fetchJSON, HERMES_BASE_PATH } from "@/lib/api";
import { useEffect } from "react";

export type ApkProjectStatus = "Draft" | "Generating" | "Generated" | "Building" | "Signing" | "Ready" | "Release ready" | "Failed";
export type ApkProject = {
  id: string;
  name: string;
  prompt: string;
  status: ApkProjectStatus;
  phase: string;
  progress: number;
  created_at: number;
  updated_at: number;
  last_error?: string | null;
  files?: string[];
  events?: ApkProjectEvent[];
  artifact?: { name: string; bytes: number; sha256: string; kind: "debug" } | null;
  release_artifact?: { name: string; bytes: number; sha256: string; version_name: string } | null;
  artifact_url?: string | null;
  preview?: { status: "pending" | "ready" | "unavailable"; name?: string; reason?: string };
};
export type ApkProjectEvent = { id: number; message: string; phase: string; created_at: number; details?: Record<string, unknown> };

type ApkProjectsResponse = { projects: ApkProject[] };
export type ApkCapabilities = { ready: boolean; java: boolean; gradle: boolean; android_sdk: boolean; adb: boolean; preview_ready: boolean; apksigner: boolean; zipalign: boolean; release_ready: boolean; release_missing: string[]; signing: "debug-only" | "release-ready"; missing: string[] };

export const apkProjectsApi = {
  create: (prompt: string, name?: string) => fetchJSON<ApkProject>("/api/apk-projects", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt, name }) }),
  get: (id: string) => fetchJSON<ApkProject>(`/api/apk-projects/${encodeURIComponent(id)}`),
  generate: (id: string) => fetchJSON<ApkProject>(`/api/apk-projects/${encodeURIComponent(id)}/generate`, { method: "POST" }),
  build: (id: string) => fetchJSON<ApkProject>(`/api/apk-projects/${encodeURIComponent(id)}/build`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ force: true }) }),
  release: (id: string, version_name?: string) => fetchJSON<ApkProject>(`/api/apk-projects/${encodeURIComponent(id)}/release`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ confirm: true, version_name }) }),
  events: (id: string) => fetchJSON<{ project_id: string; events: ApkProjectEvent[] }>(`/api/apk-projects/${encodeURIComponent(id)}/events`),
  capabilities: () => fetchJSON<ApkCapabilities>("/api/apk-projects/capabilities"),
  previewUrl: (id: string) => `${HERMES_BASE_PATH}/api/apk-projects/${encodeURIComponent(id)}/preview`,
  downloadUrl: (id: string) => `${HERMES_BASE_PATH}/api/apk-projects/${encodeURIComponent(id)}/download`,
  releaseDownloadUrl: (id: string) => `${HERMES_BASE_PATH}/api/apk-projects/${encodeURIComponent(id)}/release-download`,
};

export function useApkProjectPolling(project: ApkProject | null, onUpdate: (next: ApkProject) => void): void {
  useEffect(() => {
    if (!project || !["Generating", "Building"].includes(project.status)) return undefined;
    let cancelled = false;
    const poll = async () => {
      try {
        const next = await apkProjectsApi.get(project.id);
        if (!cancelled) onUpdate(next);
      } catch { /* keep the card usable during transient worker restarts */ }
    };
    void poll();
    const timer = window.setInterval(() => void poll(), 1200);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [project, onUpdate]);
}

export function apkProjectsList(): Promise<ApkProjectsResponse> {
  return fetchJSON<ApkProjectsResponse>("/api/apk-projects");
}
