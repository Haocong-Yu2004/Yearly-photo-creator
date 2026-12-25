import type { ExportFormat, ExportLayer, ExportStatusResult, ProjectSnapshot } from '@/types'
import { dimensionsFor } from '@/model/project'
import { drawPoster } from '@/engine/posterRenderer'
import { loadImage, photoPreviewUrl } from '@/engine/imageCache'
import { ensureYearFonts } from '@/engine/fonts'

interface MockExportJob {
  state: 'running' | 'done' | 'error' | 'cancelled'
  progress: number
  stage: string
  path: string
  error?: string
  cancelled?: boolean
}

const jobs = new Map<string, MockExportJob>()
let jobSequence = 1

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms))
}

function fileNameFromPath(path: string, fallback: string): string {
  const cleaned = path.replace(/\\/g, '/')
  return cleaned.split('/').filter(Boolean).pop() || fallback
}

async function runExport(job: MockExportJob, snapshot: ProjectSnapshot, options: Record<string, any>) {
  try {
    await ensureYearFonts()
    const longEdge = Number(options.longEdge || snapshot.export.longEdge || 4096)
    const dimensions = dimensionsFor(snapshot.canvas.aspect, longEdge)
    const format = (String(options.format || snapshot.export.format || 'jpg').toLowerCase() === 'png' ? 'png' : 'jpg') as ExportFormat
    const layer = (['full', 'wall', 'year'].includes(String(options.layer)) ? options.layer : 'full') as ExportLayer
    const quality = Math.min(1, Math.max(0.4, Number(options.quality || snapshot.export.quality || 95) / 100))

    job.stage = '正在读取照片'
    job.progress = 0.06
    const photoMap = new Map(snapshot.photos.map((photo) => [photo.id, photo]))
    const uniquePhotoIds = Array.from(new Set(snapshot.placements.map((placement) => placement.photoId)))
    let loaded = 0
    const concurrency = 6
    let cursor = 0
    async function worker() {
      while (cursor < uniquePhotoIds.length && !job.cancelled) {
        const id = uniquePhotoIds[cursor++]
        const photo = photoMap.get(id)
        if (photo) {
          await loadImage(photoPreviewUrl(photo))
          loaded += 1
          job.progress = 0.06 + (loaded / Math.max(1, uniquePhotoIds.length)) * 0.34
        }
      }
    }
    await Promise.all(Array.from({ length: Math.min(concurrency, uniquePhotoIds.length) }, worker))
    if (job.cancelled) throw new Error('cancelled')
    await delay(90)
    if (job.cancelled) throw new Error('cancelled')

    job.stage = '正在合成海报与年份'
    job.progress = 0.44
    await delay(30)
    const canvas = document.createElement('canvas')
    canvas.width = dimensions.width
    canvas.height = dimensions.height
    const ctx = canvas.getContext('2d', { alpha: layer === 'year' || format === 'png' })
    if (!ctx) throw new Error('当前环境无法创建导出画布')
    ctx.clearRect(0, 0, dimensions.width, dimensions.height)
    if (format === 'jpg' && layer === 'year') {
      ctx.fillStyle = '#ffffff'
      ctx.fillRect(0, 0, dimensions.width, dimensions.height)
    }
    await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()))
    drawPoster(ctx, dimensions.width, dimensions.height, snapshot, {
      layer,
      clear: false,
      yearUseCache: false,
    })
    if (job.cancelled) throw new Error('cancelled')
    job.stage = format === 'png' ? '正在无损编码 PNG' : `正在编码 JPG · ${Math.round(quality * 100)}%`
    job.progress = 0.74

    const mime = format === 'png' ? 'image/png' : 'image/jpeg'
    const blob = await new Promise<Blob | null>((resolve) => {
      canvas.toBlob((result) => resolve(result), mime, format === 'png' ? undefined : quality)
    })
    if (job.cancelled) throw new Error('cancelled')
    if (!blob) throw new Error('图片编码失败，请尝试降低导出分辨率')
    job.progress = 0.94
    job.stage = '正在写入文件'
    await delay(80)

    const fileName = fileNameFromPath(job.path, `年度摄影.${format}`)
    const downloadUrl = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = downloadUrl
    anchor.download = fileName
    anchor.style.display = 'none'
    document.body.appendChild(anchor)
    anchor.click()
    anchor.remove()
    window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 4000)
    canvas.width = 1
    canvas.height = 1
    job.progress = 1
    job.stage = '导出完成'
    job.state = 'done'
  } catch (error: any) {
    if (job.cancelled || String(error?.message || error).toLowerCase().includes('cancel')) {
      job.state = 'cancelled'
      job.stage = '已取消'
      job.progress = 0
    } else {
      job.state = 'error'
      job.error = String(error?.message || error || '导出失败')
      job.stage = '导出失败'
    }
  }
}

export function startMockExport(
  snapshot: ProjectSnapshot,
  options: Record<string, any>,
  path: string,
): { jobId: string } {
  const jobId = `mock_export_${Date.now()}_${jobSequence++}`
  const job: MockExportJob = {
    state: 'running',
    progress: 0.02,
    stage: '正在准备导出任务',
    path,
  }
  jobs.set(jobId, job)
  void runExport(job, snapshot, options)
  return { jobId }
}

export function getMockExportStatus(jobId: string): ExportStatusResult {
  const job = jobs.get(jobId)
  if (!job) return { state: 'error', error: '导出任务不存在' }
  return {
    state: job.state,
    status: job.state,
    progress: job.progress,
    stage: job.stage,
    path: job.path,
    error: job.error,
  }
}

export function cancelMockExport(jobId: string): { ok: boolean } {
  const job = jobs.get(jobId)
  if (job && job.state === 'running') {
    job.cancelled = true
    job.state = 'cancelled'
    job.stage = '已取消'
  }
  return { ok: true }
}
