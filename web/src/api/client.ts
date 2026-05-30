const BASE = '/api/v1'

export type JobStatus = 'queued' | 'running' | 'done' | 'failed'

export interface Session {
  session_id: string
  status: string
  current_version: number
  scene_summary?: {
    inventory?: Record<string, number>
    environment?: string
    version?: number
  }
  versions: Array<{
    version: number
    preview_url?: string
    glb_url?: string
    blend_url?: string
    thumbnail_url?: string
  }>
}

export async function createSession(): Promise<{ session_id: string }> {
  const res = await fetch(`${BASE}/sessions`, { method: 'POST' })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function generate(sessionId: string, prompt: string): Promise<{ job_id: string }> {
  const res = await fetch(`${BASE}/sessions/${sessionId}/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt, reference_image_urls: [], export: { formats: ['glb'], animations: true } }),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function enrich(sessionId: string, prompt: string): Promise<{ job_id: string }> {
  const res = await fetch(`${BASE}/sessions/${sessionId}/enrich`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt, reference_image_urls: [] }),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function getSession(sessionId: string): Promise<Session> {
  const res = await fetch(`${BASE}/sessions/${sessionId}`)
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function pollJob(jobId: string): Promise<Record<string, unknown>> {
  const res = await fetch(`${BASE}/jobs/${jobId}`)
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}
