import type {
  ColorOrder,
  LayoutMetrics,
  LayoutResult,
  LayoutState,
  PhotoRecord,
  Placement,
  ProjectSnapshot,
} from '@/types'

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value))
}

function hashSeed(seed: number): () => number {
  let value = seed >>> 0
  return () => {
    value += 0x6d2b79f5
    let result = value
    result = Math.imul(result ^ (result >>> 15), result | 1)
    result ^= result + Math.imul(result ^ (result >>> 7), result | 61)
    return ((result ^ (result >>> 14)) >>> 0) / 4294967296
  }
}

function shuffle<T>(items: T[], seed: number): T[] {
  const result = [...items]
  const random = hashSeed(seed)
  for (let i = result.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1))
    ;[result[i], result[j]] = [result[j], result[i]]
  }
  return result
}

function hueFromHex(hex: string): number {
  const match = /^#?([0-9a-f]{6})$/i.exec(hex || '')
  if (!match) return 0
  const value = parseInt(match[1], 16)
  const r = ((value >> 16) & 255) / 255
  const g = ((value >> 8) & 255) / 255
  const b = (value & 255) / 255
  const max = Math.max(r, g, b)
  const min = Math.min(r, g, b)
  const delta = max - min
  if (delta === 0) return 0
  let hue = 0
  if (max === r) hue = ((g - b) / delta) % 6
  else if (max === g) hue = (b - r) / delta + 2
  else hue = (r - g) / delta + 4
  return (hue * 60 + 360) % 360
}

function orderedPhotos(photos: PhotoRecord[], layout: LayoutState, variant: number): PhotoRecord[] {
  let result: PhotoRecord[]
  const order: ColorOrder = layout.colorOrder
  if (order === 'manual') {
    result = [...photos]
  } else if (order === 'random') {
    result = shuffle(photos, layout.seed + variant * 1009)
  } else {
    result = [...photos]
    if (order === 'warm-cool') {
      result.sort((a, b) => {
        const delta = (a.warmth ?? 0) - (b.warmth ?? 0)
        if (Math.abs(delta) > 0.025) return delta
        return (a.brightness ?? 0.5) - (b.brightness ?? 0.5)
      })
    } else if (order === 'brightness') {
      result.sort((a, b) => (a.brightness ?? 0.5) - (b.brightness ?? 0.5))
    } else if (order === 'time') {
      result.sort((a, b) => {
        const ta = a.capturedAt || ''
        const tb = b.capturedAt || ''
        if (ta && tb && ta !== tb) return ta.localeCompare(tb)
        return a.name.localeCompare(b.name, 'zh-CN', { numeric: true })
      })
    } else if (order === 'cluster') {
      result.sort((a, b) => {
        const ha = hueFromHex(a.palette?.[0] || '#888888')
        const hb = hueFromHex(b.palette?.[0] || '#888888')
        const sa = a.saturation ?? 0.5
        const sb = b.saturation ?? 0.5
        if (sa < 0.12 && sb >= 0.12) return -1
        if (sb < 0.12 && sa >= 0.12) return 1
        if (Math.abs(ha - hb) > 8) return ha - hb
        return (a.brightness ?? 0.5) - (b.brightness ?? 0.5)
      })
    }
  }
  if (layout.reverse) result.reverse()
  return result
}

function distributeCounts(total: number, weights: number[]): number[] {
  if (!weights.length) return []
  const normalizedTotal = weights.reduce((sum, item) => sum + item, 0)
  const raw = weights.map((weight) => (weight / normalizedTotal) * total)
  const counts = raw.map((value) => Math.max(1, Math.floor(value)))
  let used = counts.reduce((sum, value) => sum + value, 0)
  while (used < total) {
    let best = 0
    let bestRemainder = -1
    raw.forEach((value, index) => {
      const remainder = value - Math.floor(value)
      if (remainder > bestRemainder) {
        bestRemainder = remainder
        best = index
      }
    })
    counts[best] += 1
    raw[best] = -100
    used += 1
  }
  while (used > total) {
    let best = -1
    let bestCount = 1
    counts.forEach((count, index) => {
      if (count > bestCount) {
        bestCount = count
        best = index
      }
    })
    if (best < 0) break
    counts[best] -= 1
    used -= 1
  }
  return counts
}

