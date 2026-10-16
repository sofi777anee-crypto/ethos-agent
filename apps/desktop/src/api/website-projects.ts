import { ethosApi, profileScoped } from './client'

export type WebsiteStatus = 'Building' | 'Deploying' | 'Draft' | 'Failed' | 'Generating' | 'Paused' | 'Preview ready' | 'Published'

export interface WebsiteProject {
  active_version?: string | null
  agent_summary?: string | null
  created_at: number
  id: string
  job_id?: string | null
  job_status?: 'cancelled' | 'cancelling' | 'failed' | 'paused' | 'queued' | 'running' | 'succeeded' | null
  last_error?: string | null
  name: string
  prompt: string
  published_url?: string | null
  status: WebsiteStatus
  updated_at: number
  versions: string[]
}

export interface WebsiteJobEvent {
  created_at: number
  event_type: string
  id: number
  message: string
  phase?: string | null
}

export interface WebsitePreviewTicket {
  ticket: string
  ttl_seconds: number
}

const projectPath = (id: string, suffix = '') => `/api/website-projects/${encodeURIComponent(id)}${suffix}`

export function listWebsiteProjects(): Promise<{ projects: WebsiteProject[] }> {
  return ethosApi<{ projects: WebsiteProject[] }>({ ...profileScoped(), path: '/api/website-projects' })
}

export function createWebsiteProject(prompt: string, name?: string): Promise<WebsiteProject> {
  return ethosApi<WebsiteProject>({ ...profileScoped(), path: '/api/website-projects', method: 'POST', body: { prompt, name } })
}

export function generateWebsite(projectId: string, prompt: string, background = false): Promise<WebsiteProject> {
  return ethosApi<WebsiteProject>({ ...profileScoped(), path: projectPath(projectId, '/generate'), method: 'POST', body: { prompt, background } })
}

export function editWebsite(projectId: string, message: string, background = false): Promise<WebsiteProject> {
  return ethosApi<WebsiteProject>({ ...profileScoped(), path: projectPath(projectId, '/agent-edit'), method: 'POST', body: { message, background } })
}

export function getWebsiteProject(projectId: string): Promise<WebsiteProject> {
  return ethosApi<WebsiteProject>({ ...profileScoped(), path: projectPath(projectId) })
}

export function buildWebsite(projectId: string, background = false): Promise<WebsiteProject> {
  return ethosApi<WebsiteProject>({ ...profileScoped(), path: projectPath(projectId, '/build'), method: 'POST', body: { background } })
}

export function deployWebsite(projectId: string, background = false): Promise<WebsiteProject> {
  return ethosApi<WebsiteProject>({ ...profileScoped(), path: projectPath(projectId, '/deploy'), method: 'POST', body: { background } })
}

export function pauseWebsiteJob(projectId: string, jobId: string): Promise<WebsiteProject> {
  return ethosApi<WebsiteProject>({ ...profileScoped(), path: projectPath(projectId, `/jobs/${encodeURIComponent(jobId)}/pause`), method: 'POST' })
}

export function cancelWebsiteJob(projectId: string, jobId: string): Promise<WebsiteProject> {
  return ethosApi<WebsiteProject>({ ...profileScoped(), path: projectPath(projectId, `/jobs/${encodeURIComponent(jobId)}/cancel`), method: 'POST' })
}

export function resumeWebsiteJob(projectId: string, jobId: string): Promise<WebsiteProject> {
  return ethosApi<WebsiteProject>({ ...profileScoped(), path: projectPath(projectId, `/jobs/${encodeURIComponent(jobId)}/resume`), method: 'POST' })
}

export function retryWebsiteJob(projectId: string, jobId: string): Promise<WebsiteProject> {
  return ethosApi<WebsiteProject>({ ...profileScoped(), path: projectPath(projectId, `/jobs/${encodeURIComponent(jobId)}/retry`), method: 'POST' })
}

export function getWebsiteJobEvents(projectId: string, jobId: string): Promise<{ events: WebsiteJobEvent[]; job_id: string }> {
  return ethosApi<{ events: WebsiteJobEvent[]; job_id: string }>({ ...profileScoped(), path: projectPath(projectId, `/jobs/${encodeURIComponent(jobId)}/events`) })
}

export function getWebsitePreviewTicket(projectId: string): Promise<WebsitePreviewTicket> {
  return ethosApi<WebsitePreviewTicket>({ ...profileScoped(), path: '/api/auth/website-preview-ticket', method: 'POST', body: { project_id: projectId } })
}

export function websitePreviewUrl(projectId: string, ticket?: string | null, version?: string | null): string {
  const params = new URLSearchParams()
  if (ticket) params.set('ticket', ticket)
  if (version) params.set('version', version)
  const query = params.toString()
  return `/api/website-projects/${encodeURIComponent(projectId)}/preview/index.html${query ? `?${query}` : ''}`
}
