import type { GlyphKind, YearState, YearStyle } from '@/types'
import { STYLE_GLYPH_FONTS } from '@/data/presets'

interface RGB {
  r: number
  g: number
  b: number
}

interface Span {
  x0: number
  x1: number
}

interface MaskResult {
  canvas: HTMLCanvasElement
  spans: Span[]
}

const layerCache = new Map<string, HTMLCanvasElement>()
const MAX_CACHE_ITEMS = 18

function createCanvas(width: number, height: number): HTMLCanvasElement {
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, Math.ceil(width))
  canvas.height = Math.max(1, Math.ceil(height))
  return canvas
}

function clamp(value: number, min = 0, max = 1): number {
  return Math.min(max, Math.max(min, value))
}

function smoothstep(edge0: number, edge1: number, value: number): number {
  const t = clamp((value - edge0) / Math.max(0.0001, edge1 - edge0))
  return t * t * (3 - 2 * t)
}

export function normalizeHexColor(input: string, fallback = '#f05a32'): string {
  const value = String(input ?? '').trim()
  if (/^#[0-9a-f]{6}$/i.test(value)) return value.toLowerCase()
  if (/^#[0-9a-f]{3}$/i.test(value)) {
    return (
      '#' +
      value
        .slice(1)
        .split('')
        .map((part) => part + part)
        .join('')
        .toLowerCase()
    )
  }
  return fallback
}

function hexToRgb(hex: string): RGB {
  const normalized = normalizeHexColor(hex)
  return {
    r: parseInt(normalized.slice(1, 3), 16),
    g: parseInt(normalized.slice(3, 5), 16),
    b: parseInt(normalized.slice(5, 7), 16),
  }
}

function rgbToCss({ r, g, b }: RGB, alpha = 1): string {
  return `rgba(${Math.round(r)}, ${Math.round(g)}, ${Math.round(b)}, ${clamp(alpha)})`
}

function sampleGradient(stops: RGB[], t: number): RGB {
  if (!stops.length) return { r: 255, g: 255, b: 255 }
  if (stops.length === 1) return stops[0]
  const position = clamp(t) * (stops.length - 1)
  const index = Math.min(stops.length - 2, Math.floor(position))
  const local = position - index
  const a = stops[index]
  const b = stops[index + 1]
  return {
    r: a.r + (b.r - a.r) * local,
    g: a.g + (b.g - a.g) * local,
    b: a.b + (b.b - a.b) * local,
  }
}

const SEGMENT_MAP: Record<string, string[]> = {
  '0': ['a', 'b', 'c', 'd', 'e', 'f'],
  '1': ['b', 'c'],
  '2': ['a', 'b', 'g', 'e', 'd'],
  '3': ['a', 'b', 'g', 'c', 'd'],
  '4': ['f', 'g', 'b', 'c'],
  '5': ['a', 'f', 'g', 'c', 'd'],
  '6': ['a', 'f', 'g', 'e', 'c', 'd'],
  '7': ['a', 'b', 'c'],
  '8': ['a', 'b', 'c', 'd', 'e', 'f', 'g'],
  '9': ['a', 'b', 'c', 'd', 'f', 'g'],
}

function addRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number) {
  if (w <= 0 || h <= 0) return
  ctx.rect(x, y, w, h)
}

