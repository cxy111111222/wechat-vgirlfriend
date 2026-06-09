<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'

const props = defineProps<{
  glbUrl: string | null
}>()

const container = ref<HTMLDivElement | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)
const playing = ref(true)

let renderer: THREE.WebGLRenderer | null = null
let scene: THREE.Scene | null = null
let camera: THREE.PerspectiveCamera | null = null
let controls: OrbitControls | null = null
let mixer: THREE.AnimationMixer | null = null
let clock = new THREE.Clock()
let animId = 0

function dispose() {
  cancelAnimationFrame(animId)
  mixer = null
  controls?.dispose()
  renderer?.dispose()
  renderer = null
  scene = null
  camera = null
  controls = null
}

async function loadGlb(url: string) {
  if (!container.value) return
  dispose()
  loading.value = true
  error.value = null

  const w = container.value.clientWidth
  const h = container.value.clientHeight || 480

  scene = new THREE.Scene()
  scene.background = new THREE.Color(0x111a24)

  camera = new THREE.PerspectiveCamera(50, w / h, 0.1, 500)
  camera.position.set(4, 3, 6)

  renderer = new THREE.WebGLRenderer({ antialias: true })
  renderer.setSize(w, h)
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.15
  container.value.innerHTML = ''
  container.value.appendChild(renderer.domElement)

  const pmrem = new THREE.PMREMGenerator(renderer)
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture
  pmrem.dispose()

  controls = new OrbitControls(camera, renderer.domElement)
  controls.enableDamping = true

  scene.add(new THREE.HemisphereLight(0xddeeff, 0x445533, 0.55))
  const sun = new THREE.DirectionalLight(0xffffff, 1.35)
  sun.position.set(8, 14, 6)
  scene.add(sun)
  scene.add(new THREE.AmbientLight(0xffffff, 0.25))

  const loader = new GLTFLoader()
  try {
    const gltf = await loader.loadAsync(url)
    scene.add(gltf.scene)

    if (gltf.animations.length) {
      mixer = new THREE.AnimationMixer(gltf.scene)
      gltf.animations.forEach((clip) => mixer!.clipAction(clip).play())
    }

    const box = new THREE.Box3().setFromObject(gltf.scene)
    const center = box.getCenter(new THREE.Vector3())
    const size = box.getSize(new THREE.Vector3()).length()
    controls.target.copy(center)
    camera.position.copy(center).add(new THREE.Vector3(size * 0.6, size * 0.4, size * 0.8))
    controls.update()
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'GLB 加载失败'
  } finally {
    loading.value = false
  }

  const tick = () => {
    animId = requestAnimationFrame(tick)
    const dt = clock.getDelta()
    if (playing.value && mixer) mixer.update(dt)
    controls?.update()
    if (renderer && scene && camera) renderer.render(scene, camera)
  }
  tick()
}

function togglePlay() {
  playing.value = !playing.value
}

watch(
  () => props.glbUrl,
  (url) => {
    if (url) loadGlb(url)
  },
  { immediate: true },
)

onMounted(() => {
  if (props.glbUrl) loadGlb(props.glbUrl)
})

onBeforeUnmount(dispose)
</script>

<template>
  <div class="viewer">
    <div ref="container" class="canvas-wrap" />
    <div v-if="!glbUrl && !loading && !error" class="overlay empty">
      <div class="empty-card">
        <p class="empty-title">暂无场景预览</p>
        <p class="empty-text">点击上方“生成场景”后，这里会展示 3D 场景。</p>
      </div>
    </div>
    <div v-if="loading" class="overlay">加载中…</div>
    <div v-if="error" class="overlay error">{{ error }}</div>
    <button v-if="glbUrl" class="play-btn" type="button" @click="togglePlay">
      {{ playing ? '暂停动画' : '播放动画' }}
    </button>
  </div>
</template>

<style scoped>
.viewer {
  position: relative;
  border-radius: 8px;
  overflow: hidden;
  background: radial-gradient(circle at 50% 22%, #1b2a3b 0%, #0b121a 72%);
  min-height: 240px;
  border: 1px solid rgba(168, 218, 220, 0.14);
}
.canvas-wrap {
  width: 100%;
  min-height: 240px;
}
.overlay {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(10, 16, 24, 0.62);
  font-size: 14px;
  color: #d0d7de;
}
.overlay.error {
  color: #ff7b72;
}
.overlay.empty {
  background: rgba(8, 14, 22, 0.58);
}
.empty-card {
  text-align: center;
  padding: 14px 16px;
  border-radius: 12px;
  background: rgba(13, 17, 23, 0.62);
  border: 1px solid rgba(48, 54, 61, 0.9);
}
.empty-title {
  margin: 0 0 6px;
  font-size: 13px;
  color: #a8dadc;
}
.empty-text {
  margin: 0;
  font-size: 12px;
  color: #8b949e;
}
.play-btn {
  position: absolute;
  bottom: 12px;
  right: 12px;
  padding: 6px 12px;
  border: 1px solid rgba(168, 218, 220, 0.3);
  border-radius: 6px;
  background: rgba(13, 17, 23, 0.75);
  color: #a8dadc;
  cursor: pointer;
}
</style>
