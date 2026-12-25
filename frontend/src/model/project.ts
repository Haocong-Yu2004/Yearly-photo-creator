import type {
  CanvasState,
  CropState,
  ExportFormat,
  PhotoRecord,
  Placement,
  ProjectSnapshot,
  YearState,
  YearStyle,
} from '@/types'
import { BUILTIN_STYLES, clonePreset, getDefaultStyle } from '@/data/presets'

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value))
}

export function cloneSnapshot<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T
}

export function parseAspectRatio(aspect: string, width?: number, height?: number): number {
  const match = /^\s*(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)\s*$/.exec(aspect || '')
  if (match) return Math.max(0.1, Number(match[1]) / Math.max(0.1, Number(match[2])))
  if (width && height) return width / height
  return 1
}

export function dimensionsFor(aspect: string, longEdge: number): { width: number; height: number } {
  const ratio = parseAspectRatio(aspect)
  const edge = Math.max(512, Math.round(longEdge))
  if (ratio >= 1) return { width: edge, height: Math.round(edge / ratio) }
  return { width: Math.round(edge * ratio), height: edge }
}

export function createDefaultYear(year = new Date().getFullYear()): YearState {
  return {
    text: String(year).padStart(4, '0').slice(0, 4),
    x: 0.5,
    y: 0.5,
    width: 0.84,
    height: 0.22,
    styleId: 'classic',
    opacity: 1,
    style: getDefaultStyle(),
  }
}

export function createEmptyProject(year = new Date().getFullYear()): ProjectSnapshot {
  const dims = dimensionsFor('1:1', 4096)
  return {
    version: 1,
    name: '未命名年度摄影',
    canvas: { width: dims.width, height: dims.height, aspect: '1:1' },
    year: createDefaultYear(year),
    layout: {
      mode: 'mosaic',
      avoidYear: true,
      colorOrder: 'warm-cool',
      reverse: false,
      seed: 2026,
    },
    photos: [],
    placements: [],
    export: { format: 'jpg', quality: 95, layer: 'full', longEdge: 4096 },
  }
}

export function normalizeStyle(raw: Partial<YearStyle> | null | undefined, fallbackId = 'classic'): YearStyle {
  const base =
    clonePreset(BUILTIN_STYLES.find((style) => style.id === (raw?.id || fallbackId)) || BUILTIN_STYLES[0]) ||
    getDefaultStyle()
  const colors = Array.isArray(raw?.colors)
    ? raw!.colors.filter((color): color is string => typeof color === 'string' && color.length > 0)
    : base.colors
  return {
    ...base,
    ...raw,
    id: raw?.id || raw?.name || fallbackId,
    name: raw?.name || base.name,
    colors: colors.length ? colors : base.colors,
    angle: Number.isFinite(Number(raw?.angle)) ? Number(raw?.angle) : base.angle,
    opacity: Number.isFinite(Number(raw?.opacity)) ? clamp(Number(raw?.opacity), 0, 1) : base.opacity,
    stroke: Number.isFinite(Number(raw?.stroke)) ? clamp(Number(raw?.stroke), 0, 12) : base.stroke,
    tracking: Number.isFinite(Number(raw?.tracking)) ? clamp(Number(raw?.tracking), -0.04, 0.14) : base.tracking,
    weight: Number.isFinite(Number(raw?.weight)) ? clamp(Number(raw?.weight), 0.72, 1.25) : base.weight,
    shadow: Number.isFinite(Number(raw?.shadow)) ? clamp(Number(raw?.shadow), 0, 2) : base.shadow,
    bevel: Number.isFinite(Number(raw?.bevel)) ? clamp(Number(raw?.bevel), 0, 2.5) : base.bevel,
    glow: Number.isFinite(Number(raw?.glow)) ? clamp(Number(raw?.glow), 0, 2) : base.glow,
    builtin: raw?.builtin ?? base.builtin ?? false,
  }
}

export function normalizeCrop(raw: Partial<CropState> | null | undefined): CropState {
  return {
    zoom: clamp(Number(raw?.zoom) || 1, 1, 6),
    x: clamp(Number.isFinite(Number(raw?.x)) ? Number(raw?.x) : 0.5, 0, 1),
    y: clamp(Number.isFinite(Number(raw?.y)) ? Number(raw?.y) : 0.5, 0, 1),
  }
}

