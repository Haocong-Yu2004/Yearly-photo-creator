<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'
import { ImagePlus, ShieldCheck } from 'lucide-vue-next'
import AppHeader from '@/components/AppHeader.vue'
import Workspace from '@/components/Workspace.vue'
import PhotoBin from '@/components/PhotoBin.vue'
import Inspector from '@/components/Inspector.vue'
import ToastStack from '@/components/ToastStack.vue'
import HelpModal from '@/components/HelpModal.vue'
import ExportProgress from '@/components/ExportProgress.vue'
import {
  applyCrop,
  cancelCrop,
  cancelTrial,
  clearPhotoSelection,
  closeCandidates,
  closeHelp,
  commitTrial,
  editor,
  ensurePlacements,
  importDropped,
  redo,
  saveProject,
  setInspectorTab,
  toast,
  undo,
} from '@/stores/editor'

let dragDepth = 0

function hasFiles(event: DragEvent): boolean {
  const types = event.dataTransfer?.types
  if (!types) return false
  return Array.from(types).includes('Files')
}

function isTypingTarget(target: EventTarget | null): boolean {
  const element = target as HTMLElement | null
  if (!element) return false
  if (element.isContentEditable || element.tagName === 'TEXTAREA') return true
  if (element.tagName !== 'INPUT') return false
  const type = (element as HTMLInputElement).type
  return !['range', 'color', 'checkbox', 'radio', 'button', 'file', 'submit'].includes(type)
}

function onDragEnter(event: DragEvent) {
  if (!hasFiles(event)) return
  event.preventDefault()
  dragDepth += 1
  editor.dropActive = true
}

function onDragOver(event: DragEvent) {
  if (!hasFiles(event)) return
  event.preventDefault()
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy'
}

function onDragLeave(event: DragEvent) {
  if (!hasFiles(event)) return
  dragDepth = Math.max(0, dragDepth - 1)
  if (dragDepth === 0) editor.dropActive = false
}

function onDrop(event: DragEvent) {
  if (!hasFiles(event)) return
  event.preventDefault()
  dragDepth = 0
  editor.dropActive = false
  const files = Array.from(event.dataTransfer?.files || [])
  if (files.length) void importDropped(files)
}

function onKeyDown(event: KeyboardEvent) {
  const key = event.key.toLowerCase()
  const modifier = event.ctrlKey || event.metaKey
  const typing = isTypingTarget(event.target)

  if (event.altKey && !typing && ['1', '2', '3'].includes(event.key)) {
    event.preventDefault()
    event.stopPropagation()
    setInspectorTab(event.key === '1' ? 'layout' : event.key === '2' ? 'year' : 'export')
    return
  }

  if (modifier && key === 's') {
    event.preventDefault()
    event.stopPropagation()
    void saveProject(false)
    return
  }
  if (modifier && key === 'z' && !typing) {
    event.preventDefault()
    event.stopPropagation()
    if (event.shiftKey) redo()
    else undo()
    return
  }
  if (modifier && key === 'y' && !typing) {
    event.preventDefault()
    event.stopPropagation()
    redo()
    return
  }
  if (event.key === 'Enter' && editor.trialBase && !typing) {
    event.preventDefault()
    event.stopPropagation()
    commitTrial()
    return
  }
  if (event.key === 'Escape') {
    if (editor.helpOpen) {
      closeHelp()
      event.preventDefault()
      event.stopPropagation()
    } else if (editor.dropActive) {
      editor.dropActive = false
    } else if (editor.trialBase) {
      cancelTrial()
      toast('已恢复试用前的年份样式', 'info', { timeout: 1800 })
      event.preventDefault()
      event.stopPropagation()
    } else if (editor.candidatesOpen) {
      closeCandidates()
      event.preventDefault()
      event.stopPropagation()
    } else if (editor.cropEditing) {
      cancelCrop()
      event.preventDefault()
      event.stopPropagation()
    } else if (editor.selectedPhotoId) {
      clearPhotoSelection()
      event.preventDefault()
      event.stopPropagation()
    }
    return
  }
  if (event.key === 'Enter' && editor.cropEditing && !typing) {
    const tag = (event.target as HTMLElement | null)?.tagName
    if (tag === 'BUTTON' || tag === 'A') return
    event.preventDefault()
    event.stopPropagation()
    applyCrop()
    return
  }
}

onMounted(() => {
  ensurePlacements()
  window.addEventListener('dragenter', onDragEnter)
  window.addEventListener('dragover', onDragOver)
  window.addEventListener('dragleave', onDragLeave)
  window.addEventListener('drop', onDrop)
  window.addEventListener('keydown', onKeyDown, true)
})

onBeforeUnmount(() => {
  window.removeEventListener('dragenter', onDragEnter)
  window.removeEventListener('dragover', onDragOver)
  window.removeEventListener('dragleave', onDragLeave)
  window.removeEventListener('drop', onDrop)
  window.removeEventListener('keydown', onKeyDown, true)
})
</script>

<template>
  <div class="app-shell" :class="{ 'is-inspector-collapsed': editor.sidebarCollapsed }">
    <AppHeader />
    <div class="app-body">
      <PhotoBin />
      <main class="main-column">
        <Workspace />
      </main>
      <Inspector />
    </div>

    <ExportProgress />
    <ToastStack />
    <HelpModal />

    <Transition name="drop-fade">
      <div v-if="editor.dropActive" class="drop-overlay" aria-hidden="true">
        <div class="drop-overlay__panel">
          <span class="drop-overlay__icon"><ImagePlus :size="38" :stroke-width="1.45" /></span>
          <strong>松开以导入照片</strong>
          <p>支持 JPG、PNG，可一次拖入多张照片或整个文件夹</p>
          <span class="drop-overlay__privacy"><ShieldCheck :size="15" /> 只在本地读取与分析</span>
        </div>
      </div>
    </Transition>
  </div>
</template>
