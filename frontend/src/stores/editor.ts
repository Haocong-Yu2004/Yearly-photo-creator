import { reactive } from 'vue'
import type {
  BootstrapResult,
  CandidateOption,
  CropState,
  ExportFormat,
  ExportPathResult,
  ExportStatusResult,
  ImportResult,
  LayoutState,
  PhotoRecord,
  Placement,
  ProjectSnapshot,
  ToastItem,
  YearStyle,
} from '@/types'
import { BUILTIN_STYLES, clonePreset, getDefaultStyle } from '@/data/presets'
import {
  cloneSnapshot,
  createEmptyProject,
  dimensionsFor,
  normalizeSnapshot,
  normalizeStyle,
  replaceYearStyle,
} from '@/model/project'
import {
  getBridge,
  getBridgeMode,
  getMockBridge,
  importDroppedFiles,
  rememberRecentStyle,
  type BridgeMode,
} from '@/bridge'
import { ensureYearFonts } from '@/engine/fonts'
import { preloadProjectImages } from '@/engine/imageCache'

const FAVORITES_KEY = 'yp-favorite-styles-v1'

export type InspectorTab = 'layout' | 'year' | 'export'

export interface ExportJobState {
  active: boolean
  completed: boolean
  jobId: string | null
  progress: number
  stage: string
  path: string
  format: ExportFormat
  cancelling: boolean
  error: string
}

export interface EditorState {
  ready: boolean
  bridgeMode: BridgeMode
  snapshot: ProjectSnapshot
  presets: YearStyle[]
  customStyles: YearStyle[]
  favorites: string[]
  recentStyles: string[]
  styleUsage: Record<string, number>
  galleryFilter: 'all' | 'favorites' | 'mine'
  selectedPhotoId: string | null
  cropEditing: boolean
  cropDraft: CropState | null
  sidebarCollapsed: boolean
  inspectorTab: InspectorTab
  candidates: CandidateOption[]
  candidatesOpen: boolean
  candidatesLoading: boolean
  layoutBusy: boolean
  busyImport: boolean
  busyReplace: boolean
  saving: boolean
  saveStatus: 'saved' | 'dirty' | 'saving' | 'error'
  savedPath: string | null
  lastSavedAt: string | null
  trialBase: ProjectSnapshot | null
  trialStyleId: string | null
  toasts: ToastItem[]
  helpOpen: boolean
  exportJob: ExportJobState
  locateToken: number
  dropActive: boolean
  canUndo: boolean
  canRedo: boolean
}

function readFavorites(): string[] {
  try {
    const raw = localStorage.getItem(FAVORITES_KEY)
    const parsed = raw ? JSON.parse(raw) : []
    return Array.isArray(parsed) ? parsed.map(String) : []
  } catch {
    return []
  }
}

function writeFavorites(ids: string[]): void {
  try {
    localStorage.setItem(FAVORITES_KEY, JSON.stringify(ids))
  } catch {
    // Favorites remain available for this session even when storage is unavailable.
  }
}

const blankExport: ExportJobState = {
  active: false,
  completed: false,
  jobId: null,
  progress: 0,
  stage: '',
  path: '',
  format: 'jpg',
  cancelling: false,
  error: '',
}

export const editor = reactive<EditorState>({
  ready: false,
  bridgeMode: 'mock',
  snapshot: createEmptyProject(),
  presets: BUILTIN_STYLES.map((style) => clonePreset(style)),
  customStyles: [],
  favorites: [],
  recentStyles: ['classic', 'minimal', 'soft-round'],
  styleUsage: {},
  galleryFilter: 'all',
  selectedPhotoId: null,
  cropEditing: false,
  cropDraft: null,
  sidebarCollapsed: false,
  inspectorTab: 'year',
  candidates: [],
  candidatesOpen: false,
  candidatesLoading: false,
  layoutBusy: false,
  busyImport: false,
  busyReplace: false,
  saving: false,
  saveStatus: 'dirty',
  savedPath: null,
  lastSavedAt: null,
  trialBase: null,
  trialStyleId: null,
  toasts: [],
  helpOpen: false,
  exportJob: { ...blankExport },
  locateToken: 0,
  dropActive: false,
  canUndo: false,
  canRedo: false,
})

let past: ProjectSnapshot[] = []
let future: ProjectSnapshot[] = []
let activeMergeKey: string | null = null
let mergeTimer = 0
let toastSequence = 1
let exportPollToken = 0
let autosaveTimer = 0

function updateHistoryFlags(): void {
  editor.canUndo = past.length > 0 || editor.trialBase !== null
  editor.canRedo = future.length > 0
}

function closeMerge(): void {
  activeMergeKey = null
  if (mergeTimer) {
    window.clearTimeout(mergeTimer)
    mergeTimer = 0
  }
}

function scheduleMergeClose(): void {
  if (mergeTimer) window.clearTimeout(mergeTimer)
  mergeTimer = window.setTimeout(() => {
    activeMergeKey = null
    mergeTimer = 0
  }, 520)
}

function pushPast(snapshot: ProjectSnapshot): void {
  past.push(cloneSnapshot(snapshot))
  if (past.length > 80) past.shift()
  future = []
  updateHistoryFlags()
}

function markDirty(): void {
  if (editor.saveStatus !== 'saving') editor.saveStatus = 'dirty'
  scheduleNativeAutosave()
}

