<script setup lang="ts">
import {
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  reactive,
  ref,
  watch,
} from 'vue'
import {
  Check,
  CircleDot,
  Hand,
  ImagePlus,
  Images,
  LoaderCircle,
  Maximize2,
  Minimize2,
  Minus,
  Move,
  Plus,
  Scan,
  ShieldCheck,
  Shuffle,
  X,
} from 'lucide-vue-next'
import PosterCanvas from '@/components/PosterCanvas.vue'
import CandidateTray from '@/components/CandidateTray.vue'
import IconButton from '@/components/IconButton.vue'
import {
  applyCrop,
  cancelCrop,
  editor,
  importFromPicker,
  loadDemo,
  mutateSnapshot,
  nudgeCropZoom,
  panCropBy,
  selectPhoto,
  setCropFocus,
  swapPhotosByPhotoId,
  toast,
  toggleCandidates,
} from '@/stores/editor'

interface PanGesture {
  type: 'pan'
  pointerId: number
  lastX: number
  lastY: number
  capture: Element
}

interface CropGesture {
  type: 'crop'
  pointerId: number
  lastX: number
  lastY: number
  startX: number
  startY: number
  moved: boolean
  capture: Element
}

interface PhotoGesture {
  type: 'photo'
  pointerId: number
  startX: number
  startY: number
  photoId: string
  capture: Element
}

interface YearGesture {
  type: 'year'
  pointerId: number
  startX: number
  startY: number
  yearX: number
  yearY: number
  capture: Element
}

type Gesture = PanGesture | CropGesture | PhotoGesture | YearGesture

const BASE_LONG_EDGE = 600
const viewportRef = ref<HTMLElement | null>(null)
const stageRef = ref<HTMLElement | null>(null)
const zoom = ref(1)
const pan = reactive({ x: 0, y: 0 })
const panTool = ref(false)
const yearMoveTool = ref(false)
const spaceDown = ref(false)
const atFit = ref(true)
const fullscreen = ref(false)
const dragSourceId = ref<string | null>(null)
const dragTargetId = ref<string | null>(null)
let gesture: Gesture | null = null

const canvasAspect = computed(
  () => editor.snapshot.canvas.width / Math.max(1, editor.snapshot.canvas.height),
)

const baseSize = computed(() => {
  if (canvasAspect.value >= 1) {
    return { w: BASE_LONG_EDGE, h: BASE_LONG_EDGE / canvasAspect.value }
  }
  return { w: BASE_LONG_EDGE * canvasAspect.value, h: BASE_LONG_EDGE }
})

const stageStyle = computed(() => ({
  width: `${baseSize.value.w}px`,
  height: `${baseSize.value.h}px`,
  left: '50%',
  top: '50%',
  marginLeft: `${pan.x - baseSize.value.w / 2}px`,
  marginTop: `${pan.y - baseSize.value.h / 2}px`,
  transform: `scale(${zoom.value})`,
}))

const zoomPercent = computed(() => Math.round(zoom.value * 100))
const selectedPlacement = computed(() => {
  if (!editor.selectedPhotoId) return null
  return (
    editor.snapshot.placements.find((placement) => placement.photoId === editor.selectedPhotoId) ||
    null
  )
})

const cursorMode = computed(() => {
  if (gesture?.type === 'pan') return 'is-panning'
  if (gesture?.type === 'crop') return 'is-crop-dragging'
  if (gesture?.type === 'photo' && dragSourceId.value) return 'is-photo-dragging'
  if (gesture?.type === 'year') return 'is-year-dragging'
  if (panTool.value || spaceDown.value) return 'is-pan-ready'
  if (editor.cropEditing) return 'is-crop-ready'
  if (yearMoveTool.value) return 'is-year-ready'
  return ''
})

function clamp(value: number, min: number, max: number) {
  return Math.min(max, Math.max(min, value))
}

function fitToWindow() {
  const viewport = viewportRef.value
  if (!viewport) return
  const rect = viewport.getBoundingClientRect()
  const availableW = Math.max(160, rect.width - 112)
  const availableH = Math.max(160, rect.height - 124)
  const next = clamp(
    Math.min(1, availableW / baseSize.value.w, availableH / baseSize.value.h),
    0.34,
    1,
  )
  zoom.value = next
  pan.x = 0
  pan.y = 0
  atFit.value = true
}

