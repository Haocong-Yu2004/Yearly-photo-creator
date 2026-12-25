<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { CropState, ProjectSnapshot } from '@/types'
import { drawPreview } from '@/engine/posterRenderer'
import { getLoadedImage, loadImage, photoPreviewUrl } from '@/engine/imageCache'

const props = withDefaults(
  defineProps<{
    snapshot: ProjectSnapshot
    selectedPhotoId?: string | null
    cropMode?: boolean
    cropDraft?: CropState | null
    showSelection?: boolean
    swapSourceId?: string | null
    swapTargetId?: string | null
    maxDimension?: number
    width?: number
    height?: number
  }>(),
  {
    selectedPhotoId: null,
    cropMode: false,
    cropDraft: null,
    showSelection: false,
    swapSourceId: null,
    swapTargetId: null,
    maxDimension: 1200,
    width: 0,
    height: 0,
  },
)

const canvasRef = ref<HTMLCanvasElement | null>(null)
let raf = 0
let loadBatch = 0

const dimensions = computed(() => {
  if (props.width && props.height) return { w: props.width, h: props.height }
  const aspect = props.snapshot.canvas.width / Math.max(1, props.snapshot.canvas.height)
  if (aspect >= 1) {
    return {
      w: props.maxDimension,
      h: Math.max(64, Math.round(props.maxDimension / aspect)),
    }
  }
  return {
    w: Math.max(64, Math.round(props.maxDimension * aspect)),
    h: props.maxDimension,
  }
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
  if (!canvas) return
  const { w, h } = dimensions.value
  if (canvas.width !== w) canvas.width = w
  if (canvas.height !== h) canvas.height = h
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  drawPreview(ctx, w, h, props.snapshot, {
    selectedPhotoId: props.selectedPhotoId,
    cropMode: props.cropMode,
    cropDraft: props.cropDraft,
    showSelection: props.showSelection,
    swapSourceId: props.swapSourceId,
    swapTargetId: props.swapTargetId,
  })
}

function loadProjectPhotos() {
  const batch = ++loadBatch
  props.snapshot.photos.forEach((photo) => {
    const url = photoPreviewUrl(photo)
    if (!url || getLoadedImage(url)) return
    void loadImage(url).then(() => {
      if (batch === loadBatch) scheduleDraw()
    })
  })
}

watch(
  () =>
    `${props.snapshot.photos.map((photo) => `${photo.id}:${photo.previewUrl}`).join('|')}`,
  () => {
    loadProjectPhotos()
    scheduleDraw()
  },
  { immediate: true },
)

watch(
  () => [
    props.snapshot,
    props.selectedPhotoId,
    props.cropMode,
    props.cropDraft?.zoom,
    props.cropDraft?.x,
    props.cropDraft?.y,
    props.showSelection,
    props.swapSourceId,
    props.swapTargetId,
    props.width,
    props.height,
    props.maxDimension,
  ],
  scheduleDraw,
  { deep: true },
)

onMounted(() => {
  loadProjectPhotos()
  scheduleDraw()
})

onBeforeUnmount(() => {
  if (raf) cancelAnimationFrame(raf)
})

defineExpose({ redraw: draw })
</script>

<template>
  <canvas ref="canvasRef" class="poster-canvas" :width="dimensions.w" :height="dimensions.h" />
</template>