function scheduleNativeAutosave(delay = 850): void {
  if (editor.bridgeMode !== 'pywebview' || !editor.ready || editor.trialBase) return
  if (autosaveTimer) window.clearTimeout(autosaveTimer)
  autosaveTimer = window.setTimeout(() => {
    autosaveTimer = 0
    const bridge = getBridge()
    if (typeof bridge.autosave !== 'function' || editor.trialBase) return
    void Promise.resolve(bridge.autosave(cloneSnapshot(editor.snapshot))).catch(() => undefined)
  }, delay)
}

function markSaved(path?: string | null): void {
  editor.saveStatus = 'saved'
  editor.lastSavedAt = new Date().toISOString()
  if (path) editor.savedPath = path
}

function afterSnapshotReplaced(preload = true): void {
  if (preload) preloadProjectImages(editor.snapshot)
  updateHistoryFlags()
}

function sanitizeYearText(value: string, fallback: string): string {
  const digits = String(value || '').replace(/\D/g, '').slice(0, 4)
  return digits || fallback
}

function styleById(id: string): YearStyle | null {
  const builtin = editor.presets.find((style) => style.id === id)
  if (builtin) return builtin
  const custom = editor.customStyles.find((style) => style.id === id)
  if (custom) return custom
  const fallback = BUILTIN_STYLES.find((style) => style.id === id)
  return fallback || null
}

export function allStyles(): YearStyle[] {
  return [...editor.presets, ...editor.customStyles]
}

export function initializeEditor(bootstrap: BootstrapResult, mode: BridgeMode): void {
  editor.bridgeMode = mode
  editor.presets =
    Array.isArray(bootstrap.presets) && bootstrap.presets.length
      ? bootstrap.presets.map((style) => normalizeStyle(style))
      : BUILTIN_STYLES.map((style) => clonePreset(style))
  editor.customStyles = (bootstrap.customStyles || []).map((style) => normalizeStyle(style))
  editor.favorites = readFavorites()
  editor.recentStyles = bootstrap.recentStyles?.length
    ? bootstrap.recentStyles
    : ['classic', 'minimal', 'soft-round']
  editor.snapshot = bootstrap.project
    ? normalizeSnapshot(bootstrap.project)
    : createEmptyProject()
  editor.inspectorTab = bootstrap.project ? 'year' : 'layout'
  editor.saveStatus = bootstrap.project ? 'saved' : 'dirty'
  editor.lastSavedAt = bootstrap.project ? new Date().toISOString() : null
  editor.ready = true
  past = []
  future = []
  closeMerge()
  afterSnapshotReplaced(true)
}

export function toast(
  message: string,
  type: ToastItem['type'] = 'info',
  options: {
    actionLabel?: string
    onAction?: () => void | Promise<void>
    timeout?: number
  } = {},
): number {
  const id = toastSequence++
  const timeout = options.timeout ?? (options.actionLabel ? 6500 : 3200)
  const item: ToastItem = {
    id,
    type,
    message,
    actionLabel: options.actionLabel,
    onAction: options.onAction,
    timeout,
  }
  editor.toasts.push(item)
  if (editor.toasts.length > 4) editor.toasts.shift()
  if (timeout > 0) {
    window.setTimeout(() => dismissToast(id), timeout)
  }
  return id
}

export function dismissToast(id: number): void {
  const index = editor.toasts.findIndex((item) => item.id === id)
  if (index >= 0) editor.toasts.splice(index, 1)
}

export async function runToastAction(id: number): Promise<void> {
  const item = editor.toasts.find((entry) => entry.id === id)
  if (!item) return
  dismissToast(id)
  try {
    await item.onAction?.()
  } catch (error: any) {
    toast(String(error?.message || error || '操作失败'), 'error')
  }
}

function closeTransientUi(): void {
  editor.selectedPhotoId = null
  editor.cropEditing = false
  editor.cropDraft = null
}

function trimHistory(): void {
  if (past.length > 100) past.shift()
}

export function mutateSnapshot(
  mutator: (draft: ProjectSnapshot) => void,
  options: { mergeKey?: string; history?: boolean; invalidateCandidates?: boolean } = {},
): void {
  if (editor.trialBase) commitTrial()
  const shouldRecord = options.history !== false
  if (options.mergeKey) {
    if (activeMergeKey !== options.mergeKey) {
      closeMerge()
      activeMergeKey = options.mergeKey
      if (shouldRecord) {
        pushPast(editor.snapshot)
        trimHistory()
      }
    }
    scheduleMergeClose()
  } else {
    closeMerge()
    if (shouldRecord) {
      pushPast(editor.snapshot)
      trimHistory()
    }
  }
  mutator(editor.snapshot)
  if (options.invalidateCandidates) editor.candidatesOpen = false
  markDirty()
  updateHistoryFlags()
}

export function replaceSnapshot(
  next: ProjectSnapshot,
  options: { toastMessage?: string; preload?: boolean } = {},
): void {
  closeMerge()
  pushPast(editor.snapshot)
  trimHistory()
  editor.snapshot = normalizeSnapshot(next)
  closeTransientUi()
  markDirty()
  afterSnapshotReplaced(options.preload !== false)
}

