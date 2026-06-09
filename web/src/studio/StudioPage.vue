<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AvatarViewer from './AvatarViewer.vue'
import ChatPanel from './ChatPanel.vue'
import PhotoUploadPanel from './PhotoUploadPanel.vue'
import VoiceClonePanel from './VoiceClonePanel.vue'
import SceneViewer from '../components/SceneViewer.vue'
import {
  createSceneSession,
  generateScene,
  getVoiceProfile,
  getPrimaryConversation,
  getPersonaScenePrompt,
  patchVoicePlayback,
  getSceneSession,
  listMessages,
  pollJob,
  pollAvatarJob,
  replaceOpenclawPersona,
  resolveAssetUrl,
  sendMessage,
  uploadVoiceProfile,
  uploadAvatarPhoto,
  type Conversation,
  type Message,
  type VoiceProfile,
} from './api'
import { StudioWs } from './ws'

const route = useRoute()
const router = useRouter()

const conversation = ref<Conversation | null>(null)
const messages = ref<Message[]>([])
const glbUrl = ref<string | null>('/assets/head/sample_head.glb')
const sending = ref(false)
const draft = ref('')
const avatarBusy = ref(false)
const avatarProgress = ref('')
const showUpload = ref(false)
const viewerRef = ref<InstanceType<typeof AvatarViewer> | null>(null)
const personaContact = ref('')
const replacingPersona = ref(false)
const replacePersonaStatus = ref('')
const scenePrompt = ref('')
const scenePromptTouched = ref(false)
const sceneSessionId = ref<string | null>(null)
const sceneGlbUrl = ref<string | null>(null)
const sceneBusy = ref(false)
const sceneStatus = ref('')
const sceneInventoryText = ref('')
const voiceProfile = ref<VoiceProfile | null>(null)
const voiceCloneBusy = ref(false)
const voiceStatus = ref('')

const ws = new StudioWs()

const activeId = computed(() => conversation.value?.id ?? null)

const avatarStatusLabel = computed(() => {
  const s = conversation.value?.avatar_status
  if (avatarBusy.value) return avatarProgress.value || '生成中…'
  if (s === 'ready') return '头像已就绪'
  if (s === 'queued' || s === 'running') return '头像生成中'
  if (s === 'failed') return '生成失败，请重传'
  return '使用默认头像 · 可上传照片'
})

const sessionHint = computed(() => {
  const ch = conversation.value?.channel
  const sk = conversation.value?.openclaw_session_key || ''
  if (sk.includes('@im.wechat') || sk.includes('openclaw-weixin')) {
    return '微信与网页共用此会话'
  }
  if (ch === 'mixed') return '微信与网页共用此会话'
  return '网页聊天 · 微信消息将自动汇入'
})

async function loadSession() {
  try {
    const conv = await getPrimaryConversation()
    conversation.value = conv
    if (route.params.conversationId !== conv.id) {
      router.replace({ name: 'studio', params: { conversationId: conv.id } })
    }
    messages.value = (await listMessages(conv.id)).map((m) => ({ ...m, local_status: 'sent' as const }))
    glbUrl.value = resolveAssetUrl(conv.avatar_glb_url) || '/assets/head/sample_head.glb'
    voiceProfile.value = await getVoiceProfile(conv.id)
    if (!scenePromptTouched.value) {
      await syncScenePromptFromSkill(personaContact.value || conv.title)
    }
    await hydrateSceneForConversation(conv.id)
    ws.connect(conv.id, buildWsHandlers())
  } catch (e) {
    avatarProgress.value = '无法连接后端，请确认 API 已启动 (port 8000)'
    console.error(e)
  }
}

async function refreshVoiceProfile() {
  if (!activeId.value) return
  voiceProfile.value = await getVoiceProfile(activeId.value)
}

async function onUploadVoice(file: File) {
  if (!activeId.value) return
  voiceCloneBusy.value = true
  voiceStatus.value = '上传参考音中…'
  try {
    voiceProfile.value = await uploadVoiceProfile(activeId.value, file)
    voiceStatus.value = voiceProfile.value.state === 'ready' ? '语音克隆已就绪' : '语音克隆不可用，已显示失败状态'
  } catch (e) {
    console.error(e)
    voiceStatus.value = '上传失败'
  } finally {
    voiceCloneBusy.value = false
  }
}

async function onToggleVoicePlay(enabled: boolean) {
  if (!activeId.value) return
  try {
    const patched = await patchVoicePlayback(activeId.value, enabled)
    if (conversation.value) {
      conversation.value = { ...conversation.value, voice_play_enabled: patched.voice_play_enabled }
    }
  } catch (e) {
    console.error(e)
  }
}