function drawSegmentDigit(
  ctx: CanvasRenderingContext2D,
  char: string,
  x: number,
  y: number,
  width: number,
  height: number,
  glyph: 'square' | 'seven',
) {
  const active = SEGMENT_MAP[char]
  if (!active) return
  const t = height * (glyph === 'seven' ? 0.16 : 0.235)
  const gap = height * (glyph === 'seven' ? 0.035 : 0)
  const verticalT = glyph === 'seven' ? t * 0.78 : t
  const mid = height / 2
  ctx.save()
  ctx.translate(x, y)
  ctx.beginPath()
  if (glyph === 'square') {
    if (active.includes('a')) addRect(ctx, 0, 0, width, t)
    if (active.includes('g')) addRect(ctx, 0, mid - t / 2, width, t)
    if (active.includes('d')) addRect(ctx, 0, height - t, width, t)
    if (active.includes('f')) addRect(ctx, 0, 0, t, mid + t / 2)
    if (active.includes('b')) addRect(ctx, width - t, 0, t, mid + t / 2)
    if (active.includes('e')) addRect(ctx, 0, mid - t / 2, t, height - mid + t / 2)
    if (active.includes('c'))
      addRect(ctx, width - t, mid - t / 2, t, height - mid + t / 2)
  } else {
    const upperStart = t + gap
    const upperEnd = mid - t / 2 - gap
    const lowerStart = mid + t / 2 + gap
    const lowerEnd = height - t - gap
    if (active.includes('a')) addRect(ctx, gap, 0, width - 2 * gap, t)
    if (active.includes('g')) addRect(ctx, gap, mid - t / 2, width - 2 * gap, t)
    if (active.includes('d')) addRect(ctx, gap, height - t, width - 2 * gap, t)
    if (active.includes('f')) addRect(ctx, gap, upperStart, verticalT, upperEnd - upperStart)
    if (active.includes('b'))
      addRect(ctx, width - gap - verticalT, upperStart, verticalT, upperEnd - upperStart)
    if (active.includes('e')) addRect(ctx, gap, lowerStart, verticalT, lowerEnd - lowerStart)
    if (active.includes('c'))
      addRect(ctx, width - gap - verticalT, lowerStart, verticalT, lowerEnd - lowerStart)
  }
  ctx.fill()
  ctx.restore()
}

function drawCustomGlyph(
  ctx: CanvasRenderingContext2D,
  text: string,
  rect: { x: number; y: number; w: number; h: number },
  glyph: 'square' | 'seven',
  tracking: number,
): Span[] {
  const chars = [...text]
  const count = Math.max(1, chars.length)
  let cellW = rect.h * (glyph === 'seven' ? 0.62 : 0.7)
  let fontH = rect.h
  const baseGap = fontH * Math.max(0.02, 0.105 + tracking * 1.6)
  let gap = baseGap
  let total = count * cellW + Math.max(0, count - 1) * gap

  if (total > rect.w) {
    const scale = rect.w / total
    fontH *= scale
    cellW *= scale
    gap *= scale
    total = rect.w
  } else if (count > 1) {
    const extra = Math.min(
      (rect.w - total) / (count - 1),
      fontH * (0.22 + Math.max(0, tracking) * 1.4),
    )
    gap += extra
    total = count * cellW + (count - 1) * gap
  }

  let cursor = rect.x + (rect.w - total) / 2
  const y = rect.y + (rect.h - fontH) / 2
  const spans: Span[] = []
  ctx.fillStyle = '#fff'
  chars.forEach((char, index) => {
    const digitX = cursor + index * (cellW + gap)
    drawSegmentDigit(ctx, char, digitX, y, cellW, fontH, glyph)
    spans.push({ x0: digitX, x1: digitX + cellW })
  })
  return spans
}

function fontFamilyFor(glyph: GlyphKind): string {
  if (glyph === 'sans') return STYLE_GLYPH_FONTS.sans
  if (glyph === 'rounded') return STYLE_GLYPH_FONTS.rounded
  if (glyph === 'serif') return STYLE_GLYPH_FONTS.serif
  if (glyph === 'slab') return STYLE_GLYPH_FONTS.slab
  return STYLE_GLYPH_FONTS.sans
}

function drawFontGlyph(
  ctx: CanvasRenderingContext2D,
  text: string,
  rect: { x: number; y: number; w: number; h: number },
  style: YearStyle,
): Span[] {
  const chars = [...text]
  const family = fontFamilyFor(style.glyph)
  const basePx = 100
  const baseTracking = style.tracking * basePx
  const weightX = clamp(style.weight ?? 1, 0.72, 1.25)
  ctx.font = `400 ${basePx}px ${family}`
  ctx.textBaseline = 'alphabetic'
  ctx.textAlign = 'left'
  ctx.fillStyle = '#fff'

  const metrics = chars.map((char) => ctx.measureText(char))
  const widths = metrics.map((metric) => metric.width * weightX)
  let maxAscent = 0
  let maxDescent = 0
  metrics.forEach((metric) => {
    maxAscent = Math.max(maxAscent, metric.actualBoundingBoxAscent || basePx * 0.74)
    maxDescent = Math.max(maxDescent, metric.actualBoundingBoxDescent || basePx * 0.02)
  })
  const naturalWidth = widths.reduce((sum, width) => sum + width, 0) + baseTracking * Math.max(0, chars.length - 1)
  const naturalHeight = Math.max(1, maxAscent + maxDescent)
  const scale = Math.min(rect.w / Math.max(1, naturalWidth), rect.h / naturalHeight)

  const finalFont = basePx * scale
  const totalWidth =
    (widths.reduce((sum, width) => sum + width, 0) + baseTracking * Math.max(0, chars.length - 1)) *
    scale
  let cursor = rect.x + (rect.w - totalWidth) / 2
  const baseline = rect.y + (rect.h - naturalHeight * scale) / 2 + maxAscent * scale
  const spans: Span[] = []

  ctx.font = `400 ${finalFont}px ${family}`
  chars.forEach((char, index) => {
    const width = widths[index] * scale
    ctx.save()
    ctx.translate(cursor, baseline)
    ctx.scale(weightX, 1)
    ctx.fillText(char, 0, 0)
    ctx.restore()
    spans.push({ x0: cursor, x1: cursor + width })
    cursor += width + baseTracking * scale
  })
  return spans
}