export function undo(): void {
  if (editor.trialBase) {
    cancelTrial()
    return
  }
  closeMerge()
  if (!past.length) return
  const previous = past.pop()!
  future.push(cloneSnapshot(editor.snapshot))
  editor.snapshot = previous
  closeTransientUi()
  editor.candidatesOpen = false
  markDirty()
  afterSnapshotReplaced(true)
}

export function redo(): void {
  if (editor.trialBase) return
  closeMerge()
  if (!future.length) return
  const next = future.pop()!
  past.push(cloneSnapshot(editor.snapshot))
  editor.snapshot = next
  closeTransientUi()
  editor.candidatesOpen = false
  markDirty()
  afterSnapshotReplaced(true)
}

export function newProject(): void {
  cancelTrial()
  closeMerge()
  const previous = cloneSnapshot(editor.snapshot)
  pushPast(previous)
  future = []
  editor.snapshot = createEmptyProject()
  editor.savedPath = null
  editor.lastSavedAt = null
  editor.saveStatus = 'dirty'
  editor.candidates = []
  editor.candidatesOpen = false
  closeTransientUi()
  afterSnapshotReplaced(false)
  scheduleNativeAutosave()
  toast('已新建空白工程，可用撤销恢复之前的项目', 'info')
}

export async function openProject(): Promise<void> {
  try {
    commitTrial()
    closeMerge()
    const result = await getBridge().open_project()
    if (!result || result.cancelled || !result.project) return
    const before = cloneSnapshot(editor.snapshot)
    pushPast(before)
    future = []
    editor.snapshot = normalizeSnapshot(result.project)
    editor.savedPath = result.path || null
    editor.saveStatus = 'saved'
    editor.lastSavedAt = new Date().toISOString()
    editor.candidates = []
    editor.candidatesOpen = false
    closeTransientUi()
    afterSnapshotReplaced(true)
    scheduleNativeAutosave(150)
    toast('工程已打开', 'success')
  } catch (error: any) {
    toast(String(error?.message || error || '打开工程失败'), 'error')
  }
}

export async function saveProject(silent = false): Promise<void> {
  if (editor.saving) return
  commitTrial()
  closeMerge()
  editor.saving = true
  editor.saveStatus = 'saving'
  try {
    const result = await getBridge().save_project(cloneSnapshot(editor.snapshot), editor.savedPath)
    if (result?.cancelled) {
      editor.saveStatus = 'dirty'
      return
    }
    markSaved(result?.path || editor.savedPath)
    if (!silent) {
      toast(result?.path ? `工程已保存到 ${result.path}` : '工程已保存', 'success')
    }
  } catch (error: any) {
    editor.saveStatus = 'error'
    if (!silent) toast(String(error?.message || error || '保存工程失败'), 'error')
  } finally {
    editor.saving = false
  }
}

export async function importFromPicker(kind: 'photos' | 'folder' = 'photos'): Promise<void> {
  if (editor.busyImport) return
  editor.busyImport = true
  try {
    const bridge = getBridge()
    const result = kind === 'folder' ? await bridge.pick_folder() : await bridge.pick_photos()
    await applyImportResult(result)
  } catch (error: any) {
    toast(String(error?.message || error || '导入照片失败'), 'error')
  } finally {
    editor.busyImport = false
  }
}

export async function importDropped(fileList: File[]): Promise<void> {
  if (!fileList.length || editor.busyImport) return
  editor.busyImport = true
  try {
    const result = await importDroppedFiles(fileList)
    await applyImportResult(result)
  } catch (error: any) {
    toast(String(error?.message || error || '拖入照片失败'), 'error')
  } finally {
    editor.busyImport = false
  }
}

export async function loadDemo(count = 61): Promise<void> {
  if (editor.busyImport) return
  editor.busyImport = true
  try {
    const result = await getBridge().load_demo(count)
    await applyImportResult(result, { fromDemo: true })
  } catch (error: any) {
    toast(String(error?.message || error || '载入示例失败'), 'error')
  } finally {
    editor.busyImport = false
  }
}

async function applyImportResult(
  result: ImportResult,
  options: { fromDemo?: boolean } = {},
): Promise<void> {
  const rejectedCount = result.rejected?.length || 0
  if (!result.photos?.length) {
    const reason = result.rejected?.[0]?.reason
    toast(
      rejectedCount
        ? `没有可用照片：${reason || '文件格式不受支持'}`
        : '没有选择照片',
      rejectedCount ? 'warning' : 'info',
    )
    return
  }
  commitTrial()
  closeMerge()
  const before = cloneSnapshot(editor.snapshot)
  const existing = before.photos || []
  const existingIds = new Set(existing.map((photo) => photo.id))
  const appended = result.photos.filter((photo) => !existingIds.has(photo.id))
  const photos = [...existing, ...appended]
  const working = cloneSnapshot(before)
  working.photos = photos
  if (!before.photos.length) working.name = options.fromDemo ? '2026 年度摄影' : `${working.year.text} 年度摄影`
  if (!photos.length) return
  const layout = await getBridge().arrange(working, 0)
  working.placements = layout.placements
  pushPast(before)
  trimHistory()
  editor.snapshot = normalizeSnapshot(working)
  editor.candidates = []
  editor.candidatesOpen = false
  closeTransientUi()
  markDirty()
  afterSnapshotReplaced(true)

  const duplicateCount = result.duplicates?.length || 0
  const duplicateNote = duplicateCount ? `，其中 ${duplicateCount} 张疑似重复已保留` : ''
  if (rejectedCount) {
    toast(
      `已导入 ${appended.length} 张照片，${rejectedCount} 个文件未能读取${duplicateNote}`,
      'warning',
    )
  } else {
    toast(`已导入 ${appended.length} 张照片${duplicateNote}`, 'success')
  }
}