function fallbackScenePrompt(seed: string) {
  const name = seed?.trim() || '这位联系人'
  return `为${name}设计一个恰到好处的微信聊天背景场景：简洁、真实、不过度花哨；室内或街角轻生活氛围，暖色灯光，保留少量桌面/绿植元素，适合长时间聊天观看。`
}

async function syncScenePromptFromSkill(seed: string) {
  try {
    const res = await getPersonaScenePrompt(seed || '')
    scenePrompt.value = res.prompt
  } catch {
    scenePrompt.value = fallbackScenePrompt(seed)
  }
}

async function hydrateSceneForConversation(conversationId: string) {
  const key = `studio_scene_session_${conversationId}`
  const cached = localStorage.getItem(key)
  if (!cached) return
  sceneSessionId.value = cached
  try {
    const detail = await getSceneSession(cached)
    const latest = detail.versions.find((v) => v.version === detail.current_version)
    sceneGlbUrl.value = resolveAssetUrl(latest?.preview_url || latest?.glb_url || null)
    const inv = detail.scene_summary?.inventory || {}
    const parts = Object.entries(inv)
      .filter(([, n]) => Number(n) > 0)
      .map(([k, n]) => `${k}x${n}`)
    sceneInventoryText.value = parts.join(' / ')
  } catch {
    localStorage.removeItem(key)
    sceneSessionId.value = null
  }
}

async function ensureSceneSession() {
  if (sceneSessionId.value) return sceneSessionId.value
  const created = await createSceneSession()
  sceneSessionId.value = created.session_id
  if (activeId.value) {
    localStorage.setItem(`studio_scene_session_${activeId.value}`, created.session_id)
  }
  return created.session_id
}

async function generateSceneNow(auto = false) {
  if (sceneBusy.value) return
  const prompt = scenePrompt.value.trim()
  if (!prompt) {
    if (!auto) sceneStatus.value = '请输入场景描述'
    return
  }
  sceneBusy.value = true
  sceneStatus.value = auto ? '头像生成中，已同步生成场景…' : '正在生成场景…'
  try {
    const sid = await ensureSceneSession()
    const { job_id } = await generateScene(sid, prompt)
    for (let i = 0; i < 180; i++) {
      await new Promise((r) => setTimeout(r, 1000))
      const job = await pollJob(job_id)
      if (job.status === 'running') sceneStatus.value = '场景建模中…'
      if (job.status === 'queued') sceneStatus.value = '场景排队中…'
      if (job.status === 'done') {
        sceneGlbUrl.value = resolveAssetUrl((job.preview_url as string) || (job.glb_url as string) || null)
        const sum = (job.scene_summary as { inventory?: Record<string, number> } | undefined)?.inventory || {}
        const parts = Object.entries(sum)
          .filter(([, n]) => Number(n) > 0)
          .map(([k, n]) => `${k}x${n}`)
        sceneInventoryText.value = parts.join(' / ')
        sceneStatus.value = '场景已就绪'
        return
      }
      if (job.status === 'failed') {
        sceneStatus.value = '场景生成失败'
        return
      }
    }
    sceneStatus.value = '场景生成超时'
  } catch (e) {
    console.error(e)
    sceneStatus.value = '场景生成失败'
  } finally {
    sceneBusy.value = false
  }
}

function buildWsHandlers() {
  return {
    onAck: (p: { glb_url?: string }) => {
      if (p.glb_url) glbUrl.value = resolveAssetUrl(p.glb_url)
    },
    onMessage: (p: Record<string, unknown>) => {
      if (p.conversation_id !== activeId.value) return
      if (!messages.value.some((m) => m.id === p.id)) {
        messages.value.push({
          id: String(p.id),
          conversation_id: String(p.conversation_id),
          role: String(p.role),
          content: String(p.content),
          channel: String(p.channel || 'web'),
          media_url: p.media_url ? String(p.media_url) : null,
          tts_source: p.tts_source ? String(p.tts_source) : null,
          created_at: String(p.created_at),
          local_status: 'sent',
        })
      }
    },
    onPerformanceStart: (p: Record<string, unknown>) => {
      if (p.conversation_id !== activeId.value) return
      const msgId = p.message_id ? String(p.message_id) : ''
      const source = p.tts_source ? String(p.tts_source) : ''
      if (msgId && source) {
        const idx = messages.value.findIndex((m) => m.id === msgId)
        if (idx >= 0) {
          messages.value[idx] = { ...messages.value[idx], tts_source: source }
        }
      }
      viewerRef.value?.playPerformance(p)
    },
    onPerformanceEnd: () => viewerRef.value?.endPerformance(),
    onAvatarReload: (p: { conversation_id: string; glb_url: string }) => {
      if (p.conversation_id !== activeId.value) return
      glbUrl.value = resolveAssetUrl(p.glb_url)
      avatarBusy.value = false
      avatarProgress.value = ''
    },
    onConversationUpdated: async () => {
      conversation.value = await getPrimaryConversation()
      if (activeId.value) {
        voiceProfile.value = await getVoiceProfile(activeId.value)
      }
    },
  }
}

