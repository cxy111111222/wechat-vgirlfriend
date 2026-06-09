<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'

const props = defineProps<{
  glbUrl: string | null
  voicePlayEnabled?: boolean
}>()

const emit = defineEmits<{
  performanceEnd: []
}>()

const container = ref<HTMLDivElement | null>(null)
const status = ref('idle')

let renderer: THREE.WebGLRenderer | null = null
let scene: THREE.Scene | null = null
let camera: THREE.PerspectiveCamera | null = null
let controls: OrbitControls | null = null
let mixer: THREE.AnimationMixer | null = null
let root: THREE.Object3D | null = null
let jawMorph: { mesh: THREE.Mesh; index: number } | null = null
let blinkMorph: { mesh: THREE.Mesh; index: number } | null = null
let clock = new THREE.Clock()
let animId = 0
let talkUntil = 0
let gestureQueue: Array<{ clip: string; duration_ms: number | null }> = []
let gestureTimer = 0
let audioEl: HTMLAudioElement | null = null
let nextBlink = 0
let resizeObserver: ResizeObserver | null = null

function findHeadObject(rootObj: THREE.Object3D): THREE.Object3D {
  const skip = /^(HeadBack|Neck|Eye_|AvatarRoot)/i
  let exact: THREE.Object3D | null = null
  let named: THREE.Object3D | null = null
  let largest: THREE.Object3D | null = null
  let largestVol = 0

  rootObj.traverse((child) => {
    if (!(child instanceof THREE.Mesh)) return
    if (skip.test(child.name)) return
    if (child.name === 'Head') exact = child
    if (/^Head$/i.test(child.name)) named = child
    const box = new THREE.Box3().setFromObject(child)
    const size = box.getSize(new THREE.Vector3())
    const vol = size.x * size.y * size.z
    if (vol > largestVol) {
      largestVol = vol
      largest = child
    }
  })

  return exact ?? named ?? largest ?? rootObj
}

function dispose() {
  cancelAnimationFrame(animId)
  audioEl?.pause()
  audioEl = null
  mixer = null
  root = null
  jawMorph = null
  blinkMorph = null
  controls?.dispose()
  controls = null
  resizeObserver?.disconnect()
  resizeObserver = null
  renderer?.dispose()
  renderer = null
  scene = null
  camera = null
}

function findMorphs(obj: THREE.Object3D) {
  obj.traverse((child) => {
    if (!(child instanceof THREE.Mesh) || !child.morphTargetDictionary) return
    if (child.morphTargetDictionary.jaw_open != null) {
      jawMorph = { mesh: child, index: child.morphTargetDictionary.jaw_open }
    }
    if (child.morphTargetDictionary.blink != null) {
      blinkMorph = { mesh: child, index: child.morphTargetDictionary.blink }
    }
  })
}

function frameCamera(target: THREE.Object3D): THREE.Vector3 {
  const focus = new THREE.Vector3()
  if (!camera || !container.value) return focus

  target.updateWorldMatrix(true, true)
  const head = findHeadObject(target)
  head.updateWorldMatrix(true, true)

  const box = new THREE.Box3().setFromObject(head)
  if (box.isEmpty()) return focus

  const center = box.getCenter(new THREE.Vector3())
  const size = box.getSize(new THREE.Vector3())
  focus.copy(center)
  focus.y += size.y * 0.06

  const aspect = container.value.clientWidth / Math.max(container.value.clientHeight, 1)
  camera.aspect = aspect
  const fovRad = (camera.fov * Math.PI) / 180
  const halfTan = Math.tan(fovRad / 2)
  const pad = 1.32
  const dist =
    Math.max((size.y * 0.5) / halfTan, (size.x * 0.5) / (halfTan * aspect), 0.12) * pad

  camera.position.set(focus.x, focus.y + size.y * 0.02, focus.z + dist)
  camera.lookAt(focus)
  camera.near = Math.max(dist / 200, 0.001)
  camera.far = dist * 30
  camera.updateProjectionMatrix()

  if (controls) {
    controls.target.copy(focus)
    controls.minDistance = dist * 0.55
    controls.maxDistance = dist * 2.5
    controls.update()
  }
  return focus
}