function buildBaseMask(
  text: string,
  style: YearStyle,
  targetW: number,
  targetH: number,
  pad: number,
): MaskResult {
  const canvas = createCanvas(targetW + pad * 2, targetH + pad * 2)
  const ctx = canvas.getContext('2d', { willReadFrequently: true })!
  const rect = { x: pad, y: pad, w: targetW, h: targetH }
  let spans: Span[]
  if (style.glyph === 'square' || style.glyph === 'seven') {
    spans = drawCustomGlyph(ctx, text, rect, style.glyph, style.tracking ?? 0)
  } else {
    spans = drawFontGlyph(ctx, text, rect, style)
  }
  return { canvas, spans }
}

function expandMask(base: HTMLCanvasElement, radius: number): HTMLCanvasElement {
  const canvas = createCanvas(base.width, base.height)
  const ctx = canvas.getContext('2d')!
  if (radius < 0.6) {
    ctx.drawImage(base, 0, 0)
    return canvas
  }
  const steps = Math.max(16, Math.ceil(radius * 4))
  for (const ring of [1, 0.66, 0.34]) {
    for (let i = 0; i < steps; i++) {
      const angle = (i / steps) * Math.PI * 2
      ctx.drawImage(base, Math.cos(angle) * radius * ring, Math.sin(angle) * radius * ring)
    }
  }
  ctx.drawImage(base, 0, 0)
  return canvas
}

function ringFromMask(expanded: HTMLCanvasElement, base: HTMLCanvasElement): HTMLCanvasElement {
  const canvas = createCanvas(expanded.width, expanded.height)
  const ctx = canvas.getContext('2d', { willReadFrequently: true })!
  ctx.drawImage(expanded, 0, 0)
  ctx.globalCompositeOperation = 'destination-out'
  ctx.drawImage(base, 0, 0)
  return canvas
}

function buildGradientLut(colors: string[]): Uint8ClampedArray {
  const stops = (colors.length ? colors : ['#ffffff']).map(hexToRgb)
  const lut = new Uint8ClampedArray(256 * 3)
  for (let i = 0; i < 256; i++) {
    const color = sampleGradient(stops, i / 255)
    lut[i * 3] = color.r
    lut[i * 3 + 1] = color.g
    lut[i * 3 + 2] = color.b
  }
  return lut
}

function projectionBounds(spans: Span[], targetY: number, targetH: number, dx: number, dy: number) {
  let min = Number.POSITIVE_INFINITY
  let max = Number.NEGATIVE_INFINITY
  spans.forEach((span) => {
    const corners = [
      [span.x0, targetY],
      [span.x1, targetY],
      [span.x0, targetY + targetH],
      [span.x1, targetY + targetH],
    ]
    corners.forEach(([x, y]) => {
      const projection = x * dx + y * dy
      min = Math.min(min, projection)
      max = Math.max(max, projection)
    })
  })
  return { min, max: Math.max(min + 1, max) }
}

