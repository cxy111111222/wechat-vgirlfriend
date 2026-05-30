<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AvatarViewer from './AvatarViewer.vue'
import ChatPanel from './ChatPanel.vue'
import PhotoUploadPanel from './PhotoUploadPanel.vue'
import VoiceClonePanel from './VoiceClonePanel.vue'
import {
  getVoiceProfile,
  getPrimaryConversation,
  patchVoicePlayback,
  listMessages,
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
const viewerKey = ref(0)

function setGlbUrl(path: string | null | undefined, forceReload = false) {
  const base = resolveAssetUrl(path) || '/assets/head/sample_head.glb'
  glbUrl.value = `${base}${base.includes('?') ? '&' : '?'}v=${Date.now()}`
  if (forceReload) viewerKey.value += 1
}
const sending = ref(false)
const draft = ref('')
const avatarBusy = ref(false)
const avatarProgress = ref('')
const showUpload = ref(false)
const viewerRef = ref<InstanceType<typeof AvatarViewer> | null>(null)
const personaContact = ref('')
const replacingPersona = ref(false)
const replacePersonaStatus = ref('')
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
    setGlbUrl(conv.avatar_glb_url)
    voiceProfile.value = await getVoiceProfile(conv.id)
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

function buildWsHandlers() {
  return {
    onAck: (p: { glb_url?: string }) => {
      if (p.glb_url) setGlbUrl(p.glb_url)
    },
    onMessage: (p: Record<string, unknown>) => {
      if (p.conversation_id !== activeId.value) return
      const msgId = String(p.id)
      // 检查是否已存在相同 ID 的消息（可能来自 API 响应）
      const existingIdx = messages.value.findIndex((m) => m.id === msgId)
      if (existingIdx >= 0) {
        // 如果已存在，更新消息（可能 WebSocket 包含更多信息如 media_url）
        messages.value[existingIdx] = {
          ...messages.value[existingIdx],
          id: msgId,
          conversation_id: String(p.conversation_id),
          role: String(p.role),
          content: String(p.content),
          channel: String(p.channel || 'web'),
          media_url: p.media_url ? String(p.media_url) : messages.value[existingIdx].media_url,
          tts_source: p.tts_source ? String(p.tts_source) : messages.value[existingIdx].tts_source,
          created_at: String(p.created_at),
          local_status: 'sent' as const,
        }
      } else {
        // 检查是否存在本地临时消息（local-xxx ID）具有相同内容，避免重复
        const localMsgIdx = messages.value.findIndex(
          (m) => m.id.startsWith('local-') && m.content === String(p.content) && m.role === String(p.role)
        )
        if (localMsgIdx >= 0) {
          // 替换本地消息
          messages.value[localMsgIdx] = {
            id: msgId,
            conversation_id: String(p.conversation_id),
            role: String(p.role),
            content: String(p.content),
            channel: String(p.channel || 'web'),
            media_url: p.media_url ? String(p.media_url) : null,
            tts_source: p.tts_source ? String(p.tts_source) : null,
            created_at: String(p.created_at),
            local_status: 'sent' as const,
          }
        } else {
          // 添加新消息
          messages.value.push({
            id: msgId,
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
      setGlbUrl(p.glb_url)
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
  // 删除所有相关的本地临时消息（包括可能的重复）
  messages.value = messages.value.filter((m) => m.id !== localId && !m.id.startsWith('local-'))
  // 检查是否已存在服务器消息（避免重复）
  const idx = messages.value.findIndex((m) => m.id === serverMsg.id)
  const normalized = { ...serverMsg, local_status: 'sent' as const, local_error: null }
  if (idx >= 0) {
    messages.value[idx] = normalized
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
  try {
    const { job_id } = await uploadAvatarPhoto(activeId.value, file)
    avatarProgress.value = '检测人脸…'
    for (let i = 0; i < 180; i++) {
      await new Promise((r) => setTimeout(r, 1000))
      const job = await pollAvatarJob(job_id)
      if (job.status === 'running') avatarProgress.value = '正在建模（MediaPipe + Blender）…'
      if (job.status === 'queued') avatarProgress.value = '排队中…'
      if (job.status === 'done') {
        setGlbUrl(job.head_glb_url)
        avatarProgress.value = '完成'
        conversation.value = await getPrimaryConversation()
        break
      } if (job.status === 'failed') {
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
  } catch (e) {
    console.error(e)
    replacePersonaStatus.value = '替换失败，请确认蒸馏配置与 OpenClaw 可用'
  } finally {
    replacingPersona.value = false
  }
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
        <button type="button" class="btn primary" :disabled="!activeId || avatarBusy" @click="showUpload = true">
          上传正面照
        </button>
      </div>
    </header>
    <p v-if="replacePersonaStatus" class="persona-status">{{ replacePersonaStatus }}</p>

    <main class="workspace">
      <section class="left-pane">
        <div class="viewer-card">
          <AvatarViewer
            :key="viewerKey"
            ref="viewerRef"
            :glb-url="glbUrl"
            :voice-play-enabled="conversation?.voice_play_enabled"
          />
        </div>
        <VoiceClonePanel
          :profile="voiceProfile"
          :busy="voiceCloneBusy"
          @upload="onUploadVoice"
          @refresh="refreshVoiceProfile"
        />
        <p v-if="voiceStatus" class="voice-status">{{ voiceStatus }}</p>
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
  flex-wrap: wrap;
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
.persona-status,
.voice-status {
  margin: 6px 20px 0;
  font-size: 12px;
  color: #8b949e;
}
.voice-status {
  margin: 0;
  padding: 0 4px 4px;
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
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 0;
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
.viewer-card {
  flex: 1;
  min-height: 280px;
  border: 1px solid #21262d;
  border-radius: 14px;
  overflow: hidden;
  background: linear-gradient(180deg, #11161d 0%, #0f151d 100%);
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.22);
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
@media (max-width: 1100px) {
  .studio {
    min-height: 0;
  }
  .workspace {
    grid-template-columns: 1fr;
    gap: 10px;
    padding: 10px 14px 12px;
  }
  .viewer-card {
    min-height: 34vh;
  }
}
</style>
