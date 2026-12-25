<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import {
  Check,
  Crop,
  Lock,
  LockOpen,
  MousePointer2,
  RotateCcw,
  X,
} from 'lucide-vue-next'
import SliderControl from '@/components/SliderControl.vue'
import {
  applyCrop,
  cancelCrop,
  editor,
  nudgeCropZoom,
  panCropBy,
  resetCropDraft,
  setCropFocus,
  setCropZoom,
  toggleSelectedLock,
} from '@/stores/editor'
import { getLoadedImage, loadImage, photoPreviewUrl } from '@/engine/imageCache'

const canvasRef = ref<HTMLCanvasElement | null>(null)
const dragging = ref(false)
let raf = 0
let gesture: {
  pointerId: number
  startX: number
  startY: number
  lastX: number
  lastY: number
  moved: boolean
} | null = null

const placement = computed(() =>
  editor.snapshot.placements.find((item) => item.photoId === editor.selectedPhotoId),
)
const photo = computed(() =>
  editor.snapshot.photos.find((item) => item.id === editor.selectedPhotoId),
)
const cellRatio = computed(() => {
  const p = placement.value
  if (!p) return 1
  const canvasAspect = editor.snapshot.canvas.width / Math.max(1, editor.snapshot.canvas.height)
  return Math.min(2.15, Math.max(0.62, (p.w / Math.max(0.0001, p.h)) * canvasAspect))
})
const backingSize = computed(() => {
  const ratio = cellRatio.value
  if (ratio >= 1) return { w: 520, h: Math.max(160, Math.round(520 / ratio)) }
  return { w: Math.max(180, Math.round(390 * ratio)), h: 390 }
})
const focusLabel = computed(() => {
  const draft = editor.cropDraft
  if (!draft) return ''
  return `X ${Math.round(draft.x * 100)}% · Y ${Math.round(draft.y * 100)}%`
})
const cellIndex = computed(() => {
  if (!editor.selectedPhotoId) return -1
  return editor.snapshot.photos.findIndex((item) => item.id === editor.selectedPhotoId)
})

function scheduleDraw() {
  if (raf) return
  raf = requestAnimationFrame(() => {
    raf = 0
    draw()
  })
}

function draw() {
  const canvas = canvasRef.value
  const currentPhoto = photo.value
  const draft = editor.cropDraft
  if (!canvas || !currentPhoto || !draft) return
  const { w, h } = backingSize.value
  if (canvas.width !== w) canvas.width = w
  if (canvas.height !== h) canvas.height = h
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  ctx.clearRect(0, 0, w, h)
  const image = getLoadedImage(photoPreviewUrl(currentPhoto))
  if (!image) {
    const gradient = ctx.createLinearGradient(0, 0, w, h)
    gradient.addColorStop(0, currentPhoto.palette?.[0] || '#3f4d5a')
    gradient.addColorStop(1, currentPhoto.palette?.[1] || '#c8a27d')
    ctx.fillStyle = gradient
    ctx.fillRect(0, 0, w, h)
    return
  }
  const iw = image.naturalWidth || image.width || 1
  const ih = image.naturalHeight || image.height || 1
  const zoom = Math.max(1, draft.zoom)
  const scale = Math.max(w / iw, h / ih) * zoom
  const viewW = Math.min(iw, w / scale)
  const viewH = Math.min(ih, h / scale)
  const sx = Math.min(iw - viewW, Math.max(0, draft.x * iw - viewW / 2))
  const sy = Math.min(ih - viewH, Math.max(0, draft.y * ih - viewH / 2))
  ctx.drawImage(image, sx, sy, viewW, viewH, 0, 0, w, h)

  ctx.save()
  const shade = ctx.createLinearGradient(0, 0, 0, h)
  shade.addColorStop(0, 'rgba(10,14,19,.20)')
  shade.addColorStop(0.55, 'rgba(10,14,19,0)')
  shade.addColorStop(1, 'rgba(10,14,19,.32)')
  ctx.fillStyle = shade
  ctx.fillRect(0, 0, w, h)
  if (zoom > 1.04) {
    ctx.strokeStyle = 'rgba(255,255,255,.3)'
    ctx.lineWidth = 1
    ctx.setLineDash([5, 5])
    for (let i = 1; i <= 2; i++) {
      ctx.beginPath()
      ctx.moveTo((w * i) / 3, 0)
      ctx.lineTo((w * i) / 3, h)
      ctx.moveTo(0, (h * i) / 3)
      ctx.lineTo(w, (h * i) / 3)
      ctx.stroke()
    }
    ctx.setLineDash([])
  }
  const fx = ((draft.x * iw - sx) / viewW) * w
  const fy = ((draft.y * ih - sy) / viewH) * h
  const px = Math.min(w - 14, Math.max(14, fx))
  const py = Math.min(h - 14, Math.max(14, fy))
  ctx.beginPath()
  ctx.arc(px, py, 8, 0, Math.PI * 2)
  ctx.fillStyle = 'rgba(255,255,255,.94)'
  ctx.fill()
  ctx.lineWidth = 2
  ctx.strokeStyle = '#f05a32'
  ctx.stroke()
  ctx.beginPath()
  ctx.moveTo(px - 13, py)
  ctx.lineTo(px + 13, py)
  ctx.moveTo(px, py - 13)
  ctx.lineTo(px, py + 13)
  ctx.strokeStyle = 'rgba(255,255,255,.92)'
  ctx.lineWidth = 1.5
  ctx.stroke()
  ctx.restore()
}

function loadPhoto() {
  const current = photo.value
  if (!current) return
  const url = photoPreviewUrl(current)
  if (getLoadedImage(url)) {
    scheduleDraw()
    return
  }
  void loadImage(url).then(scheduleDraw)
}

