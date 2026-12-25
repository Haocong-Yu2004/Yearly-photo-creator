import type { ImportResult, PhotoRecord, RejectedPhoto } from '@/types'

const DEMO_COUNT = 61
const DIMENSIONS = [
  [640, 427],
  [640, 480],
  [480, 640],
  [640, 360],
  [500, 500],
  [640, 400],
  [480, 600],
  [600, 450],
]

const FALLBACK_PALETTES = [
  ['#1f435d', '#d59c63', '#f0d2aa'],
  ['#2b5f56', '#8fb18b', '#e8c878'],
  ['#5f2e39', '#d87b6a', '#f5cba7'],
  ['#2c3f69', '#7d8bb8', '#f1d7c8'],
  ['#54412f', '#ba8d5e', '#f2e2c7'],
  ['#31585f', '#84a9a2', '#e7ddbb'],
  ['#4c385f', '#b57da6', '#f0c6a9'],
  ['#243c36', '#75937a', '#d9c79d'],
]

function padded(index: number): string {
  return String(index).padStart(2, '0')
}

export function getDemoImageUrl(index: number): string {
  const cycle = ((Math.max(1, index) - 1) % DEMO_COUNT) + 1
  const relative = `${import.meta.env.BASE_URL || './'}demo/${padded(cycle)}.jpg`
  return new URL(relative, window.location.href).href
}

function rgbToHex(r: number, g: number, b: number): string {
  return (
    '#' +
    [r, g, b]
      .map((value) => Math.round(Math.min(255, Math.max(0, value))).toString(16).padStart(2, '0'))
      .join('')
  )
}

interface Analysis {
  width: number
  height: number
  warmth: number
  brightness: number
  saturation: number
  palette: string[]
}