function _localMessageId() {
  return `local-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`
}

function _upsertServerUserMessage(localId: string, serverMsg: Message) {
  messages.value = messages.value.filter((m) => m.id !== serverMsg.id || m.id === localId)
  const idx = messages.value.findIndex((m) => m.id === localId)
  const normalized = { ...serverMsg, local_status: 'sent' as const, local_error: null }
  if (idx >= 0) {
    messages.value.splice(idx, 1, normalized)
  } else {
    messages.value.push(normalized)
  }
}

async function handleSend(text: string, retryId?: string) {
  if (!activeId.value) return
  const payload = text.trim()
  if (!payload) return

  let localId = retryId || _localMessageId()
  if (retryId) {
    const idx = messages.value.findIndex((m) => m.id === retryId)
    if (idx >= 0) {
      messages.value[idx] = {
        ...messages.value[idx],
        local_status: 'sending',
        local_error: null,
      }
    }
  } else {
    messages.value.push({
      id: localId,
      conversation_id: activeId.value,
      role: 'user',
      content: payload,
      channel: 'web',
      created_at: new Date().toISOString(),
      local_status: 'sending',
      local_error: null,
      local_only: true,
    })
  }

  sending.value = true
  try {
    const res = await sendMessage(activeId.value, payload)
    _upsertServerUserMessage(localId, res.user_msg)
    if (res.assistant_msg && !messages.value.some((m) => m.id === res.assistant_msg!.id)) {
      messages.value.push({ ...res.assistant_msg, local_status: 'sent' })
    }
    conversation.value = await getPrimaryConversation()
    if (!scenePromptTouched.value && conversation.value) {
      await syncScenePromptFromSkill(personaContact.value || conversation.value.title)
    }
  } catch (e) {
    const idx = messages.value.findIndex((m) => m.id === localId)
    if (idx >= 0) {
      messages.value[idx] = {
        ...messages.value[idx],
        local_status: 'failed',
        local_error: e instanceof Error ? e.message : '发送失败',
      }
    }
  } finally {
    sending.value = false
  }
}

async function retryMessage(id: string) {
  const m = messages.value.find((x) => x.id === id)
  if (!m || m.role !== 'user') return
  await handleSend(m.content, id)
}

async function onUploadPhoto(file: File) {
  if (!activeId.value) {
    avatarProgress.value = '会话未就绪，请刷新页面'
    return
  }
  showUpload.value = false
  avatarBusy.value = true
  avatarProgress.value = '上传照片…'
  void generateSceneNow(true)
  try {
    const { job_id } = await uploadAvatarPhoto(activeId.value, file)
    avatarProgress.value = '检测人脸…'
    for (let i = 0; i < 180; i++) {
      await new Promise((r) => setTimeout(r, 1000))
      const job = await pollAvatarJob(job_id)
      if (job.status === 'running') avatarProgress.value = '正在建模（MediaPipe + Blender）…'
      if (job.status === 'queued') avatarProgress.value = '排队中…'
      if (job.status === 'done') {
        glbUrl.value = resolveAssetUrl(job.head_glb_url)
        avatarProgress.value = '完成'
        conversation.value = await getPrimaryConversation()
        break
      }
      if (job.status === 'failed') {
        avatarProgress.value =
          job.error_code === 'NO_FACE'
            ? '未检测到人脸，请换正面清晰照片'
            : job.error_code === 'MISSING_DEPS'
              ? '缺少 mediapipe，请在项目目录运行 pip install mediapipe scipy numpy'
              : job.error_code === 'BLENDER_FAILED'
                ? 'Blender 建模失败，请查看 job.log'
                : '生成失败'
        break
      }
    }
  } catch (e) {
    avatarProgress.value = '上传失败：请确认 API 已启动 (http://127.0.0.1:8000)'
    console.error(e)
  } finally {
    avatarBusy.value = false
    setTimeout(() => {
      avatarProgress.value = ''
    }, 5000)
  }
}

