<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  Aperture,
  BadgeCheck,
  Check,
  ChevronDown,
  CircleHelp,
  CloudUpload,
  Download,
  FilePlus2,
  FolderInput,
  FolderOpen,
  ImagePlus,
  Images,
  LoaderCircle,
  Pencil,
  Redo2,
  Save,
  TriangleAlert,
  Undo2,
} from 'lucide-vue-next'
import IconButton from '@/components/IconButton.vue'
import {
  editor,
  importFromPicker,
  loadDemo,
  mutateSnapshot,
  newProject,
  openHelp,
  openProject,
  redo,
  saveProject,
  startExport,
  toast,
  undo,
} from '@/stores/editor'

const rootRef = ref<HTMLElement | null>(null)
const renameInputRef = ref<HTMLInputElement | null>(null)
const openMenu = ref<'project' | 'import' | null>(null)
const renaming = ref(false)
const nameDraft = ref('')

const saveLabel = computed(() => {
  if (editor.saveStatus === 'saving') return '保存中'
  if (editor.saveStatus === 'saved') return '已保存'
  if (editor.saveStatus === 'error') return '保存失败'
  return '有更改'
})

const saveIcon = computed(() => {
  if (editor.saveStatus === 'saving') return LoaderCircle
  if (editor.saveStatus === 'error') return TriangleAlert
  if (editor.saveStatus === 'dirty') return CloudUpload
  return BadgeCheck
})

const exportLabel = computed(() => `导出 ${editor.snapshot.export.format.toUpperCase()}`)

function toggleMenu(menu: 'project' | 'import') {
  openMenu.value = openMenu.value === menu ? null : menu
}

async function startRename() {
  openMenu.value = null
  nameDraft.value = editor.snapshot.name
  renaming.value = true
  await nextTick()
  renameInputRef.value?.focus()
  renameInputRef.value?.select()
}

function commitRename() {
  if (!renaming.value) return
  const next = nameDraft.value.replace(/\s+/g, ' ').trim().slice(0, 40)
  renaming.value = false
  if (!next) {
    toast('工程名称不能为空', 'warning')
    return
  }
  if (next !== editor.snapshot.name) {
    mutateSnapshot((draft) => {
      draft.name = next
    })
  }
}

function cancelRename() {
  renaming.value = false
  nameDraft.value = editor.snapshot.name
}

async function runMenuAction(action: () => void | Promise<void>) {
  openMenu.value = null
  await action()
}

function onDocumentPointerDown(event: PointerEvent) {
  if (!rootRef.value) return
  if (!rootRef.value.contains(event.target as Node)) openMenu.value = null
}

onMounted(() => document.addEventListener('pointerdown', onDocumentPointerDown))
onBeforeUnmount(() => document.removeEventListener('pointerdown', onDocumentPointerDown))
</script>

