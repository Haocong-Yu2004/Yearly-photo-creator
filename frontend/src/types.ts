export type GlyphKind = 'square' | 'rounded' | 'sans' | 'serif' | 'slab' | 'seven'
export type FillKind = 'gradient' | 'solid' | 'none'
export type LayoutMode = 'mosaic' | 'rows'
export type ColorOrder = 'warm-cool' | 'cluster' | 'brightness' | 'time' | 'random' | 'manual'
export type ExportFormat = 'jpg' | 'png'
export type ExportLayer = 'full' | 'wall' | 'year'

export interface YearStyle {
  id: string
  name: string
  description?: string
  glyph: GlyphKind
  fill: FillKind
  colors: string[]
  angle: number
  opacity: number
  stroke: number
  tracking: number
  weight: number
  shadow: number
  bevel: number
  glow: number
  perDigit?: boolean
  sheen?: number
  shadowColor?: string
  hardShadow?: string
  builtin?: boolean
}

export interface YearState {
  text: string
  x: number
  y: number
  width: number
  height: number
  styleId: string
  opacity: number
  style: YearStyle
}

export interface LayoutState {
  mode: LayoutMode
  avoidYear: boolean
  colorOrder: ColorOrder
  reverse: boolean
  seed: number
}

export interface CropState {
  zoom: number
  x: number
  y: number
}

export interface PhotoRecord {
  id: string
  name: string
  path: string
  width: number
  height: number
  thumbUrl: string
  previewUrl: string
  warmth: number
  brightness: number
  saturation: number
  aspect: number
  palette: string[]
  capturedAt?: string
  isDuplicate?: boolean
  hasAlpha?: boolean
}

export interface Placement {
  photoId: string
  x: number
  y: number
  w: number
  h: number
  zone: 'top' | 'middle' | 'bottom' | string
  locked: boolean
  crop: CropState
  visible: number
}

export interface ExportState {
  format: ExportFormat
  quality: number
  layer: ExportLayer
  longEdge: number
}

export interface CanvasState {
  width: number
  height: number
  aspect: string
}

export interface ProjectSnapshot {
  version: number
  name: string
  canvas: CanvasState
  year: YearState
  layout: LayoutState
  photos: PhotoRecord[]
  placements: Placement[]
  export: ExportState
}

export interface RejectedPhoto {
  path: string
  name: string
  reason: string
}

export interface DuplicatePhoto {
  id: string
  duplicateOf: string
}

export interface ImportResult {
  photos: PhotoRecord[]
  rejected: RejectedPhoto[]
  duplicates: DuplicatePhoto[]
}

export interface LayoutMetrics {
  averageCrop?: number
  maxCrop?: number
  hiddenCount?: number
  score?: number
  [key: string]: unknown
}

export interface LayoutResult {
  placements: Placement[]
  metrics: LayoutMetrics
}

export interface BootstrapResult {
  session?: string
  origin?: string
  token?: string
  presets?: YearStyle[]
  recentStyles?: string[]
  project?: ProjectSnapshot | null
  appVersion?: string
  customStyles?: YearStyle[]
  styleUsage?: Record<string, number>
}

export interface SaveProjectResult {
  path?: string | null
  savedAt?: string
  cancelled?: boolean
}

export interface OpenProjectResult {
  project?: ProjectSnapshot | null
  path?: string | null
  cancelled?: boolean
}

export interface ExportPathResult {
  path?: string | null
  cancelled?: boolean
}

export interface StartExportResult {
  jobId?: string
  job_id?: string
  id?: string
}

export interface ExportStatusResult {
  state?: 'queued' | 'running' | 'done' | 'completed' | 'error' | 'failed' | 'cancelled' | 'canceled'
  status?: string
  progress?: number
  stage?: string
  message?: string
  path?: string
  outputPath?: string
  error?: string
}

export interface BridgeApi {
  bootstrap(): Promise<BootstrapResult>
  pick_photos(): Promise<ImportResult>
  pick_folder(): Promise<ImportResult>
  load_demo(count?: number): Promise<ImportResult>
  arrange(snapshot: ProjectSnapshot, variant?: number): Promise<LayoutResult>
  save_project(snapshot: ProjectSnapshot, path?: string | null): Promise<SaveProjectResult>
  autosave?(snapshot: ProjectSnapshot): Promise<{ ok?: boolean; savedAt?: string }>
  open_project(path?: string | null): Promise<OpenProjectResult>
  save_style(style: YearStyle): Promise<YearStyle[]>
  get_styles(): Promise<{ presets: YearStyle[]; custom: YearStyle[] }>
  remember_style?(styleId: string): Promise<unknown>
  start_export(
    snapshot: ProjectSnapshot,
    options: Record<string, unknown>,
    path?: string | null,
  ): Promise<StartExportResult | string>
  export_status(jobId: string): Promise<ExportStatusResult>
  cancel_export(jobId: string): Promise<unknown>
  pick_export_path(format: ExportFormat, name?: string): Promise<ExportPathResult | string>
  open_folder(path: string): Promise<unknown>
  relocate_project?(project: ProjectSnapshot): Promise<OpenProjectResult | ProjectSnapshot>
  import_paths?(paths: string[]): Promise<ImportResult>
}

export interface CandidateOption {
  variant: number
  title: string
  subtitle: string
  placements: Placement[]
  metrics: LayoutMetrics
}

export interface ToastItem {
  id: number
  type: 'info' | 'success' | 'warning' | 'error'
  message: string
  actionLabel?: string
  onAction?: () => void | Promise<void>
  timeout?: number
}