export function setGalleryFilter(filter: EditorState['galleryFilter']): void {
  editor.galleryFilter = filter
}

export function toggleFavorite(styleId: string): void {
  const index = editor.favorites.indexOf(styleId)
  if (index >= 0) editor.favorites.splice(index, 1)
  else editor.favorites.unshift(styleId)
  writeFavorites([...editor.favorites])
}

export function tryStyle(styleOrId: YearStyle | string): void {
  const style =
    typeof styleOrId === 'string' ? styleById(styleOrId) : normalizeStyle(styleOrId, styleOrId.id)
  if (!style) return
  if (editor.cropEditing) cancelCrop()
  if (!editor.trialBase) {
    editor.trialBase = cloneSnapshot(editor.snapshot)
  } else if (editor.trialBase.year.styleId === style.id && editor.trialStyleId === style.id) {
    cancelTrial()
    return
  }
  const snapshot = editor.snapshot
  snapshot.year.styleId = style.id
  snapshot.year.style = normalizeStyle(clonePresetSafe(style), style.id)
  editor.trialStyleId = style.id
  updateHistoryFlags()
}

function clonePresetSafe(style: YearStyle): YearStyle {
  return { ...style, colors: [...style.colors] }
}

export function commitTrial(): void {
  if (!editor.trialBase) return
  const base = editor.trialBase
  const chosenId = editor.trialStyleId || editor.snapshot.year.styleId
  editor.trialBase = null
  editor.trialStyleId = null
  pushPast(base)
  trimHistory()
  editor.styleUsage[chosenId] = (editor.styleUsage[chosenId] || 0) + 1
  editor.recentStyles = [chosenId, ...editor.recentStyles.filter((id) => id !== chosenId)].slice(0, 8)
  rememberRecentStyle(chosenId)
  markDirty()
  updateHistoryFlags()
}

export function cancelTrial(): void {
  if (!editor.trialBase) return
  editor.snapshot = editor.trialBase
  editor.trialBase = null
  editor.trialStyleId = null
  updateHistoryFlags()
}

export function mutateStyle(mutator: (style: YearStyle) => void, mergeKey?: string): void {
  mutateSnapshot(
    (draft) => {
      mutator(draft.year.style)
    },
    { mergeKey },
  )
}

export function resetCurrentStyle(): void {
  const preset = styleById(editor.snapshot.year.styleId)
  if (!preset) return
  mutateSnapshot((draft) => {
    draft.year.style = normalizeStyle(clonePresetSafe(preset), preset.id)
  })
  toast('已恢复当前样式的默认外观', 'info')
}

export function setYearText(value: string): void {
  const next = sanitizeYearText(value, editor.snapshot.year.text)
  if (next === editor.snapshot.year.text) return
  mutateSnapshot((draft) => {
    draft.year.text = next
  })
}

export function normalizeYearText(): void {
  const padded = editor.snapshot.year.text.padStart(4, '0').slice(0, 4)
  if (padded !== editor.snapshot.year.text) {
    mutateSnapshot((draft) => {
      draft.year.text = padded
    })
  }
}

export function stepYear(delta: number): void {
  const current = Number(editor.snapshot.year.text) || 0
  const next = String(Math.min(9999, Math.max(0, current + delta))).padStart(4, '0')
  mutateSnapshot((draft) => {
    draft.year.text = next
  })
}

export function autoPickYearColors(): void {
  if (editor.trialBase) commitTrial()
  const photoMap = new Map(editor.snapshot.photos.map((photo) => [photo.id, photo]))
  const candidates = editor.snapshot.placements
    .filter((placement) => placement.y < 0.66 && placement.y + placement.h > 0.34)
    .sort((a, b) => a.x - b.x)
    .map((placement) => photoMap.get(placement.photoId))
    .filter((photo): photo is PhotoRecord => Boolean(photo))
  const fallback = styleById(editor.snapshot.year.styleId)?.colors || getDefaultStyle().colors
  const pick: string[] = []
  if (candidates.length) {
    const total = candidates.length
    for (let i = 0; i < 4; i++) {
      const photo = candidates[Math.min(total - 1, Math.round((i / 3) * (total - 1)))]
      const color = photo.palette?.[0]
      if (color) pick.push(color)
    }
  }
  const colors = (pick.length >= 3 ? pick : fallback).map((color) => {
    const match = /^#([0-9a-f]{6})$/i.exec(color)
    if (!match) return color
    const value = parseInt(match[1], 16)
    const r = Math.min(255, Math.round(((value >> 16) & 255) * 0.86 + 38))
    const g = Math.min(255, Math.round(((value >> 8) & 255) * 0.86 + 34))
    const b = Math.min(255, Math.round((value & 255) * 0.86 + 30))
    return `#${[r, g, b].map((part) => part.toString(16).padStart(2, '0')).join('')}`
  })
  mutateSnapshot((draft) => {
    draft.year.style.colors = colors.slice(0, 5)
    draft.year.style.fill = 'gradient'
  })
  toast('已从年份附近的照片取色', 'success')
}