function setZoomOne() {
  zoom.value = 1
  pan.x = 0
  pan.y = 0
  atFit.value = true
}

function applyZoom(next: number) {
  zoom.value = clamp(next, 0.34, 3.4)
  atFit.value = false
}

function applyFocalZoom(next: number, clientX: number, clientY: number) {
  const viewport = viewportRef.value
  if (!viewport) return
  const rect = viewport.getBoundingClientRect()
  const target = clamp(next, 0.34, 3.4)
  const centerX = rect.left + rect.width / 2
  const centerY = rect.top + rect.height / 2
  const mouseFromCenterX = clientX - centerX
  const mouseFromCenterY = clientY - centerY
  const originX = (mouseFromCenterX - pan.x) / zoom.value
  const originY = (mouseFromCenterY - pan.y) / zoom.value
  pan.x = mouseFromCenterX - originX * target
  pan.y = mouseFromCenterY - originY * target
  zoom.value = target
  atFit.value = false
}

function onWheel(event: WheelEvent) {
  if (!editor.snapshot.photos.length) return
  if ((event.target as Element)?.closest?.('.candidate-tray')) return
  if (editor.cropEditing && editor.cropDraft) {
    event.preventDefault()
    nudgeCropZoom(event.deltaY)
    return
  }
  if (!event.ctrlKey && !event.metaKey) return
  event.preventDefault()
  const factor = Math.exp(-event.deltaY * 0.0016)
  applyFocalZoom(zoom.value * factor, event.clientX, event.clientY)
}

function normalizedPoint(event: PointerEvent) {
  const stage = stageRef.value
  if (!stage) return { x: 0, y: 0, rect: new DOMRect(0, 0, 1, 1) }
  const rect = stage.getBoundingClientRect()
  return {
    x: clamp((event.clientX - rect.left) / Math.max(1, rect.width), 0, 1),
    y: clamp((event.clientY - rect.top) / Math.max(1, rect.height), 0, 1),
    rect,
  }
}

function placementAt(x: number, y: number) {
  const placements = editor.snapshot.placements
  for (let index = placements.length - 1; index >= 0; index--) {
    const placement = placements[index]
    if (
      x >= placement.x &&
      x <= placement.x + placement.w &&
      y >= placement.y &&
      y <= placement.y + placement.h
    ) {
      return placement
    }
  }
  return null
}

function insideYear(nx: number, ny: number) {
  const year = editor.snapshot.year
  return (
    Math.abs(nx - year.x) <= year.width * 0.49 &&
    Math.abs(ny - year.y) <= year.height * 0.56
  )
}

function startPan(event: PointerEvent, capture: Element) {
  gesture = {
    type: 'pan',
    pointerId: event.pointerId,
    lastX: event.clientX,
    lastY: event.clientY,
    capture,
  }
  try {
    capture.setPointerCapture(event.pointerId)
  } catch {
    // Pointer capture may be unavailable in synthetic test events.
  }
}

function onViewportPointerDown(event: PointerEvent) {
  if (!editor.snapshot.photos.length) return
  if (event.button === 1 || panTool.value || spaceDown.value) {
    event.preventDefault()
    startPan(event, event.currentTarget as Element)
  }
}

