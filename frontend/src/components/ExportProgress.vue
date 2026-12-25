<script setup lang="ts">
import { computed } from 'vue'
import {
  CheckCircle2,
  FolderOpen,
  LoaderCircle,
  TriangleAlert,
  X,
} from 'lucide-vue-next'
import {
  cancelExport,
  dismissExportBanner,
  editor,
  openFolder,
} from '@/stores/editor'

const job = computed(() => editor.exportJob)
const visible = computed(() => job.value.active || job.value.completed || Boolean(job.value.error))
const fileName = computed(() => {
  const path = job.value.path.replace(/\\/g, '/')
  return path.split('/').filter(Boolean).pop() || `年度摄影.${job.value.format}`
})
const percent = computed(() => Math.max(0, Math.min(100, Math.round(job.value.progress))))
</script>

<template>
  <Transition name="export-slide">
    <section
      v-if="visible"
      class="export-progress"
      :class="{ 'is-compact-right': editor.sidebarCollapsed }"
      aria-live="polite"
    >
      <div class="export-progress__icon" :class="{ 'is-complete': job.completed, 'is-error': job.error }">
        <LoaderCircle v-if="job.active" :size="19" class="spin" />
        <CheckCircle2 v-else-if="job.completed" :size="20" />
        <TriangleAlert v-else :size="19" />
      </div>
      <div class="export-progress__body">
        <div class="export-progress__head">
          <strong>{{ job.active ? `正在导出 ${job.format.toUpperCase()}` : job.completed ? '导出完成' : '导出未完成' }}</strong>
          <span>{{ job.active ? `${percent}%` : job.format.toUpperCase() }}</span>
        </div>
        <div class="export-progress__file" :title="job.path">{{ fileName }}</div>
        <div v-if="job.active" class="export-progress__bar" aria-hidden="true">
          <span :style="{ width: `${percent}%` }"></span>
        </div>
        <p v-if="job.error">{{ job.error }}</p>
        <p v-else>{{ job.stage || job.path }}</p>
        <div v-if="job.completed" class="export-progress__done-actions">
          <button type="button" @click="openFolder(job.path)">
            <FolderOpen :size="14" />
            打开文件夹
          </button>
          <button type="button" class="is-quiet" @click="dismissExportBanner">完成</button>
        </div>
      </div>
      <button
        v-if="job.active"
        type="button"
        class="export-progress__cancel"
        :disabled="job.cancelling"
        @click="cancelExport"
      >
        {{ job.cancelling ? '取消中…' : '取消' }}
      </button>
      <button
        v-else
        type="button"
        class="export-progress__close"
        aria-label="关闭导出提示"
        title="关闭"
        @click="dismissExportBanner"
      >
        <X :size="15" />
      </button>
    </section>
  </Transition>
</template>
