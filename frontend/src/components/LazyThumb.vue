<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { PhotoRecord } from '@/types'
import { normalizeHex } from '@/engine/posterRenderer'

const props = defineProps<{
  photo: PhotoRecord
}>()

const root = ref<HTMLElement | null>(null)
const visible = ref(false)
const failed = ref(false)
let observer: IntersectionObserver | null = null

const fallback = computed(() => {
  const a = normalizeHex(props.photo.palette?.[0] || '#586879', '#586879')
  const b = normalizeHex(props.photo.palette?.[1] || '#c5a581', '#c5a581')
  return `linear-gradient(145deg, ${a}, ${b})`
})

onMounted(() => {
  if (!('IntersectionObserver' in window)) {
    visible.value = true
    return
  }
  observer = new IntersectionObserver(
    (entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        visible.value = true
        observer?.disconnect()
      }
    },
    { rootMargin: '220px' },
  )
  if (root.value) observer.observe(root.value)
})

watch(
  () => props.photo.thumbUrl,
  () => {
    failed.value = false
  },
)

onBeforeUnmount(() => observer?.disconnect())
</script>

<template>
  <div ref="root" class="lazy-thumb" :style="{ background: fallback }">
    <img
      v-if="visible && photo.thumbUrl && !failed"
      :src="photo.thumbUrl"
      :alt="photo.name"
      loading="lazy"
      decoding="async"
      draggable="false"
      @error="failed = true"
    />
    <span v-else class="lazy-thumb__placeholder">{{ photo.name.slice(0, 1) }}</span>
  </div>
</template>
