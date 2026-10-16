import { ethosApi, profileScoped } from './client'

export type TaskStatus =
  | 'queued'
  | 'planning'
  | 'executing'
  | 'waiting_approval'
  | 'verifying'
  | 'repairing'
  | 'paused'
  | 'stopping'
  | 'completed'
  | 'failed'
  | 'cancelled'
  | 'timeout'

export interface TaskEvent {
  id: number
  task_id: string
  event_type: string
  phase?: string | null
  message: string
  details?: Record<string, unknown> | null
  created_at: number
}

export interface TaskStep {
  id: number
  task_id: string
  step_key: string
  position: number
  title: string
  status: 'pending' | 'running' | 'paused' | 'completed' | 'failed'
  phase: string
  progress: number
  error?: string | null
  evidence?: Record<string, unknown> | null
  depends_on?: string[] | null
  attempt: number
  max_attempts: number
  completion_contract?: Record<string, unknown> | null
  checkpoint?: Record<string, unknown> | null
  created_at: number
  updated_at: number
}

export interface TaskPlan {
  version: number
  goal: string
  steps: TaskStep[]
  order: string[]
  approval_required: boolean
  approval_status: 'pending' | 'approved' | 'rejected' | 'not_required'
  plan_hash: string
  approved_by?: string | null
  approved_at?: number | null
}

export interface TaskRecord {
  id: string
  owner_id: string
  source: string
  source_id: string
  kind: string
  title: string
  status: TaskStatus
  phase: string
  progress: number
  error?: string | null
  created_at: number
  updated_at: number
  last_event_at?: number | null
  metadata: Record<string, unknown>
  is_active: boolean
  is_terminal: boolean
  events?: TaskEvent[]
  steps?: TaskStep[]
  plan?: TaskPlan | null
}

export function listTasks(status?: TaskStatus): Promise<{ tasks: TaskRecord[] }> {
  return ethosApi<{ tasks: TaskRecord[] }>({
    ...profileScoped(),
    path: `/api/tasks${status ? `?status=${encodeURIComponent(status)}` : ''}`
  })
}

export function getTask(id: string): Promise<TaskRecord> {
  return ethosApi<TaskRecord>({ ...profileScoped(), path: `/api/tasks/${encodeURIComponent(id)}` })
}

export function controlTask(id: string, action: 'pause' | 'resume' | 'cancel'): Promise<TaskRecord> {
  return ethosApi<TaskRecord>({
    ...profileScoped(),
    path: `/api/tasks/${encodeURIComponent(id)}/${action}`,
    method: 'POST'
  })
}

export function approveTask(id: string): Promise<TaskRecord> {
  return taskDecision(id, 'approve')
}

export function rejectTask(id: string): Promise<TaskRecord> {
  return taskDecision(id, 'reject')
}

export function executeTask(id: string): Promise<TaskRecord> {
  return ethosApi<TaskRecord>({
    ...profileScoped(),
    path: `/api/tasks/${encodeURIComponent(id)}/execute`,
    method: 'POST'
  })
}

function taskDecision(id: string, decision: 'approve' | 'reject'): Promise<TaskRecord> {
  return ethosApi<TaskRecord>({
    ...profileScoped(),
    path: `/api/tasks/${encodeURIComponent(id)}/${decision}`,
    method: 'POST'
  })
}
