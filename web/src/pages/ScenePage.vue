<script setup lang="ts">
import { computed, ref } from 'vue'
import SceneViewer from '../components/SceneViewer.vue'
import { createSession, enrich, generate, getSession, pollJob } from '../api/client'

const EXAMPLES = [
  { label: '城市公园', text: '城市街角小公园：石板路、长椅、路灯，路边几棵樱花树' },
  { label: '森林', text: '森林小路，松树、灌木和石头，地面落叶' },
  { label: '海滩', text: '海边棕榈林和礁石，沙滩地面' },
  { label: '庭院', text: '中式庭院：亭台、矮墙、池水，几棵阔叶树' },
  { label: '樱花', text: '樱花小路，春风里花瓣飘落，偏日系清新' },
]

const ENRICH_EXAMPLES = [
  '路边再加几棵松树和石头',
  '湖边加一张长椅和路灯',
  '去掉路边的石头',
  '改成冬天雪景',
]

const prompt = ref(EXAMPLES[0].text)
const enrichPrompt = ref(ENRICH_EXAMPLES[0])
const sessionId = ref<string | null>(null)
const jobStatus = ref('')
const jobStage = ref('')
const jobError = ref('')
const logUrl = ref<string | null>(null)
const glbUrl = ref<string | null>(null)
const blendUrl = ref<string | null>(null)
const downloadGlbUrl = ref<string | null>(null)
const currentVersion = ref(0)
const versions = ref<Array<{ version: number; preview_url?: string; thumbnail_url?: string }>>([])
const sceneInventory = ref<Record<string, number>>({})
const busy = ref(false)
const viewerKey = ref(0)

const canEnrich = computed(() => !!sessionId.value && currentVersion.value >= 1)

const inventoryText = computed(() => {
  const parts = Object.entries(sceneInventory.value)
    .filter(([, n]) => n > 0)
    .map(([k, n]) => `${k}×${n}`)
  return parts.length ? parts.join('、') : '（尚无物体统计）'
})

function previewUrl(url: string | null, version?: number) {
  if (!url) return null
  const v = version ?? currentVersion.value
  const sep = url.includes('?') ? '&' : '?'
  return `${url}${sep}v=${v}&t=${Date.now()}`
}

function thumbUrl(url: string | undefined, version: number) {
  if (!url) return null
  return previewUrl(url, version)
}

async function ensureSession() {
  if (!sessionId.value) {
    const s = await createSession()
    sessionId.value = s.session_id
  }
}

async function refreshSession() {
  if (!sessionId.value) return
  const detail = await getSession(sessionId.value)
  currentVersion.value = detail.current_version
  versions.value = detail.versions
  sceneInventory.value = detail.scene_summary?.inventory ?? {}
  const latest = detail.versions.find((v) => v.version === detail.current_version)
  if (latest?.preview_url) {
    glbUrl.value = previewUrl(latest.preview_url, detail.current_version)
    viewerKey.value += 1
  }
  if (latest?.blend_url) blendUrl.value = latest.blend_url
  if (latest?.glb_url) downloadGlbUrl.value = latest.glb_url
}

async function waitJob(jobId: string) {
  jobError.value = ''
  logUrl.value = null
  for (let i = 0; i < 120; i++) {
    const job = await pollJob(jobId)
    const st = String(job.status)
    jobStatus.value = st
    if (st === 'queued') jobStage.value = '排队中…'
    else if (st === 'running') jobStage.value = 'Blender 建模与导出…'
    else if (st === 'done') jobStage.value = '完成'

    if (job.status === 'done') {
      const ver = (job.version as number) || currentVersion.value + 1
      const raw = (job.preview_url as string) || (job.glb_url as string) || null
      glbUrl.value = previewUrl(raw, ver)
      viewerKey.value += 1
      downloadGlbUrl.value = (job.glb_url as string) || raw
      blendUrl.value = (job.blend_url as string) || null
      if (typeof job.version === 'number') currentVersion.value = job.version as number
      const sum = job.scene_summary as { inventory?: Record<string, number> } | undefined
      if (sum?.inventory) sceneInventory.value = sum.inventory
      await refreshSession()
      return
    }
    if (job.status === 'failed') {
      jobError.value = String(job.error || '任务失败')
      logUrl.value = (job.log_url as string) || null
      throw new Error(jobError.value)
    }
    await new Promise((r) => setTimeout(r, 1500))
  }
  throw new Error('轮询超时')
}

async function onGenerate() {
  busy.value = true
  jobStatus.value = 'queued'
  jobStage.value = '生成 Scene DSL…'
  glbUrl.value = null
  try {
    await ensureSession()
    const { job_id } = await generate(sessionId.value!, prompt.value)
    jobStage.value = '排队 / Blender 执行…'
    await waitJob(job_id)
  } catch (e) {
    jobStatus.value = e instanceof Error ? e.message : '错误'
  } finally {
    busy.value = false
  }
}

async function onEnrich() {
  if (!sessionId.value) return
  busy.value = true
  jobStatus.value = 'queued'
  jobStage.value = '分析增量需求…'
  try {
    const { job_id } = await enrich(sessionId.value, enrichPrompt.value)
    jobStage.value = '在上一版场景上追加…'
    await waitJob(job_id)
  } catch (e) {
    jobStatus.value = e instanceof Error ? e.message : '错误'
  } finally {
    busy.value = false
  }
}