function onStagePointerDown(event: PointerEvent) {
  if (!editor.snapshot.photos.length) return
  if (event.button === 1 || panTool.value || spaceDown.value) {
    event.preventDefault()
    startPan(event, event.currentTarget as Element)
    return
  }
  if (event.button !== 0) return
  const point = normalizedPoint(event)
  if ((yearMoveTool.value || event.altKey) && insideYear(point.x, point.y)) {
    event.preventDefault()
    gesture = {
      type: 'year',
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      yearX: editor.snapshot.year.x,
      yearY: editor.snapshot.year.y,
      capture: event.currentTarget as Element,
    }
    try {
      ;(event.currentTarget as Element).setPointerCapture(event.pointerId)
    } catch {
      // Ignore synthetic pointer events without an active pointer.
    }
    return
  }
  const selected = selectedPlacement.value
  if (editor.cropEditing && selected) {
    const inSelected =
      point.x >= selected.x &&
      point.x <= selected.x + selected.w &&
      point.y >= selected.y &&
      point.y <= selected.y + selected.h
    if (inSelected) {
      event.preventDefault()
      gesture = {
        type: 'crop',
        pointerId: event.pointerId,
        lastX: event.clientX,
        lastY: event.clientY,
        startX: event.clientX,
        startY: event.clientY,
        moved: false,
        capture: event.currentTarget as Element,
      }
      try {
        ;(event.currentTarget as Element).setPointerCapture(event.pointerId)
      } catch {
        // Ignore synthetic pointer events.
      }
      return
    }
    const hit = placementAt(point.x, point.y)
    if (hit) selectPhoto(hit.photoId)
    return
  }
  const hit = placementAt(point.x, point.y)
  if (!hit) return
  event.preventDefault()
  gesture = {
    type: 'photo',
    pointerId: event.pointerId,
    startX: event.clientX,
    startY: event.clientY,
    photoId: hit.photoId,
    capture: event.currentTarget as Element,
  }
  try {
    ;(event.currentTarget as Element).setPointerCapture(event.pointerId)
  } catch {
    // Ignore synthetic pointer events.
  }
}

function onPointerMove(event: PointerEvent) {
  const current = gesture
  if (!current || current.pointerId !== event.pointerId) return
  if (current.type === 'pan') {
    pan.x += event.clientX - current.lastX
    pan.y += event.clientY - current.lastY
    current.lastX = event.clientX
    current.lastY = event.clientY
    atFit.value = false
    return
  }
  if (current.type === 'crop') {
    if (!current.moved && Math.hypot(event.clientX - current.startX, event.clientY - current.startY) < 4) {
      return
    }
    current.moved = true
    const rect = stageRef.value?.getBoundingClientRect()
    if (!rect) return
    panCropBy(
      (event.clientX - current.lastX) / Math.max(1, rect.width),
      (event.clientY - current.lastY) / Math.max(1, rect.height),
    )
    current.lastX = event.clientX
    current.lastY = event.clientY
    return
  }
  if (current.type === 'photo') {
    const distance = Math.hypot(event.clientX - current.startX, event.clientY - current.startY)
    if (!dragSourceId.value && distance > 6) dragSourceId.value = current.photoId
    if (!dragSourceId.value) return
    const point = normalizedPoint(event)
    const stageRect = stageRef.value?.getBoundingClientRect()
    const inside =
      stageRect &&
      event.clientX >= stageRect.left &&
      event.clientX <= stageRect.right &&
      event.clientY >= stageRect.top &&
      event.clientY <= stageRect.bottom
    const target = inside ? placementAt(point.x, point.y) : null
    dragTargetId.value = target?.photoId || null
    return
  }
  if (current.type === 'year') {
    const rect = stageRef.value?.getBoundingClientRect()
    if (!rect) return
    let nextX = clamp(current.yearX + (event.clientX - current.startX) / Math.max(1, rect.width), 0.06, 0.94)
    let nextY = clamp(current.yearY + (event.clientY - current.startY) / Math.max(1, rect.height), 0.14, 0.86)
    if (Math.abs(nextX - 0.5) < 0.014) nextX = 0.5
    if (Math.abs(nextY - 0.5) < 0.014) nextY = 0.5
    mutateSnapshot(
      (draft) => {
        draft.year.x = nextX
        draft.year.y = nextY
      },
      { mergeKey: 'year-position' },
    )
  }
}

function finishGesture(event: PointerEvent) {
  const current = gesture
  if (!current || current.pointerId !== event.pointerId) return
  gesture = null
  try {
    current.capture.releasePointerCapture(event.pointerId)
  } catch {
    // The pointer may already have been released.
  }
  if (current.type === 'crop' && !current.moved) {
    const point = normalizedPoint(event)
    setCropFocus(point.x, point.y)
  } else if (current.type === 'photo') {
    if (dragSourceId.value) {
      const source = dragSourceId.value
      const target = dragTargetId.value
      dragSourceId.value = null
      dragTargetId.value = null
      if (target && target !== source) swapPhotosByPhotoId(source, target)
    } else {
      selectPhoto(current.photoId)
    }
  }
  dragSourceId.value = null
  dragTargetId.value = null
}

