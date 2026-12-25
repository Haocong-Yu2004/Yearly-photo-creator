<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import {
  ArrowLeftRight,
  Check,
  Crop,
  Images,
  ListChecks,
  Lock,
  LockOpen,
  Plus,
  RefreshCw,
  Trash2,
  X,
} from 'lucide-vue-next'
import LazyThumb from '@/components/LazyThumb.vue'
import {
  clearPhotoSelection,
  editor,
  importFromPicker,
  locatePhoto,
  removePhoto,
  replaceSelectedPhoto,
  selectPhoto,
  swapPhotosByPhotoId,
  toggleSelectedLock,
} from '@/stores/editor'

const stripRef = ref<HTMLElement | null>(null)
const manageMode = ref(false)
const draggingId = ref<string | null>(null)
const dragOverId = ref<string | null>(null)
const suppressClick = ref(false)

// Follow the wall's placement order so dragging a thumbnail gives visible feedback
// in the rail as well as on the poster.
const orderedPhotos = computed(() => {
  const byId = new Map(editor.snapshot.photos.map((photo) => [photo.id, photo]))
  const ordered = []
  const seen = new Set<string>()
  for (const placement of editor.snapshot.placements) {
    const photo = byId.get(placement.photoId)
    if (photo && !seen.has(photo.id)) {
      ordered.push(photo)
      seen.add(photo.id)
    }
  }
  for (const photo of editor.snapshot.photos) {
    if (!seen.has(photo.id)) ordered.push(photo)
  }
  return ordered
})

const usagePercent = computed(() => {
  const total = editor.snapshot.photos.length
  if (!total) return 0
  return Math.min(100, Math.round((editor.snapshot.placements.length / total) * 100))
})

const selectedPlacement = computed(() => {
  if (!editor.selectedPhotoId) return null
  return (
    editor.snapshot.placements.find((placement) => placement.photoId === editor.selectedPhotoId) ||
    null
  )
})

const selectedPhoto = computed(() => {
  if (!editor.selectedPhotoId) return null
  return editor.snapshot.photos.find((photo) => photo.id === editor.selectedPhotoId) || null
})

function onDragStart(event: DragEvent, photoId: string) {
  draggingId.value = photoId
  suppressClick.value = true
  if (event.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move'
    event.dataTransfer.setData('text/plain', photoId)
  }
}

function onDragEnd() {
  draggingId.value = null
  dragOverId.value = null
  window.setTimeout(() => {
    suppressClick.value = false
  }, 40)
}

function onDragOver(event: DragEvent, photoId: string) {
  if (!draggingId.value) return
  event.preventDefault()
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
  dragOverId.value = photoId
}

function onDrop(event: DragEvent, targetId: string) {
  event.preventDefault()
  const source = draggingId.value || event.dataTransfer?.getData('text/plain') || ''
  dragOverId.value = null
  draggingId.value = null
  if (source && source !== targetId) swapPhotosByPhotoId(source, targetId)
}

function onThumbClick(photoId: string) {
  if (suppressClick.value) return
  locatePhoto(photoId)
}

function enterCrop() {
  if (!editor.selectedPhotoId) return
  if (!editor.cropEditing) selectPhoto(editor.selectedPhotoId, false)
}

watch(
  () => editor.selectedPhotoId,
  async (id) => {
    if (!id) return
    await nextTick()
    const item = stripRef.value?.querySelector<HTMLElement>(`[data-photo-id="${CSS.escape(id)}"]`)
    item?.scrollIntoView({
      behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth',
      inline: 'nearest',
      block: 'nearest',
    })
  },
)
</script>