async function onReplacePersona() {
  const name = personaContact.value.trim()
  if (!name) {
    replacePersonaStatus.value = '请输入联系人名字'
    return
  }
  replacingPersona.value = true
  replacePersonaStatus.value = '正在蒸馏并部署到 OpenClaw…'
  try {
    const res = await replaceOpenclawPersona(name, {
      deploySkillId: 'weixin-human-chat',
      restartGateway: false,
    })
    replacePersonaStatus.value = res.ok
      ? `已替换为 ${name} 的人设`
      : '替换失败，请查看后端日志'
    scenePromptTouched.value = false
    await syncScenePromptFromSkill(name)
  } catch (e) {
    console.error(e)
    replacePersonaStatus.value = '替换失败，请确认蒸馏配置与 OpenClaw 可用'
  } finally {
    replacingPersona.value = false
  }
}

function resetScenePromptByAI() {
  const seed = (personaContact.value || conversation.value?.title || '').trim()
  scenePromptTouched.value = false
  void syncScenePromptFromSkill(seed)
}

onMounted(() => loadSession())

onBeforeUnmount(() => ws.close())

watch(
  () => route.params.conversationId,
  async (id) => {
    if (typeof id === 'string' && id !== activeId.value) await loadSession()
  },
)
</script>

<template>
  <div class="studio">
    <header class="top">
      <div class="brand">
        <h1>Avatar Studio</h1>
        <p>{{ sessionHint }}</p>
      </div>
      <div class="actions">
        <span class="status-pill" :class="{ busy: avatarBusy }">{{ avatarStatusLabel }}</span>
        <label class="voice-toggle">
          <input
            type="checkbox"
            :checked="conversation?.voice_play_enabled ?? true"
            @change="onToggleVoicePlay(($event.target as HTMLInputElement).checked)"
          />
          <span>播放语音</span>
        </label>
        <div class="persona-replace">
          <input
            v-model="personaContact"
            class="persona-input"
            type="text"
            placeholder="输入联系人名替换人设"
            :disabled="replacingPersona"
            @keydown.enter.prevent="onReplacePersona"
          />
          <button type="button" class="btn primary" :disabled="replacingPersona" @click="onReplacePersona">
            {{ replacingPersona ? '替换中…' : '替换人设' }}
          </button>
        </div>
        <button
          type="button"
          class="btn primary"
          :disabled="sceneBusy"
          @click="generateSceneNow(false)"
        >
          {{ sceneBusy ? '场景生成中…' : '生成场景' }}
        </button>
        <button type="button" class="btn primary" :disabled="!activeId || avatarBusy" @click="showUpload = true">
          上传正面照
        </button>
      </div>
    </header>
    <p v-if="replacePersonaStatus" class="persona-status">{{ replacePersonaStatus }}</p>

    <main class="workspace">
      <section class="left-pane">
        <div class="viewer-card">
          <AvatarViewer ref="viewerRef" :glb-url="glbUrl" :voice-play-enabled="conversation?.voice_play_enabled" />
        </div>
        <VoiceClonePanel
          :profile="voiceProfile"
          :busy="voiceCloneBusy"
          @upload="onUploadVoice"
          @refresh="refreshVoiceProfile"
        />
        <p v-if="voiceStatus" class="persona-status">{{ voiceStatus }}</p>
        <div class="scene-card">
          <div class="scene-head">
            <span>AI 场景</span>
            <small>{{ sceneStatus || '待生成' }}</small>
          </div>
          <textarea
            v-model="scenePrompt"
            class="scene-input"
            placeholder="输入场景描述，建议简洁真实"
            @input="scenePromptTouched = true"
          />
          <button
            type="button"
            class="btn ghost reset-scene-btn"
            :disabled="sceneBusy"
            @click="resetScenePromptByAI"
          >
            使用 AI 推荐场景词
          </button>
          <SceneViewer :glb-url="sceneGlbUrl" />
          <p v-if="sceneInventoryText" class="scene-meta">场景元素：{{ sceneInventoryText }}</p>
        </div>
      </section>

      <section class="right-pane">
        <ChatPanel
          v-model:draft="draft"
          :messages="messages"
          :sending="sending"
          @send="handleSend"
          @retry="retryMessage"
        />
      </section>
    </main>

    <PhotoUploadPanel v-if="showUpload" @close="showUpload = false" @upload="onUploadPhoto" />
  </div>