export async function saveCurrentAsStyle(): Promise<void> {
  commitTrial()
  const current = editor.snapshot.year.style
  const existingCustom = editor.customStyles.find((style) => style.id === current.id)
  const name = existingCustom
    ? existingCustom.name
    : `我的样式 ${String(editor.customStyles.length + 1).padStart(2, '0')}`
  const style: YearStyle = {
    ...clonePresetSafe(current),
    id: existingCustom ? existingCustom.id : current.id.startsWith('custom_') ? current.id : '',
    name,
    builtin: false,
  } as YearStyle
  try {
    const custom = await getBridge().save_style(style)
    const normalized = (Array.isArray(custom) ? custom : []).map((item) => normalizeStyle(item))
    if (normalized.length) editor.customStyles = normalized
    const saved =
      normalized.find((item) => item.id === style.id) ||
      normalized.find((item) => item.name === name) ||
      normalized[0]
    if (saved) {
      closeMerge()
      pushPast(editor.snapshot)
      trimHistory()
      editor.snapshot.year.style = normalizeStyle(clonePresetSafe(saved), saved.id)
      editor.snapshot.year.styleId = saved.id
      editor.galleryFilter = 'mine'
      markDirty()
      updateHistoryFlags()
      toast(`已保存为「${saved.name}」`, 'success')
    } else {
      toast('样式已保存', 'success')
    }
  } catch (error: any) {
    toast(String(error?.message || error || '保存样式失败'), 'error')
  }
}

export async function refreshCustomStyles(): Promise<void> {
  try {
    const result = await getBridge().get_styles()
    if (result?.custom) editor.customStyles = result.custom.map((style) => normalizeStyle(style))
    if (result?.presets?.length) editor.presets = result.presets.map((style) => normalizeStyle(style))
  } catch {
    // Keep the in-memory style library if refresh is unavailable.
  }
}

export async function generateCandidates(open = true): Promise<void> {
  if (!editor.snapshot.photos.length) {
    toast('先导入一些照片，再生成排版方案', 'info')
    return
  }
  if (editor.candidatesLoading) return
  if (editor.cropEditing) cancelCrop()
  closeMerge()
  editor.candidatesLoading = true
  editor.candidatesOpen = true
  try {
    const bridge = getBridge()
    const base = cloneSnapshot(editor.snapshot)
    const results = await Promise.all([0, 1, 2].map((variant) => bridge.arrange(cloneSnapshot(base), variant)))
    const meta = [
      ['少裁剪', '优先保留原始构图与主体'],
      ['色彩优先', '顺着冷暖与明暗自然过渡'],
      ['均衡节奏', '更丰富的格子大小与错落边界'],
    ]
    editor.candidates = results.map((result, index) => ({
      variant: index,
      title: meta[index][0],
      subtitle: meta[index][1],
      placements: result.placements,
      metrics: result.metrics || {},
    }))
    editor.candidatesOpen = open
  } catch (error: any) {
    editor.candidatesOpen = false
    toast(String(error?.message || error || '生成重排方案失败'), 'error')
  } finally {
    editor.candidatesLoading = false
  }
}

export function toggleCandidates(): void {
  if (editor.candidatesOpen) {
    editor.candidatesOpen = false
    return
  }
  if (editor.candidates.length) editor.candidatesOpen = true
  else void generateCandidates(true)
}

export function closeCandidates(): void {
  editor.candidatesOpen = false
}

export function applyCandidate(option: CandidateOption): void {
  commitTrial()
  closeMerge()
  const before = cloneSnapshot(editor.snapshot)
  pushPast(before)
  editor.snapshot.placements = cloneSnapshot(option.placements)
  closeTransientUi()
  editor.candidatesOpen = false
  markDirty()
  afterSnapshotReplaced(true)
  toast(`已采用「${option.title}」方案`, 'success')
}

export async function updateLayout(patch: Partial<LayoutState>): Promise<void> {
  if (editor.layoutBusy) return
  commitTrial()
  closeMerge()
  editor.layoutBusy = true
  try {
    const before = cloneSnapshot(editor.snapshot)
    const working = cloneSnapshot(before)
    working.layout = { ...working.layout, ...patch }
    const layout = await getBridge().arrange(working, 0)
    working.placements = layout.placements
    pushPast(before)
    editor.snapshot = normalizeSnapshot(working)
    editor.candidates = []
    editor.candidatesOpen = false
    closeTransientUi()
    markDirty()
    afterSnapshotReplaced(true)
  } catch (error: any) {
    toast(String(error?.message || error || '更新排版失败'), 'error')
  } finally {
    editor.layoutBusy = false
  }
}

