<script setup lang="ts">
import { computed } from 'vue'
import { Check, LoaderCircle, RotateCcw, X } from 'lucide-vue-next'
import type { ProjectSnapshot } from '@/types'
import PosterCanvas from '@/components/PosterCanvas.vue'
import IconButton from '@/components/IconButton.vue'
import { applyCandidate, closeCandidates, editor } from '@/stores/editor'

const cards = computed(() =>
  editor.candidates.map((option) => ({
    option,
    snapshot: {
      ...editor.snapshot,
      placements: option.placements,
    } as ProjectSnapshot,
    cropLoss: Math.round((Number(option.metrics.averageCrop) || 0) * 100),
    visible: Math.round((Number(option.metrics.visibleRatio) || 1) * 100),
  })),
)
</script>

<template>
  <Transition name="tray-pop">
    <section v-if="editor.candidatesOpen" class="candidate-tray" aria-label="重排候选方案">
      <header class="candidate-tray__head">
        <div>
          <strong>重排候选</strong>
          <span>当前方案保留不变，选择满意的一张再采用</span>
        </div>
        <IconButton label="关闭候选" size="sm" @click="closeCandidates">
          <X :size="16" />
        </IconButton>
      </header>

      <div v-if="editor.candidatesLoading" class="candidate-grid">
        <div v-for="index in 3" :key="index" class="candidate-card candidate-card--loading">
          <div class="candidate-skeleton"><LoaderCircle v-if="index === 2" :size="22" class="spin" /></div>
          <span></span>
          <span></span>
        </div>
      </div>

      <div v-else class="candidate-grid">
        <article v-for="card in cards" :key="card.option.variant" class="candidate-card">
          <div class="candidate-preview">
            <PosterCanvas :snapshot="card.snapshot" :max-dimension="320" />
          </div>
          <div class="candidate-copy">
            <div class="candidate-title">
              <strong>{{ card.option.title }}</strong>
              <span>v{{ card.option.variant + 1 }}</span>
            </div>
            <p>{{ card.option.subtitle }}</p>
          </div>
          <div class="candidate-metrics">
            <span>平均裁剪 {{ card.cropLoss }}%</span>
            <span>可见度 {{ card.visible }}%</span>
          </div>
          <button type="button" class="candidate-apply" @click="applyCandidate(card.option)">
            <Check :size="15" />
            采用此方案
          </button>
        </article>
      </div>

      <footer class="candidate-tray__foot">
        <RotateCcw :size="13" />
        采用后可随时撤销，也可继续微调样式与裁剪
      </footer>
    </section>
  </Transition>
</template>