function cancelGesture(event?: PointerEvent) {
  if (!gesture) return
  if (event) {
    try {
      gesture.capture.releasePointerCapture(event.pointerId)
    } catch {
      // Ignore release errors.
    }
  }
  gesture = null
  dragSourceId.value = null
  dragTargetId.value = null
}

function onKeyDown(event: KeyboardEvent) {
  const target = event.target as HTMLElement | null
  const typing =
    target &&
    (target.tagName === 'INPUT' ||
      target.tagName === 'TEXTAREA' ||
      target.tagName === 'SELECT' ||
      target.isContentEditable)
  if (event.code === 'Space' && !typing && editor.snapshot.photos.length) {
    spaceDown.value = true
    event.preventDefault()
  }
}

function onKeyUp(event: KeyboardEvent) {
  if (event.code === 'Space') spaceDown.value = false
}

function onWindowBlur() {
  spaceDown.value = false
  cancelGesture()
}

function onFullscreenChange() {
  fullscreen.value = Boolean(document.fullscreenElement)
}

async function toggleFullscreen() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen()
    else await document.documentElement.requestFullscreen()
  } catch {
    toast('当前窗口未允许进入全屏，可使用右上角全屏按钮或窗口最大化', 'info')
  }
}

watch(
  () => editor.snapshot.canvas.aspect,
  () => {
    void nextTick(() => fitToWindow())
  },
)

watch(
  () => editor.locateToken,
  () => {
    if (!editor.locateToken || !editor.selectedPhotoId) return
    void nextTick(() => {
      if (atFit.value) return
      const placement = selectedPlacement.value
      if (!placement) return
      const centerX = placement.x + placement.w / 2
      const centerY = placement.y + placement.h / 2
      pan.x = -(centerX - 0.5) * baseSize.value.w * zoom.value
      pan.y = -(centerY - 0.5) * baseSize.value.h * zoom.value
      atFit.value = false
    })
  },
)

onMounted(() => {
  void nextTick(() => fitToWindow())
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('keyup', onKeyUp)
  window.addEventListener('blur', onWindowBlur)
  document.addEventListener('fullscreenchange', onFullscreenChange)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('keyup', onKeyUp)
  window.removeEventListener('blur', onWindowBlur)
  document.removeEventListener('fullscreenchange', onFullscreenChange)
})
</script>