function processMask(
  mask: HTMLCanvasElement,
  style: YearStyle,
  spans: Span[],
  targetW: number,
  targetH: number,
  pad: number,
  forceSolid?: string,
): HTMLCanvasElement {
  const width = mask.width
  const height = mask.height
  const sourceCtx = mask.getContext('2d', { willReadFrequently: true })!
  const source = sourceCtx.getImageData(0, 0, width, height)
  const src = source.data
  const output = new ImageData(width, height)
  const out = output.data

  const distance = new Uint16Array(width * height)
  const INF = 65000
  for (let i = 0, p = 3; i < distance.length; i++, p += 4) {
    distance[i] = src[p] > 24 ? INF : 0
  }
  for (let y = 1; y < height - 1; y++) {
    const row = y * width
    for (let x = 1; x < width - 1; x++) {
      const i = row + x
      if (!distance[i]) continue
      const best = Math.min(
        distance[i - 1] + 2,
        distance[i - width] + 2,
        distance[i - width - 1] + 3,
        distance[i - width + 1] + 3,
        distance[i],
      )
      distance[i] = best
    }
  }
  for (let y = height - 2; y >= 1; y--) {
    const row = y * width
    for (let x = width - 2; x >= 1; x--) {
      const i = row + x
      if (!distance[i]) continue
      const best = Math.min(
        distance[i + 1] + 2,
        distance[i + width] + 2,
        distance[i + width - 1] + 3,
        distance[i + width + 1] + 3,
        distance[i],
      )
      distance[i] = best
    }
  }

  const colors = forceSolid ? [forceSolid] : style.colors.length ? style.colors : ['#ffffff']
  const globalLut = buildGradientLut(colors)
  const angle = ((style.angle ?? 0) * Math.PI) / 180
  const dx = Math.cos(angle)
  const dy = Math.sin(angle)
  const targetY = pad
  const projected = projectionBounds(spans, targetY, targetH, dx, dy)
  const spanLuts: Uint8ClampedArray[] = []
  const spanBounds = spans.map((span) => {
    const c0 = span.x0 * dx + targetY * dy
    const c1 = span.x0 * dx + (targetY + targetH) * dy
    const c2 = span.x1 * dx + targetY * dy
    const c3 = span.x1 * dx + (targetY + targetH) * dy
    const min = Math.min(c0, c1, c2, c3)
    const max = Math.max(c0, c1, c2, c3)
    return { min, max: Math.max(min + 1, max) }
  })

  if (style.perDigit && colors.length > 1 && spans.length) {
    const stopRgb = colors.map(hexToRgb)
    spans.forEach((_, index) => {
      const startT = spans.length === 1 ? 0 : index / spans.length
      const endT = spans.length === 1 ? 1 : (index + 1) / spans.length
      const localStops =
        colors.length >= spans.length * 2
          ? [stopRgb[index * 2] ?? sampleGradient(stopRgb, startT), stopRgb[index * 2 + 1] ?? sampleGradient(stopRgb, endT)]
          : [sampleGradient(stopRgb, startT), sampleGradient(stopRgb, endT)]
      const lut = new Uint8ClampedArray(256 * 3)
      for (let i = 0; i < 256; i++) {
        const color = sampleGradient(localStops, i / 255)
        lut[i * 3] = color.r
        lut[i * 3 + 1] = color.g
        lut[i * 3 + 2] = color.b
      }
      spanLuts.push(lut)
    })
  }

  const bevel = clamp(style.bevel ?? 0, 0, 2.5)
  const edgeWidth = Math.max(1.5, targetH * 0.072)
  const bevelStrength = Math.min(1.5, bevel)
  const sheen = clamp(style.sheen ?? 0, 0, 1.5)

  for (let y = 1; y < height - 1; y++) {
    const row = y * width
    for (let x = 1; x < width - 1; x++) {
      const i = row + x
      const alpha = src[i * 4 + 3]
      if (alpha === 0) continue
      const oi = i * 4
      const gradientT = (x * dx + y * dy - projected.min) / (projected.max - projected.min)
      let lut = globalLut
      let localT = gradientT
      if (spanLuts.length) {
        let spanIndex = 0
        for (let s = 0; s < spans.length; s++) {
          if (x >= spans[s].x0 && x <= spans[s].x1) {
            spanIndex = s
            break
          }
          if (x > spans[s].x1) spanIndex = Math.min(spans.length - 1, s + 1)
        }
        lut = spanLuts[Math.min(spanLuts.length - 1, spanIndex)]
        const bounds = spanBounds[Math.min(spanBounds.length - 1, spanIndex)]
        localT = (x * dx + y * dy - bounds.min) / (bounds.max - bounds.min)
      }
      const ti = Math.round(clamp(localT) * 255) * 3
      let r = lut[ti]
      let g = lut[ti + 1]
      let b = lut[ti + 2]

      if (sheen > 0) {
        const sheenAxis = clamp((x - pad) / Math.max(1, targetW) * 0.72 + (targetH - (y - pad)) / Math.max(1, targetH) * 0.28)
        const band = Math.exp(-Math.pow((sheenAxis - 0.36) / 0.105, 2))
        const lift = band * sheen * 30
        r = Math.min(255, r + lift)
        g = Math.min(255, g + lift)
        b = Math.min(255, b + lift)
      }

      if (bevel > 0.01) {
        const d = distance[i] / 2
        const edge = 1 - smoothstep(0, edgeWidth, d)
        const rim = 1 - smoothstep(0, Math.max(1, edgeWidth * 0.32), d)
        const gx = (src[(i + 1) * 4 + 3] - src[(i - 1) * 4 + 3]) / 255
        const gy = (src[(i + width) * 4 + 3] - src[(i - width) * 4 + 3]) / 255
        const magnitude = Math.max(0.001, Math.hypot(gx, gy))
        const nx = gx / magnitude
        const ny = gy / magnitude
        const light = clamp(nx * 0.56 + ny * 0.78, -1, 1)
        const innerGradient = edge * bevelStrength
        if (light > 0) {
          const highlight = clamp(innerGradient * light * 0.72 + rim * light * 0.34 * bevelStrength, 0, 1)
          r = r + (255 - r) * highlight
          g = g + (255 - g) * highlight
          b = b + (255 - b) * highlight
        } else {
          const shade = clamp(innerGradient * -light * 0.66 + rim * -light * 0.25 * bevelStrength, 0, 0.88)
          r *= 1 - shade
          g *= 1 - shade
          b *= 1 - shade
        }
        const innerShade = (1 - smoothstep(0, edgeWidth * 2.15, d)) * (1 - edge) * -0.12 * bevelStrength
        const factor = 1 + innerShade
        r *= factor
        g *= factor
        b *= factor
      }

      out[oi] = clamp(r, 0, 255)
      out[oi + 1] = clamp(g, 0, 255)
      out[oi + 2] = clamp(b, 0, 255)
      out[oi + 3] = alpha
    }
  }

  const canvas = createCanvas(width, height)
  canvas.getContext('2d')!.putImageData(output, 0, 0)
  return canvas
}