export async function changeAspect(aspect: string): Promise<void> {
  if (editor.snapshot.canvas.aspect === aspect) return
  if (editor.layoutBusy) return
  commitTrial()
  closeMerge()
  editor.layoutBusy = true
  try {
    const before = cloneSnapshot(editor.snapshot)
    const working = cloneSnapshot(before)
    const longEdge = working.export.longEdge || Math.max(working.canvas.width, working.canvas.height)
    const dims = dimensionsFor(aspect, longEdge)
    working.canvas = { aspect, width: dims.width, height: dims.height }
    if (working.photos.length) {
      const layout = await getBridge().arrange(working, 0)
      working.placements = layout.placements
    }
    pushPast(before)
    editor.snapshot = normalizeSnapshot(working)
    editor.candidates = []
    editor.candidatesOpen = false
    closeTransientUi()
    markDirty()
    afterSnapshotReplaced(true)
  } catch (error: any) {
    toast(String(error?.message || error || '切换画布比例失败'), 'error')
  } finally {
    editor.layoutBusy = false
  }
}

export function setResolution(longEdge: number): void {
  const safe = Math.max(512, Math.round(longEdge))
  mutateSnapshot((draft) => {
    const dims = dimensionsFor(draft.canvas.aspect, safe)
    draft.canvas.width = dims.width
    draft.canvas.height = dims.height
    draft.export.longEdge = safe
  })
}

export function setExportFormat(format: ExportFormat): void {
  if (editor.snapshot.export.format === format) return
  mutateSnapshot((draft) => {
    draft.export.format = format
  })
}

export function setExportLayer(layer: ProjectSnapshot['export']['layer']): void {
  if (editor.snapshot.export.layer === layer) return
  mutateSnapshot((draft) => {
    draft.export.layer = layer
  })
}

export function setExportQuality(quality: number, merge = true): void {
  const safe = Math.min(100, Math.max(40, Math.round(quality)))
  mutateSnapshot(
    (draft) => {
      draft.export.quality = safe
    },
    merge ? { mergeKey: 'export-quality' } : {},
  )
}

export function selectPhoto(photoId: string | null, locate = false): void {
  if (!photoId) {
    clearPhotoSelection()
    return
  }
  const placement = editor.snapshot.placements.find((item) => item.photoId === photoId)
  if (!placement) return
  if (editor.selectedPhotoId && editor.selectedPhotoId !== photoId) {
    closeTransientUi()
  }
  editor.selectedPhotoId = photoId
  editor.cropDraft = { ...placement.crop }
  editor.cropEditing = true
  if (locate) editor.locateToken += 1
  editor.candidatesOpen = false
}

export function clearPhotoSelection(): void {
  closeTransientUi()
}

function selectedPlacement(): Placement | null {
  if (!editor.selectedPhotoId) return null
  return (
    editor.snapshot.placements.find((placement) => placement.photoId === editor.selectedPhotoId) ||
    null
  )
}

function selectedPhoto(): PhotoRecord | null {
  if (!editor.selectedPhotoId) return null
  return editor.snapshot.photos.find((photo) => photo.id === editor.selectedPhotoId) || null
}

export function setCropZoom(zoom: number, mergeKey = 'crop-zoom'): void {
  if (!editor.cropDraft) return
  editor.cropDraft.zoom = Math.min(6, Math.max(1, zoom))
  // Touch the merge key so wheel/slider edits later collapse if applied without changes.
  void mergeKey
}

export function nudgeCropZoom(deltaY: number): void {
  if (!editor.cropDraft) return
  const multiplier = Math.exp(-deltaY * 0.0014)
  editor.cropDraft.zoom = Math.min(6, Math.max(1, editor.cropDraft.zoom * multiplier))
}

export function panCropBy(dxNormalized: number, dyNormalized: number): void {
  if (!editor.cropDraft) return
  const placement = selectedPlacement()
  const photo = selectedPhoto()
  if (!placement || !photo) return
  const canvasAspect = editor.snapshot.canvas.width / Math.max(1, editor.snapshot.canvas.height)
  const boxRatio = (placement.w / Math.max(0.0001, placement.h)) * canvasAspect
  const photoRatio = Math.max(0.05, photo.aspect || 1)
  const zoom = Math.max(1, editor.cropDraft.zoom)
  const viewX = Math.min(1, boxRatio / photoRatio / zoom)
  const viewY = Math.min(1, photoRatio / boxRatio / zoom)
  editor.cropDraft.x = Math.min(1, Math.max(0, editor.cropDraft.x - dxNormalized * viewX))
  editor.cropDraft.y = Math.min(1, Math.max(0, editor.cropDraft.y - dyNormalized * viewY))
}

export function setCropFocus(normalizedX: number, normalizedY: number): void {
  if (!editor.cropDraft) return
  const placement = selectedPlacement()
  const photo = selectedPhoto()
  const zoom = Math.max(1, editor.cropDraft.zoom)
  let minX = 0
  let maxX = 1
  let minY = 0
  let maxY = 1
  if (placement && photo) {
    const canvasAspect = editor.snapshot.canvas.width / Math.max(1, editor.snapshot.canvas.height)
    const boxRatio = (placement.w / Math.max(0.0001, placement.h)) * canvasAspect
    const photoRatio = Math.max(0.05, photo.aspect || 1)
    const viewX = Math.min(1, boxRatio / photoRatio / zoom)
    const viewY = Math.min(1, photoRatio / boxRatio / zoom)
    minX = viewX / 2
    maxX = 1 - viewX / 2
    minY = viewY / 2
    maxY = 1 - viewY / 2
  }
  editor.cropDraft.x = Math.min(maxX, Math.max(minX, normalizedX))
  editor.cropDraft.y = Math.min(maxY, Math.max(minY, normalizedY))
}

