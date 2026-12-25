import type {
  BootstrapResult,
  ImportResult,
  LayoutResult,
  PhotoRecord,
  YearStyle,
} from '@/types'
import { BUILTIN_STYLES } from '@/data/presets'
import { normalizeStyle } from '@/model/project'

export function parseBridgeValue<T = any>(value: unknown): T {
  let current: unknown = value
  for (let depth = 0; depth < 2 && typeof current === 'string'; depth++) {
    const trimmed = current.trim()
    if (!trimmed || (!trimmed.startsWith('{') && !trimmed.startsWith('[') && trimmed !== 'null')) break
    try {
      current = JSON.parse(trimmed)
    } catch {
      break
    }
  }
  return current as T
}

export function normalizePresetList(raw: unknown): YearStyle[] {
  if (!Array.isArray(raw) || !raw.length) return BUILTIN_STYLES.map((style) => normalizeStyle(style))
  const provided = raw
    .filter((item) => item && typeof item === 'object')
    .map((item: any) => normalizeStyle(item.style ? { ...item.style, id: item.id || item.style.id, name: item.name || item.style.name } : item))
  const ids = new Set(provided.map((item) => item.id))
  const missing = BUILTIN_STYLES.filter((item) => !ids.has(item.id)).map((item) => normalizeStyle(item))
  return [...provided, ...missing].slice(0, 12)
}

export function normalizeImportResult(raw: any): ImportResult {
  const source = raw && typeof raw === 'object' ? raw : {}
  const photosRaw = Array.isArray(source.photos) ? source.photos : Array.isArray(source.items) ? source.items : []
  const photos: PhotoRecord[] = photosRaw
    .filter((item: any) => item && typeof item === 'object')
    .map((item: any, index: number) => {
      const width = Math.max(1, Number(item.width) || 1600)
      const height = Math.max(1, Number(item.height) || 1200)
      return {
        id: String(item.id || `p_${Date.now()}_${index}`),
        name: String(item.name || `照片 ${index + 1}`),
        path: String(item.path || item.name || ''),
        width,
        height,
        thumbUrl: String(item.thumbUrl || item.thumb_url || item.thumb || ''),
        previewUrl: String(item.previewUrl || item.preview_url || item.preview || item.thumbUrl || item.thumb_url || ''),
        warmth: Number.isFinite(Number(item.warmth)) ? Number(item.warmth) : 0,
        brightness: Number.isFinite(Number(item.brightness)) ? Number(item.brightness) : 0.5,
        saturation: Number.isFinite(Number(item.saturation)) ? Number(item.saturation) : 0.5,
        aspect: Number(item.aspect) > 0.05 ? Number(item.aspect) : width / height,
        palette: Array.isArray(item.palette) ? item.palette.map(String) : ['#73808f', '#c7ad92', '#39434d'],
        capturedAt: item.capturedAt || item.captured_at || undefined,
        isDuplicate: Boolean(item.isDuplicate || item.is_duplicate),
        hasAlpha: Boolean(item.hasAlpha || item.has_alpha),
      }
    })
  return {
    photos,
    rejected: Array.isArray(source.rejected) ? source.rejected : [],
    duplicates: Array.isArray(source.duplicates) ? source.duplicates : [],
  }
}

export function normalizeBootstrap(raw: any): BootstrapResult {
  const source = parseBridgeValue<any>(raw) || {}
  return {
    ...source,
    session: source.session || source.sessionId || source.session_id,
    origin: source.origin || source.baseOrigin || source.base_origin,
    token: source.token || source.sessionToken || source.session_token,
    presets: normalizePresetList(source.presets),
    recentStyles: source.recentStyles || source.recent_styles || [],
    customStyles: Array.isArray(source.customStyles || source.custom_styles)
      ? (source.customStyles || source.custom_styles).map((item: any) => normalizeStyle(item))
      : [],
    project: source.project || null,
    appVersion: source.appVersion || source.app_version || '0.1.0',
  }
}

export function normalizeLayoutResult(raw: any): LayoutResult {
  const source = parseBridgeValue<any>(raw) || {}
  const placementsRaw = Array.isArray(source) ? source : Array.isArray(source.placements) ? source.placements : []
  return {
    placements: placementsRaw.map((item: any) => ({
      photoId: String(item.photoId || item.photo_id),
      x: Number(item.x) || 0,
      y: Number(item.y) || 0,
      w: Number(item.w || item.width) || 0.1,
      h: Number(item.h || item.height) || 0.1,
      zone: String(item.zone || 'middle'),
      locked: Boolean(item.locked),
      crop: {
        zoom: Math.max(1, Number(item.crop?.zoom) || 1),
        x: Math.min(1, Math.max(0, Number(item.crop?.x) || 0.5)),
        y: Math.min(1, Math.max(0, Number(item.crop?.y) || 0.5)),
      },
      visible: Number.isFinite(Number(item.visible)) ? Number(item.visible) : 1,
    })),
    metrics: source.metrics && typeof source.metrics === 'object' ? source.metrics : {},
  }
}
