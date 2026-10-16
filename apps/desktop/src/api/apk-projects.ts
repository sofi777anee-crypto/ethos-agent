import { ethosApi, profileScoped } from './client'

export type ApkProjectStatus = 'Building' | 'Draft' | 'Failed' | 'Generated' | 'Generating' | 'Ready' | 'Release ready' | 'Signing'

export interface ApkProject {
  artifact?: { bytes: number; kind: 'debug'; name: string; sha256: string } | null
  artifact_url?: string | null
  created_at: number
  id: string
  last_error?: string | null
  name: string
  phase: string
  preview?: { name?: string; reason?: string; status: 'pending' | 'ready' | 'unavailable' }
  progress: number
  prompt: string
  release_artifact?: { bytes: number; name: string; sha256: string; version_name: string } | null
  status: ApkProjectStatus
  updated_at: number
}

export interface ApkCapabilities {
  adb: boolean
  android_sdk: boolean
  apksigner: boolean
  gradle: boolean
  java: boolean
  missing: string[]
  preview_ready: boolean
  ready: boolean
  release_missing: string[]
  release_ready: boolean
  signing: 'debug-only' | 'release-ready'
  zipalign: boolean
}

const projectPath = (id: string, suffix = '') => `/api/apk-projects/${encodeURIComponent(id)}${suffix}`

export function listApkProjects(): Promise<{ projects: ApkProject[] }> {
  return ethosApi<{ projects: ApkProject[] }>({ ...profileScoped(), path: '/api/apk-projects' })
}
export function createApkProject(prompt: string, name?: string): Promise<ApkProject> {
  return ethosApi<ApkProject>({ ...profileScoped(), path: '/api/apk-projects', method: 'POST', body: { prompt, name } })
}
export function getApkProject(id: string): Promise<ApkProject> {
  return ethosApi<ApkProject>({ ...profileScoped(), path: projectPath(id) })
}
export function generateApkProject(id: string): Promise<ApkProject> {
  return ethosApi<ApkProject>({ ...profileScoped(), path: projectPath(id, '/generate'), method: 'POST' })
}
export function buildApkProject(id: string): Promise<ApkProject> {
  return ethosApi<ApkProject>({ ...profileScoped(), path: projectPath(id, '/build'), method: 'POST', body: { force: true } })
}
export function releaseApkProject(id: string, versionName?: string): Promise<ApkProject> {
  return ethosApi<ApkProject>({ ...profileScoped(), path: projectPath(id, '/release'), method: 'POST', body: { confirm: true, version_name: versionName } })
}
export function getApkCapabilities(): Promise<ApkCapabilities> {
  return ethosApi<ApkCapabilities>({ ...profileScoped(), path: '/api/apk-projects/capabilities' })
}
export function apkPreviewUrl(id: string): string { return `/api/apk-projects/${encodeURIComponent(id)}/preview` }
export function apkDownloadUrl(id: string): string { return `/api/apk-projects/${encodeURIComponent(id)}/download` }
export function apkReleaseDownloadUrl(id: string): string { return `/api/apk-projects/${encodeURIComponent(id)}/release-download` }