function onWheel(event: WheelEvent) {
  event.preventDefault()
  nudgeCropZoom(event.deltaY)
}

function onPointerDown(event: PointerEvent) {
  if (event.button !== 0) return
  event.preventDefault()
  dragging.value = true
  gesture = {
    pointerId: event.pointerId,
    startX: event.clientX,
    startY: event.clientY,
    lastX: event.clientX,
    lastY: event.clientY,
    moved: false,
  }
  ;(event.currentTarget as Element).setPointerCapture(event.pointerId)
}

function onPointerMove(event: PointerEvent) {
  if (!gesture || gesture.pointerId !== event.pointerId) return
  if (!gesture.moved && Math.hypot(event.clientX - gesture.startX, event.clientY - gesture.startY) < 4) {
    return
  }
  gesture.moved = true
  const rect = canvasRef.value?.getBoundingClientRect()
  if (!rect) return
  panCropBy(
    (event.clientX - gesture.lastX) / Math.max(1, rect.width),
    (event.clientY - gesture.lastY) / Math.max(1, rect.height),
  )
  gesture.lastX = event.clientX
  gesture.lastY = event.clientY
}

function finishPointer(event: PointerEvent) {
  if (!gesture || gesture.pointerId !== event.pointerId) return
  const current = gesture
  gesture = null
  dragging.value = false
  try {
    ;(event.currentTarget as Element).releasePointerCapture(event.pointerId)
  } catch {
    // Ignore synthetic pointer events.
  }
  if (!current.moved) {
    const rect = canvasRef.value?.getBoundingClientRect()
    if (!rect) return
    const nx = Math.min(1, Math.max(0, (event.clientX - rect.left) / Math.max(1, rect.width)))
    const ny = Math.min(1, Math.max(0, (event.clientY - rect.top) / Math.max(1, rect.height)))
    setCropFocus(nx, ny)
  }
}

function cancelPointer(event: PointerEvent) {
  if (gesture?.pointerId !== event.pointerId) return
  gesture = null
  dragging.value = false
}

watch(
  () => editor.selectedPhotoId,
  () => {
    loadPhoto()
    scheduleDraw()
  },
)
watch(
  () => [editor.cropDraft?.zoom, editor.cropDraft?.x, editor.cropDraft?.y, cellRatio.value],
  scheduleDraw,
)
onMounted(() => {
  loadPhoto()
  scheduleDraw()
})
onBeforeUnmount(() => {
  if (raf) cancelAnimationFrame(raf)
})
</script>

<template>
  <section v-if="photo && editor.cropDraft" class="crop-panel">
    <header class="crop-panel__head">
      <div class="section-heading__title">
        <Crop :size="17" />
        <div>
          <h2>裁剪焦点</h2>
          <span>第 {{ String(cellIndex + 1).padStart(2, '0') }} 张 · {{ photo.width }} × {{ photo.height }}</span>
        </div>
      </div>
      <button type="button" class="icon-btn icon-btn--ghost icon-btn--md" title="取消裁剪  Esc" aria-label="取消裁剪" @click="cancelCrop">
        <X :size="17" />
      </button>
    </header>

    <div class="crop-photo-name" :title="photo.name">{{ photo.name }}</div>

    <div class="crop-preview-frame">
      <canvas
        ref="canvasRef"
        class="crop-preview-canvas"
        :class="{ 'is-dragging': dragging }"
        :style="{ aspectRatio: `${backingSize.w} / ${backingSize.h}` }"
        @wheel="onWheel"
        @pointerdown="onPointerDown"
        @pointermove="onPointerMove"
        @pointerup="finishPointer"
        @pointercancel="cancelPointer"
      />
      <div class="crop-preview-badge">
        <MousePointer2 :size="13" />
        单击焦点 · 拖动平移
      </div>
    </div>

    <div class="crop-controls">
      <div class="crop-zoom-head">
        <span>照片缩放</span>
        <strong>{{ Math.round(editor.cropDraft.zoom * 100) }}%</strong>
      </div>
      <SliderControl
        :model-value="editor.cropDraft.zoom"
        label="裁剪缩放"
        :min="1"
        :max="6"
        :step="0.01"
        :display="(value) => `${Math.round(value * 100)}%`"
        @update:model-value="setCropZoom($event)"
      />
      <div class="crop-focus-readout">
        <span>焦点位置</span>
        <strong>{{ focusLabel }}</strong>
        <button type="button" title="重置为居中、100% 缩放" @click="resetCropDraft">
          <RotateCcw :size="13" />
          重置
        </button>
      </div>
    </div>

    <button
      type="button"
      class="crop-lock-button"
      :class="{ 'is-active': placement?.locked }"
      @click="toggleSelectedLock"
    >
      <LockOpen v-if="placement?.locked" :size="15" />
      <Lock v-else :size="15" />
      {{ placement?.locked ? '已锁定位置，点击解锁' : '锁定这张照片的位置' }}
    </button>

    <div class="crop-help">
      <span><kbd>滚轮</kbd> 缩放</span>
      <span><kbd>拖动</kbd> 平移取景</span>
      <span><kbd>单击</kbd> 指定保留焦点</span>
    </div>

    <div class="crop-actions">
      <button type="button" class="crop-confirm-button" title="确认裁剪并返回样式面板  Enter" @click="applyCrop">
        <Check :size="16" />
        确认裁剪
      </button>
      <button type="button" class="crop-cancel-button" title="放弃本次裁剪  Esc" @click="cancelCrop">
        取消
      </button>
    </div>
  </section>
</template>
