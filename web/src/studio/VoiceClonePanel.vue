<script setup lang="ts">
import { computed, ref } from 'vue'
import type { VoiceProfile } from './api'

const props = defineProps<{
  profile: VoiceProfile | null
  busy?: boolean
}>()

const emit = defineEmits<{
  upload: [file: File]
  refresh: []
}>()

const fileInput = ref<HTMLInputElement | null>(null)

const stateLabel = computed(() => {
  const s = props.profile?.state
  if (s === 'ready') return '已就绪'
  if (s === 'failed') return `失败: ${props.profile?.error_code || 'UNKNOWN'}`
  return '未配置'
})

function openPicker() {
  fileInput.value?.click()
}

function onFileChange(ev: Event) {
  const el = ev.target as HTMLInputElement
  const file = el.files?.[0]
  if (!file) return
  emit('upload', file)
  el.value = ''
}
</script>

<template>
  <div class="voice-clone-panel">
    <div class="head">
      <span>语音克隆</span>
      <small>{{ stateLabel }}</small>
    </div>
    <p class="hint">上传 10-30 秒参考音（wav/mp3/m4a），后续优先使用克隆音色。</p>
    <div class="actions">
      <button type="button" class="btn primary" :disabled="busy" @click="openPicker">
        {{ busy ? '处理中…' : '上传参考音' }}
      </button>
      <button type="button" class="btn ghost" :disabled="busy" @click="emit('refresh')">刷新状态</button>
    </div>
    <p v-if="profile?.speaker_id" class="meta">speaker: {{ profile.speaker_id }}</p>
    <p v-if="profile?.ref_audio_url" class="meta">参考音：{{ profile.ref_audio_url }}</p>
    <input
      ref="fileInput"
      type="file"
      accept=".wav,.mp3,.m4a,audio/wav,audio/mpeg,audio/mp4,audio/*"
      class="hidden"
      @change="onFileChange"
    />
  </div>
</template>

<style scoped>
.voice-clone-panel {
  border: 1px solid #21262d;
  border-radius: 12px;
  background: #0f151d;
  padding: 10px;
}
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  color: #a8dadc;
  font-size: 12px;
}
.hint {
  margin: 8px 0;
  font-size: 12px;
  color: #8b949e;
}
.actions {
  display: flex;
  gap: 8px;
}
.btn {
  padding: 6px 10px;
  border-radius: 8px;
  font-size: 12px;
  cursor: pointer;
}
.btn.primary {
  background: linear-gradient(135deg, #2d6a4f, #1d3557);
  color: #fff;
  border: none;
}
.btn.ghost {
  color: #8b949e;
  border: 1px solid #30363d;
  background: transparent;
}
.btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.meta {
  margin: 6px 0 0;
  font-size: 11px;
  color: #8b949e;
  word-break: break-all;
}
.hidden {
  display: none;
}
</style>
