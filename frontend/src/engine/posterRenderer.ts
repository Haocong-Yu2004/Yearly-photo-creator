import type { CropState, PhotoRecord, Placement, ProjectSnapshot, YearState } from '@/types'
import { drawYear } from '@/engine/yearRenderer'
import { getLoadedImage, loadImage, photoPreviewUrl } from '@/engine/imageCache'

export interface PosterDrawOptions {
  layer?: 'full' | 'wall' | 'year'
  clear?: boolean
  background?: string
  yearUseCache?: boolean
}

export interface PreviewOverlayOptions {
  selectedPhotoId?: string | null
  cropMode?: boolean
  cropDraft?: CropState | null
  swapSourceId?: string | null
  swapTargetId?: string | null
  showSelection?: boolean
}

export function normalizeHex(input: string, fallback = '#4b5563'): string {
  const value = String(input || '').trim()
  if (/^#[0-9a-f]{6}$/i.test(value)) return value
  if (/^#[0-9a-f]{3}$/i.test(value)) {
    return '#' + value.slice(1).split('').map((part) => part + part).join('')
  }
  return fallback
}

export function drawPhotoFallback(
  ctx: CanvasRenderingContext2D,
  photo: PhotoRecord | undefined,
  x: number,
  y: number,
  w: number,
  h: number,
) {
  const colors = (photo?.palette?.length ? photo.palette : ['#758293', '#c4a98c', '#3f4854']).map(
    (color) => normalizeHex(color, '#758293'),
  )
  const gradient = ctx.createLinearGradient(x, y, x + w, y + h)
  gradient.addColorStop(0, colors[0])
  gradient.addColorStop(0.52, colors[Math.min(1, colors.length - 1)])
  gradient.addColorStop(1, colors[colors.length - 1])
  ctx.fillStyle = gradient
  ctx.fillRect(x, y, w, h)
  const radius = Math.min(w, h) * 0.16
  const glow = ctx.createRadialGradient(
    x + w * (0.3 + ((photo?.brightness ?? 0.5) * 0.4)),
    y + h * 0.32,
    0,
    x + w * 0.48,
    y + h * 0.46,
    Math.max(2, radius * 4.5),
  )
  glow.addColorStop(0, 'rgba(255,255,255,.24)')
  glow.addColorStop(1, 'rgba(255,255,255,0)')
  ctx.fillStyle = glow
  ctx.fillRect(x, y, w, h)
}

export function drawPlacementPhoto(
  ctx: CanvasRenderingContext2D,
  photo: PhotoRecord | undefined,
  placement: Placement,
  width: number,
  height: number,
  cropOverride?: CropState | null,
) {
  const x = placement.x * width
  const y = placement.y * height
  const w = placement.w * width
  const h = placement.h * height
  const image = photo ? getLoadedImage(photoPreviewUrl(photo)) : null
  const crop = cropOverride ?? placement.crop ?? { zoom: 1, x: 0.5, y: 0.5 }

  ctx.save()
  ctx.beginPath()
  ctx.rect(x, y, w, h)
  ctx.clip()
  if (!image) {
    drawPhotoFallback(ctx, photo, x, y, w, h)
    ctx.restore()
    return
  }

  const iw = image.naturalWidth || image.width || 1
  const ih = image.naturalHeight || image.height || 1
  const zoom = Math.max(1, Number(crop.zoom) || 1)
  const scale = Math.max(w / iw, h / ih) * zoom
  const sourceViewW = Math.min(iw, w / scale)
  const sourceViewH = Math.min(ih, h / scale)
  const focusX = Math.min(1, Math.max(0, Number.isFinite(crop.x) ? crop.x : 0.5))
  const focusY = Math.min(1, Math.max(0, Number.isFinite(crop.y) ? crop.y : 0.5))
  const rawSx = focusX * iw - sourceViewW / 2
  const rawSy = focusY * ih - sourceViewH / 2
  const sx = Math.min(iw - sourceViewW, Math.max(0, rawSx))
  const sy = Math.min(ih - sourceViewH, Math.max(0, rawSy))

  // A quarter-pixel overlap avoids hairline seams between neighboring cells.
  ctx.drawImage(
    image,
    sx,
    sy,
    sourceViewW,
    sourceViewH,
    x - 0.25,
    y - 0.25,
    w + 0.5,
    h + 0.5,
  )
  ctx.restore()
}

export function drawPoster(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  snapshot: ProjectSnapshot,
  options: PosterDrawOptions = {},
) {
  const layer = options.layer ?? 'full'
  ctx.save()
  ctx.setTransform(1, 0, 0, 1, 0, 0)
  if (options.clear !== false) {
    ctx.clearRect(0, 0, width, height)
  }
  if (layer !== 'year') {
    ctx.fillStyle = snapshot.photos.length ? '#1c2026' : '#e4e7ea'
    ctx.fillRect(0, 0, width, height)
    const photoMap = new Map(snapshot.photos.map((photo) => [photo.id, photo]))
    snapshot.placements.forEach((placement) => {
      const photo = photoMap.get(placement.photoId)
      drawPlacementPhoto(ctx, photo, placement, width, height)
    })
  } else if (options.background) {
    ctx.fillStyle = options.background
    ctx.fillRect(0, 0, width, height)
  }
  if (layer !== 'wall') {
    drawYear(ctx, width, height, snapshot.year, options.yearUseCache !== false)
  }
  ctx.restore()
}

function getPlacementRect(placement: Placement, width: number, height: number) {
  return {
    x: placement.x * width,
    y: placement.y * height,
    w: placement.w * width,
    h: placement.h * height,
  }
}

export function drawPreview(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  snapshot: ProjectSnapshot,
  overlay: PreviewOverlayOptions = {},
) {
  drawPoster(ctx, width, height, snapshot, { layer: 'full', clear: true, yearUseCache: true })
  const photoMap = new Map(snapshot.photos.map((photo) => [photo.id, photo]))
  const selected = overlay.selectedPhotoId
    ? snapshot.placements.find((placement) => placement.photoId === overlay.selectedPhotoId)
    : null

  if (selected && overlay.cropMode) {
    const rect = getPlacementRect(selected, width, height)
    ctx.save()
    ctx.fillStyle = 'rgba(13, 17, 23, 0.56)'
    ctx.fillRect(0, 0, width, height)
    ctx.restore()
    const photo = photoMap.get(selected.photoId)
    drawPlacementPhoto(ctx, photo, selected, width, height, overlay.cropDraft)
  }

  if (selected && (overlay.showSelection || overlay.cropMode)) {
    const rect = getPlacementRect(selected, width, height)
    const unit = Math.max(1, width / 760)
    ctx.save()
    ctx.strokeStyle = '#ff6a3d'
    ctx.lineWidth = unit * 2.2
    const inset = Math.max(1.5, unit * 1.5)
    ctx.strokeRect(
      rect.x + inset,
      rect.y + inset,
      Math.max(1, rect.w - inset * 2),
      Math.max(1, rect.h - inset * 2),
    )
    if (overlay.cropMode) {
      ctx.fillStyle = 'rgba(255,255,255,.94)'
      const handle = unit * 4.2
      const corners: Array<[number, number]> = [
        [rect.x + inset, rect.y + inset],
        [rect.x + rect.w - inset, rect.y + inset],
        [rect.x + inset, rect.y + rect.h - inset],
        [rect.x + rect.w - inset, rect.y + rect.h - inset],
      ]
      corners.forEach(([cx, cy]) => {
        ctx.beginPath()
        ctx.arc(cx, cy, handle, 0, Math.PI * 2)
        ctx.fill()
        ctx.stroke()
      })
      const draft = overlay.cropDraft ?? selected.crop
      const focusPointX = rect.x + rect.w * Math.min(1, Math.max(0, draft.x))
      const focusPointY = rect.y + rect.h * Math.min(1, Math.max(0, draft.y))
      ctx.beginPath()
      ctx.arc(focusPointX, focusPointY, handle * 0.62, 0, Math.PI * 2)
      ctx.fillStyle = '#ffffff'
      ctx.fill()
      ctx.beginPath()
      ctx.arc(focusPointX, focusPointY, handle * 0.3, 0, Math.PI * 2)
      ctx.fillStyle = '#f05a32'
      ctx.fill()
    }
    ctx.restore()
  }

  if (overlay.swapSourceId) {
    const source = snapshot.placements.find((item) => item.photoId === overlay.swapSourceId)
    if (source) {
      const rect = getPlacementRect(source, width, height)
      ctx.save()
      ctx.setLineDash([Math.max(4, width * 0.008), Math.max(3, width * 0.006)])
      ctx.lineWidth = Math.max(1.5, width * 0.002)
      ctx.strokeStyle = 'rgba(255,255,255,.9)'
      ctx.strokeRect(rect.x + 2, rect.y + 2, rect.w - 4, rect.h - 4)
      ctx.restore()
    }
  }

  if (overlay.swapTargetId && overlay.swapTargetId !== overlay.swapSourceId) {
    const target = snapshot.placements.find((item) => item.photoId === overlay.swapTargetId)
    if (target) {
      const rect = getPlacementRect(target, width, height)
      ctx.save()
      ctx.fillStyle = 'rgba(240, 90, 50, .16)'
      ctx.fillRect(rect.x, rect.y, rect.w, rect.h)
      ctx.strokeStyle = '#ff6a3d'
      ctx.lineWidth = Math.max(2, width * 0.003)
      ctx.strokeRect(rect.x + 2, rect.y + 2, rect.w - 4, rect.h - 4)
      ctx.restore()
    }
  }
}

export async function preloadForVisiblePlacements(snapshot: ProjectSnapshot): Promise<void> {
  const photoMap = new Map(snapshot.photos.map((photo) => [photo.id, photo]))
  await Promise.all(
    snapshot.placements.slice(0, 80).map((placement) => {
      const photo = photoMap.get(placement.photoId)
      return photo ? loadImage(photoPreviewUrl(photo)) : Promise.resolve(null)
    }),
  )
}

export function findPlacementAt(
  placements: Placement[],
  normalizedX: number,
  normalizedY: number,
): Placement | null {
  for (let i = placements.length - 1; i >= 0; i--) {
    const p = placements[i]
    if (
      normalizedX >= p.x &&
      normalizedX <= p.x + p.w &&
      normalizedY >= p.y &&
      normalizedY <= p.y + p.h
    ) {
      return p
    }
  }
  return null
}

export function isPointInsideYear(year: YearState, nx: number, ny: number): boolean {
  return (
    Math.abs(nx - year.x) <= year.width * 0.46 &&
    Math.abs(ny - year.y) <= year.height * 0.55
  )
}