function area<T>(items: T[], counts: number[]): T[][] {
  const result: T[][] = []
  let cursor = 0
  counts.forEach((count) => {
    result.push(items.slice(cursor, cursor + count))
    cursor += count
  })
  return result
}

function columnWidthWeights(count: number, variant: number): number[] {
  const patterns = [
    [1.04, 0.88, 1.12, 0.94, 1.08, 0.9, 1.02, 0.86, 1.1, 0.95, 1.06, 0.92],
    [0.9, 1.12, 0.95, 1.07, 0.86, 1.08, 1.0, 1.14, 0.92, 1.04, 0.88, 1.08],
    [1.12, 1.0, 0.86, 1.1, 0.94, 1.05, 0.84, 1.12, 1.0, 0.9, 1.08, 1.02],
  ]
  const pattern = patterns[Math.abs(variant) % patterns.length]
  const raw = Array.from({ length: count }, (_, index) => pattern[index % pattern.length])
  const sum = raw.reduce((total, item) => total + item, 0)
  return raw.map((item) => item / sum)
}

function basePlacement(photo: PhotoRecord, cropMap: Map<string, Placement>): Placement {
  const previous = cropMap.get(photo.id)
  return {
    photoId: photo.id,
    x: 0,
    y: 0,
    w: 0,
    h: 0,
    zone: 'top',
    locked: Boolean(previous?.locked),
    crop: previous
      ? {
          zoom: Math.max(1, Number(previous.crop?.zoom) || 1),
          x: clamp(Number(previous.crop?.x) || 0.5, 0, 1),
          y: clamp(Number(previous.crop?.y) || 0.5, 0, 1),
        }
      : { zoom: 1, x: 0.5, y: 0.5 },
    visible: 1,
  }
}

function zoneFor(y: number, h: number): string {
  const center = y + h / 2
  if (center < 0.38) return 'top'
  if (center > 0.62) return 'bottom'
  return 'middle'
}

interface Region {
  x: number
  y: number
  w: number
  h: number
}

function buildMosaicRegion(
  ordered: PhotoRecord[],
  canvasAspect: number,
  variant: number,
  cropMap: Map<string, Placement>,
  region: Region,
  zoneName?: string,
): Placement[] {
  const total = ordered.length
  const offsets = [0, -1, 1, 2]
  const regionAspect = Math.max(0.25, (region.w * canvasAspect) / Math.max(0.001, region.h))
  const targetColumns = Math.round(Math.sqrt(total * regionAspect * 0.9))
  const columns = clamp(targetColumns + (offsets[Math.abs(variant) % offsets.length] || 0), 1, Math.min(total, 16))
  const widthWeights = columnWidthWeights(columns, variant)
  const counts = distributeCounts(total, widthWeights)
  const groups = area(ordered, counts)
  const result: Placement[] = []
  let xCursor = 0
  groups.forEach((group, columnIndex) => {
    const columnWidth = columnIndex === groups.length - 1 ? 1 - xCursor : widthWeights[columnIndex]
    const invAspectSum = group.reduce((sum, photo) => sum + 1 / Math.max(0.2, photo.aspect || 1), 0)
    let yCursor = 0
    group.forEach((photo, photoIndex) => {
      const isLast = photoIndex === group.length - 1
      const height = isLast
        ? 1 - yCursor
        : (1 / Math.max(0.2, photo.aspect || 1)) / Math.max(0.001, invAspectSum)
      const placement = basePlacement(photo, cropMap)
      placement.x = region.x + xCursor * region.w
      placement.y = region.y + yCursor * region.h
      placement.w = columnWidth * region.w
      placement.h = height * region.h
      placement.zone = zoneName || zoneFor(placement.y, placement.h)
      result.push(placement)
      yCursor += height
    })
    xCursor += columnWidth
  })
  return result
}

