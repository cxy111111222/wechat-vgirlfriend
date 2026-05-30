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

interface VisemeTarget {
  mesh: THREE.Mesh
  index: number
  visemeNames: Set<string>
}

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
let visemeTargets: VisemeTarget[] = []
let clock = new THREE.Clock()
let animId = 0
let talkUntil = 0
let gestureQueue: Array<{ clip: string; duration_ms: number | null }> = []
let gestureTimer = 0
let audioEl: HTMLAudioElement | null = null
let audioCtx: AudioContext | null = null
let analyser: AnalyserNode | null = null
let audioSource: MediaElementAudioSourceNode | null = null
let nextBlink = 0
let resizeObserver: ResizeObserver | null = null
let homeCameraPos: THREE.Vector3 | null = null
let homeTarget: THREE.Vector3 | null = null

const VISEME_NAMES = [
  'sil', 'PP', 'FF', 'TH', 'DD', 'kk', 'CH', 'SS', 'nn', 'RR',
  'aa', 'E', 'I', 'O', 'U', 'AU', 'OI', 'ER', 'a', 'i', 'u', 'OH'
]

const VISEME_TO_AU: Record<string, number[]> = {
  'sil': [],
  'PP': [25, 26],
  'FF': [22, 23],
  'TH': [19],
  'DD': [24, 26],
  'kk': [26],
  'CH': [26],
  'SS': [20],
  'nn': [26],
  'RR': [25, 26],
  'aa': [26, 27],
  'E': [20, 25],
  'I': [20, 25],
  'O': [26, 27],
  'U': [22, 26],
  'AU': [26, 27],
  'OI': [25, 26],
  'ER': [20, 25],
  'a': [26, 27],
  'i': [20, 25],
  'u': [22, 26],
  'OH': [26, 27],
}