function enhanceMeshRendering(obj: THREE.Object3D) {
  obj.traverse((child) => {
    if (!(child instanceof THREE.Mesh)) return
    child.geometry?.computeVertexNormals()
    const materials = Array.isArray(child.material) ? child.material : [child.material]
    for (const mat of materials) {
      if (!(mat instanceof THREE.MeshStandardMaterial)) continue
      mat.flatShading = false
      mat.side = /^(Head|Neck)$/i.test((child as THREE.Mesh).name)
        ? THREE.FrontSide
        : mat.side
      mat.roughness = Math.min(mat.roughness, 0.42)
      mat.metalness = 0.02
      mat.envMapIntensity = 1.1
    }
  })
}

async function loadGlb(url: string) {
  if (!container.value) return
  dispose()
  status.value = 'loading'

  const w = container.value.clientWidth
  const h = container.value.clientHeight || 480

  scene = new THREE.Scene()
  scene.background = new THREE.Color(0x0f1419)

  camera = new THREE.PerspectiveCamera(32, w / h, 0.001, 50)

  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setSize(w, h)
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.05
  container.value.innerHTML = ''
  container.value.appendChild(renderer.domElement)

  controls = new OrbitControls(camera, renderer.domElement)
  controls.enableDamping = true
  controls.dampingFactor = 0.08
  controls.enablePan = false

  resizeObserver = new ResizeObserver(() => {
    if (!container.value || !renderer || !camera) return
    const nw = container.value.clientWidth
    const nh = container.value.clientHeight || 480
    renderer.setSize(nw, nh)
    if (root) frameCamera(root)
  })
  resizeObserver.observe(container.value)

  const pmrem = new THREE.PMREMGenerator(renderer)
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture
  pmrem.dispose()

  scene.add(new THREE.HemisphereLight(0xe8f0ff, 0x2a3544, 0.62))
  const key = new THREE.DirectionalLight(0xfff5eb, 1.55)
  key.position.set(0.35, 1.15, 1.6)
  scene.add(key)
  const fill = new THREE.DirectionalLight(0xaaccff, 0.42)
  fill.position.set(-1.1, 0.15, 0.9)
  scene.add(fill)
  const rim = new THREE.DirectionalLight(0xffd6b0, 0.38)
  rim.position.set(0.1, 0.35, -1.8)
  scene.add(rim)

  const loader = new GLTFLoader()
  try {
    const gltf = await loader.loadAsync(url)
    root = gltf.scene
    enhanceMeshRendering(root)
    scene.add(root)
    findMorphs(root)
    frameCamera(root)

    if (gltf.animations.length) {
      mixer = new THREE.AnimationMixer(root)
      const idle = gltf.animations.find((a) => /idle/i.test(a.name)) || gltf.animations[0]
      mixer.clipAction(idle).play()
    }
    status.value = 'idle'
    nextBlink = performance.now() + 2500 + Math.random() * 2000
  } catch {
    status.value = 'error'
  }

  const tick = () => {
    animId = requestAnimationFrame(tick)
    const dt = clock.getDelta()
    const now = performance.now()
    controls?.update()
    mixer?.update(dt)

    if (root && gestureQueue.length && now >= gestureTimer) {
      const g = gestureQueue.shift()!
      playGesture(g.clip, g.duration_ms)
      gestureTimer = now + (g.duration_ms ?? 800)
    }

    if (blinkMorph && now >= nextBlink && now >= talkUntil) {
      const infl = blinkMorph.mesh.morphTargetInfluences!
      const idx = blinkMorph.index
      const phase = (now - nextBlink) / 180
      if (phase < 1) {
        infl[idx] = Math.sin(phase * Math.PI)
      } else {
        infl[idx] = 0
        nextBlink = now + 2800 + Math.random() * 2400
      }
    }

    if (jawMorph && now < talkUntil) {
      const t = (now % 160) / 160
      jawMorph.mesh.morphTargetInfluences![jawMorph.index] =
        0.12 + Math.sin(t * Math.PI * 10) * 0.18
    } else if (jawMorph) {
      jawMorph.mesh.morphTargetInfluences![jawMorph.index] = THREE.MathUtils.lerp(
        jawMorph.mesh.morphTargetInfluences![jawMorph.index] || 0,
        0,
        0.18,
      )
    }

    if (renderer && scene && camera) renderer.render(scene, camera)
  }
  tick()
}