function buildRowsRegion(
  ordered: PhotoRecord[],
  canvasAspect: number,
  variant: number,
  cropMap: Map<string, Placement>,
  region: Region,
  zoneName?: string,
): Placement[] {
  const total = ordered.length
  if (total === 1) {
    const placement = basePlacement(ordered[0], cropMap)
    placement.x = region.x
    placement.y = region.y
    placement.w = region.w
    placement.h = region.h
    placement.zone = zoneName || 'row'
    return [placement]
  }
  const offsets = [0, 1, -1, 2]
  const regionAspect = Math.max(0.25, (region.w * canvasAspect) / Math.max(0.001, region.h))
  const targetRows = Math.round(Math.sqrt(total / regionAspect * 0.95))
  const rows = clamp(targetRows + (offsets[Math.abs(variant) % offsets.length] || 0), 1, Math.min(total, 14))
  const rowBaseWeights = Array.from({ length: rows }, (_, index) => {
    const phase = ((index % 4) - 1.5) * 0.035
    return 1 + phase * (variant % 2 === 0 ? 1 : -1)
  })
  const counts = distributeCounts(total, rowBaseWeights)
  const groups = area(ordered, counts)
  const result: Placement[] = []
  groups.forEach((group, rowIndex) => {
    const rowHeight = 1 / groups.length
    const yCursor = rowIndex * rowHeight
    const aspects = group.map((photo) => Math.max(0.2, photo.aspect || 1))
    const aspectSum = Math.max(0.001, aspects.reduce((sum, item) => sum + item, 0))
    let xCursor = 0
    group.forEach((photo, photoIndex) => {
      const isLast = photoIndex === group.length - 1
      const width = isLast
        ? 1 - xCursor
        : aspects[photoIndex] / aspectSum
      const placement = basePlacement(photo, cropMap)
      placement.x = region.x + xCursor * region.w
      placement.y = region.y + yCursor * region.h
      placement.w = width * region.w
      placement.h = rowHeight * region.h
      placement.zone =
        zoneName || (rowIndex < rows * 0.34 ? 'top' : rowIndex > rows * 0.66 ? 'bottom' : 'middle')
      result.push(placement)
      xCursor += width
    })
  })
  return result
}

function buildMosaic(
  ordered: PhotoRecord[],
  canvasAspect: number,
  variant: number,
  cropMap: Map<string, Placement>,
): Placement[] {
  const total = ordered.length
  const offsets = [0, -1, 1, 2]
  const targetColumns = Math.round(Math.sqrt(total * Math.max(0.3, canvasAspect) * 0.9))
  const columns = clamp(targetColumns + (offsets[Math.abs(variant) % offsets.length] || 0), 1, Math.min(total, 16))
  const widthWeights = columnWidthWeights(columns, variant)
  const counts = distributeCounts(total, widthWeights)
  const groups = area(ordered, counts)
  const result: Placement[] = []
  let xCursor = 0
  groups.forEach((group, columnIndex) => {
    const columnWidth = columnIndex === groups.length - 1 ? 1 - xCursor : widthWeights[columnIndex]
    const invAspectSum = group.reduce((sum, photo) => sum + 1 / Math.max(0.2, photo.aspect || 1), 0)
    let yCursor = 0
    group.forEach((photo, photoIndex) => {
      const isLast = photoIndex === group.length - 1
      const height = isLast
        ? 1 - yCursor
        : (1 / Math.max(0.2, photo.aspect || 1)) / Math.max(0.001, invAspectSum)
      const placement = basePlacement(photo, cropMap)
      placement.x = xCursor
      placement.y = yCursor
      placement.w = columnWidth
      placement.h = height
      placement.zone = zoneFor(yCursor, height)
      result.push(placement)
      yCursor += height
    })
    xCursor += columnWidth
  })
  return result
}