function findHeadObject(rootObj: THREE.Object3D): THREE.Object3D {
  const skip = /^(HeadBack|Neck|Eye_|AvatarRoot|Jaw|Root|Sphere|HeadTemplate|AvatarArmature)$/i
  let exact: THREE.Object3D | null = null
  let named: THREE.Object3D | null = null
  let largest: THREE.Object3D | null = null
  let largestVol = 0

  rootObj.traverse((child) => {
    if (!(child instanceof THREE.Mesh)) return
    if (skip.test(child.name)) return
    if (child.name === 'AvatarHead' || child.name === 'Head') exact = child
    if (/^(AvatarHead|Head)$/i.test(child.name)) named = child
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
  if (audioSource) {
    try {
      audioSource.disconnect()
    } catch {
      /* ignore */
    }
  }
  audioSource = null
  analyser = null
  if (audioCtx) {
    audioCtx.close().catch(() => {})
    audioCtx = null
  }
  mixer = null
  root = null
  jawMorph = null
  blinkMorph = null
  visemeTargets = []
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
  jawMorph = null
  blinkMorph = null
  visemeTargets = []

  const knownVisemes: Record<string, string[]> = {
    jaw_open: ['aa', 'O', 'AU', 'a', 'E', 'I', 'OH'],
    mouth_open: ['aa', 'O', 'AU', 'a', 'E', 'I', 'OH'],
    mouth_smile: ['I', 'E'],
    mouth_frown: ['U', 'PP'],
    jaw_right: ['ER', 'RR'],
    jaw_left: ['ER', 'RR'],
    mouth_smirk_left: ['I', 'E'],
    mouth_smirk_right: ['I', 'E'],
    mouth_pout: ['U', 'PP'],
    mouth_lower_left: ['U', 'O'],
    mouth_lower_right: ['U', 'O'],
    mouth_upper_up: ['I', 'E'],
    mouth_stretch: ['SS', 'CH'],
    mouth_dimple_left: ['I', 'E'],
    mouth_dimple_right: ['I', 'E'],
  }

  const seen = new Map<string, VisemeTarget>()

  obj.traverse((child) => {
    if (!(child instanceof THREE.Mesh) || !child.morphTargetDictionary) return

    const dict = child.morphTargetDictionary
    const allMorphNames = Object.keys(dict).filter((k) =>
      /jaw|mouth|lip|smile|frown|pout|smirk|cheek|tongue|blink|eye|brow|viseme|stretch|dimple|open/i.test(k),
    )

    if (allMorphNames.length > 0) {
      console.log(
        `[MorphDebug] Mesh "${child.name}" has ${Object.keys(dict).length} morphs. Facial-related:`,
        allMorphNames,
      )
    }

    for (const [morphName, visemeList] of Object.entries(knownVisemes)) {
      if (child.morphTargetDictionary[morphName] != null) {
        const index = child.morphTargetDictionary[morphName]
        const key = `${child.uuid}:${index}`
        if (seen.has(key)) {
          for (const v of visemeList) seen.get(key)!.visemeNames.add(v)
        } else {
          const vt: VisemeTarget = {
            mesh: child,
            index,
            visemeNames: new Set(visemeList),
          }
          seen.set(key, vt)
          visemeTargets.push(vt)
        }
        console.log(`[Viseme] Found morph '${morphName}' -> visemes: ${visemeList.join(', ')}`)
      }
    }

    if (child.morphTargetDictionary.jaw_open != null) {
      jawMorph = { mesh: child, index: child.morphTargetDictionary.jaw_open }
    }
    if (child.morphTargetDictionary.blink != null) {
      blinkMorph = { mesh: child, index: child.morphTargetDictionary.blink }
    }
  })

  if (visemeTargets.length > 0) {
    console.log(`[Viseme] Total unique viseme targets found: ${visemeTargets.length}`)
  }
}

const AXIS_X = new THREE.Vector3(1, 0, 0)
const AXIS_Y = new THREE.Vector3(0, 1, 0)
const AXIS_Z = new THREE.Vector3(0, 0, 1)
const CANDIDATE_UP = [AXIS_X, AXIS_Y, AXIS_Z]

type PortraitFrame = {
  viewDir: THREE.Vector3
  headUp: THREE.Vector3
  focus: THREE.Vector3
  faceW: number
  faceH: number
}

function collectPortraitSamples(rootObj: THREE.Object3D) {
  const positions: THREE.Vector3[] = []
  const normals: THREE.Vector3[] = []
  rootObj.traverse((child) => {
    if (!(child instanceof THREE.Mesh)) return
    if (/^(Hair|Eye_|HeadBack|Neck|Jaw|Root|HeadTemplate|AvatarArmature)$/i.test(child.name)) return
    if (/^(Jaw|Neck|Root|HeadTemplate|HeadBack|Cube|BakeO)$/i.test(child.name)) return
    const geo = child.geometry
    const posAttr = geo.attributes.position
    const nrmAttr = geo.attributes.normal
    if (!posAttr) return
    child.updateWorldMatrix(true, false)
    const mw = child.matrixWorld
    const nm = new THREE.Matrix3().getNormalMatrix(mw)
    for (let i = 0; i < posAttr.count; i++) {
      positions.push(new THREE.Vector3().fromBufferAttribute(posAttr, i).applyMatrix4(mw))
      if (nrmAttr) {
        normals.push(new THREE.Vector3().fromBufferAttribute(nrmAttr, i).applyMatrix3(nm).normalize())
      }
    }
  })
  return { positions, normals }
}

function portraitBounds(rootObj: THREE.Object3D) {
  const { positions } = collectPortraitSamples(rootObj)
  if (positions.length === 0) {
    return new THREE.Box3().setFromObject(rootObj)
  }
  return new THREE.Box3().setFromPoints(positions)
}

/** From mesh center toward the face (side with more surface vertices). */
function detectFaceForward(positions: THREE.Vector3[], center: THREE.Vector3): THREE.Vector3 {
  let best = new THREE.Vector3(0, -1, 0)
  let bestScore = -1
  for (const ax of CANDIDATE_UP) {
    let neg = 0
    let pos = 0
    for (const p of positions) {
      const d = p.clone().sub(center).dot(ax)
      if (d < -0.008) neg++
      else if (d > 0.008) pos++
    }
    const majority = Math.max(neg, pos)
    const asym = Math.abs(neg - pos) / (neg + pos + 1)
    const score = majority * (0.65 + asym * 0.35)
    if (score > bestScore) {
      bestScore = score
      best = ax.clone().multiplyScalar(neg > pos ? -1 : 1)
    }
  }
  return best.normalize()
}

/** Detect view / up / focus from mesh (works even when export is not studio-aligned). */
function analyzePortrait(rootObj: THREE.Object3D): PortraitFrame | null {
  const box = portraitBounds(rootObj)
  if (box.isEmpty()) return null

  const { positions, normals } = collectPortraitSamples(rootObj)
  if (positions.length < 24 || normals.length < 24) return null

  const center = box.getCenter(new THREE.Vector3())
  // faceForward: center → face; camera sits on that side (not on the back of the head).
  const faceForward = detectFaceForward(positions, center)
  const viewDir = faceForward.clone()

  let headUp = AXIS_Z.clone()
  let bestSpread = -1
  for (const ax of CANDIDATE_UP) {
    if (Math.abs(ax.dot(viewDir)) > 0.88) continue
    const vals: number[] = []
    for (let i = 0; i < positions.length; i++) {
      if (normals[i].dot(faceForward) < 0.08) continue
      vals.push(positions[i].clone().sub(center).dot(ax))
    }
    if (vals.length < 40) continue
    const spread = Math.max(...vals) - Math.min(...vals)
    if (spread > bestSpread) {
      bestSpread = spread
      headUp = ax.clone()
    }
  }

  let crownPos = 0
  let crownNeg = 0
  for (let i = 0; i < positions.length; i++) {
    if (normals[i].dot(faceForward) < 0.08) continue
    const h = positions[i].clone().sub(center).dot(headUp)
    if (h > 0.012) crownPos++
    else if (h < -0.012) crownNeg++
  }
  if (crownNeg > crownPos * 1.12) headUp.negate()

  const corners = [box.min, box.max]
  let minH = Infinity
  let maxH = -Infinity
  for (const c of corners) {
    const h = c.clone().sub(center).dot(headUp)
    minH = Math.min(minH, h)
    maxH = Math.max(maxH, h)
  }
  const focus = center.clone().addScaledVector(headUp, minH + (maxH - minH) * 0.58)

  const right = new THREE.Vector3().crossVectors(headUp, viewDir)
  if (right.lengthSq() < 1e-8) right.set(1, 0, 0)
  else right.normalize()

  let wMin = Infinity
  let wMax = -Infinity
  let hMin = Infinity
  let hMax = -Infinity
  for (let i = 0; i < positions.length; i++) {
    if (normals[i].dot(faceForward) < 0.05) continue
    const rel = positions[i].clone().sub(focus)
    const u = rel.dot(right)
    const v = rel.dot(headUp)
    wMin = Math.min(wMin, u)
    wMax = Math.max(wMax, u)
    hMin = Math.min(hMin, v)
    hMax = Math.max(hMax, v)
  }
  const size = box.getSize(new THREE.Vector3())
  const faceW = Number.isFinite(wMax - wMin) ? wMax - wMin : size.x
  const faceH = Number.isFinite(hMax - hMin) ? hMax - hMin : Math.max(size.x, size.y, size.z)

  return { viewDir, headUp, focus, faceW, faceH }
}

function fixPortraitOrientation(rootObj: THREE.Object3D) {
  rootObj.rotation.set(0, 0, 0)
  rootObj.updateWorldMatrix(true, true)

  const head = findHeadObject(rootObj)
  const { positions, normals } = collectPortraitSamples(head)
  if (positions.length < 24 || normals.length < 24) return

  const box = portraitBounds(head)
  const center = box.getCenter(new THREE.Vector3())
  const faceForward = detectFaceForward(positions, center)

  let frontFacing = 0
  let backFacing = 0
  for (const n of normals) {
    if (n.dot(faceForward) > 0.1) frontFacing++
    else if (n.dot(faceForward) < -0.1) backFacing++
  }
  if (backFacing > frontFacing * 1.12) {
    rootObj.rotateY(Math.PI)
    rootObj.updateWorldMatrix(true, true)
  }

  let hiZ = 0
  let loZ = 0
  for (let i = 0; i < positions.length; i++) {
    if (normals[i].dot(faceForward) < 0.08) continue
    const relZ = positions[i].z - center.z
    if (relZ > 0.01) hiZ++
    else if (relZ < -0.01) loZ++
  }
  if (loZ > hiZ * 1.12) {
    rootObj.rotateZ(Math.PI)
    rootObj.updateWorldMatrix(true, true)
  }
}

function applyPortraitCamera(frame: PortraitFrame, dist: number) {
  if (!camera) return
  const { viewDir, headUp, focus } = frame
  const camPos = focus
    .clone()
    .add(viewDir.clone().multiplyScalar(dist))
    .add(headUp.clone().multiplyScalar(dist * 0.1))

  camera.up.copy(headUp)
  camera.position.copy(camPos)
  camera.lookAt(focus)
  camera.near = Math.max(dist / 200, 0.001)
  camera.far = dist * 30
  camera.updateProjectionMatrix()

  if (controls) {
    controls.target.copy(focus)
    controls.minDistance = dist * 0.55
    controls.maxDistance = dist * 1.8
    controls.update()
  }

  homeCameraPos = camPos.clone()
  homeTarget = focus.clone()
}

function frameCamera(target: THREE.Object3D): THREE.Vector3 {
  const focus = new THREE.Vector3()
  if (!camera || !container.value) return focus

  target.updateWorldMatrix(true, true)
  const frame = analyzePortrait(target)
  if (!frame) return focus

  const aspect = container.value.clientWidth / Math.max(container.value.clientHeight, 1)
  camera.aspect = aspect
  const fovRad = (camera.fov * Math.PI) / 180
  const halfTan = Math.tan(fovRad / 2)
  const pad = 1.1
  const dist =
    Math.max((frame.faceH * 0.5) / halfTan, (frame.faceW * 0.48) / (halfTan * aspect), 0.14) * pad

  applyPortraitCamera(frame, dist)
  return frame.focus.clone()
}

function resetCameraView() {
  if (!root || !camera || !controls || !homeCameraPos || !homeTarget) return
  camera.position.copy(homeCameraPos)
  controls.target.copy(homeTarget)
  const frame = analyzePortrait(root)
  camera.up.copy(frame?.headUp ?? AXIS_Z)
  camera.lookAt(homeTarget)
  controls.update()
}

function updateCameraAspect() {
  if (!camera || !container.value) return
  const aspect = container.value.clientWidth / Math.max(container.value.clientHeight, 1)
  camera.aspect = aspect
  camera.updateProjectionMatrix()
}

function setupAudioAnalyser(el: HTMLAudioElement) {
  if (audioCtx) return
  try {
    audioCtx = new AudioContext()
    analyser = audioCtx.createAnalyser()
    analyser.fftSize = 512
    audioSource = audioCtx.createMediaElementSource(el)
    audioSource.connect(analyser)
    analyser.connect(audioCtx.destination)
  } catch {
    audioCtx = null
    analyser = null
    audioSource = null
  }
}

function readAudioLevel(): number {
  if (!analyser) return 0
  const buf = new Uint8Array(analyser.frequencyBinCount)
  analyser.getByteTimeDomainData(buf)
  let sum = 0
  for (let i = 0; i < buf.length; i++) {
    const v = (buf[i] - 128) / 128
    sum += v * v
  }
  return Math.sqrt(sum / buf.length)
}

let currentVisemeName = 'sil'
let visemeChangeTime = 0
let visemeTransitionStart = 0
let prevVisemeName = 'sil'
const VISEME_DURATION = 100
const VISEME_BLEND_MS = 40

function updateVisemes(now: number) {
  const speaking = now < talkUntil

  if (!speaking) {
    for (const vt of visemeTargets) {
      const infl = vt.mesh.morphTargetInfluences!
      infl[vt.index] = THREE.MathUtils.lerp(infl[vt.index] || 0, 0, 0.22)
    }
    if (jawMorph) {
      const infl = jawMorph.mesh.morphTargetInfluences!
      infl[jawMorph.index] = THREE.MathUtils.lerp(infl[jawMorph.index] || 0, 0, 0.18)
    }
    currentVisemeName = 'sil'
    prevVisemeName = 'sil'
    return
  }

  if (visemeTargets.length === 0) {
    if (jawMorph) {
      const infl = jawMorph.mesh.morphTargetInfluences!
      const audioLevel = readAudioLevel()
      const t = ((now % 140) / 140)
      const wave = 0.08 + Math.sin(t * Math.PI * 8) * 0.06
      infl[jawMorph.index] = THREE.MathUtils.clamp(audioLevel * 2.8 + wave, 0.05, 0.42)
    }
    return
  }

  if (now >= visemeChangeTime) {
    prevVisemeName = currentVisemeName
    const nextIdx = (VISEME_NAMES.indexOf(currentVisemeName) + 1 + Math.floor(Math.random() * 3)) % VISEME_NAMES.length
    currentVisemeName = VISEME_NAMES[nextIdx]
    visemeChangeTime = now + VISEME_DURATION + Math.random() * 60
    visemeTransitionStart = now
  }

  const blendT = Math.min(1, (now - visemeTransitionStart) / VISEME_BLEND_MS)
  const audioLevel = readAudioLevel()

  for (const vt of visemeTargets) {
    const infl = vt.mesh.morphTargetInfluences!

    const targetValue =
      vt.visemeNames.has(currentVisemeName) ? 1.0 :
      vt.visemeNames.has(prevVisemeName) ? 1.0 - blendT :
      0

    infl[vt.index] = THREE.MathUtils.lerp(infl[vt.index] || 0, targetValue, 0.28)
  }

  if (jawMorph) {
    const infl = jawMorph.mesh.morphTargetInfluences!
    const auList = VISEME_TO_AU[currentVisemeName] || []
    let jawTarget = 0.02

    if (auList.includes(26) || auList.includes(27)) {
      jawTarget = audioLevel * 3.8 + 0.08
    } else if (auList.length > 0) {
      jawTarget = audioLevel * 2.2 + 0.04
    } else {
      jawTarget = audioLevel * 1.8 + 0.03
    }

    infl[jawMorph.index] = THREE.MathUtils.lerp(
      infl[jawMorph.index] || 0,
      THREE.MathUtils.clamp(jawTarget, 0.02, 0.55),
      0.30,
    )
  }
}

function hideRigArtifacts(obj: THREE.Object3D) {
  obj.traverse((child) => {
    if (/^(Jaw|Neck|Root|HeadTemplate|HeadBack|Cube|BakeO|AvatarArmature)$/i.test(child.name)) {
      child.visible = false
    }
    if (!(child instanceof THREE.Mesh)) return
    const geoName = child.geometry?.name ?? ''
    if (/^Cube/i.test(geoName) || /^Cube/i.test(child.name)) {
      child.visible = false
      return
    }
    if (/^Hair$/i.test(child.name) && /cube/i.test(geoName)) {
      child.visible = false
      return
    }
    const mats = Array.isArray(child.material) ? child.material : [child.material]
    for (const mat of mats) {
      if (mat && /^HeadSkin$/i.test(mat.name)) {
        mat.visible = false
      }
    }
  })
}

function enhanceMeshRendering(obj: THREE.Object3D) {
  obj.traverse((child) => {
    if (!(child instanceof THREE.Mesh)) return
    child.geometry?.computeVertexNormals()
    const materials = Array.isArray(child.material) ? child.material : [child.material]
    for (const mat of materials) {
      if (!(mat instanceof THREE.MeshStandardMaterial)) continue
      mat.flatShading = false
      const isHair = /^Hair$/i.test((child as THREE.Mesh).name) || /^Curve\./i.test((child as THREE.Mesh).name)
      mat.side = /^(AvatarHead|Head|Neck|Hair|Curve\.\d+)$/i.test((child as THREE.Mesh).name)
        ? THREE.FrontSide
        : mat.side
      if (isHair) {
        mat.roughness = 0.98
        mat.metalness = 0
        mat.envMapIntensity = 0.15
        mat.color.setRGB(0.12, 0.1, 0.09)
      } else if (/^(AvatarHead|Head)$/i.test((child as THREE.Mesh).name)) {
        mat.roughness = Math.min(mat.roughness, 0.48)
        mat.metalness = 0.0
        mat.envMapIntensity = 0.85
      } else {
        mat.roughness = Math.min(mat.roughness, 0.42)
        mat.metalness = 0.02
        mat.envMapIntensity = 1.1
      }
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
  renderer.toneMappingExposure = 0.92
  container.value.innerHTML = ''
  container.value.appendChild(renderer.domElement)

  controls = new OrbitControls(camera, renderer.domElement)
  controls.enableRotate = false
  controls.enableZoom = true
  controls.enablePan = false
  controls.enableDamping = true
  controls.dampingFactor = 0.08
  controls.rotateSpeed = 0.85
  controls.zoomSpeed = 0.9
  controls.panSpeed = 0.6

  resizeObserver = new ResizeObserver(() => {
    if (!container.value || !renderer || !camera) return
    const nw = container.value.clientWidth
    const nh = container.value.clientHeight || 480
    renderer.setSize(nw, nh)
    if (root) frameCamera(root)
    else updateCameraAspect()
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
    hideRigArtifacts(root)
    enhanceMeshRendering(root)
    scene.add(root)
    fixPortraitOrientation(root)
    findMorphs(root)
    frameCamera(root)

    console.log('[AvatarViewer] Model loaded, viseme targets found:', visemeTargets.length)

    // Do not auto-play root Idle/Nod — they rotate the model and break the frontal view.
    const morphOnly = gltf.animations.filter((a) =>
      /morph|shape|jaw|blink|viseme/i.test(a.name),
    )
    if (morphOnly.length) {
      mixer = new THREE.AnimationMixer(root)
      mixer.clipAction(morphOnly[0]).play()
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

    updateVisemes(now)

    if (renderer && scene && camera) renderer.render(scene, camera)
  }
  tick()
}

function playGesture(clip: string, durationMs: number | null) {
  if (!root) return
  if (clip === 'talk') {
    talkUntil = performance.now() + (durationMs ?? 4000)
    status.value = 'talk'
    return
  }
  status.value = clip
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
    setupAudioAnalyser(audioEl)
    audioEl.addEventListener('loadedmetadata', () => {
      talkUntil = performance.now() + (audioEl?.duration ?? 4) * 1000 + 300
    })
    audioEl.addEventListener('play', () => {
      audioCtx?.resume().catch(() => {})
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
      <button type="button" class="reset-view" @click="resetCameraView">重置视角</button>
      <span class="hint">滚轮缩放 · 重置视角</span>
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
.reset-view {
  position: absolute;
  bottom: 14px;
  right: 14px;
  pointer-events: auto;
  font-size: 11px;
  color: #e6edf3;
  background: rgba(15, 20, 25, 0.78);
  padding: 5px 12px;
  border-radius: 999px;
  border: 1px solid rgba(168, 218, 220, 0.35);
  cursor: pointer;
}
.reset-view:hover {
  background: rgba(30, 40, 52, 0.9);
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