export function resetCropDraft(): void {
  if (!editor.cropDraft) return
  editor.cropDraft.zoom = 1
  editor.cropDraft.x = 0.5
  editor.cropDraft.y = 0.5
}

export function applyCrop(): void {
  const placement = selectedPlacement()
  const draft = editor.cropDraft
  if (!placement || !draft) {
    clearPhotoSelection()
    return
  }
  const changed =
    Math.abs(placement.crop.zoom - draft.zoom) > 0.001 ||
    Math.abs(placement.crop.x - draft.x) > 0.001 ||
    Math.abs(placement.crop.y - draft.y) > 0.001
  if (changed) {
    mutateSnapshot((snapshot) => {
      const target = snapshot.placements.find((item) => item.photoId === placement.photoId)
      if (target) target.crop = { ...draft }
    })
    toast('裁剪焦点已更新', 'success')
  }
  clearPhotoSelection()
}

export function cancelCrop(): void {
  clearPhotoSelection()
}

export function toggleSelectedLock(): void {
  const id = editor.selectedPhotoId
  if (!id) return
  togglePhotoLock(id)
}

export function togglePhotoLock(photoId: string): void {
  const target = editor.snapshot.placements.find((item) => item.photoId === photoId)
  if (!target) return
  const nextLocked = !target.locked
  mutateSnapshot((draft) => {
    const placement = draft.placements.find((item) => item.photoId === photoId)
    if (placement) placement.locked = nextLocked
  })
  toast(nextLocked ? '已锁定该照片，重新排序时会留在原位置' : '已取消锁定', 'info')
}

export async function removePhoto(photoId: string): Promise<void> {
  const before = cloneSnapshot(editor.snapshot)
  if (!before.photos.some((photo) => photo.id === photoId)) return
  commitTrial()
  closeMerge()
  const working = cloneSnapshot(before)
  working.photos = working.photos.filter((photo) => photo.id !== photoId)
  working.placements = working.placements.filter((placement) => placement.photoId !== photoId)
  if (working.photos.length) {
    try {
      const layout = await getBridge().arrange(working, 0)
      working.placements = layout.placements
    } catch (error: any) {
      toast(String(error?.message || error || '移除照片后重排失败'), 'error')
      return
    }
  }
  pushPast(before)
  editor.snapshot = normalizeSnapshot(working)
  editor.candidates = []
  editor.candidatesOpen = false
  closeTransientUi()
  markDirty()
  afterSnapshotReplaced(true)
  toast('已从工程中移除照片，本地源文件未被删除', 'info')
}

export async function replaceSelectedPhoto(): Promise<void> {
  const oldId = editor.selectedPhotoId
  if (!oldId || editor.busyReplace) return
  editor.busyReplace = true
  try {
    const result = await getBridge().pick_photos()
    const incoming = result.photos?.[0]
    if (!incoming) return
    commitTrial()
    closeMerge()
    const before = cloneSnapshot(editor.snapshot)
    const working = cloneSnapshot(before)
    const index = working.photos.findIndex((photo) => photo.id === oldId)
    if (index < 0) return
    working.photos[index] = incoming
    working.placements = working.placements.map((placement) =>
      placement.photoId === oldId
        ? { ...placement, photoId: incoming.id, crop: { zoom: 1, x: 0.5, y: 0.5 } }
        : placement,
    )
    const layout = await getBridge().arrange(working, 0)
    working.placements = layout.placements
    pushPast(before)
    editor.snapshot = normalizeSnapshot(working)
    editor.candidates = []
    editor.candidatesOpen = false
    closeTransientUi()
    markDirty()
    afterSnapshotReplaced(true)
    toast(`已替换为 ${incoming.name}`, 'success')
  } catch (error: any) {
    toast(String(error?.message || error || '替换照片失败'), 'error')
  } finally {
    editor.busyReplace = false
  }
}

export function swapPhotosByPhotoId(sourceId: string, targetId: string): void {
  if (!sourceId || !targetId || sourceId === targetId) return
  const sourceIndex = editor.snapshot.placements.findIndex((placement) => placement.photoId === sourceId)
  const targetIndex = editor.snapshot.placements.findIndex((placement) => placement.photoId === targetId)
  if (sourceIndex < 0 || targetIndex < 0) return
  mutateSnapshot((draft) => {
    const a = draft.placements[sourceIndex]
    const b = draft.placements[targetIndex]
    const payloadA = { photoId: a.photoId, crop: { ...a.crop }, locked: a.locked }
    const payloadB = { photoId: b.photoId, crop: { ...b.crop }, locked: b.locked }
    Object.assign(a, payloadB)
    Object.assign(b, payloadA)
  })
  closeTransientUi()
  toast('已交换两张照片 · Ctrl+Z 可撤销', 'success', { timeout: 2200 })
}

export function locatePhoto(photoId: string): void {
  selectPhoto(photoId, true)
}

