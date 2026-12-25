import type {
  BootstrapResult,
  BridgeApi,
  ExportFormat,
  ExportPathResult,
  ImportResult,
  LayoutResult,
  OpenProjectResult,
  PhotoRecord,
  ProjectSnapshot,
  SaveProjectResult,
  StartExportResult,
  YearStyle,
} from '@/types'
import {
  normalizeBootstrap,
  normalizeImportResult,
  normalizeLayoutResult,
  parseBridgeValue,
} from '@/bridge/normalize'
import { MockBridge } from '@/mock/bridge'
import { importBrowserFiles } from '@/mock/demo'
import { cloneSnapshot, normalizeSnapshot } from '@/model/project'

export type BridgeMode = 'pywebview' | 'mock'

let activeBridge: BridgeApi = new MockBridge()
let bridgeMode: BridgeMode = 'mock'
let assetContext: { origin?: string; session?: string; token?: string } = {}
let rawPywebview: Record<string, (...args: any[]) => any> | null = null

function waitForPywebview(timeout = 220): Promise<Record<string, (...args: any[]) => any> | null> {
  if (window.pywebview?.api) return Promise.resolve(window.pywebview.api)
  return new Promise((resolve) => {
    let settled = false
    const finish = () => {
      if (settled) return
      settled = true
      window.removeEventListener('pywebviewready', finish)
      resolve(window.pywebview?.api || null)
    }
    window.addEventListener('pywebviewready', finish, { once: true })
    window.setTimeout(finish, timeout)
  })
}

async function callPywebview<T = any>(method: string, ...args: any[]): Promise<T> {
  if (!rawPywebview) throw new Error('桌面桥接尚未初始化')
  const fn = rawPywebview[method]
  if (typeof fn !== 'function') throw new Error(`当前桌面版本不支持 ${method}`)
  const result = await Promise.resolve(fn.apply(rawPywebview, args))
  return parseBridgeValue<T>(result)
}

function hasMethod(method: string): boolean {
  return Boolean(rawPywebview && typeof rawPywebview[method] === 'function')
}

function joinOriginPath(path: string, context: { origin?: string; token?: string; session?: string }): string {
  if (!path || /^(?:data:|blob:|https?:|file:)/i.test(path)) return path
  let result = path
  if (context.origin && path.startsWith('/')) {
    result = `${context.origin.replace(/\/$/, '')}${path}`
  } else if (!path.startsWith('/') && !path.startsWith('./') && !path.startsWith('../')) {
    result = `${context.origin?.replace(/\/$/, '') || ''}/${path.replace(/^\//, '')}`
  }
  if (context.token && result.startsWith('http')) {
    try {
      const url = new URL(result)
      if (!url.searchParams.has('token')) url.searchParams.set('token', context.token)
      result = url.toString()
    } catch {
      // Keep the original path if URL parsing fails.
    }
  }
  return result
}

function resolveRawPhoto(photo: any, context: { origin?: string; token?: string; session?: string }): any {
  const next = { ...photo }
  const buildResource = (kind: 'thumb' | 'preview'): string => {
    if (!context.origin || !context.session) return ''
    const url = new URL(`${context.origin.replace(/\/$/, '')}/res/${context.session}/${photo.id}/${kind}`)
    if (context.token) url.searchParams.set('token', context.token)
    return url.toString()
  }
  const rawThumb = photo.thumbUrl || photo.thumb_url || photo.thumb
  const rawPreview = photo.previewUrl || photo.preview_url || photo.preview
  next.thumbUrl = rawThumb ? joinOriginPath(String(rawThumb), context) : buildResource('thumb')
  next.previewUrl = rawPreview ? joinOriginPath(String(rawPreview), context) : buildResource('preview')
  return next
}

function resolveImportAssets(result: ImportResult, context = assetContext): ImportResult {
  return {
    ...result,
    photos: result.photos.map((photo) => resolveRawPhoto(photo, context) as PhotoRecord),
  }
}

function resolveProjectAssets(snapshot: ProjectSnapshot, context = assetContext): ProjectSnapshot {
  const resolved = normalizeSnapshot(snapshot)
  resolved.photos = resolved.photos.map((photo) => resolveRawPhoto(photo, context) as PhotoRecord)
  return resolved
}

class PywebviewBridge implements BridgeApi {
  async bootstrap(): Promise<BootstrapResult> {
    const result = normalizeBootstrap(await callPywebview('bootstrap'))
    assetContext = { origin: result.origin, session: result.session, token: result.token }
    if (result.project) result.project = resolveProjectAssets(normalizeSnapshot(result.project), assetContext)
    return result
  }

  async pick_photos(): Promise<ImportResult> {
    return resolveImportAssets(normalizeImportResult(await callPywebview('pick_photos')))
  }

  async pick_folder(): Promise<ImportResult> {
    if (!hasMethod('pick_folder')) return this.pick_photos()
    return resolveImportAssets(normalizeImportResult(await callPywebview('pick_folder')))
  }

