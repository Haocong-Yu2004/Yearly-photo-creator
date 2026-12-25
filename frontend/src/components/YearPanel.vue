<script setup lang="ts">
import { computed } from 'vue'
import {
  Blend,
  BookmarkPlus,
  Check,
  Circle,
  Minus,
  Palette,
  Plus,
  RotateCcw,
  SquareDashed,
  Star,
  Type,
  WandSparkles,
  X,
} from 'lucide-vue-next'
import type { FillKind, GlyphKind, YearStyle } from '@/types'
import StylePreview from '@/components/StylePreview.vue'
import SliderControl from '@/components/SliderControl.vue'
import { GLYPH_OPTIONS } from '@/data/presets'
import { normalizeHexColor } from '@/engine/yearRenderer'
import {
  allStyles,
  autoPickYearColors,
  cancelTrial,
  commitTrial,
  editor,
  mutateSnapshot,
  mutateStyle,
  normalizeYearText,
  resetCurrentStyle,
  saveCurrentAsStyle,
  setGalleryFilter,
  setYearText,
  stepYear,
  toggleFavorite,
  tryStyle,
} from '@/stores/editor'

const currentStyle = computed(() => editor.snapshot.year.style)
const yearText = computed(() => editor.snapshot.year.text)

const previewPhoto = computed(() => {
  const photoMap = new Map(editor.snapshot.photos.map((photo) => [photo.id, photo]))
  const centered = [...editor.snapshot.placements]
    .filter((placement) => photoMap.has(placement.photoId))
    .sort((a, b) => {
      const da = Math.hypot(a.x + a.w / 2 - 0.5, a.y + a.h / 2 - 0.5)
      const db = Math.hypot(b.x + b.w / 2 - 0.5, b.y + b.h / 2 - 0.5)
      return da - db
    })[0]
  return centered ? photoMap.get(centered.photoId) || null : editor.snapshot.photos[0] || null
})

const previewBackground = computed(
  () => previewPhoto.value?.previewUrl || previewPhoto.value?.thumbUrl || '',
)

const galleryStyles = computed(() => {
  const styles = allStyles()
  if (editor.galleryFilter === 'favorites') {
    return styles.filter((style) => editor.favorites.includes(style.id))
  }
  if (editor.galleryFilter === 'mine') return editor.customStyles
  return styles
})

const fillOptions: Array<{ value: FillKind; label: string; icon: any }> = [
  { value: 'gradient', label: '渐变', icon: Blend },
  { value: 'solid', label: '纯色', icon: Circle },
  { value: 'none', label: '空心', icon: SquareDashed },
]

type NumberStyleKey =
  | 'angle'
  | 'opacity'
  | 'stroke'
  | 'tracking'
  | 'weight'
  | 'shadow'
  | 'bevel'
  | 'glow'
  | 'sheen'
type YearNumberKey = 'x' | 'y' | 'width' | 'height'

function setStyleNumber(key: NumberStyleKey, value: number, merge = true) {
  mutateStyle(
    (style) => {
      ;(style[key] as number) = value
    },
    merge ? `style-${key}` : undefined,
  )
}

function setYearNumber(key: YearNumberKey, value: number) {
  mutateSnapshot(
    (draft) => {
      draft.year[key] = value
    },
    { mergeKey: `year-${key}` },
  )
}

function centerYear() {
  mutateSnapshot((draft) => {
    draft.year.x = 0.5
    draft.year.y = 0.5
  })
}

function setGlyph(glyph: GlyphKind) {
  mutateStyle((style) => {
    style.glyph = glyph
  })
}

function setFill(fill: FillKind) {
  mutateStyle((style) => {
    style.fill = fill
    if (fill === 'none' && style.stroke < 0.9) style.stroke = 1.8
  })
}

function updateColor(index: number, value: string) {
  mutateStyle(
    (style) => {
      style.colors[index] = value
    },
    `style-color-${index}`,
  )
}

function addColor() {
  if (currentStyle.value.colors.length >= 6) return
  mutateStyle((style) => {
    style.colors.push(style.colors[style.colors.length - 1] || '#ffffff')
  })
}

function setPerDigit(value: boolean) {
  mutateStyle((style) => {
    style.perDigit = value
  })
}