export function normalizeExportStatus(raw:any, jobId: string): ExportStatusResult {
  const source = raw && typeof raw === 'object' ? raw : {}
  const rawStatus = String(source.state || source.status || '').toLowerCase()
  let state: ExportStatusResult['state'] = 'running'
  if (['done', 'completed', 'complete', 'success', 'finished'].includes(rawStatus)) state = 'done'
  else if (['error', 'failed', 'failure'].includes(rawStatus)) state = 'error'
  else if (['cancelled', 'canceled', 'aborted'].includes(rawStatus)) state = 'cancelled'
  else if (['queued', 'pending', 'waiting'].includes(rawStatus)) state = 'queued'
  else if (rawStatus) state = 'running'
  const progressRaw = Number(source.progress ?? source.percent ?? 0)
  const progress = progressRaw <= 1 ? progressRaw * 100 : progressRaw
  return {
    state,
    status: rawStatus,
    progress: Number.isFinite(progress) ? progress : undefined,
    stage: source.stage || source.message || '',
    path: source.path || source.outputPath || source.output_path,
    error: source.error || source.message,
    raw: undefined,
    jobId,
  } as ExportStatusResult
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms))
}

export async function startExport(): Promise<void> {
  if (editor.exportJob.active) return
  if (!editor.snapshot.photos.length) {
    toast('先导入照片，再导出年度海报', 'warning')
    return
  }
  commitTrial()
  closeMerge()
  const format = editor.snapshot.export.format
  const runToken = ++exportPollToken
  let chosen: ExportPathResult | string | null = null
  try {
    chosen = await getBridge().pick_export_path(format, editor.snapshot.name)
  } catch (error: any) {
    toast(String(error?.message || error || '无法选择导出位置'), 'error')
    return
  }
  const pickedPath =
    typeof chosen === 'string'
      ? chosen
      : chosen?.cancelled
        ? null
        : chosen?.path || null
  if (!pickedPath) return
  editor.exportJob = {
    active: true,
    completed: false,
    jobId: null,
    progress: 2,
    stage: '正在准备导出任务',
    path: pickedPath,
    format,
    cancelling: false,
    error: '',
  }
  try {
    const options = {
      longEdge: editor.snapshot.export.longEdge,
      format,
      quality: editor.snapshot.export.quality,
      layer: editor.snapshot.export.layer,
    }
    const started = await getBridge().start_export(cloneSnapshot(editor.snapshot), options, pickedPath)
    const jobId =
      typeof started === 'string'
        ? started
        : started?.jobId || started?.job_id || started?.id || ''
    if (!jobId) throw new Error('导出任务未能启动')
    editor.exportJob.jobId = jobId
    while (runToken === exportPollToken && editor.exportJob.jobId === jobId) {
      const status = normalizeExportStatus(await getBridge().export_status(jobId), jobId)
      if (runToken !== exportPollToken) break
      if (status.progress !== undefined) {
        editor.exportJob.progress = Math.max(
          editor.exportJob.progress,
          Math.min(100, status.progress),
        )
      }
      if (status.stage) editor.exportJob.stage = status.stage
      if (status.state === 'done') {
        editor.exportJob.progress = 100
        editor.exportJob.stage = '导出完成'
        editor.exportJob.active = false
        editor.exportJob.completed = true
        editor.exportJob.path = status.path || pickedPath
        const finalPath = editor.exportJob.path
        toast(`已导出 ${format.toUpperCase()}：${finalPath}`, 'success', {
          actionLabel: '打开文件夹',
          onAction: () => openFolder(finalPath),
          timeout: 8000,
        })
        break
      }
      if (status.state === 'cancelled') {
        editor.exportJob.active = false
        editor.exportJob.stage = '已取消导出'
        toast('已取消导出', 'info')
        break
      }
      if (status.state === 'error') {
        throw new Error(status.error || '导出失败')
      }
      await delay(150)
    }
  } catch (error: any) {
    if (runToken !== exportPollToken) return
    const message = String(error?.message || error || '导出失败')
    editor.exportJob.active = false
    editor.exportJob.error = message
    editor.exportJob.stage = '导出失败'
    toast(message, 'error')
  }
}

export async function cancelExport(): Promise<void> {
  const job = editor.exportJob
  if (!job.active || job.cancelling) return
  job.cancelling = true
  job.stage = '正在取消…'
  if (job.jobId) {
    try {
      await getBridge().cancel_export(job.jobId)
    } catch {
      // The polling loop still observes a cancelled state when supported.
    }
  } else {
    exportPollToken += 1
    job.active = false
    job.stage = '已取消导出'
  }
}

export function dismissExportBanner(): void {
  if (!editor.exportJob.active) editor.exportJob = { ...blankExport }
}

export async function openFolder(path: string): Promise<void> {
  try {
    const result = await getBridge().open_folder(path)
    if (result && typeof result === 'object' && (result as any).ok === false) {
      toast(String((result as any).message || '无法打开文件夹'), 'info')
    }
  } catch (error: any) {
    toast(String(error?.message || error || '无法打开文件夹'), 'info')
  }
}

export function toggleSidebar(): void {
  editor.sidebarCollapsed = !editor.sidebarCollapsed
}

export function setInspectorTab(tab: InspectorTab): void {
  editor.inspectorTab = tab
  editor.sidebarCollapsed = false
}

export function openHelp(): void {
  editor.helpOpen = true
}

export function closeHelp(): void {
  editor.helpOpen = false
}

export function ensurePlacements(): void {
  if (editor.snapshot.photos.length && editor.snapshot.placements.length !== editor.snapshot.photos.length) {
    void updateLayout({})
  }
}
