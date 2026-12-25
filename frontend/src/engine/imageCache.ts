import type { PhotoRecord } from '@/types'

interface CacheEntry {
  image: HTMLImageElement
  ready: boolean
  failed: boolean
  promise: Promise<HTMLImageElement | null>
}

const cache = new Map<string, CacheEntry>()

function resolveUrl(url: string): string {
  if (!url) return ''
  try {
    return new URL(url, window.location.href).href
  } catch {
    return url
  }
}

export function getLoadedImage(url: string): HTMLImageElement | null {
  const entry = cache.get(resolveUrl(url))
  return entry?.ready && !entry.failed ? entry.image : null
}

export function loadImage(url: string): Promise<HTMLImageElement | null> {
  if (!url) return Promise.resolve(null)
  const absolute = resolveUrl(url)
  const existing = cache.get(absolute)
  if (existing) return existing.promise

  const image = new Image()
  image.decoding = 'async'
  try {
    if (new URL(absolute).origin !== window.location.origin) {
      image.crossOrigin = 'anonymous'
    }
  } catch {
    // Relative and data URLs keep their default loading mode.
  }

  const entry = {
    image,
    ready: false,
    failed: false,
  } as CacheEntry
  entry.promise = new Promise((resolve) => {
    image.onload = () => {
      entry.ready = true
      resolve(image)
    }
    image.onerror = () => {
      entry.failed = true
      resolve(null)
    }
  })
  cache.set(absolute, entry)
  image.src = absolute
  return entry.promise
}

export function photoPreviewUrl(photo: PhotoRecord): string {
  return photo.previewUrl || photo.thumbUrl
}

export function preloadProjectImages(snapshot: {
  photos: PhotoRecord[]
  placements: Array<{ photoId: string; visible?: number }>
}): void {
  const byId = new Map(snapshot.photos.map((photo) => [photo.id, photo]))
  snapshot.placements.forEach((placement) => {
    const photo = byId.get(placement.photoId)
    if (photo) void loadImage(photoPreviewUrl(photo))
  })
}

export function clearImageCache(): void {
  cache.clear()
}