function buildRows(
  ordered: PhotoRecord[],
  canvasAspect: number,
  variant: number,
  cropMap: Map<string, Placement>,
): Placement[] {
  const total = ordered.length
  const offsets = [0, 1, -1, 2]
  const targetRows = Math.round(Math.sqrt(total / Math.max(0.4, canvasAspect) * 0.78))
  const rows = clamp(targetRows + (offsets[Math.abs(variant) % offsets.length] || 0), 1, Math.min(total, 14))
  const rowBaseWeights = Array.from({ length: rows }, (_, index) => {
    const phase = ((index % 4) - 1.5) * 0.035
    return 1 + phase * (variant % 2 === 0 ? 1 : -1)
  })
  const counts = distributeCounts(total, rowBaseWeights)
  const groups = area(ordered, counts)
  const rowHeightWeights = groups.map((group) => {
    const aspectSum = group.reduce((sum, photo) => sum + Math.max(0.2, photo.aspect || 1), 0)
    return 1 / Math.max(0.2, aspectSum)
  })
  const weightSum = rowHeightWeights.reduce((sum, item) => sum + item, 0)
  const normalizedHeights = rowHeightWeights.map((weight) => weight / weightSum)
  const result: Placement[] = []
  let yCursor = 0
  groups.forEach((group, rowIndex) => {
    const rowHeight = rowIndex === groups.length - 1 ? 1 - yCursor : normalizedHeights[rowIndex]
    let xCursor = 0
    group.forEach((photo, photoIndex) => {
      const isLast = photoIndex === group.length - 1
      const width = isLast
        ? 1 - xCursor
        : (rowHeight * Math.max(0.2, photo.aspect || 1)) / Math.max(0.2, canvasAspect)
      const placement = basePlacement(photo, cropMap)
      placement.x = xCursor
      placement.y = yCursor
      placement.w = width
      placement.h = rowHeight
      placement.zone = rowIndex < rows * 0.34 ? 'top' : rowIndex > rows * 0.66 ? 'bottom' : 'middle'
      result.push(placement)
      xCursor += width
    })
    yCursor += rowHeight
  })
  return result
}

type RectWindow = { x: number; y: number; w: number; h: number }

const DIGIT_SEGMENTS: Record<string, string> = {
  '0': 'abcedf',
  '1': 'bc',
  '2': 'abged',
  '3': 'abgcd',
  '4': 'fgbc',
  '5': 'afgcd',
  '6': 'afgecd',
  '7': 'abc',
  '8': 'abcdefg',
  '9': 'abfgcd',
}

function insideEstimatedGlyph(x: number, y: number, year: ProjectSnapshot['year']): boolean {
  const x0 = year.x - year.width / 2
  const y0 = year.y - year.height / 2
  const u = (x - x0) / Math.max(0.001, year.width)
  const v = (y - y0) / Math.max(0.001, year.height)
  if (u < 0 || u > 1 || v < 0 || v > 1) return false
  const glyph = year.style.glyph
  // Canvas mock uses a conservative block for font glyphs. The native engine
  // samples the real distance-field renderer for their exact counters.
  if (glyph !== 'square' && glyph !== 'seven') return true
  const chars = [...(year.text || '2026')]
  const index = Math.min(chars.length - 1, Math.floor(u * chars.length))
  const active = DIGIT_SEGMENTS[chars[index]]
  if (!active) return false
  const localU = u * chars.length - index
  const tx = glyph === 'seven' ? 0.18 : 0.23
  const ty = glyph === 'seven' ? 0.17 : 0.21
  const top = v <= ty
  const middle = Math.abs(v - 0.5) <= ty / 2
  const bottom = v >= 1 - ty
  const upper = v > ty * 0.55 && v < 0.5 + ty / 2
  const lower = v > 0.5 - ty / 2 && v < 1 - ty * 0.55
  const left = localU <= tx
  const right = localU >= 1 - tx
  return (
    (active.includes('a') && top) ||
    (active.includes('g') && middle) ||
    (active.includes('d') && bottom) ||
    (active.includes('f') && left && upper) ||
    (active.includes('b') && right && upper) ||
    (active.includes('e') && left && lower) ||
    (active.includes('c') && right && lower)
  )
}