<template>
  <aside class="photo-bin" aria-label="照片库">
    <header class="photo-bin__head">
      <div class="bin-title-group">
        <span class="bin-title-icon"><Images :size="17" /></span>
        <span class="bin-title-copy">
          <strong>照片库</strong>
          <small>按上墙顺序浏览</small>
        </span>
        <span class="count-pill">{{ editor.snapshot.photos.length }}</span>
      </div>
      <button
        v-if="editor.snapshot.photos.length"
        type="button"
        class="manage-toggle"
        :class="{ 'is-active': manageMode }"
        :title="manageMode ? '完成管理' : '管理照片'"
        @click="manageMode = !manageMode"
      >
        <Check v-if="manageMode" :size="14" />
        <ListChecks v-else :size="15" />
        <span>{{ manageMode ? '完成' : '管理' }}</span>
      </button>
    </header>

    <div v-if="editor.snapshot.photos.length" class="bin-usage">
      <div class="bin-usage__copy">
        <span>已上墙 <strong>{{ editor.snapshot.placements.length }}</strong></span>
        <span>共 {{ editor.snapshot.photos.length }} 张</span>
      </div>
      <span class="bin-usage__track" aria-hidden="true">
        <span :style="{ width: `${usagePercent}%` }"></span>
      </span>
    </div>

    <div class="bin-add-row">
      <button
        type="button"
        class="add-photo-tile"
        :disabled="editor.busyImport"
        title="添加更多 JPG / PNG 照片"
        @click="importFromPicker('photos')"
      >
        <Plus :size="17" />
        <span>{{ editor.busyImport ? '正在读取…' : '添加照片' }}</span>
      </button>
    </div>

    <Transition name="selection-slide">
      <section v-if="selectedPhoto" class="selected-photo-actions" aria-label="选中照片操作">
        <div class="selected-photo-actions__title">
          <span class="selected-photo-actions__mark"></span>
          <span class="selected-name" :title="selectedPhoto.name">{{ selectedPhoto.name }}</span>
          <button
            type="button"
            class="mini-action mini-action--icon"
            title="取消选择"
            aria-label="取消选择照片"
            @click="clearPhotoSelection"
          >
            <X :size="15" />
          </button>
        </div>
        <div class="selected-photo-actions__grid">
          <button
            type="button"
            class="mini-action"
            :class="{ 'is-active': selectedPlacement?.locked }"
            :title="selectedPlacement?.locked ? '取消锁定' : '锁定照片位置'"
            @click="toggleSelectedLock"
          >
            <LockOpen v-if="selectedPlacement?.locked" :size="14" />
            <Lock v-else :size="14" />
            {{ selectedPlacement?.locked ? '已锁定' : '锁定' }}
          </button>
          <button
            type="button"
            class="mini-action"
            :class="{ 'is-active': editor.cropEditing }"
            title="调整裁剪焦点"
            @click="enterCrop"
          >
            <Crop :size="14" />
            裁剪
          </button>
          <button
            type="button"
            class="mini-action"
            :disabled="editor.busyReplace"
            title="用另一张照片替换"
            @click="replaceSelectedPhoto"
          >
            <RefreshCw :size="14" :class="{ spin: editor.busyReplace }" />
            替换
          </button>
          <button
            type="button"
            class="mini-action mini-action--danger"
            title="仅从工程移除，不删除源文件"
            @click="removePhoto(selectedPhoto.id)"
          >
            <Trash2 :size="14" />
            移除
          </button>
        </div>
      </section>
    </Transition>

    <div ref="stripRef" class="thumb-strip">
      <div v-if="!orderedPhotos.length" class="bin-empty-copy">
        <span class="bin-empty-copy__icon"><Images :size="23" /></span>
        <strong>还没有照片</strong>
        <span>导入后会在这里按上墙顺序排列，可直接拖动互换位置。</span>
      </div>

      <div
        v-for="(photo, index) in orderedPhotos"
        :key="photo.id"
        class="thumb-item"
        :class="{
          'is-active': editor.selectedPhotoId === photo.id,
          'is-dragging': draggingId === photo.id,
          'is-drag-over': dragOverId === photo.id && draggingId !== photo.id,
        }"
        :data-photo-id="photo.id"
        draggable="true"
        role="button"
        tabindex="0"
        :aria-label="`定位并选择 ${photo.name}`"
        :title="`${photo.name} · 拖动可交换海报位置`"
        @click="onThumbClick(photo.id)"
        @keydown.enter.prevent="onThumbClick(photo.id)"
        @dragstart="onDragStart($event, photo.id)"
        @dragend="onDragEnd"
        @dragover="onDragOver($event, photo.id)"
        @dragleave="dragOverId === photo.id && (dragOverId = null)"
        @drop="onDrop($event, photo.id)"
      >
        <LazyThumb :photo="photo" />
        <span class="thumb-index">{{ String(index + 1).padStart(2, '0') }}</span>
        <span v-if="photo.isDuplicate" class="duplicate-dot" title="疑似重复照片"></span>
        <span
          v-if="editor.snapshot.placements.find((p) => p.photoId === photo.id)?.locked"
          class="thumb-lock"
          title="位置已锁定"
        >
          <Lock :size="11" />
        </span>
        <button
          v-if="manageMode"
          type="button"
          class="thumb-remove"
          :aria-label="`移除 ${photo.name}`"
          title="从工程移除（不删除源文件）"
          @click.stop="removePhoto(photo.id)"
        >
          <X :size="13" />
        </button>
      </div>
    </div>

    <footer class="bin-footer">
      <ArrowLeftRight :size="13" />
      <span>{{ editor.snapshot.photos.length ? '拖动缩略图，互换海报位置' : '支持 JPG / PNG，可整批导入' }}</span>
    </footer>
  </aside>
</template>