async function analyzeImage(url: string, seed: number): Promise<Analysis> {
  const fallbackDims = DIMENSIONS[seed % DIMENSIONS.length]
  const palette = FALLBACK_PALETTES[seed % FALLBACK_PALETTES.length]
  const fallback: Analysis = {
    width: fallbackDims[0],
    height: fallbackDims[1],
    warmth: ((seed * 37) % 200) / 100 - 1,
    brightness: 0.32 + ((seed * 19) % 55) / 100,
    saturation: 0.36 + ((seed * 13) % 48) / 100,
    palette,
  }
  try {
    const image = new Image()
    image.decoding = 'async'
    const loaded = new Promise<boolean>((resolve) => {
      image.onload = () => resolve(true)
      image.onerror = () => resolve(false)
    })
    image.src = url
    if (!(await loaded) || !image.naturalWidth) return fallback
    const sample = document.createElement('canvas')
    sample.width = 18
    sample.height = 18
    const ctx = sample.getContext('2d', { willReadFrequently: true })
    if (!ctx) return { ...fallback, width: image.naturalWidth, height: image.naturalHeight }
    ctx.drawImage(image, 0, 0, 18, 18)
    const data = ctx.getImageData(0, 0, 18, 18).data
    let rSum = 0
    let gSum = 0
    let bSum = 0
    let brightSum = 0
    let satSum = 0
    const buckets = new Map<string, { r: number; g: number; b: number; count: number }>()
    for (let i = 0; i < data.length; i += 4) {
      if (data[i + 3] < 32) continue
      const r = data[i]
      const g = data[i + 1]
      const b = data[i + 2]
      rSum += r
      gSum += g
      bSum += b
      const max = Math.max(r, g, b)
      const min = Math.min(r, g, b)
      brightSum += (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255
      satSum += max === 0 ? 0 : (max - min) / max
      const key = `${r >> 5}-${g >> 5}-${b >> 5}`
      const bucket = buckets.get(key) || { r: 0, g: 0, b: 0, count: 0 }
      bucket.r += r
      bucket.g += g
      bucket.b += b
      bucket.count += 1
      buckets.set(key, bucket)
    }
    const pixelCount = Math.max(1, data.length / 4)
    const avgR = rSum / pixelCount
    const avgG = gSum / pixelCount
    const avgB = bSum / pixelCount
    const topBuckets = Array.from(buckets.values())
      .sort((a, b) => b.count - a.count)
      .slice(0, 4)
      .map((bucket) => rgbToHex(bucket.r / bucket.count, bucket.g / bucket.count, bucket.b / bucket.count))
    if (topBuckets.length < 3) topBuckets.push(...palette.slice(topBuckets.length))
    return {
      width: image.naturalWidth || fallbackDims[0],
      height: image.naturalHeight || fallbackDims[1],
      warmth: Math.max(-1, Math.min(1, (avgR - avgB) / 128)),
      brightness: Math.max(0.08, Math.min(0.95, brightSum / pixelCount)),
      saturation: Math.max(0.02, Math.min(1, satSum / pixelCount)),
      palette: topBuckets,
    }
  } catch {
    return fallback
  }
}

export async function createDemoImport(count = DEMO_COUNT): Promise<ImportResult> {
  const safeCount = Math.max(1, Math.min(120, Math.round(Number(count) || DEMO_COUNT)))
  const startDate = new Date('2026-01-03T08:20:00').getTime()
  const photos = await Promise.all(
    Array.from({ length: safeCount }, async (_, offset) => {
      const index = offset + 1
      const url = getDemoImageUrl(index)
      const analysis = await analyzeImage(url, index)
      const captured = new Date(startDate + offset * 4.7 * 24 * 3600 * 1000).toISOString()
      const record: PhotoRecord = {
        id: `demo_${padded(index)}`,
        name: `年度瞬间 ${padded(index)}.jpg`,
        path: `demo/${padded(((index - 1) % DEMO_COUNT) + 1)}.jpg`,
        width: analysis.width,
        height: analysis.height,
        thumbUrl: url,
        previewUrl: url,
        warmth: Number(analysis.warmth.toFixed(3)),
        brightness: Number(analysis.brightness.toFixed(3)),
        saturation: Number(analysis.saturation.toFixed(3)),
        aspect: analysis.width / Math.max(1, analysis.height),
        palette: analysis.palette,
        capturedAt: captured,
      }
      return record
    }),
  )
  return { photos, rejected: [], duplicates: [] }
}

export async function importBrowserFiles(files: File[]): Promise<ImportResult> {
  const rejected: RejectedPhoto[] = []
  const valid: Array<{ file: File; url: string }> = []
  const allowed = /\.(jpe?g|png)$/i
  files.forEach((file) => {
    if (!file.type.startsWith('image/') && !allowed.test(file.name)) {
      rejected.push({ path: file.name, name: file.name, reason: '仅支持 JPG 与 PNG 照片' })
      return
    }
    if (!/^image\/(jpeg|png)$/i.test(file.type) && !allowed.test(file.name)) {
      rejected.push({ path: file.name, name: file.name, reason: '该图片格式暂不支持' })
      return
    }
    valid.push({ file, url: URL.createObjectURL(file) })
  })

  const photos: PhotoRecord[] = []
  for (let index = 0; index < valid.length; index++) {
    const { file, url } = valid[index]
    const analysis = await analyzeImage(url, index + 3)
    const ok = analysis.width > 0 && analysis.height > 0
    if (!ok) {
      URL.revokeObjectURL(url)
      rejected.push({ path: file.name, name: file.name, reason: '图片已损坏或无法读取' })
      continue
    }
    const capturedAt =
      file.lastModified > 0 ? new Date(file.lastModified).toISOString() : undefined
    photos.push({
      id: `local_${Date.now()}_${index}_${Math.random().toString(36).slice(2, 7)}`,
      name: file.name,
      path: file.name,
      width: analysis.width,
      height: analysis.height,
      thumbUrl: url,
      previewUrl: url,
      warmth: Number(analysis.warmth.toFixed(3)),
      brightness: Number(analysis.brightness.toFixed(3)),
      saturation: Number(analysis.saturation.toFixed(3)),
      aspect: analysis.width / Math.max(1, analysis.height),
      palette: analysis.palette,
      capturedAt,
      hasAlpha: file.type === 'image/png',
    })
  }
  return { photos, rejected, duplicates: [] }
}