async function loadVersion(v: number) {
  if (!sessionId.value) return
  const detail = await getSession(sessionId.value)
  const ver = detail.versions.find((x) => x.version === v)
  if (ver?.preview_url) {
    glbUrl.value = previewUrl(ver.preview_url, v)
    viewerKey.value += 1
    currentVersion.value = v
  }
}

function useExample(text: string) {
  prompt.value = text
}
</script>

<template>
  <div class="layout">
    <header>
      <h1>AI 场景 3D</h1>
      <a href="/studio" class="studio-link">Avatar Studio →</a>
      <p class="sub">公园、森林、街道、海滩、庭院或花卉 — 支持增量丰富（enrich）</p>
    </header>

    <aside class="panel">
      <label>场景描述</label>
      <div class="chips">
        <button
          v-for="ex in EXAMPLES"
          :key="ex.label"
          type="button"
          class="chip"
          @click="useExample(ex.text)"
        >
          {{ ex.label }}
        </button>
      </div>
      <textarea v-model="prompt" rows="4" />

      <button :disabled="busy" type="button" @click="onGenerate">
        {{ busy ? '生成中…' : '生成场景' }}
      </button>

      <label>增量丰富（基于当前版本 scene.blend）</label>
      <div class="chips">
        <button
          v-for="(t, i) in ENRICH_EXAMPLES"
          :key="i"
          type="button"
          class="chip"
          @click="enrichPrompt = t"
        >
          {{ t.slice(0, 8) }}…
        </button>
      </div>
      <textarea v-model="enrichPrompt" rows="2" />
      <button :disabled="busy || !canEnrich" type="button" class="secondary" @click="onEnrich">
        丰富场景
      </button>

      <div v-if="versions.length >= 1" class="versions">
        <span>版本：</span>
        <button
          v-for="v in versions"
          :key="v.version"
          type="button"
          class="ver-btn"
          :class="{ active: v.version === currentVersion }"
          :title="`v${v.version}`"
          @click="loadVersion(v.version)"
        >
          <img
            v-if="v.thumbnail_url"
            :src="thumbUrl(v.thumbnail_url, v.version)!"
            alt=""
            class="ver-thumb"
          />
          <span v-else>v{{ v.version }}</span>
        </button>
      </div>

      <div class="downloads" v-if="glbUrl || blendUrl">
        <a v-if="downloadGlbUrl" :href="downloadGlbUrl" download>下载 scene.glb</a>
        <a v-if="blendUrl" :href="blendUrl" download>下载 scene.blend</a>
      </div>

      <div class="meta">
        <div v-if="sessionId">会话: {{ sessionId.slice(0, 8) }}…</div>
        <div v-if="jobStage">{{ jobStage }}</div>
        <div v-if="jobStatus && !jobStage">状态: {{ jobStatus }}</div>
        <div v-if="currentVersion">当前: v{{ currentVersion }}</div>
        <div v-if="Object.keys(sceneInventory).length" class="inv">
          场景物体: {{ inventoryText }}
        </div>
        <div v-if="jobError" class="err">{{ jobError }}</div>
        <a v-if="logUrl" :href="logUrl" target="_blank" rel="noopener">查看 job.log</a>
      </div>
    </aside>

    <main>
      <SceneViewer :key="viewerKey" :glb-url="glbUrl" />
      <p v-if="!glbUrl" class="hint">生成完成后将在此加载 preview.glb</p>
    </main>
  </div>
</template>

<style scoped>
.layout {
  display: grid;
  grid-template-columns: 340px 1fr;
  gap: 24px;
  max-width: 1280px;
  margin: 0 auto;
  padding: 24px;
}
header {
  grid-column: 1 / -1;
}
.studio-link {
  float: right;
  font-size: 13px;
  color: #1d3557;
  text-decoration: none;
  margin-top: 4px;
}
.sub {
  color: #555;
  margin: 0;
}
.panel {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.chip {
  padding: 4px 8px;
  font-size: 11px;
  background: #e9ecef;
  color: #333;
  border: 1px solid #dee2e6;
  border-radius: 4px;
  cursor: pointer;
}
.chip:hover {
  background: #dee2e6;
}
textarea {
  width: 100%;
  padding: 8px;
  border-radius: 6px;
  border: 1px solid #ccc;
  font: inherit;
  box-sizing: border-box;
}
button {
  padding: 10px;
  border: none;
  border-radius: 6px;
  background: #2d6a4f;
  color: #fff;
  cursor: pointer;
  font-weight: 600;
}
button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
button.secondary {
  background: #457b9d;
}
.versions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
  font-size: 13px;
}
.ver-btn {
  padding: 2px;
  min-width: 44px;
  height: 44px;
  font-size: 11px;
  background: #6c757d;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.ver-btn.active {
  outline: 2px solid #2d6a4f;
  background: #2d6a4f;
}
.ver-thumb {
  width: 40px;
  height: 40px;
  object-fit: cover;
  border-radius: 4px;
}
.downloads {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
}
.downloads a {
  color: #1d3557;
}
.meta {
  font-size: 12px;
  color: #666;
  margin-top: 12px;
  line-height: 1.5;
}
.inv {
  color: #495057;
}
.err {
  color: #c1121f;
  word-break: break-word;
}
.hint {
  text-align: center;
  color: #888;
  font-size: 13px;
}
@media (max-width: 768px) {
  .layout {
    grid-template-columns: 1fr;
  }
}
</style>