<template>
  <header ref="rootRef" class="app-header">
    <div class="brand-area">
      <div class="brand-mark" aria-hidden="true">
        <Aperture :size="21" :stroke-width="2.2" />
      </div>
      <div class="brand-name">
        <strong>Yearly Photo</strong>
        <span>年度摄影</span>
      </div>
      <span class="header-rule" aria-hidden="true"></span>
      <div class="menu-anchor project-anchor">
        <div class="project-name-cluster" :class="{ 'is-editing': renaming }">
          <div v-if="renaming" class="project-rename-field">
            <Pencil :size="13" />
            <input
              ref="renameInputRef"
              v-model="nameDraft"
              type="text"
              maxlength="40"
              aria-label="工程名称"
              @blur="commitRename"
              @keydown.enter.prevent="commitRename"
              @keydown.esc.prevent="cancelRename"
            />
          </div>
          <template v-else>
            <button
              type="button"
              class="project-name-button"
              :class="{ 'is-open': openMenu === 'project' }"
              :aria-expanded="openMenu === 'project'"
              title="工程菜单"
              @click="toggleMenu('project')"
            >
              <span class="project-name-button__text">{{ editor.snapshot.name }}</span>
              <ChevronDown :size="15" />
            </button>
            <button
              type="button"
              class="project-rename-button"
              title="重命名工程"
              aria-label="重命名工程"
              @click="startRename"
            >
              <Pencil :size="13" />
            </button>
          </template>
        </div>
        <Transition name="menu-pop">
          <div v-if="openMenu === 'project'" class="header-menu project-menu" role="menu">
            <div class="header-menu__eyebrow">工程</div>
            <button type="button" class="menu-item" role="menuitem" @click="startRename">
              <Pencil :size="17" />
              <span class="menu-item__copy">
                <strong>重命名工程</strong>
                <small>当前：{{ editor.snapshot.name }}</small>
              </span>
            </button>
            <button type="button" class="menu-item" role="menuitem" @click="runMenuAction(newProject)">
              <FilePlus2 :size="17" />
              <span class="menu-item__copy">
                <strong>新建工程</strong>
                <small>从空白画布开始</small>
              </span>
            </button>
            <button type="button" class="menu-item" role="menuitem" @click="runMenuAction(openProject)">
              <FolderOpen :size="17" />
              <span class="menu-item__copy">
                <strong>打开工程</strong>
                <small>继续编辑 .yphoto 文件</small>
              </span>
            </button>
            <button
              type="button"
              class="menu-item"
              role="menuitem"
              :disabled="editor.saving"
              @click="runMenuAction(() => saveProject(false))"
            >
              <Save :size="17" />
              <span class="menu-item__copy">
                <strong>保存工程</strong>
                <small>{{ editor.savedPath || '尚未选择保存位置' }}</small>
              </span>
              <kbd>Ctrl S</kbd>
            </button>
            <div class="header-menu__separator"></div>
            <button
              type="button"
              class="menu-item"
              role="menuitem"
              :disabled="editor.busyImport"
              @click="runMenuAction(() => loadDemo(61))"
            >
              <Images :size="17" />
              <span class="menu-item__copy">
                <strong>载入示例照片</strong>
                <small>61 张离线照片与年度拼图</small>
              </span>
            </button>
            <div class="header-menu__foot">
              <span class="status-dot" :class="{ online: editor.bridgeMode === 'pywebview' }"></span>
              {{ editor.bridgeMode === 'pywebview' ? '桌面本地模式' : '浏览器离线演示模式' }}
            </div>
          </div>
        </Transition>
      </div>
    </div>

    <div class="header-actions">
      <div class="history-buttons" role="group" aria-label="历史记录">
        <IconButton label="撤销  Ctrl+Z" :disabled="!editor.canUndo" @click="undo">
          <Undo2 :size="18" />
        </IconButton>
        <IconButton label="重做  Ctrl+Shift+Z" :disabled="!editor.canRedo" @click="redo">
          <Redo2 :size="18" />
        </IconButton>
      </div>

      <button
        type="button"
        class="save-state-button"
        :class="`is-${editor.saveStatus}`"
        :disabled="editor.saving"
        title="保存工程  Ctrl+S"
        @click="saveProject(false)"
      >
        <component
          :is="saveIcon"
          :size="16"
          :class="{ spin: editor.saveStatus === 'saving' }"
        />
        <span>{{ saveLabel }}</span>
      </button>

      <button type="button" class="header-text-button help-button" @click="openHelp">
        <CircleHelp :size="17" />
        <span>使用帮助</span>
      </button>

      <div class="menu-anchor">
        <div class="split-button" :class="{ 'is-open': openMenu === 'import' }">
          <button
            type="button"
            class="split-button__main"
            :disabled="editor.busyImport"
            @click="importFromPicker('photos')"
          >
            <LoaderCircle v-if="editor.busyImport" :size="16" class="spin" />
            <ImagePlus v-else :size="16" />
            <span>{{ editor.busyImport ? '正在导入' : '导入照片' }}</span>
          </button>
          <button
            type="button"
            class="split-button__chevron"
            aria-label="更多导入方式"
            :aria-expanded="openMenu === 'import'"
            title="更多导入方式"
            @click="toggleMenu('import')"
          >
            <ChevronDown :size="14" />
          </button>
        </div>
        <Transition name="menu-pop">
          <div v-if="openMenu === 'import'" class="header-menu import-menu" role="menu">
            <button
              type="button"
              class="menu-item"
              role="menuitem"
              @click="runMenuAction(() => importFromPicker('photos'))"
            >
              <ImagePlus :size="17" />
              <span class="menu-item__copy">
                <strong>选择照片</strong>
                <small>支持一次选择多张 JPG / PNG</small>
              </span>
            </button>
            <button
              type="button"
              class="menu-item"
              role="menuitem"
              @click="runMenuAction(() => importFromPicker('folder'))"
            >
              <FolderInput :size="17" />
              <span class="menu-item__copy">
                <strong>导入文件夹</strong>
                <small>自动读取其中的全部照片</small>
              </span>
            </button>
          </div>
        </Transition>
      </div>

      <button
        type="button"
        class="export-primary-button"
        :disabled="!editor.snapshot.photos.length || editor.exportJob.active"
        @click="startExport"
      >
        <Download :size="17" :stroke-width="2.2" />
        <span>{{ exportLabel }}</span>
      </button>
    </div>
  </header>
</template>