function paintLayer(
  ctx: CanvasRenderingContext2D,
  source: HTMLCanvasElement,
  dx: number,
  dy: number,
  style: YearStyle,
  targetH: number,
  opacity: number,
  mode: 'shadow' | 'glow' | 'normal',
) {
  ctx.save()
  ctx.globalAlpha = mode === 'normal' ? opacity : opacity * 0.68
  if (mode === 'shadow') {
    const isHard = Boolean(style.hardShadow)
    const strength = clamp(style.shadow ?? 0, 0, 2)
    ctx.shadowColor = isHard
      ? normalizeHexColor(style.hardShadow ?? '#b94d35', '#b94d35')
      : rgbToCss(hexToRgb(style.shadowColor || '#17120e'), 0.72)
    ctx.shadowBlur = isHard ? 0 : targetH * 0.105 * strength
    ctx.shadowOffsetX = targetH * (isHard ? 0.065 : 0.052) * Math.max(0.45, strength)
    ctx.shadowOffsetY = targetH * (isHard ? 0.09 : 0.078) * Math.max(0.45, strength)
    if (mode === 'shadow' && !isHard) ctx.filter = `blur(${Math.max(0.5, targetH * 0.006 * strength)}px)`
  } else if (mode === 'glow') {
    const strength = clamp(style.glow ?? 0, 0, 2)
    const glowColor = normalizeHexColor(style.colors[0] || '#ff6047')
    ctx.shadowColor = rgbToCss(hexToRgb(glowColor), 0.86)
    ctx.shadowBlur = targetH * 0.26 * strength
    ctx.shadowOffsetX = 0
    ctx.shadowOffsetY = 0
  }
  ctx.drawImage(source, dx, dy)
  ctx.restore()
}

