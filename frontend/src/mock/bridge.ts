import type {
  BootstrapResult,
  BridgeApi,
  ExportFormat,
  ExportPathResult,
  ImportResult,
  LayoutResult,
  OpenProjectResult,
  ProjectSnapshot,
  SaveProjectResult,
  StartExportResult,
  YearStyle,
} from '@/types'
import { BUILTIN_STYLES, clonePreset } from '@/data/presets'
import { cloneSnapshot, createEmptyProject, normalizeSnapshot, normalizeStyle } from '@/model/project'
import { arrangePhotos } from '@/engine/layoutEngine'
import { createDemoImport, importBrowserFiles } from '@/mock/demo'
import { cancelMockExport, getMockExportStatus, startMockExport } from '@/mock/exportJob'

const STORAGE_CUSTOM = 'yp-mock-custom-styles-v1'
const STORAGE_LAST_PROJECT = 'yp-mock-last-project-v1'
const STORAGE_PROJECT_FILES = 'yp-mock-project-files-v1'
const STORAGE_LAST_PATH = 'yp-mock-last-path-v1'
const STORAGE_RECENT_STYLES = 'yp-mock-recent-styles-v1'

function readStorage<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key)
    return raw ? (JSON.parse(raw) as T) : fallback
  } catch {
    return fallback
  }
}

function writeStorage(key: string, value: unknown): void {
  try {
    localStorage.setItem(key, JSON.stringify(value))
  } catch {
    // Private modes may deny storage; the in-memory session still works.
  }
}

function pickFiles(accept: string, multiple: boolean, directory: boolean): Promise<File[]> {
  return new Promise((resolve) => {
    const input = document.createElement('input')
    input.type = 'file'
    input.accept = accept
    input.multiple = multiple
    input.style.position = 'fixed'
    input.style.left = '-10000px'
    if (directory) {
      ;(input as HTMLInputElement & { webkitdirectory: boolean }).webkitdirectory = true
    }
    let settled = false
    const finish = (files: File[]) => {
      if (settled) return
      settled = true
      input.remove()
      resolve(files)
    }
    input.addEventListener('change', () => finish(Array.from(input.files || [])))
    input.addEventListener('cancel', () => finish([]))
    document.body.appendChild(input)
    input.click()
  })
}

function emptyImport(): ImportResult {
  return { photos: [], rejected: [], duplicates: [] }
}

export class MockBridge implements BridgeApi {
  async bootstrap(): Promise<BootstrapResult> {
    const params = new URLSearchParams(window.location.search)
    const forceEmpty = params.get('empty') === '1'
    const custom = readStorage<YearStyle[]>(STORAGE_CUSTOM, []).map((style) => normalizeStyle(style))
    const recentStyles = readStorage<string[]>(STORAGE_RECENT_STYLES, ['classic', 'minimal', 'soft-round'])
    let project: ProjectSnapshot | null = null
    if (!forceEmpty) {
      const last = readStorage<ProjectSnapshot | null>(STORAGE_LAST_PROJECT, null)
      if (last) project = normalizeSnapshot(last)
      else project = await this.buildDemoProject(61)
    }
    return {
      session: 'mock-session',
      origin: window.location.origin,
      token: '',
      presets: BUILTIN_STYLES.map((style) => normalizeStyle(style)),
      recentStyles,
      customStyles: custom,
      project,
      appVersion: '0.1.0 · 浏览器演示',
    }
  }

  private async buildDemoProject(count: number): Promise<ProjectSnapshot> {
    const result = await createDemoImport(count)
    const snapshot = createEmptyProject(2026)
    snapshot.name = '2026 年度摄影'
    snapshot.photos = result.photos
    snapshot.placements = arrangePhotos(snapshot, 0).placements
    snapshot.export.longEdge = 4096
    return snapshot
  }

  async pick_photos(): Promise<ImportResult> {
    const files = await pickFiles('.jpg,.jpeg,.png,image/jpeg,image/png', true, false)
    return files.length ? importBrowserFiles(files) : emptyImport()
  }

  async pick_folder(): Promise<ImportResult> {
    const files = await pickFiles('image/jpeg,image/png,.jpg,.jpeg,.png', true, true)
    return files.length ? importBrowserFiles(files) : emptyImport()
  }

  async load_demo(count = 61): Promise<ImportResult> {
    return createDemoImport(count)
  }

