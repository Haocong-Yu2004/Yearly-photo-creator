<script setup lang="ts">
import { computed } from 'vue'
import {
  ChevronDown,
  Download,
  FileImage,
  Image as ImageIcon,
  Layers3,
  ShieldCheck,
} from 'lucide-vue-next'
import type { ExportFormat, ExportLayer } from '@/types'
import { FORMAT_OPTIONS, RESOLUTION_PRESETS } from '@/data/presets'
import SliderControl from '@/components/SliderControl.vue'
import {
  editor,
  setExportFormat,
  setExportLayer,
  setExportQuality,
  setResolution,
} from '@/stores/editor'

const currentFormat = computed(() => editor.snapshot.export.format)
const currentResolution = computed(() => editor.snapshot.export.longEdge)
const actualDimensions = computed(
  () => `${editor.snapshot.canvas.width} × ${editor.snapshot.canvas.height} px`,
)
const estimatedName = computed(
  () => `${editor.snapshot.name.replace(/[\\/:*?"<>|]/g, '_') || '年度摄影'}.${currentFormat.value}`,
)
const resolutionLabel = computed(() => {
  const preset = RESOLUTION_PRESETS.find((item) => item.longEdge === currentResolution.value)
  return preset ? `${preset.label} · ${preset.hint}` : `${currentResolution.value} px`
})
const layerLabel = computed(() => {
  if (editor.snapshot.export.layer === 'wall') return '仅照片墙'
  if (editor.snapshot.export.layer === 'year') return '透明年份层'
  return '完整海报'
})

function onResolution(event: Event) {
  setResolution(Number((event.target as HTMLSelectElement).value))
}

function onFormat(format: ExportFormat) {
  setExportFormat(format)
}

function onLayer(event: Event) {
  setExportLayer((event.target as HTMLSelectElement).value as ExportLayer)
}
</script>

<template>
  <section class="inspector-section export-section">
    <header class="section-heading">
      <div class="section-heading__title">
        <Download :size="16" />
        <h2>输出规格</h2>
      </div>
      <span class="section-note">按原图合成</span>
    </header>

    <div class="export-receipt">
      <span class="export-receipt__format">{{ currentFormat }}</span>
      <div class="export-receipt__copy">
        <strong>{{ actualDimensions }}</strong>
        <span>{{ resolutionLabel }} · {{ layerLabel }}</span>
      </div>
      <span class="export-receipt__quality">{{ currentFormat === 'jpg' ? `Q${editor.snapshot.export.quality}` : '无损' }}</span>
    </div>

    <div class="control-block export-field-grid">
      <label class="field-stack">
        <span class="field-label">导出分辨率</span>
        <span class="select-wrap">
          <select :value="currentResolution" @change="onResolution">
            <option
              v-for="item in RESOLUTION_PRESETS"
              :key="item.longEdge"
              :value="item.longEdge"
            >
              {{ item.label }} · 长边 {{ item.longEdge }} px
            </option>
          </select>
          <ChevronDown :size="14" class="select-chevron" />
        </span>
      </label>
      <div class="field-stack">
        <span class="field-label">文件格式</span>
        <div class="format-toggle">
          <button
            v-for="format in FORMAT_OPTIONS"
            :key="format.value"
            type="button"
            :class="{ 'is-active': currentFormat === format.value }"
            @click="onFormat(format.value)"
          >
            {{ format.label }}
          </button>
        </div>
      </div>
    </div>

    <div v-if="currentFormat === 'jpg'" class="quality-block">
      <SliderControl
        :model-value="editor.snapshot.export.quality"
        label="JPG 图片质量"
        :min="40"
        :max="100"
        :step="1"
        unit="%"
        @update:model-value="setExportQuality($event)"
      />
    </div>
    <div v-else class="png-note">
      <ShieldCheck :size="15" />
      PNG 使用无损压缩，透明年份图层将保留透明通道。
    </div>

    <details class="inspector-details advanced-details">
      <summary>
        <span><Layers3 :size="15" /> 高级导出项</span>
        <span class="summary-hint">内容图层</span>
      </summary>
      <div class="details-body">
        <label class="field-stack">
          <span class="field-label">导出内容</span>
          <span class="select-wrap">
            <select :value="editor.snapshot.export.layer" @change="onLayer">
              <option value="full">完整海报（照片墙 + 年份）</option>
              <option value="wall">仅照片墙</option>
              <option value="year">仅年份图层</option>
            </select>
            <ChevronDown :size="14" class="select-chevron" />
          </span>
        </label>
        <div class="export-file-summary">
          <FileImage :size="15" />
          <div>
            <span>预计文件名</span>
            <strong>{{ estimatedName }}</strong>
          </div>
        </div>
      </div>
    </details>

    <div class="export-assurance">
      <ImageIcon :size="15" />
      <span>按原图重新采样合成，始终输出 <strong>{{ actualDimensions }}</strong>，不会放大预览截图。</span>
    </div>
  </section>
</template>
