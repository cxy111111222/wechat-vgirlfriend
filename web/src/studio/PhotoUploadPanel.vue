<script setup lang="ts">
import { ref } from 'vue'

const emit = defineEmits<{
  close: []
  upload: [file: File]
}>()

const dragOver = ref(false)
const error = ref('')

function onFile(ev: Event) {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) validateAndEmit(file)
  input.value = ''
}

function onDrop(ev: DragEvent) {
  dragOver.value = false
  const file = ev.dataTransfer?.files?.[0]
  if (file) validateAndEmit(file)
}

function validateAndEmit(file: File) {
  error.value = ''
  if (!file.type.startsWith('image/')) {
    error.value = '请上传图片文件（JPG/PNG）'
    return
  }
  if (file.size < 8000) {
    error.value = '图片太小，请使用更清晰的照片'
    return
  }
  emit('upload', file)
}
</script>

<template>
  <div class="backdrop" @click.self="emit('close')">
    <div class="modal">
      <header>
        <h2>上传正面照</h2>
        <button type="button" class="close" @click="emit('close')">×</button>
      </header>
      <ul class="tips">
        <li>正面、光线均匀，无墨镜口罩</li>
        <li>脸占画面约一半，建议 ≥ 512px</li>
        <li>使用 MediaPipe 人脸网格 + Blender 生成 3D 头（约 1～2 分钟）</li>
      </ul>
      <div
        class="drop"
        :class="{ over: dragOver }"
        @dragover.prevent="dragOver = true"
        @dragleave="dragOver = false"
        @drop.prevent="onDrop"
      >
        <p>拖拽照片到此处，或</p>
        <label class="pick">
          选择文件
          <input type="file" accept="image/*" hidden @change="onFile" />
        </label>
      </div>
      <p v-if="error" class="err">{{ error }}</p>
    </div>
  </div>
</template>

<style scoped>
.backdrop {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.65);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 100;
}
.modal {
  width: min(440px, 92vw);
  background: #161b22;
  border: 1px solid #30363d;
  border-radius: 14px;
  padding: 20px;
  box-shadow: 0 16px 48px rgba(0, 0, 0, 0.5);
}
header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
header h2 {
  margin: 0;
  font-size: 16px;
}
.close {
  border: none;
  background: transparent;
  color: #8b949e;
  font-size: 22px;
  cursor: pointer;
  line-height: 1;
}
.tips {
  margin: 14px 0;
  padding-left: 18px;
  font-size: 12px;
  color: #8b949e;
  line-height: 1.6;
}
.drop {
  border: 2px dashed #30363d;
  border-radius: 12px;
  padding: 28px;
  text-align: center;
  transition: border-color 0.15s, background 0.15s;
}
.drop.over {
  border-color: #a8dadc;
  background: rgba(168, 218, 220, 0.06);
}
.drop p {
  margin: 0 0 10px;
  font-size: 13px;
  color: #8b949e;
}
.pick {
  display: inline-block;
  padding: 8px 16px;
  background: #2d6a4f;
  color: #fff;
  border-radius: 8px;
  font-size: 13px;
  cursor: pointer;
}
.err {
  margin: 10px 0 0;
  font-size: 12px;
  color: #f85149;
}
</style>
