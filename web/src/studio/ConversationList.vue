<script setup lang="ts">
import type { Conversation } from './api'

defineProps<{
  items: Conversation[]
  activeId: string | null
}>()

const emit = defineEmits<{
  select: [id: string]
  create: []
}>()

function statusIcon(status: string) {
  if (status === 'ready') return '●'
  if (status === 'failed') return '✕'
  if (status === 'queued' || status === 'running') return '◌'
  return '○'
}
</script>

<template>
  <aside class="list">
    <div class="head">
      <h2>会话</h2>
      <button type="button" class="new" @click="emit('create')">+ 新建</button>
    </div>
    <ul>
      <li
        v-for="c in items"
        :key="c.id"
        :class="{ active: c.id === activeId, wechat: c.channel === 'wechat' }"
        @click="emit('select', c.id)"
      >
        <span class="icon">{{ c.channel === 'wechat' ? '微' : '网' }}</span>
        <span class="meta-block">
          <span class="title">{{ c.title }}</span>
          <span class="meta">{{ statusIcon(c.avatar_status) }} {{ c.avatar_status }}</span>
        </span>
      </li>
    </ul>
  </aside>
</template>

<style scoped>
.list {
  border-right: 1px solid #21262d;
  background: #161b22;
  display: flex;
  flex-direction: column;
  min-width: 240px;
}
.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 12px;
  border-bottom: 1px solid #21262d;
}
.head h2 {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  color: #8b949e;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}
.new {
  border: none;
  background: #21262d;
  color: #a8dadc;
  border-radius: 6px;
  padding: 5px 10px;
  cursor: pointer;
  font-size: 12px;
}
.new:hover {
  background: #30363d;
}
ul {
  list-style: none;
  margin: 0;
  padding: 8px;
  overflow-y: auto;
  flex: 1;
}
li {
  display: flex;
  gap: 10px;
  align-items: center;
  padding: 10px;
  border-radius: 10px;
  cursor: pointer;
  margin-bottom: 4px;
}
li:hover {
  background: #21262d;
}
li.active {
  background: rgba(45, 106, 79, 0.25);
  border: 1px solid rgba(45, 106, 79, 0.45);
}
li.wechat .icon {
  background: #2ea04333;
  color: #3fb950;
}
.icon {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  background: #21262d;
  color: #8b949e;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 700;
  flex-shrink: 0;
}
.meta-block {
  min-width: 0;
}
.title {
  display: block;
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.meta {
  font-size: 11px;
  color: #8b949e;
}
</style>