<template>
  <section class="workspace" aria-label="海报工作台">
    <div class="workspace-titlebar">
      <div class="workspace-project">
        <span class="workspace-project__name">{{ editor.snapshot.name }}</span>
        <span v-if="editor.snapshot.photos.length" class="workspace-project__meta">
          {{ editor.snapshot.canvas.width }} × {{ editor.snapshot.canvas.height }} px
        </span>
        <span v-else class="workspace-project__meta">尚未导入照片</span>
      </div>
      <div class="workspace-toolbar">
        <button
          type="button"
          class="toolbar-button"
          :class="{ 'is-active': editor.candidatesOpen }"
          :disabled="!editor.snapshot.photos.length || editor.candidatesLoading"
          @click="toggleCandidates"
        >
          <LoaderCircle v-if="editor.candidatesLoading" :size="15" class="spin" />
          <Shuffle v-else :size="15" />
          <span>重排候选</span>
        </button>
        <span class="toolbar-separator"></span>
        <IconButton
          :label="fullscreen ? '退出全屏' : '全屏预览'"
          size="sm"
          @click="toggleFullscreen"
        >
          <Minimize2 v-if="fullscreen" :size="16" />
          <Maximize2 v-else :size="16" />
        </IconButton>
      </div>
    </div>

    <div
      v-if="!editor.snapshot.photos.length"
      class="empty-state"
      :class="{ 'is-busy': editor.busyImport }"
    >
      <div class="empty-state__icon" aria-hidden="true">
        <Images :size="35" :stroke-width="1.45" />
        <span class="empty-state__spark"></span>
      </div>
      <h1>把这一年的照片放在这里</h1>
      <p>拖入 JPG 或 PNG，自动铺满照片墙并生成立体年份。无需设置行列，常用 30～100 张都能自然排版。</p>
      <div class="empty-state__actions">
        <button
          type="button"
          class="button button--neutral"
          :disabled="editor.busyImport"
          @click="importFromPicker('photos')"
        >
          <LoaderCircle v-if="editor.busyImport" :size="17" class="spin" />
          <ImagePlus v-else :size="17" />
          {{ editor.busyImport ? '正在读取照片…' : '选择照片' }}
        </button>
        <button
          type="button"
          class="button button--secondary"
          :disabled="editor.busyImport"
          @click="loadDemo(61)"
        >
          <Images :size="17" />
          载入 61 张示例
        </button>
      </div>
      <div class="empty-state__privacy">
        <ShieldCheck :size="14" />
        照片仅在本机处理，不会上传，也不会修改原文件
      </div>
    </div>

    <div
      v-else
      ref="viewportRef"
      class="workspace-viewport"
      :class="cursorMode"
      @wheel="onWheel"
      @pointerdown.self="onViewportPointerDown"
      @pointermove="onPointerMove"
      @pointerup="finishGesture"
      @pointercancel="cancelGesture"
      @dblclick.self="fitToWindow"
    >
      <div
        ref="stageRef"
        class="poster-stage"
        :style="stageStyle"
        @pointerdown.stop="onStagePointerDown"
        @pointermove.stop="onPointerMove"
        @pointerup.stop="finishGesture"
        @pointercancel.stop="cancelGesture"
      >
        <PosterCanvas
          :snapshot="editor.snapshot"
          :selected-photo-id="editor.selectedPhotoId"
          :crop-mode="editor.cropEditing"
          :crop-draft="editor.cropDraft"
          :swap-source-id="dragSourceId"
          :swap-target-id="dragTargetId"
          :max-dimension="1200"
        />
      </div>

      <div v-if="editor.cropEditing && editor.cropDraft" class="crop-floating-bar">
        <div class="crop-floating-bar__copy">
          <CircleDot :size="15" />
          <span>裁剪焦点</span>
          <strong>{{ Math.round(editor.cropDraft.zoom * 100) }}%</strong>
        </div>
        <span class="crop-floating-bar__hint">滚轮缩放 · 拖动平移 · 单击设定焦点</span>
        <button type="button" class="crop-action crop-action--confirm" @click="applyCrop">
          <Check :size="15" />
          Enter 确认
        </button>
        <button type="button" class="crop-action" @click="cancelCrop">
          <X :size="15" />
          Esc 取消
        </button>
      </div>

      <div v-else-if="yearMoveTool" class="tool-floating-hint">
        <Move :size="14" />
        拖动年份调整位置，靠近画布中心会自动吸附
      </div>

      <div class="zoom-dock" role="toolbar" aria-label="画布缩放与工具">
        <IconButton label="缩小  −" size="sm" @click="applyZoom(zoom - 0.1)">
          <Minus :size="15" />
        </IconButton>
        <span class="zoom-value" aria-live="polite">{{ zoomPercent }}%</span>
        <IconButton label="放大  +" size="sm" @click="applyZoom(zoom + 0.1)">
          <Plus :size="15" />
        </IconButton>
        <span class="zoom-separator"></span>
        <IconButton label="适合窗口" size="sm" :active="atFit && Math.abs(zoom - 1) > 0.005" @click="fitToWindow">
          <Scan :size="16" />
        </IconButton>
        <button type="button" class="zoom-text-button" title="按基准尺寸显示" @click="setZoomOne">
          100%
        </button>
        <span class="zoom-separator"></span>
        <IconButton label="平移画布（也可按住空格或鼠标中键拖动）" size="sm" :active="panTool" @click="panTool = !panTool">
          <Hand :size="16" />
        </IconButton>
        <IconButton label="移动年份位置（也可按住 Alt 拖动年份）" size="sm" :active="yearMoveTool" @click="yearMoveTool = !yearMoveTool">
          <Move :size="16" />
        </IconButton>
      </div>

      <CandidateTray />
    </div>
  </section>
</template>