export function normalizeSnapshot(raw: any, year = new Date().getFullYear()): ProjectSnapshot {
  const fallback = createEmptyProject(year)
  if (!raw || typeof raw !== 'object') return fallback
  const source = raw.project && typeof raw.project === 'object' ? raw.project : raw
  const canvasRaw = source.canvas || {}
  const aspect = String(canvasRaw.aspect || fallback.canvas.aspect)
  const width = Math.max(256, Math.round(Number(canvasRaw.width) || fallback.canvas.width))
  const rawHeight = Number(canvasRaw.height)
  const height = Math.max(256, Math.round(rawHeight || (aspect.includes(':') ? dimensionsFor(aspect, width).height : fallback.canvas.height)))
  const yearRaw = source.year || {}
  const styleSource = yearRaw.style || source.yearStyle || source.style || {}
  const styleId = String(yearRaw.styleId || yearRaw.style_id || styleSource.id || 'classic')
  const style = normalizeStyle({ ...styleSource, id: styleSource.id || styleId }, styleId)
  const exportRaw = source.export || {}
  const format: ExportFormat = String(exportRaw.format || 'jpg').toLowerCase() === 'png' ? 'png' : 'jpg'
  const longEdge = Math.max(
    width,
    height,
    Number(exportRaw.longEdge || exportRaw.long_edge) || Math.max(width, height, 4096),
  )
  const photosRaw = Array.isArray(source.photos) ? source.photos : []
  const photos: PhotoRecord[] = photosRaw
    .filter((item: any) => item && typeof item === 'object')
    .map((item: any, index: number) => {
      const pWidth = Math.max(1, Number(item.width) || 1600)
      const pHeight = Math.max(1, Number(item.height) || 1200)
      const palette = Array.isArray(item.palette) && item.palette.length
        ? item.palette.map((color: unknown) => String(color))
        : ['#73808f', '#c7ad92', '#39434d']
      return {
        id: String(item.id || `photo_${index + 1}`),
        name: String(item.name || `照片 ${index + 1}`),
        path: String(item.path || item.name || ''),
        width: pWidth,
        height: pHeight,
        thumbUrl: String(item.thumbUrl || item.thumb_url || item.thumb || item.previewUrl || item.preview_url || ''),
        previewUrl: String(item.previewUrl || item.preview_url || item.preview || item.thumbUrl || item.thumb_url || ''),
        warmth: clamp(Number(item.warmth) || 0, -1, 1),
        brightness: clamp(Number(item.brightness) || 0.5, 0, 1),
        saturation: clamp(Number(item.saturation) || 0.5, 0, 1),
        aspect: Number(item.aspect) > 0.05 ? Number(item.aspect) : pWidth / pHeight,
        palette,
        capturedAt: item.capturedAt || item.captured_at || undefined,
        isDuplicate: Boolean(item.isDuplicate || item.is_duplicate),
        hasAlpha: Boolean(item.hasAlpha || item.has_alpha),
      }
    })
  const photoIds = new Set(photos.map((photo) => photo.id))
  const placementsRaw = Array.isArray(source.placements) ? source.placements : []
  const placements: Placement[] = placementsRaw
    .filter((item: any) => item && typeof item === 'object' && photoIds.has(String(item.photoId || item.photo_id)))
    .map((item: any) => ({
      photoId: String(item.photoId || item.photo_id),
      x: Number(item.x) || 0,
      y: Number(item.y) || 0,
      w: Number(item.w || item.width) || 0.1,
      h: Number(item.h || item.height) || 0.1,
      zone: String(item.zone || 'middle'),
      locked: Boolean(item.locked),
      crop: normalizeCrop(item.crop),
      visible: Number.isFinite(Number(item.visible)) ? clamp(Number(item.visible), 0, 1) : 1,
    }))
  const layoutRaw = source.layout || {}
  const yearText = String(yearRaw.text || fallback.year.text).replace(/\D/g, '').slice(0, 4) || fallback.year.text
  return {
    version: Number(source.version) || 1,
    name: String(source.name || fallback.name),
    canvas: { width, height, aspect },
    year: {
      text: yearText,
      x: clamp(Number.isFinite(Number(yearRaw.x)) ? Number(yearRaw.x) : 0.5, 0.05, 0.95),
      y: clamp(Number.isFinite(Number(yearRaw.y)) ? Number(yearRaw.y) : 0.5, 0.05, 0.95),
      width: clamp(Number(yearRaw.width) || 0.84, 0.25, 0.98),
      height: clamp(Number(yearRaw.height) || 0.22, 0.1, 0.55),
      styleId,
      opacity: clamp(Number.isFinite(Number(yearRaw.opacity)) ? Number(yearRaw.opacity) : 1, 0, 1),
      style,
    },
    layout: {
      mode: layoutRaw.mode === 'rows' ? 'rows' : 'mosaic',
      avoidYear: layoutRaw.avoidYear !== undefined ? Boolean(layoutRaw.avoidYear) : layoutRaw.avoid_year !== false,
      colorOrder: layoutRaw.colorOrder || layoutRaw.color_order || 'warm-cool',
      reverse: Boolean(layoutRaw.reverse),
      seed: Number(layoutRaw.seed) || 2026,
    },
    photos,
    placements,
    export: {
      format,
      quality: clamp(Number(exportRaw.quality) || 95, 40, 100),
      layer: ['full', 'wall', 'year'].includes(String(exportRaw.layer)) ? exportRaw.layer : 'full',
      longEdge,
    },
  }
}

export function stylePresetFor(snapshot: ProjectSnapshot, presets: YearStyle[]): YearStyle {
  return (
    presets.find((style) => style.id === snapshot.year.styleId) ||
    BUILTIN_STYLES.find((style) => style.id === snapshot.year.styleId) ||
    snapshot.year.style
  )
}

export function replaceYearStyle(snapshot: ProjectSnapshot, style: YearStyle): void {
  snapshot.year.styleId = style.id
  snapshot.year.style = normalizeStyle(style, style.id)
}

export function canvasRatioOf(snapshot: ProjectSnapshot): number {
  return parseAspectRatio(snapshot.canvas.aspect, snapshot.canvas.width, snapshot.canvas.height)
}
