const API_BASE = import.meta.env.VITE_API_URL || ''

function url(path: string) {
  return `${API_BASE}${path}`
}

export type Conversation = {
  id: string
  title: string
  channel: string
  avatar_glb_url: string | null
  avatar_status: string
  voice_play_enabled: boolean
  openclaw_session_key: string | null
  created_at: string
  updated_at: string
}

export type Message = {
  id: string
  conversation_id: string
  role: string
  content: string
  channel: string
  created_at: string
  media_url?: string | null
  audio_url?: string | null
  tts_source?: string | null
  performance_json?: Record<string, unknown> | null
  local_status?: 'sending' | 'sent' | 'failed'
  local_error?: string | null
  local_only?: boolean
}

export type VoiceProfile = {
  conversation_id: string
  backend: string
  state: 'pending' | 'ready' | 'failed'
  ref_audio_url: string | null
  speaker_id: string | null
  error_code: string | null
  updated_at: string
}

export type PersonaReplaceResponse = {
  ok: boolean
  return_code: number
  command: string
  output: string
}

export type PersonaScenePromptResponse = {
  prompt: string
  skill_id: string
  skill_path: string
  mood: Record<string, string>
}

export type SceneSession = {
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

export async function getPrimaryConversation(): Promise<Conversation> {
  const r = await fetch(url('/api/v1/conversations/primary'))
  if (r.ok) return r.json()
  const items = await listConversations()
  if (items.length > 0) return items[0]
  return createConversation('对话')
}

/** @deprecated Use getPrimaryConversation — only one session exists. */
export async function createConversation(title?: string): Promise<Conversation> {
  const r = await fetch(url('/api/v1/conversations'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title: title || '对话', channel: 'mixed' }),
  })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function listConversations(): Promise<Conversation[]> {
  const r = await fetch(url('/api/v1/conversations?limit=50'))
  if (!r.ok) throw new Error(await r.text())
  const data = await r.json()
  return data.items
}

export async function getConversation(id: string): Promise<Conversation> {
  const r = await fetch(url(`/api/v1/conversations/${id}`))
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function listMessages(conversationId: string): Promise<Message[]> {
  const r = await fetch(url(`/api/v1/conversations/${conversationId}/messages?limit=200`))
  if (!r.ok) throw new Error(await r.text())
  const data = await r.json()
  return data.items
}

export async function sendMessage(conversationId: string, content: string) {
  const r = await fetch(url(`/api/v1/conversations/${conversationId}/messages`), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ content }),
  })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function uploadAvatarPhoto(conversationId: string, file: File) {
  const fd = new FormData()
  fd.append('front', file)
  const r = await fetch(url(`/api/v1/conversations/${conversationId}/avatar-from-photo`), {
    method: 'POST',
    body: fd,
  })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getVoiceProfile(conversationId: string): Promise<VoiceProfile> {
  const r = await fetch(url(`/api/v1/conversations/${conversationId}/voice-profile`))
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function uploadVoiceProfile(conversationId: string, file: File): Promise<VoiceProfile> {
  const fd = new FormData()
  fd.append('voice', file)
  const r = await fetch(url(`/api/v1/conversations/${conversationId}/voice-profile`), {
    method: 'POST',
    body: fd,
  })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function patchVoicePlayback(conversationId: string, voicePlayEnabled: boolean) {
  const r = await fetch(url(`/api/v1/conversations/${conversationId}/voice-playback`), {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ voice_play_enabled: voicePlayEnabled }),
  })
  if (!r.ok) throw new Error(await r.text())
  return r.json() as Promise<{ conversation_id: string; voice_play_enabled: boolean }>
}

export async function pollAvatarJob(jobId: string) {
  const r = await fetch(url(`/api/v1/jobs/${jobId}`))
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function pollJob(jobId: string) {
  const r = await fetch(url(`/api/v1/jobs/${jobId}`))
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function replaceOpenclawPersona(
  contact: string,
  options?: { deploySkillId?: string; restartGateway?: boolean },
): Promise<PersonaReplaceResponse> {
  const r = await fetch(url('/api/v1/openclaw/persona/replace'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      contact,
      deploy_skill_id: options?.deploySkillId || 'weixin-human-chat',
      restart_gateway: Boolean(options?.restartGateway),
    }),
  })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getPersonaScenePrompt(contact: string): Promise<PersonaScenePromptResponse> {
  const q = new URLSearchParams({ contact }).toString()
  const r = await fetch(url(`/api/v1/openclaw/persona/scene-prompt?${q}`))
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function createSceneSession(): Promise<{ session_id: string }> {
  const r = await fetch(url('/api/v1/sessions'), { method: 'POST' })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getSceneSession(sessionId: string): Promise<SceneSession> {
  const r = await fetch(url(`/api/v1/sessions/${sessionId}`))
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function generateScene(sessionId: string, prompt: string): Promise<{ job_id: string }> {
  const r = await fetch(url(`/api/v1/sessions/${sessionId}/generate`), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt, reference_image_urls: [], export: { formats: ['glb'], animations: true } }),
  })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export function resolveAssetUrl(path: string | null | undefined): string | null {
  if (!path) return null
  if (path.startsWith('http')) return path
  return `${API_BASE}${path}`
}