function yearBandFor(year: ProjectSnapshot['year']): { y0: number; y1: number } {
  return {
    y0: clamp(year.y - year.height / 2 - 0.003, 0, 1),
    y1: clamp(year.y + year.height / 2 + 0.003, 0, 1),
  }
}

function maskWindowsInBand(year: ProjectSnapshot['year']): RectWindow[] {
  const { y0, y1 } = yearBandFor(year)
  const bandHeight = y1 - y0
  if (bandHeight <= 1e-6) return []
  const nx = 64
  const ny = clamp(Math.round(bandHeight * 128), 18, 36)
  const dx = 1 / nx
  const dy = bandHeight / ny
  const cellClear = (ix: number, iy: number): boolean => {
    for (const fx of [0.15, 0.5, 0.85]) {
      const x = (ix + fx) * dx
      for (const fy of [0.15, 0.5, 0.85]) {
        const y = y0 + (iy + fy) * dy
        if (insideEstimatedGlyph(x, y, year)) return false
      }
    }
    return true
  }
  const opened = new Map<string, { start: number; run: [number, number] }>()
  const raw: RectWindow[] = []
  for (let ix = 0; ix < nx; ix++) {
    const runs: Array<[number, number]> = []
    let start: number | null = null
    for (let iy = 0; iy <= ny; iy++) {
      const visible = iy < ny ? cellClear(ix, iy) : false
      if (visible && start === null) start = iy
      else if (!visible && start !== null) {
        runs.push([start, iy])
        start = null
      }
    }
    const current = new Set(runs.map(([a, b]) => `${a}:${b}`))
    for (const [key, value] of Array.from(opened.entries())) {
      if (current.has(key)) continue
      opened.delete(key)
      raw.push({
        x: value.start * dx,
        y: y0 + value.run[0] * dy,
        w: (ix - value.start) * dx,
        h: (value.run[1] - value.run[0]) * dy,
      })
    }
    for (const run of runs) {
      const key = `${run[0]}:${run[1]}`
      if (!opened.has(key)) opened.set(key, { start: ix, run })
    }
  }
  for (const [key, value] of opened.entries()) {
    void key
    raw.push({
      x: value.start * dx,
      y: y0 + value.run[0] * dy,
      w: (nx - value.start) * dx,
      h: (value.run[1] - value.run[0]) * dy,
    })
  }
  const pad = 0.0022
  return raw
    .map((rect) => ({
      x: rect.x + pad,
      y: rect.y + pad,
      w: rect.w - pad * 2,
      h: rect.h - pad * 2,
    }))
    .filter((rect) => rect.w >= 0.012 && rect.h >= 0.012 && rect.w * rect.h >= 0.0018)
}

function selectCenterWindows(
  windows: RectWindow[],
  ordered: PhotoRecord[],
  canvasAspect: number,
): RectWindow[] {
  const count = ordered.length
  if (!windows.length || count < 3) return []
  let maxCenter = Math.min(windows.length, count - 2)
  if (count >= 5) maxCenter = Math.min(maxCenter, Math.max(1, Math.round(count * 0.22)))
  if (maxCenter <= 0) return []
  const averageAspect =
    ordered.reduce((sum, photo) => sum + Math.max(0.2, photo.aspect || 1), 0) / count
  const scored = windows
    .map((window) => {
      const boxAspect = (window.w * canvasAspect) / Math.max(0.001, window.h)
      const cropLoss =
        1 -
        Math.min(
          averageAspect / Math.max(0.001, boxAspect),
          boxAspect / Math.max(0.001, averageAspect),
        )
      return {
        window,
        score: window.w * window.h * (1 - 0.5 * Math.max(0, cropLoss)),
      }
    })
    .sort((a, b) => b.score - a.score)
  const chosen = scored.slice(0, maxCenter).map((item) => item.window)
  chosen.sort((a, b) => a.x - b.x || a.y - b.y)
  return chosen
}

