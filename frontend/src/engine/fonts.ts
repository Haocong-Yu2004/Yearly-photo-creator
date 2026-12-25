import archivoUrl from '@/assets/fonts/ArchivoBlack-Regular.ttf?url'
import fredokaUrl from '@/assets/fonts/Fredoka.ttf?url'
import playfairUrl from '@/assets/fonts/PlayfairDisplay.ttf?url'
import slabUrl from '@/assets/fonts/AlfaSlabOne-Regular.ttf?url'

let fontsPromise: Promise<void> | null = null

export function ensureYearFonts(): Promise<void> {
  if (fontsPromise) return fontsPromise
  if (typeof document === 'undefined' || !('fonts' in document)) {
    fontsPromise = Promise.resolve()
    return fontsPromise
  }

  const definitions: Array<[string, string, FontFaceDescriptors]> = [
    ['YP Archivo', archivoUrl, { weight: '400', style: 'normal' }],
    ['YP Fredoka', fredokaUrl, { weight: '300 700', style: 'normal' }],
    ['YP Playfair', playfairUrl, { weight: '400 900', style: 'normal' }],
    ['YP Slab', slabUrl, { weight: '400', style: 'normal' }],
  ]

  fontsPromise = Promise.all(
    definitions.map(async ([family, source, descriptors]) => {
      try {
        const face = new FontFace(family, `url("${source}")`, descriptors)
        await face.load()
        document.fonts.add(face)
      } catch (error) {
        console.warn(`无法加载年份字体 ${family}`, error)
      }
    }),
  ).then(async () => {
    await Promise.all(
      definitions.map(([family]) =>
        document.fonts.load(`400 80px "${family}"`).catch(() => []),
      ),
    )
  })
  return fontsPromise
}
