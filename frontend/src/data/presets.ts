import type { ColorOrder, ExportFormat, GlyphKind, LayoutMode, YearStyle } from '@/types'

export const BUILTIN_STYLES: YearStyle[] = [
  {
    id: 'classic',
    name: '经典立体',
    description: '蓝灰至香槟金，高光斜面与柔和投影',
    glyph: 'square',
    fill: 'gradient',
    colors: ['#7893ab', '#aba9a1', '#d8ba98', '#f7d7ae'],
    angle: 8,
    opacity: 1,
    stroke: 0,
    tracking: 0.02,
    weight: 1,
    shadow: 1.15,
    bevel: 1.35,
    glow: 0,
    sheen: 0.45,
    shadowColor: '#17120e',
    builtin: true,
  },
  {
    id: 'minimal',
    name: '简约渐变',
    description: '粉橙到浅黄，轻盈而清晰',
    glyph: 'square',
    fill: 'gradient',
    colors: ['#ff6e8a', '#ff8b70', '#ffb65c', '#ffe38c'],
    angle: 90,
    opacity: 0.96,
    stroke: 0,
    tracking: 0.025,
    weight: 1,
    shadow: 0.18,
    bevel: 0.2,
    glow: 0,
    sheen: 0.12,
    builtin: true,
  },
  {
    id: 'pure-white',
    name: '极简纯白',
    description: '干净无衬线，轻微暗影',
    glyph: 'sans',
    fill: 'solid',
    colors: ['#fffdf8'],
    angle: 0,
    opacity: 0.98,
    stroke: 0,
    tracking: 0.02,
    weight: 0.94,
    shadow: 0.72,
    bevel: 0.26,
    glow: 0.12,
    builtin: true,
  },
  {
    id: 'soft-round',
    name: '圆润柔光',
    description: '饱满圆角与柔和光晕',
    glyph: 'rounded',
    fill: 'gradient',
    colors: ['#cde9ff', '#f7c9df', '#ffb48f'],
    angle: 28,
    opacity: 1,
    stroke: 0,
    tracking: 0.025,
    weight: 0.98,
    shadow: 0.5,
    bevel: 0.48,
    glow: 0.32,
    sheen: 0.28,
    builtin: true,
  },
  {
    id: 'outline',
    name: '空心描边',
    description: '只留轮廓，让照片穿过笔画',
    glyph: 'sans',
    fill: 'none',
    colors: ['#fffaf2'],
    angle: 0,
    opacity: 0.96,
    stroke: 2.2,
    tracking: 0.035,
    weight: 0.92,
    shadow: 0.45,
    bevel: 0.08,
    glow: 0.18,
    builtin: true,
  },
  {
    id: 'champagne',
    name: '香槟金属',
    description: '衬线金属反光，暖金高光',
    glyph: 'serif',
    fill: 'gradient',
    colors: ['#755128', '#f6d992', '#a26d2b', '#fff2c8', '#aa7a3e'],
    angle: 106,
    opacity: 1,
    stroke: 0,
    tracking: 0.01,
    weight: 1.08,
    shadow: 0.7,
    bevel: 1.55,
    glow: 0.12,
    sheen: 0.65,
    builtin: true,
  },
  {
    id: 'retro-print',
    name: '复古印刷',
    description: '米白粗衬线与砖红硬投影',
    glyph: 'slab',
    fill: 'solid',
    colors: ['#f5e7ca'],
    angle: 0,
    opacity: 1,
    stroke: 0,
    tracking: 0.01,
    weight: 0.98,
    shadow: 1,
    bevel: 0.42,
    glow: 0,
    shadowColor: '#b94d35',
    hardShadow: '#b94d35',
    builtin: true,
  },
  {
    id: 'digital-clock',
    name: '电子时钟',
    description: '七段数码字形与珊瑚色外发光',
    glyph: 'seven',
    fill: 'solid',
    colors: ['#ff6047'],
    angle: 0,
    opacity: 1,
    stroke: 0,
    tracking: 0.06,
    weight: 1,
    shadow: 0.25,
    bevel: 0.28,
    glow: 1.15,
    sheen: 0.12,
    builtin: true,
  },
]

export const GLYPH_OPTIONS: Array<{ value: GlyphKind; label: string; mark: string }> = [
  { value: 'square', label: '方块', mark: '方' },
  { value: 'rounded', label: '圆体', mark: '圆' },
  { value: 'sans', label: '黑体', mark: '黑' },
  { value: 'serif', label: '衬线', mark: '衬' },
  { value: 'slab', label: '粗衬线', mark: '厚' },
  { value: 'seven', label: '数码', mark: '7' },
]

export const LAYOUT_MODES: Array<{ value: LayoutMode; label: string; hint: string }> = [
  { value: 'mosaic', label: '错落拼贴', hint: '上下分列，边界自然错开' },
  { value: 'rows', label: '等高行', hint: '横向等高排列，节奏整齐' },
]

export const COLOR_ORDERS: Array<{ value: ColorOrder; label: string }> = [
  { value: 'warm-cool', label: '冷暖渐变' },
  { value: 'cluster', label: '相似色聚类' },
  { value: 'brightness', label: '明暗层次' },
  { value: 'time', label: '拍摄时间' },
  { value: 'random', label: '随机灵感' },
]

export interface AspectPreset {
  value: string
  label: string
  ratio: number
  orientation: 'square' | 'portrait' | 'landscape'
}

export const ASPECT_PRESETS: AspectPreset[] = [
  { value: '1:1', label: '1:1', ratio: 1, orientation: 'square' },
  { value: '2:3', label: '2:3', ratio: 2 / 3, orientation: 'portrait' },
  { value: '3:4', label: '3:4', ratio: 3 / 4, orientation: 'portrait' },
  { value: '9:16', label: '9:16', ratio: 9 / 16, orientation: 'portrait' },
  { value: '4:3', label: '4:3', ratio: 4 / 3, orientation: 'landscape' },
  { value: '16:9', label: '16:9', ratio: 16 / 9, orientation: 'landscape' },
]

export const RESOLUTION_PRESETS = [
  { longEdge: 2048, label: '2K', hint: '快速分享' },
  { longEdge: 4096, label: '4K', hint: '推荐高清' },
  { longEdge: 6144, label: '6K', hint: '大幅输出' },
  { longEdge: 8192, label: '8K', hint: '收藏级' },
]

export const FORMAT_OPTIONS: Array<{ value: ExportFormat; label: string }> = [
  { value: 'jpg', label: 'JPG' },
  { value: 'png', label: 'PNG' },
]

export const STYLE_GLYPH_FONTS: Record<Exclude<GlyphKind, 'square' | 'seven'>, string> = {
  rounded: '"YP Fredoka", "Arial Rounded MT Bold", sans-serif',
  sans: '"YP Archivo", "Arial Black", sans-serif',
  serif: '"YP Playfair", Georgia, serif',
  slab: '"YP Slab", Rockwell, serif',
}

export function clonePreset(style: YearStyle): YearStyle {
  return {
    ...style,
    colors: [...style.colors],
  }
}

export function getDefaultStyle(): YearStyle {
  return clonePreset(BUILTIN_STYLES[0])
}