const favoriteCount = computed(
  () => allStyles().filter((style) => editor.favorites.includes(style.id)).length,
)
</script>

<template>
  <section class="inspector-section style-section">
    <header class="section-heading">
      <div class="section-heading__title">
        <Type :size="16" />
        <h2>年份样式</h2>
      </div>
      <button type="button" class="text-icon-button" title="恢复当前样式默认值" @click="resetCurrentStyle">
        <RotateCcw :size="14" />
        重置
      </button>
    </header>

    <div v-if="editor.trialBase" class="trial-banner">
      <div class="trial-banner__copy">
        <span class="trial-dot"></span>
        <span>正在试用「{{ currentStyle.name }}」</span>
      </div>
      <div class="trial-banner__actions">
        <button type="button" class="trial-button trial-button--keep" title="保留此样式  Enter" @click="commitTrial">
          <Check :size="13" />
          保留
        </button>
        <button type="button" class="trial-button" title="恢复试用前样式  Esc" @click="cancelTrial">
          <X :size="13" />
          取消
        </button>
      </div>
    </div>

    <div class="current-style-card">
      <StylePreview
        :style="currentStyle"
        :text="yearText"
        :background-url="previewBackground"
        :width="560"
        :height="222"
      />
      <div class="current-style-card__shade"></div>
      <div class="current-style-card__badge">当前样式</div>
      <button
        type="button"
        class="card-star"
        :class="{ 'is-favorite': editor.favorites.includes(currentStyle.id) }"
        :title="editor.favorites.includes(currentStyle.id) ? '取消收藏' : '收藏此样式'"
        @click="toggleFavorite(currentStyle.id)"
      >
        <Star :size="15" :fill="editor.favorites.includes(currentStyle.id) ? 'currentColor' : 'none'" />
      </button>
      <div class="current-style-card__copy">
        <strong>{{ currentStyle.name }}</strong>
        <span>{{ currentStyle.description || '自定义年份外观' }}</span>
      </div>
    </div>

    <div class="year-stepper-row">
      <label class="field-label" for="year-text-input">年份</label>
      <div class="year-stepper">
        <button type="button" title="上一年" aria-label="年份减一" @click="stepYear(-1)">
          <Minus :size="15" />
        </button>
        <input
          id="year-text-input"
          :value="yearText"
          type="text"
          inputmode="numeric"
          maxlength="4"
          aria-label="年份数字"
          @input="setYearText(($event.target as HTMLInputElement).value)"
          @blur="normalizeYearText"
          @keydown.enter="($event.target as HTMLInputElement).blur()"
        />
        <button type="button" title="下一年" aria-label="年份加一" @click="stepYear(1)">
          <Plus :size="15" />
        </button>
      </div>
    </div>

    <div class="gallery-tabs" role="tablist" aria-label="样式分类">
      <button
        type="button"
        role="tab"
        :aria-selected="editor.galleryFilter === 'all'"
        :class="{ 'is-active': editor.galleryFilter === 'all' }"
        @click="setGalleryFilter('all')"
      >
        全部样式
        <span>{{ allStyles().length }}</span>
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="editor.galleryFilter === 'favorites'"
        :class="{ 'is-active': editor.galleryFilter === 'favorites' }"
        @click="setGalleryFilter('favorites')"
      >
        收藏
        <span>{{ favoriteCount }}</span>
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="editor.galleryFilter === 'mine'"
        :class="{ 'is-active': editor.galleryFilter === 'mine' }"
        @click="setGalleryFilter('mine')"
      >
        我的样式
        <span>{{ editor.customStyles.length }}</span>
      </button>
    </div>

    <div v-if="galleryStyles.length" class="style-gallery">
      <div v-for="style in galleryStyles" :key="style.id" class="style-card-wrap">
        <button
          type="button"
          class="style-card"
          :class="{
            'is-active': editor.snapshot.year.styleId === style.id,
            'is-trying': editor.trialStyleId === style.id,
          }"
          :aria-pressed="editor.snapshot.year.styleId === style.id"
          :title="`${style.name}${style.description ? ` · ${style.description}` : ''}（单击试用，Esc 回退）`"
          @click="tryStyle(style)"
        >
          <StylePreview
            :style="style"
            :text="yearText"
            :background-url="previewBackground"
            :width="440"
            :height="190"
          />
          <span class="style-card__name">{{ style.name }}</span>
        </button>
        <button
          type="button"
          class="style-card__star"
          :class="{ 'is-favorite': editor.favorites.includes(style.id) }"
          :title="editor.favorites.includes(style.id) ? '取消收藏' : '收藏样式'"
          @click="toggleFavorite(style.id)"
        >
          <Star :size="12" :fill="editor.favorites.includes(style.id) ? 'currentColor' : 'none'" />
        </button>
      </div>
    </div>
    <div v-else class="gallery-empty">
      <Star :size="19" />
      <span v-if="editor.galleryFilter === 'favorites'">还没有收藏样式，点击样式卡右上角的星标即可收藏。</span>
      <span v-else>还没有保存自己的样式，微调外观后点击下方“保存为我的样式”。</span>
    </div>

    <button type="button" class="save-style-button" @click="saveCurrentAsStyle">
      <BookmarkPlus :size="16" />
      将当前外观保存为我的样式
    </button>

    <details class="inspector-details" open>
      <summary>
        <span><Palette :size="15" /> 外观微调</span>
        <span class="summary-hint">字形 · 着色 · 光影</span>
      </summary>
      <div class="details-body">
        <div class="control-block">
          <div class="control-block__head">
            <span class="field-label">字形</span>
            <span class="field-value">{{ GLYPH_OPTIONS.find((item) => item.value === currentStyle.glyph)?.label }}</span>
          </div>
          <div class="glyph-grid" role="group" aria-label="数字字形">
            <button
              v-for="glyph in GLYPH_OPTIONS"
              :key="glyph.value"
              type="button"
              class="glyph-option"
              :class="{ 'is-active': currentStyle.glyph === glyph.value }"
              :title="glyph.label"
              @click="setGlyph(glyph.value)"
            >
              <span>{{ glyph.mark }}</span>
              <small>{{ glyph.label }}</small>
            </button>
          </div>
        </div>

        <div class="control-block">
          <div class="control-block__head">
            <span class="field-label">填充方式</span>
          </div>
          <div class="segmented-control">
            <button
              v-for="option in fillOptions"
              :key="option.value"
              type="button"
              :class="{ 'is-active': currentStyle.fill === option.value }"
              @click="setFill(option.value)"
            >
              <component :is="option.icon" :size="14" />
              {{ option.label }}
            </button>
          </div>
        </div>

        <div class="control-block">
          <div class="control-block__head">
            <span class="field-label">
              {{ currentStyle.fill === 'gradient' ? '渐变色标' : currentStyle.fill === 'none' ? '描边颜色' : '主体颜色' }}
            </span>
            <button
              v-if="currentStyle.fill === 'gradient'"
              type="button"
              class="inline-add-button"
              :disabled="currentStyle.colors.length >= 6"
              title="增加渐变色标"
              @click="addColor"
            >
              <Plus :size="13" />
              色标
            </button>
          </div>
          <div class="color-swatches">
            <label
              v-for="(color, index) in currentStyle.colors"
              :key="index"
              class="color-swatch"
              :style="{ backgroundColor: normalizeHexColor(color) }"
              :title="`色标 ${index + 1}：${color}`"
            >
              <input
                type="color"
                :value="normalizeHexColor(color)"
                :aria-label="`色标 ${index + 1}`"
                @input="updateColor(index, ($event.target as HTMLInputElement).value)"
              />
            </label>
            <button
              v-if="currentStyle.fill === 'gradient' && currentStyle.colors.length < 6"
              type="button"
              class="swatch-add"
              title="增加渐变色标"
              @click="addColor"
            >
              <Plus :size="15" />
            </button>
          </div>
          <div v-if="currentStyle.fill === 'gradient'" class="inline-toggle-row">
            <div>
              <strong>每位数字独立着色</strong>
              <span>各数字使用自己的颜色过渡</span>
            </div>
            <button
              type="button"
              class="switch-button"
              role="switch"
              :aria-checked="Boolean(currentStyle.perDigit)"
              :class="{ 'is-on': currentStyle.perDigit }"
              title="逐位独立着色"
              @click="setPerDigit(!currentStyle.perDigit)"
            >
              <span></span>
            </button>
          </div>
          <button type="button" class="auto-color-button" @click="autoPickYearColors">
            <WandSparkles :size="15" />
            从附近照片自动取色
          </button>
        </div>

        <SliderControl
          v-if="currentStyle.fill === 'gradient'"
          :model-value="currentStyle.angle"
          label="渐变角度"
          :min="0"
          :max="180"
          :step="1"
          unit="°"
          @update:model-value="setStyleNumber('angle', $event)"
        />
        <SliderControl
          :model-value="currentStyle.opacity"
          label="不透明度"
          :min="0.08"
          :max="1"
          :step="0.01"
          :display="(value) => `${Math.round(value * 100)}%`"
          @update:model-value="setStyleNumber('opacity', $event)"
        />
        <SliderControl
          :model-value="currentStyle.stroke"
          label="描边粗细"
          :min="0"
          :max="6"
          :step="0.1"
          :display="(value) => `${value.toFixed(1)}%`"
          @update:model-value="setStyleNumber('stroke', $event)"
        />
        <SliderControl
          :model-value="currentStyle.tracking"
          label="字距"
          :min="-0.04"
          :max="0.14"
          :step="0.005"
          :display="(value) => `${Math.round(value * 100)}%`"
          @update:model-value="setStyleNumber('tracking', $event)"
        />
        <SliderControl
          :model-value="currentStyle.weight"
          label="笔画分量"
          :min="0.72"
          :max="1.25"
          :step="0.01"
          :display="(value) => `${Math.round(value * 100)}%`"
          @update:model-value="setStyleNumber('weight', $event)"
        />
        <SliderControl
          :model-value="currentStyle.bevel"
          label="斜面高光"
          :min="0"
          :max="2"
          :step="0.05"
          :display="(value) => `${value.toFixed(2)}×`"
          @update:model-value="setStyleNumber('bevel', $event)"
        />
        <SliderControl
          :model-value="currentStyle.shadow"
          label="投影强度"
          :min="0"
          :max="2"
          :step="0.05"
          :display="(value) => `${value.toFixed(2)}×`"
          @update:model-value="setStyleNumber('shadow', $event)"
        />
        <SliderControl
          :model-value="currentStyle.glow"
          label="外发光"
          :min="0"
          :max="2"
          :step="0.05"
          :display="(value) => `${value.toFixed(2)}×`"
          @update:model-value="setStyleNumber('glow', $event)"
        />
        <SliderControl
          :model-value="currentStyle.sheen ?? 0"
          label="表面光泽"
          :min="0"
          :max="1.2"
          :step="0.05"
          :display="(value) => `${Math.round((value / 1.2) * 100)}%`"
          @update:model-value="setStyleNumber('sheen', $event)"
        />
      </div>
    </details>

    <details class="inspector-details">
      <summary>
        <span><Type :size="15" /> 位置与大小</span>
        <span class="summary-hint">{{ Math.round(editor.snapshot.year.width * 100) }}% 宽</span>
      </summary>
      <div class="details-body">
        <div class="dual-sliders">
          <SliderControl
            :model-value="editor.snapshot.year.x"
            label="水平位置"
            :min="0.06"
            :max="0.94"
            :step="0.005"
            :display="(value) => `${Math.round(value * 100)}%`"
            @update:model-value="setYearNumber('x', $event)"
          />
          <SliderControl
            :model-value="editor.snapshot.year.y"
            label="垂直位置"
            :min="0.14"
            :max="0.86"
            :step="0.005"
            :display="(value) => `${Math.round(value * 100)}%`"
            @update:model-value="setYearNumber('y', $event)"
          />
        </div>
        <SliderControl
          :model-value="editor.snapshot.year.width"
          label="年份宽度"
          :min="0.32"
          :max="0.96"
          :step="0.005"
          :display="(value) => `${Math.round(value * 100)}%`"
          @update:model-value="setYearNumber('width', $event)"
        />
        <SliderControl
          :model-value="editor.snapshot.year.height"
          label="年份高度"
          :min="0.1"
          :max="0.5"
          :step="0.005"
          :display="(value) => `${Math.round(value * 100)}%`"
          @update:model-value="setYearNumber('height', $event)"
        />
        <button
          type="button"
          class="center-year-button"
          @click="centerYear"
        >
          居中年份
        </button>
      </div>
    </details>
  </section>
</template>
