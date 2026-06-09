<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from 'vue'
import { resolveAssetUrl, type Message } from './api'

const props = defineProps<{
  messages: Message[]
  sending: boolean
}>()

const emit = defineEmits<{
  send: [text: string]
  retry: [id: string]
}>()

const draft = defineModel<string>('draft', { default: '' })
const messagesRef = ref<HTMLElement | null>(null)

function submit() {
  const t = draft.value.trim()
  if (!t) return
  emit('send', t)
  draft.value = ''
}

function fmtTime(iso: string) {
  try {
    return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  } catch {
    return ''
  }
}

function mediaSrc(path: string | null | undefined) {
  if (!path) return null
  return resolveAssetUrl(path) || path
}

const mediaRetryNonce = ref<Record<string, number>>({})
const mediaLoadErrors = ref<Record<string, string>>({})

function mediaKey(m: Message) {
  return `${m.id}:${m.media_url || ''}`
}

function mediaSrcFor(m: Message) {
  const base = mediaSrc(m.media_url)
  if (!base) return ''
  const nonce = mediaRetryNonce.value[mediaKey(m)] || 0
  if (!nonce) return base
  return base.includes('?') ? `${base}&_retry=${nonce}` : `${base}?_retry=${nonce}`
}

function onMediaLoad(m: Message) {
  const k = mediaKey(m)
  if (!mediaLoadErrors.value[k]) return
  const next = { ...mediaLoadErrors.value }
  delete next[k]
  mediaLoadErrors.value = next
}

function onMediaError(m: Message) {
  const k = mediaKey(m)
  mediaLoadErrors.value = {
    ...mediaLoadErrors.value,
    [k]: '图片加载失败，可能是资源过期或网络波动',
  }
}

function mediaErrorText(m: Message) {
  return mediaLoadErrors.value[mediaKey(m)] || ''
}

function retryMediaLoad(m: Message) {
  const k = mediaKey(m)
  const nextRetry = (mediaRetryNonce.value[k] || 0) + 1
  mediaRetryNonce.value = { ...mediaRetryNonce.value, [k]: nextRetry }
  if (mediaLoadErrors.value[k]) {
    const next = { ...mediaLoadErrors.value }
    delete next[k]
    mediaLoadErrors.value = next
  }
}

function statusText(m: Message) {
  if (m.role !== 'user') return ''
  if (m.local_status === 'sending') return '发送中…'
  if (m.local_status === 'failed') return '发送失败'
  if (m.local_status === 'sent') return '已发送'
  return ''
}

function ttsSourceLabel(m: Message) {
  if (m.role !== 'assistant') return ''
  if (m.tts_source === 'clone') return '克隆音色'
  if (m.tts_source === 'fallback') return '回退音色'
  if (m.tts_source === 'edge') return '系统音色'
  return ''
}

function scrollToLatest() {
  const el = messagesRef.value
  if (!el) return
  el.scrollTop = el.scrollHeight
}

onMounted(() => {
  void nextTick(() => {
    scrollToLatest()
  })
})

watch(
  () => props.messages.length,
  async () => {
    await nextTick()
    scrollToLatest()
  },
)
</script>

