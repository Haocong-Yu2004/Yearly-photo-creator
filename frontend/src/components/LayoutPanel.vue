<script setup lang="ts">
import { computed } from 'vue'
import {
  ArrowDownUp,
  Columns3,
  Layers,
  LoaderCircle,
  Rows3,
  ScanLine,
  Shuffle,
  SlidersHorizontal,
} from 'lucide-vue-next'
import { COLOR_ORDERS, LAYOUT_MODES } from '@/data/presets'
import type { ColorOrder, LayoutMode } from '@/types'
import {
  editor,
  generateCandidates,
  updateLayout,
} from '@/stores/editor'

const lockedCount = computed(
  () => editor.snapshot.placements.filter((placement) => placement.locked).length,
)

function setMode(mode: LayoutMode) {
  if (editor.snapshot.layout.mode === mode) return
  void updateLayout({ mode })
}

function setAvoidYear(avoid: boolean) {
  if (editor.snapshot.layout.avoidYear === avoid) return
  void updateLayout({ avoidYear: avoid })
}

function setColorOrder(event: Event) {
  const value = (event.target as HTMLSelectElement).value as ColorOrder
  if (value === editor.snapshot.layout.colorOrder) return
  void updateLayout({ colorOrder: value })
}

function toggleReverse() {
  void updateLayout({ reverse: !editor.snapshot.layout.reverse })
}
</script>

<template>
  <section class="inspector-section">
    <header class="section-heading">
      <div class="section-heading__title">
        <SlidersHorizontal :size="16" />
        <h2>排版</h2>
      </div>
      <span v-if="lockedCount" class="section-note">已锁定 {{ lockedCount }} 张</span>
    </header>

    <div class="control-block">
      <div class="control-block__head">
        <span class="field-label">照片墙结构</span>
      </div>
      <div class="layout-mode-grid">
        <button
          v-for="mode in LAYOUT_MODES"
          :key="mode.value"
          type="button"
          :class="{ 'is-active': editor.snapshot.layout.mode === mode.value }"
          :disabled="editor.layoutBusy"
          :title="mode.hint"
          @click="setMode(mode.value)"
        >
          <Columns3 v-if="mode.value === 'mosaic'" :size="17" />
          <Rows3 v-else :size="17" />
          <span>{{ mode.label }}</span>
        </button>
      </div>
    </div>

    <div class="control-block">
      <div class="control-block__head">
        <span class="field-label">年份与照片</span>
      </div>
      <div class="segmented-control segmented-control--soft">
        <button
          type="button"
          :class="{ 'is-active': editor.snapshot.layout.avoidYear }"
          :disabled="editor.layoutBusy"
          title="让照片布局主动避开年份笔画，保留更多完整主体"
          @click="setAvoidYear(true)"
        >
          <ScanLine :size="14" />
          主动避让
        </button>
        <button
          type="button"
          :class="{ 'is-active': !editor.snapshot.layout.avoidYear }"
          :disabled="editor.layoutBusy"
          title="照片铺满整个画布，年份直接覆盖在上方"
          @click="setAvoidYear(false)"
        >
          <Layers :size="14" />
          直接覆盖
        </button>
      </div>
    </div>

    <div class="control-block">
      <div class="control-block__head">
        <label class="field-label" for="color-order-select">配色顺序</label>
        <button
          type="button"
          class="reverse-button"
          :class="{ 'is-active': editor.snapshot.layout.reverse }"
          :disabled="editor.layoutBusy"
          :title="editor.snapshot.layout.reverse ? '当前为反向排序，点击恢复' : '反向排列'"
          @click="toggleReverse"
        >
          <ArrowDownUp :size="14" />
          {{ editor.snapshot.layout.reverse ? '已反向' : '反向' }}
        </button>
      </div>
      <div class="select-wrap">
        <select
          id="color-order-select"
          :value="editor.snapshot.layout.colorOrder"
          :disabled="editor.layoutBusy"
          @change="setColorOrder"
        >
          <option v-for="option in COLOR_ORDERS" :key="option.value" :value="option.value">
            {{ option.label }}
          </option>
        </select>
      </div>
    </div>

    <button
      type="button"
      class="wide-action-button"
      :disabled="!editor.snapshot.photos.length || editor.candidatesLoading || editor.layoutBusy"
      @click="generateCandidates(true)"
    >
      <LoaderCircle v-if="editor.candidatesLoading || editor.layoutBusy" :size="16" class="spin" />
      <Shuffle v-else :size="16" />
      {{ editor.candidatesLoading ? '正在生成候选…' : '重新排版' }}
    </button>
    <p class="panel-footnote">
      先生成三套候选并保留当前画面，采用前不会改动照片位置。
    </p>
  </section>
</template>