function zoneCountsAroundBand(total: number, y0: number, y1: number): [number, number] {
  if (total <= 0) return [0, 0]
  const topHeight = clamp(y0, 0, 1)
  const bottomHeight = clamp(1 - y1, 0, 1)
  const topUsable = topHeight >= 0.035
  const bottomUsable = bottomHeight >= 0.035
  if (!topUsable && !bottomUsable) {
    return total === 1 ? [1, 0] : [Math.ceil(total / 2), Math.floor(total / 2)]
  }
  if (total === 1) {
    if (topUsable && bottomUsable) return topHeight >= bottomHeight ? [1, 0] : [0, 1]
    return topUsable ? [1, 0] : [0, 1]
  }
  if (!bottomUsable) return [total, 0]
  if (!topUsable) return [0, total]
  const top = clamp(Math.round((total * topHeight) / (topHeight + bottomHeight)), 1, total - 1)
  return [top, total - top]
}

function buildAvoidingLayout(
  assigned: PhotoRecord[],
  snapshot: ProjectSnapshot,
  canvasAspect: number,
  variant: number,
  cropMap: Map<string, Placement>,
): Placement[] {
  const { y0, y1 } = yearBandFor(snapshot.year)
  const windows = selectCenterWindows(maskWindowsInBand(snapshot.year), assigned, canvasAspect)
  const remaining = [...assigned]
  const centerPhotos: PhotoRecord[] = []
  for (const window of windows) {
    const position = clamp(
      Math.round(window.x * remaining.length - 0.5),
      0,
      remaining.length - 1,
    )
    centerPhotos.push(remaining.splice(position, 1)[0])
  }
  const [topCount, bottomCount] = zoneCountsAroundBand(remaining.length, y0, y1)
  const builder = snapshot.layout.mode === 'rows' ? buildRowsRegion : buildMosaicRegion
  const results: Placement[] = []
  if (topCount > 0) {
    results.push(
      ...builder(
        remaining.slice(0, topCount),
        canvasAspect,
        variant,
        cropMap,
        { x: 0, y: 0, w: 1, h: y0 },
        'top',
      ),
    )
  }
  if (bottomCount > 0) {
    results.push(
      ...builder(
        remaining.slice(topCount, topCount + bottomCount),
        canvasAspect,
        variant,
        cropMap,
        { x: 0, y: y1, w: 1, h: 1 - y1 },
        'bottom',
      ),
    )
  }
  windows.forEach((window, index) => {
    const placement = basePlacement(centerPhotos[index], cropMap)
    placement.x = window.x
    placement.y = window.y
    placement.w = window.w
    placement.h = window.h
    placement.zone = 'middle'
    results.push(placement)
  })
  return results
}

function estimateVisibility(placements: Placement[], snapshot: ProjectSnapshot, avoidYear: boolean): void {
  if (!avoidYear) {
    placements.forEach((placement) => {
      placement.visible = 1
    })
    return
  }
  const year = snapshot.year
  const yx0 = year.x - year.width / 2
  const yx1 = year.x + year.width / 2
  const yy0 = year.y - year.height / 2
  const yy1 = year.y + year.height / 2
  placements.forEach((placement) => {
    const overlapW = Math.max(0, Math.min(placement.x + placement.w, yx1) - Math.max(placement.x, yx0))
    const overlapH = Math.max(0, Math.min(placement.y + placement.h, yy1) - Math.max(placement.y, yy0))
    const overlapRatio = (overlapW * overlapH) / Math.max(0.0001, placement.w * placement.h)
    placement.visible = clamp(1 - overlapRatio * 0.68, 0.12, 1)
  })
}