</template>

<style scoped>
.studio {
  height: 100vh;
  display: flex;
  flex-direction: column;
  background: #0d1117;
  color: #e6edf3;
  font-family: 'Segoe UI', system-ui, sans-serif;
  overflow: hidden;
}
.top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  row-gap: 8px;
  padding: 12px 18px;
  border-bottom: 1px solid #21262d;
  background: linear-gradient(180deg, #161b22 0%, #121820 100%);
}
.brand h1 {
  margin: 0;
  font-size: 17px;
  font-weight: 600;
  letter-spacing: -0.02em;
}
.brand p {
  margin: 4px 0 0;
  font-size: 12px;
  color: #8b949e;
}
.actions {
  display: flex;
  gap: 10px;
  align-items: center;
}
.persona-replace {
  display: flex;
  align-items: center;
  gap: 8px;
}
.persona-input {
  width: 180px;
  height: 34px;
  border-radius: 8px;
  border: 1px solid #30363d;
  background: #0d1117;
  color: #e6edf3;
  padding: 0 10px;
  font-size: 13px;
}
.persona-input:disabled {
  opacity: 0.5;
}
.persona-status {
  margin: 6px 20px 0;
  font-size: 12px;
  color: #8b949e;
}
.status-pill {
  font-size: 11px;
  padding: 5px 10px;
  border-radius: 999px;
  background: #21262d;
  color: #8b949e;
  max-width: 220px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.status-pill.busy {
  color: #a8dadc;
  border: 1px solid rgba(168, 218, 220, 0.35);
}
.btn {
  padding: 8px 14px;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 500;
  text-decoration: none;
  cursor: pointer;
  border: 1px solid transparent;
}
.btn.primary {
  background: linear-gradient(135deg, #2d6a4f, #1d3557);
  color: #fff;
  border: none;
}
.btn.primary:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.btn.ghost {
  color: #8b949e;
  border-color: #30363d;
}
.workspace {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  padding: 12px 16px 14px;
  overflow: hidden;
}
.left-pane,
.right-pane {
  min-height: 0;
}
.right-pane {
  display: flex;
  overflow: hidden;
}
.left-pane {
  display: grid;
  grid-template-rows: minmax(0, 1fr) auto minmax(0, 1fr);
  gap: 12px;
  overflow-y: auto;
  padding-right: 4px;
}
.voice-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #8b949e;
}
.voice-toggle input {
  accent-color: #2d6a4f;
}
.viewer-card,
.scene-card {
  border: 1px solid #21262d;
  border-radius: 14px;
  overflow: hidden;
  background: linear-gradient(180deg, #11161d 0%, #0f151d 100%);
  min-height: 0;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.22);
}
.scene-card {
  display: flex;
  flex-direction: column;
  padding: 10px 10px 12px;
  gap: 8px;
  overflow-y: auto;
}
.scene-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  color: #a8dadc;
  font-size: 12px;
  border-bottom: 1px solid rgba(48, 54, 61, 0.65);
  padding-bottom: 6px;
}
.scene-input {
  min-height: 56px;
  max-height: 100px;
  resize: none;
  border: 1px solid #30363d;
  border-radius: 8px;
  background: #0c1117;
  color: #e6edf3;
  padding: 8px 10px;
  font-size: 12px;
  line-height: 1.5;
}
.scene-input:focus {
  outline: none;
  border-color: #4c8ea4;
  box-shadow: 0 0 0 2px rgba(76, 142, 164, 0.18);
}
.reset-scene-btn {
  align-self: flex-start;
  padding: 6px 10px;
  font-size: 12px;
}
.scene-meta {
  margin: 0;
  color: #8b949e;
  font-size: 11px;
  padding-top: 2px;
}
:deep(.right-pane .chat) {
  flex: 1;
  height: 100%;
  max-height: none;
  border: 1px solid #21262d;
  border-radius: 14px;
  overflow: hidden;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.22);
}
:deep(.scene-card .viewer) {
  min-height: 180px;
}
:deep(.scene-card .canvas-wrap) {
  min-height: 180px;
}
@media (max-width: 1100px) {
  .studio {
    min-height: 0;
  }
  .workspace {
    grid-template-columns: 1fr;
    gap: 10px;
    padding: 10px 14px 12px;
  }
  .left-pane {
    grid-template-rows: minmax(220px, 34vh) auto minmax(220px, 34vh);
    overflow-y: auto;
  }
}
</style>