  async load_demo(count = 61): Promise<ImportResult> {
    return resolveImportAssets(normalizeImportResult(await callPywebview('load_demo', count)))
  }

  async arrange(snapshot: ProjectSnapshot, variant = 0): Promise<LayoutResult> {
    return normalizeLayoutResult(await callPywebview('arrange', snapshot, variant))
  }

  async save_project(snapshot: ProjectSnapshot, path?: string | null): Promise<SaveProjectResult> {
    const result = await callPywebview<any>('save_project', snapshot, path ?? null)
    return {
      path: result?.path ?? result?.file ?? path ?? null,
      savedAt: result?.savedAt || result?.saved_at || new Date().toISOString(),
      cancelled: Boolean(result?.cancelled),
    }
  }

  async autosave(snapshot: ProjectSnapshot): Promise<{ ok?: boolean; savedAt?: string }> {
    if (!hasMethod('autosave')) return { ok: false }
    return await callPywebview('autosave', cloneSnapshot(snapshot))
  }

  async open_project(path?: string | null): Promise<OpenProjectResult> {
    const result = await callPywebview<any>('open_project', path ?? null)
    const rawProject = result?.project || result
    if (!rawProject || result?.cancelled) return { cancelled: true }
    return {
      project: resolveProjectAssets(normalizeSnapshot(rawProject)),
      path: result?.path || path || null,
    }
  }

  async save_style(style: YearStyle): Promise<YearStyle[]> {
    const result = await callPywebview<any>('save_style', style)
    return Array.isArray(result) ? result : result?.custom || result?.styles || []
  }

  async get_styles(): Promise<{ presets: YearStyle[]; custom: YearStyle[] }> {
    const result = await callPywebview<any>('get_styles')
    return { presets: result?.presets || [], custom: result?.custom || [] }
  }

  async remember_style(styleId: string): Promise<unknown> {
    if (!hasMethod('remember_style')) return null
    return await callPywebview('remember_style', styleId)
  }

  async start_export(
    snapshot: ProjectSnapshot,
    options: Record<string, unknown>,
    path?: string | null,
  ): Promise<StartExportResult | string> {
    return await callPywebview('start_export', snapshot, options, path ?? null)
  }

  async export_status(jobId: string) {
    return await callPywebview('export_status', jobId)
  }

  async cancel_export(jobId: string) {
    return await callPywebview('cancel_export', jobId)
  }

  async pick_export_path(format: ExportFormat, name?: string): Promise<ExportPathResult | string> {
    const result = await callPywebview<any>('pick_export_path', format, name || '')
    if (typeof result === 'string') return { path: result }
    return { path: result?.path ?? result?.file ?? null, cancelled: Boolean(result?.cancelled) }
  }

  async open_folder(path: string) {
    return await callPywebview('open_folder', path)
  }

  async relocate_project(project: ProjectSnapshot) {
    if (!hasMethod('relocate_project')) return { project }
    const result = await callPywebview<any>('relocate_project', project)
    return { project: result?.project ? resolveProjectAssets(normalizeSnapshot(result.project)) : project }
  }

  async import_paths(paths: string[]): Promise<ImportResult> {
    return resolveImportAssets(normalizeImportResult(await callPywebview('import_paths', paths)))
  }
}

export async function initBridge(): Promise<{ bootstrap: BootstrapResult; mode: BridgeMode }> {
  rawPywebview = await waitForPywebview()
  if (rawPywebview) {
    bridgeMode = 'pywebview'
    activeBridge = new PywebviewBridge()
  } else {
    bridgeMode = 'mock'
    activeBridge = new MockBridge()
  }
  const bootstrap = await activeBridge.bootstrap()
  return { bootstrap, mode: bridgeMode }
}

export function getBridge(): BridgeApi {
  return activeBridge
}

export function getBridgeMode(): BridgeMode {
  return bridgeMode
}

export function getMockBridge(): MockBridge | null {
  return activeBridge instanceof MockBridge ? activeBridge : null
}

export async function importDroppedFiles(files: File[]): Promise<ImportResult> {
  if (!files.length) return { photos: [], rejected: [], duplicates: [] }
  if (activeBridge instanceof MockBridge) {
    return importBrowserFiles(files)
  }
  if (hasMethod('import_paths')) {
    const paths = files
      .map((file: File & { path?: string }) => file.path)
      .filter((value): value is string => Boolean(value))
    if (paths.length) return activeBridge.import_paths!(paths)
  }
  return activeBridge.pick_photos()
}

export function rememberRecentStyle(styleId: string): void {
  if (activeBridge instanceof MockBridge) {
    activeBridge.rememberRecentStyle(styleId)
    return
  }
  const bridge = activeBridge as BridgeApi
  if (typeof bridge.remember_style === 'function') {
    void Promise.resolve(bridge.remember_style(styleId)).catch(() => undefined)
  }
}