function renderYearLayer(width: number, height: number, year: YearState): HTMLCanvasElement {
  const style = year.style
  const targetW = Math.max(2, year.width * width)
  const targetH = Math.max(2, year.height * height)
  const pad = Math.ceil(
    Math.max(
      targetH * 0.36,
      16 + targetH * 0.09 * Math.max(style.shadow ?? 0, style.glow ?? 0.3),
      targetW * 0.025,
    ),
  )
  const base = buildBaseMask(year.text || '2026', style, targetW, targetH, pad)
  const contentW = base.canvas.width
  const contentH = base.canvas.height
  const x0 = (year.x - year.width / 2) * width
  const y0 = (year.y - year.height / 2) * height
  const drawX = Math.round(x0 - pad)
  const drawY = Math.round(y0 - pad)
  const layer = createCanvas(width, height)
  const ctx = layer.getContext('2d')!
  const opacity = clamp(
    (year.opacity ?? 1) * (style.opacity ?? 1),
    0,
    1,
  )
  const strokeValue = clamp(style.stroke ?? 0, 0, 12)
  const strokeRadius = (strokeValue / 100) * targetH
  const hasStroke = strokeValue > 0.05
  let strokeLayer: HTMLCanvasElement | null = null
  let fillLayer: HTMLCanvasElement | null = null
  let primaryLayer: HTMLCanvasElement

  if (hasStroke) {
    const expanded = expandMask(base.canvas, strokeRadius)
    const ring = ringFromMask(expanded, base.canvas)
    strokeLayer = processMask(ring, style, base.spans, targetW, targetH, pad, style.colors[0] || '#ffffff')
  }

  if (style.fill !== 'none') {
    fillLayer = processMask(base.canvas, style, base.spans, targetW, targetH, pad)
  }
  primaryLayer = fillLayer ?? strokeLayer ?? base.canvas

  if (strokeLayer && fillLayer) {
    ctx.save()
    ctx.globalAlpha = opacity
    ctx.drawImage(strokeLayer, drawX, drawY)
    ctx.restore()
  }
  if ((style.glow ?? 0) > 0.02) {
    paintLayer(ctx, primaryLayer, drawX, drawY, style, targetH, opacity, 'glow')
  }
  if ((style.shadow ?? 0) > 0.02) {
    paintLayer(ctx, primaryLayer, drawX, drawY, style, targetH, opacity, 'shadow')
  }
  paintLayer(ctx, primaryLayer, drawX, drawY, style, targetH, opacity, 'normal')

  // Make sure content dimensions are referenced so minifiers keep the computed layout.
  if (contentW < 1 || contentH < 1) return layer
  return layer
}

function cacheKey(width: number, height: number, year: YearState): string {
  const style = year.style
  return [
    width,
    height,
    year.text,
    year.x.toFixed(4),
    year.y.toFixed(4),
    year.width.toFixed(4),
    year.height.toFixed(4),
    year.opacity.toFixed(3),
    style.glyph,
    style.fill,
    style.colors.join(','),
    style.angle,
    style.opacity,
    style.stroke,
    style.tracking,
    style.weight,
    style.shadow,
    style.bevel,
    style.glow,
    style.perDigit ? '1' : '0',
    style.sheen ?? 0,
    style.shadowColor ?? '',
    style.hardShadow ?? '',
  ].join('|')
}

export function getYearLayer(
  width: number,
  height: number,
  year: YearState,
  useCache = true,
): HTMLCanvasElement {
  const safeW = Math.max(1, Math.round(width))
  const safeH = Math.max(1, Math.round(height))
  const key = cacheKey(safeW, safeH, year)
  if (useCache) {
    const cached = layerCache.get(key)
    if (cached) return cached
  }
  const layer = renderYearLayer(safeW, safeH, year)
  if (useCache) {
    if (layerCache.size >= MAX_CACHE_ITEMS) {
      const oldest = layerCache.keys().next().value
      if (oldest) layerCache.delete(oldest)
    }
    layerCache.set(key, layer)
  }
  return layer
}

export function drawYear(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  year: YearState,
  useCache = true,
): void {
  const layer = getYearLayer(width, height, year, useCache)
  ctx.save()
  ctx.drawImage(layer, 0, 0)
  ctx.restore()
}

export function clearYearCache(): void {
  layerCache.clear()
}
