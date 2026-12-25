<script setup lang="ts">
import { computed } from 'vue'
import { Frame } from 'lucide-vue-next'
import { ASPECT_PRESETS } from '@/data/presets'
import { changeAspect, editor } from '@/stores/editor'

const currentAspect = computed(() => editor.snapshot.canvas.aspect)
const actualDimensions = computed(
  () => `${editor.snapshot.canvas.width} × ${editor.snapshot.canvas.height} px`,
)

function onAspect(aspect: string) {
  if (editor.layoutBusy) return
  void changeAspect(aspect)
}
</script>

<template>
  <section class="inspector-section ratio-section">
    <header class="section-heading">
      <div class="section-heading__title">
        <Frame :size="16" />
        <h2>画幅比例</h2>
      </div>
      <span class="section-note">{{ actualDimensions }}</span>
    </header>

    <div class="aspect-grid">
      <button
        v-for="aspect in ASPECT_PRESETS"
        :key="aspect.value"
        type="button"
        :class="{ 'is-active': currentAspect === aspect.value }"
        :disabled="editor.layoutBusy"
        :title="`${aspect.label} 画布`"
        :aria-label="`${aspect.label} 画布`"
        @click="onAspect(aspect.value)"
      >
        <span
          class="aspect-glyph"
          :class="`is-${aspect.orientation}`"
          :style="{ aspectRatio: aspect.ratio >= 1 ? `${aspect.ratio}` : `1 / ${1 / aspect.ratio}` }"
        ></span>
        <small>{{ aspect.label }}</small>
      </button>
    </div>
    <p class="ratio-hint">先定画幅，再选择上下分列或横向等高行。</p>
  </section>
</template>