function metricsFor(
  placements: Placement[],
  photoMap: Map<string, PhotoRecord>,
  canvasAspect: number,
  scoreBoost = 0,
): LayoutMetrics {
  let cropSum = 0
  let maxCrop = 0
  let hiddenCount = 0
  placements.forEach((placement) => {
    const photo = photoMap.get(placement.photoId)
    const boxRatio = (placement.w * canvasAspect) / Math.max(0.0001, placement.h)
    const photoRatio = Math.max(0.2, photo?.aspect || 1)
    const crop = 1 - Math.min(photoRatio / boxRatio, boxRatio / photoRatio)
    cropSum += crop
    maxCrop = Math.max(maxCrop, crop)
    if ((placement.visible ?? 1) < 0.16) hiddenCount += 1
  })
  const averageCrop = placements.length ? cropSum / placements.length : 0
  return {
    averageCrop,
    maxCrop,
    hiddenCount,
    score: clamp(100 - averageCrop * 72 - maxCrop * 18 - hiddenCount * 7 + scoreBoost, 0, 100),
  }
}

export function arrangePhotos(
  snapshot: ProjectSnapshot,
  variant = 0,
): LayoutResult {
  const photos = snapshot.photos
  if (!photos.length) return { placements: [], metrics: { averageCrop: 0, maxCrop: 0, hiddenCount: 0, score: 100 } }
  const canvasAspect = Math.max(0.25, snapshot.canvas.width / Math.max(1, snapshot.canvas.height))
  const previousPlacements = snapshot.placements || []
  const previousByPhoto = new Map(previousPlacements.map((placement) => [placement.photoId, placement]))
  const cropMap = new Map(previousByPhoto)
  const ordered = orderedPhotos(photos, snapshot.layout, variant)

  // Locked photos keep their ordinal slot when the same layout variant is recalculated.
  const lockedSlots = new Map<number, PhotoRecord>()
  const photoMap = new Map(photos.map((photo) => [photo.id, photo]))
  previousPlacements.forEach((placement, index) => {
    if (placement.locked && photoMap.has(placement.photoId)) {
      lockedSlots.set(index, photoMap.get(placement.photoId)!)
    }
  })
  const lockedIds = new Set(Array.from(lockedSlots.values()).map((photo) => photo.id))
  const free = ordered.filter((photo) => !lockedIds.has(photo.id))
  const assigned: PhotoRecord[] = []
  let freeCursor = 0
  for (let index = 0; index < photos.length; index++) {
    const locked = lockedSlots.get(index)
    assigned.push(locked ?? free[freeCursor++])
  }

  const placements =
    assigned.length === 1
      ? [
          (() => {
            const p = basePlacement(assigned[0], cropMap)
            p.x = 0
            p.y = 0
            p.w = 1
            p.h = 1
            p.zone = 'middle'
            return p
          })(),
        ]
      : snapshot.layout.mode === 'rows'
        ? buildRows(assigned, canvasAspect, variant, cropMap)
        : buildMosaic(assigned, canvasAspect, variant, cropMap)

  estimateVisibility(placements, snapshot, snapshot.layout.avoidYear)
  const boosted = metricsFor(placements, photoMap, canvasAspect, variant === 2 ? 2.5 : 0)
  const averageCrop = Number((Number(boosted.averageCrop) || 0).toFixed(4))
  const maxCrop = Number((Number(boosted.maxCrop) || 0).toFixed(4))
  return {
    placements,
    metrics: {
      averageCrop,
      maxCrop,
      visibleRatio: Number((placements.reduce((sum, p) => sum + p.visible, 0) / Math.max(1, placements.length)).toFixed(3)),
      hiddenCount: boosted.hiddenCount,
      score: Number(Number(boosted.score || 0).toFixed(1)),
    },
  }
}
