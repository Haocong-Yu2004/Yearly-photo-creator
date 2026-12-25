<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { YearState, YearStyle } from '@/types'
import { drawYear } from '@/engine/yearRenderer'
import { getLoadedImage, loadImage } from '@/engine/imageCache'

const props = withDefaults(
  defineProps<{
    style: YearStyle
    text?: string
    backgroundUrl?: string
    width?: number
    height?: number
    dimmed?: boolean
  }>(),
  {
    text: '2026',
    backgroundUrl: '',
    width: 480,
    height: 220,
    dimmed: false,
  },
)

const canvasRef = ref<HTMLCanvasElement | null>(null)
let raf = 0
let backgroundVersion = 0

const year = computed<YearState>(() => ({
  text: props.text || '2026',
  x: 0.5,
  y: 0.5,
  width: 0.8,
  height: 0.37,
  styleId: props.style.id,
  opacity: 1,
  style: props.style,
}))

function scheduleDraw() {
  if (raf) return
  raf = requestAnimationFrame(() => {
    raf = 0
    draw()
  })
}

function drawBackground(ctx: CanvasRenderingContext2D, w: number, h: number, image: HTMLImageElement | null) {
  if (image) {
    const iw = image.naturalWidth || image.width || 1
    const ih = image.naturalHeight || image.height || 1
    const scale = Math.max(w / iw, h / ih)
    const sw = w / scale
    const sh = h / scale
    const sx = (iw - sw) * 0.5
    const sy = (ih - sh) * 0.5
    ctx.drawImage(image, sx, sy, sw, sh, 0, 0, w, h)
  } else {
    const gradient = ctx.createLinearGradient(0, 0, w, h)
    gradient.addColorStop(0, '#263544')
    gradient.addColorStop(0.52, '#45515d')
    gradient.addColorStop(1, '#7d695b')
    ctx.fillStyle = gradient
    ctx.fillRect(0, 0, w, h)
    const light = ctx.createRadialGradient(w * 0.72, h * 0.22, 0, w * 0.72, h * 0.22, w * 0.58)
    light.addColorStop(0, 'rgba(255,225,183,.36)')
    light.addColorStop(1, 'rgba(255,225,183,0)')
    ctx.fillStyle = light
    ctx.fillRect(0, 0, w, h)
  }
  const shade = ctx.createLinearGradient(0, 0, 0, h)
  shade.addColorStop(0, 'rgba(10,14,19,.20)')
  shade.addColorStop(0.5, 'rgba(10,14,19,.08)')
  shade.addColorStop(1, 'rgba(10,14,19,.34)')
  ctx.fillStyle = shade
  ctx.fillRect(0, 0, w, h)
}

function draw() {
  const canvas = canvasRef.value
  if (!canvas) return
  const w = props.width
  const h = props.height
  if (canvas.width !== w) canvas.width = w
  if (canvas.height !== h) canvas.height = h
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  ctx.save()
  ctx.clearRect(0, 0, w, h)
  const image = props.backgroundUrl ? getLoadedImage(props.backgroundUrl) : null
  drawBackground(ctx, w, h, image)
  drawYear(ctx, w, h, year.value, true)
  ctx.restore()
}

function loadBackground() {
  const version = ++backgroundVersion
  if (!props.backgroundUrl || getLoadedImage(props.backgroundUrl)) {
    scheduleDraw()
    return
  }
  void loadImage(props.backgroundUrl).then(() => {
    if (version === backgroundVersion) scheduleDraw()
  })
}

watch(
  () => [props.style, props.text, props.backgroundUrl, props.width, props.height],
  () => {
    loadBackground()
    scheduleDraw()
  },
  { deep: true },
)

onMounted(() => {
  loadBackground()
  scheduleDraw()
})

onBeforeUnmount(() => {
  if (raf) cancelAnimationFrame(raf)
})
</script>

<template>
  <canvas ref="canvasRef" class="style-preview" :width="width" :height="height" />
</template>