  async arrange(snapshot: ProjectSnapshot, variant = 0): Promise<LayoutResult> {
    return arrangePhotos(snapshot, variant)
  }

  async save_project(snapshot: ProjectSnapshot, path?: string | null): Promise<SaveProjectResult> {
    const normalized = normalizeSnapshot(cloneSnapshot(snapshot))
    const targetPath =
      path || `F:/Yearly Photo Projects/${normalized.name.replace(/[\\/:*?"<>|]/g, '_') || '未命名工程'}.yphoto`
    const files = readStorage<Record<string, ProjectSnapshot>>(STORAGE_PROJECT_FILES, {})
    files[targetPath] = normalized
    writeStorage(STORAGE_PROJECT_FILES, files)
    writeStorage(STORAGE_LAST_PROJECT, normalized)
    writeStorage(STORAGE_LAST_PATH, targetPath)
    return { path: targetPath, savedAt: new Date().toISOString() }
  }

  async open_project(path?: string | null): Promise<OpenProjectResult> {
    const files = readStorage<Record<string, ProjectSnapshot>>(STORAGE_PROJECT_FILES, {})
    if (path && files[path]) return { project: normalizeSnapshot(files[path]), path }
    if (!path) {
      const lastPath = readStorage<string>(STORAGE_LAST_PATH, '')
      if (lastPath && files[lastPath]) return { project: normalizeSnapshot(files[lastPath]), path: lastPath }
      const filesPicked = await pickFiles('.yphoto,.json,application/json', false, false)
      const file = filesPicked[0]
      if (!file) return { cancelled: true }
      try {
        const parsed = JSON.parse(await file.text())
        return { project: normalizeSnapshot(parsed), path: file.name }
      } catch {
        throw new Error('工程文件无法解析，可能已损坏或版本不兼容')
      }
    }
    throw new Error('没有找到该工程文件')
  }

  async save_style(style: YearStyle): Promise<YearStyle[]> {
    const custom = readStorage<YearStyle[]>(STORAGE_CUSTOM, []).map((item) => normalizeStyle(item))
    const saved = normalizeStyle({
      ...cloneSnapshot(style),
      id: style.id.startsWith('custom_') ? style.id : `custom_${Date.now()}`,
      name: style.name || '我的样式',
      builtin: false,
    })
    const existing = custom.findIndex((item) => item.id === saved.id)
    if (existing >= 0) custom[existing] = saved
    else custom.unshift(saved)
    writeStorage(STORAGE_CUSTOM, custom)
    return custom
  }

  async get_styles(): Promise<{ presets: YearStyle[]; custom: YearStyle[] }> {
    return {
      presets: BUILTIN_STYLES.map((style) => clonePreset(style)),
      custom: readStorage<YearStyle[]>(STORAGE_CUSTOM, []).map((item) => normalizeStyle(item)),
    }
  }

  async pick_export_path(format: ExportFormat, name?: string): Promise<ExportPathResult> {
    const safe = String(name || '年度摄影').replace(/[\\/:*?"<>|]/g, '_').trim() || '年度摄影'
    return { path: `F:/Yearly Photo Export/${safe}.${format}` }
  }

  async start_export(
    snapshot: ProjectSnapshot,
    options: Record<string, unknown>,
    path?: string | null,
  ): Promise<StartExportResult> {
    const safe = String(snapshot.name || '年度摄影').replace(/[\\/:*?"<>|]/g, '_').trim() || '年度摄影'
    return startMockExport(snapshot, options, `F:/Yearly Photo Export/${safe}.${options.format || 'jpg'}`)
  }

  async export_status(jobId: string) {
    return getMockExportStatus(jobId)
  }

  async cancel_export(jobId: string) {
    return cancelMockExport(jobId)
  }

  async open_folder(_path: string) {
    return { ok: false, message: '浏览器演示模式无法打开系统文件夹，成品已下载到浏览器下载目录。' }
  }

  async relocate_project(project: ProjectSnapshot) {
    return { project }
  }

  rememberRecentStyle(styleId: string): void {
    const recent = readStorage<string[]>(STORAGE_RECENT_STYLES, [])
    const next = [styleId, ...recent.filter((id) => id !== styleId)].slice(0, 8)
    writeStorage(STORAGE_RECENT_STYLES, next)
  }
}

export function clearMockSavedProject(): void {
  try {
    localStorage.removeItem(STORAGE_LAST_PROJECT)
  } catch {
    // Ignore storage restrictions.
  }
}