function playGesture(clip: string, durationMs: number | null) {
  if (!root) return
  status.value = clip
  const baseRotX = root.rotation.x
  const baseRotZ = root.rotation.z

  if (clip === 'nod') {
    animateRotX(baseRotX + 0.18, durationMs ?? 600, () => {
      root!.rotation.x = baseRotX
    })
  } else if (clip === 'shake_head') {
    animateRotZ(baseRotZ + 0.12, durationMs ?? 700, () => {
      root!.rotation.z = baseRotZ
    })
  } else if (clip === 'think') {
    animateRotZ(baseRotZ - 0.1, durationMs ?? 900, () => {
      root!.rotation.z = baseRotZ
    })
  } else if (clip === 'talk') {
    talkUntil = performance.now() + (durationMs ?? 4000)
    status.value = 'talk'
  }
}

function animateRotX(target: number, ms: number, done: () => void) {
  if (!root) return
  const start = root.rotation.x
  const t0 = performance.now()
  const step = () => {
    const p = Math.min(1, (performance.now() - t0) / ms)
    root!.rotation.x = THREE.MathUtils.lerp(start, target, p < 0.5 ? p * 2 : (1 - p) * 2)
    if (p < 1) requestAnimationFrame(step)
    else done()
  }
  step()
}

function animateRotZ(target: number, ms: number, done: () => void) {
  if (!root) return
  const start = root.rotation.z
  const t0 = performance.now()
  const step = () => {
    const p = Math.min(1, (performance.now() - t0) / ms)
    root!.rotation.z = THREE.MathUtils.lerp(start, target, Math.sin(p * Math.PI))
    if (p < 1) requestAnimationFrame(step)
    else done()
  }
  step()
}

function playPerformance(payload: Record<string, unknown>) {
  const perf = (payload.performance as Record<string, unknown>) || payload
  const gestures = (perf.gestures as Array<{ clip: string; duration_ms?: number | null }>) || []
  gestureQueue = gestures.map((g) => ({ clip: g.clip, duration_ms: g.duration_ms ?? null }))
  gestureTimer = performance.now()

  const audio = payload.audio as { url?: string } | undefined
  if (audio?.url && props.voicePlayEnabled !== false) {
    audioEl?.pause()
    const base = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'
    const src = audio.url.startsWith('http') ? audio.url : `${base}${audio.url}`
    audioEl = new Audio(src)
    audioEl.addEventListener('loadedmetadata', () => {
      talkUntil = performance.now() + (audioEl?.duration ?? 4) * 1000 + 300
    })
    audioEl.play().catch(() => {
      talkUntil = performance.now() + 4500
    })
  }
}

function endPerformance() {
  gestureQueue = []
  talkUntil = 0
  status.value = 'idle'
  emit('performanceEnd')
}

defineExpose({ playPerformance, endPerformance })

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
  <div class="avatar-viewer">
    <div ref="container" class="canvas" />
    <div class="overlay">
      <span class="hint">拖拽旋转 · 滚轮缩放</span>
      <span class="badge">{{ status }}</span>
    </div>
  </div>
</template>

<style scoped>
.avatar-viewer {
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 420px;
  border-radius: 16px;
  overflow: hidden;
  background: radial-gradient(ellipse at 50% 30%, #1e2a38 0%, #0a0e12 70%);
  box-shadow: inset 0 0 80px rgba(0, 0, 0, 0.45);
}
.canvas {
  width: 100%;
  height: 100%;
  min-height: 420px;
  cursor: grab;
}
.canvas:active {
  cursor: grabbing;
}
.overlay {
  position: absolute;
  inset: 0;
  pointer-events: none;
}
.hint {
  position: absolute;
  bottom: 14px;
  left: 50%;
  transform: translateX(-50%);
  font-size: 11px;
  color: #8b949e;
  background: rgba(15, 20, 25, 0.65);
  padding: 4px 12px;
  border-radius: 999px;
  border: 1px solid rgba(48, 54, 61, 0.8);
}
.badge {
  position: absolute;
  top: 14px;
  right: 14px;
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.08em;
  padding: 5px 10px;
  border-radius: 999px;
  background: rgba(15, 20, 25, 0.72);
  border: 1px solid rgba(168, 218, 220, 0.25);
  color: #a8dadc;
  text-transform: uppercase;
}
</style>