<template>
  <section class="chat">
    <div ref="messagesRef" class="messages">
      <div v-if="!messages.length" class="empty">发送消息开始对话，助手回复时会驱动 3D 头像表演与语音</div>
      <div v-for="m in messages" :key="m.id" class="row" :class="m.role">
        <div class="bubble">
          <div class="head">
            <span class="role">{{ m.role === 'user' ? '你' : '助手' }}</span>
            <span class="time">{{ fmtTime(m.created_at) }}</span>
            <span v-if="m.channel === 'wechat'" class="ch">微信</span>
            <span v-else-if="m.channel === 'web' && m.role === 'user'" class="ch web">网页</span>
            <span v-if="ttsSourceLabel(m)" class="ch tts">{{ ttsSourceLabel(m) }}</span>
            <span v-if="statusText(m)" class="delivery" :class="m.local_status">{{ statusText(m) }}</span>
          </div>
          <p class="content">{{ m.content }}</p>
          <img
            v-if="m.media_url"
            class="media"
            :src="mediaSrcFor(m)"
            alt="meme"
            @error="onMediaError(m)"
            @load="onMediaLoad(m)"
          />
          <p v-if="mediaErrorText(m)" class="error-tip">{{ mediaErrorText(m) }}</p>
          <button
            v-if="mediaErrorText(m)"
            type="button"
            class="retry-btn media-retry-btn"
            @click="retryMediaLoad(m)"
          >
            重试加载图片
          </button>
          <button
            v-if="m.role === 'user' && m.local_status === 'failed'"
            type="button"
            class="retry-btn"
            @click="emit('retry', m.id)"
          >
            重试发送
          </button>
          <p v-if="m.role === 'user' && m.local_status === 'failed' && m.local_error" class="error-tip">
            {{ m.local_error }}
          </p>
        </div>
      </div>
    </div>
    <form class="composer" @submit.prevent="submit">
      <input
        v-model="draft"
        type="text"
        placeholder="输入消息，Enter 发送…"
        :disabled="sending"
        autocomplete="off"
      />
      <button type="submit" :disabled="sending || !draft.trim()">
        {{ sending ? '…' : '发送' }}
      </button>
    </form>
  </section>
</template>

<style scoped>
.chat {
  display: flex;
  flex-direction: column;
  border-top: 1px solid #21262d;
  height: 100%;
  min-height: 0;
  max-height: none;
  background: #0d1117;
  overflow: hidden;
}
.messages {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 14px 16px;
}
.empty {
  font-size: 13px;
  color: #8b949e;
  text-align: center;
  padding: 24px;
}
.row {
  display: flex;
  margin-bottom: 12px;
}
.row.user {
  justify-content: flex-end;
}
.row.assistant {
  justify-content: flex-start;
}
.bubble {
  max-width: 72%;
  padding: 10px 12px;
  border-radius: 12px;
  font-size: 14px;
  line-height: 1.5;
}
.row.user .bubble {
  background: linear-gradient(135deg, #2d6a4f, #1b4332);
  color: #fff;
  border-bottom-right-radius: 4px;
}
.row.assistant .bubble {
  background: #21262d;
  border: 1px solid #30363d;
  border-bottom-left-radius: 4px;
}
.head {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 4px;
}
.delivery {
  font-size: 10px;
  opacity: 0.7;
}
.delivery.failed {
  color: #ff7b72;
  opacity: 0.95;
}
.delivery.sending {
  color: #a8dadc;
}
.delivery.sent {
  color: #8b949e;
}
.role {
  font-size: 11px;
  font-weight: 700;
  opacity: 0.85;
}
.time,
.ch {
  font-size: 10px;
  opacity: 0.55;
}
.ch {
  padding: 1px 5px;
  border-radius: 4px;
  background: rgba(63, 185, 80, 0.2);
  color: #3fb950;
}
.ch.web {
  background: rgba(168, 218, 220, 0.15);
  color: #a8dadc;
}
.ch.tts {
  background: rgba(163, 113, 247, 0.2);
  color: #c9a9ff;
}
.content {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}
.media {
  margin-top: 8px;
  max-width: 240px;
  max-height: 240px;
  border-radius: 10px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  object-fit: cover;
  display: block;
}
.retry-btn {
  margin-top: 8px;
  padding: 4px 8px;
  border: 1px solid #ff7b72;
  color: #ff7b72;
  background: transparent;
  border-radius: 6px;
  font-size: 11px;
  cursor: pointer;
}
.media-retry-btn {
  border-color: #a8dadc;
  color: #a8dadc;
}
.error-tip {
  margin: 8px 0 0;
  font-size: 11px;
  color: #ff7b72;
}
.composer {
  display: flex;
  gap: 10px;
  padding: 12px 16px;
  border-top: 1px solid #21262d;
  background: #161b22;
}
input {
  flex: 1;
  padding: 10px 14px;
  border: 1px solid #30363d;
  border-radius: 10px;
  background: #0d1117;
  color: #e6edf3;
  font-size: 14px;
}
input:focus {
  outline: none;
  border-color: #a8dadc;
}
button {
  padding: 10px 18px;
  border: none;
  border-radius: 10px;
  background: #2d6a4f;
  color: #fff;
  font-weight: 600;
  cursor: pointer;
  font-size: 13px;
}
button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
</style>
