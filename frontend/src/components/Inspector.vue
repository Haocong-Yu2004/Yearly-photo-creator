<script setup lang="ts">
import {
  Download,
  LayoutTemplate,
  PanelRightClose,
  PanelRightOpen,
  Type,
} from 'lucide-vue-next'
import IconButton from '@/components/IconButton.vue'
import YearPanel from '@/components/YearPanel.vue'
import LayoutPanel from '@/components/LayoutPanel.vue'
import CanvasRatioPanel from '@/components/CanvasRatioPanel.vue'
import CanvasExportPanel from '@/components/CanvasExportPanel.vue'
import CropPanel from '@/components/CropPanel.vue'
import { editor, setInspectorTab, toggleSidebar, type InspectorTab } from '@/stores/editor'

const workflowTabs: Array<{
  id: InspectorTab
  index: string
  label: string
  hint: string
  shortcut: string
  icon: typeof LayoutTemplate
}> = [
  { id: 'layout', index: '01', label: '构图', hint: '画幅与排版', shortcut: 'Alt + 1', icon: LayoutTemplate },
  { id: 'year', index: '02', label: '年份', hint: '样式与位置', shortcut: 'Alt + 2', icon: Type },
  { id: 'export', index: '03', label: '成品', hint: '规格与导出', shortcut: 'Alt + 3', icon: Download },
]
</script>

<template>
  <aside class="inspector" :class="{ 'is-collapsed': editor.sidebarCollapsed }">
    <div v-if="editor.sidebarCollapsed" class="inspector-rail">
      <IconButton label="展开设置面板" @click="toggleSidebar">
        <PanelRightOpen :size="18" />
      </IconButton>
      <span class="inspector-rail__rule"></span>
      <button
        v-for="tab in workflowTabs"
        :key="tab.id"
        type="button"
        class="inspector-rail__tab"
        :class="{ 'is-active': editor.inspectorTab === tab.id }"
        :title="`${tab.label} · ${tab.hint}（${tab.shortcut}）`"
        :aria-label="`展开${tab.label}设置`"
        @click="setInspectorTab(tab.id)"
      >
        <component :is="tab.icon" :size="18" />
      </button>
    </div>

    <template v-else>
      <div class="inspector-topline">
        <span>{{ editor.cropEditing ? '照片裁剪' : '编辑流程' }}</span>
        <IconButton label="收起设置面板" size="sm" @click="toggleSidebar">
          <PanelRightClose :size="16" />
        </IconButton>
      </div>

      <nav
        v-if="!editor.cropEditing"
        class="workflow-tabs"
        role="tablist"
        aria-label="编辑流程"
      >
        <button
          v-for="tab in workflowTabs"
          :id="`workflow-tab-${tab.id}`"
          :key="tab.id"
          type="button"
          role="tab"
          class="workflow-tab"
          :class="{ 'is-active': editor.inspectorTab === tab.id }"
          :aria-selected="editor.inspectorTab === tab.id"
          :aria-controls="`workflow-panel-${tab.id}`"
          :title="`${tab.hint}（${tab.shortcut}）`"
          @click="setInspectorTab(tab.id)"
        >
          <span class="workflow-tab__index">{{ tab.index }}</span>
          <span class="workflow-tab__copy">
            <strong><component :is="tab.icon" :size="14" />{{ tab.label }}</strong>
            <small>{{ tab.hint }}</small>
          </span>
        </button>
      </nav>

      <div class="inspector-scroll">
        <CropPanel v-if="editor.selectedPhotoId && editor.cropEditing" />
        <template v-else>
          <div
            v-if="editor.inspectorTab === 'layout'"
            id="workflow-panel-layout"
            role="tabpanel"
            aria-labelledby="workflow-tab-layout"
          >
            <CanvasRatioPanel />
            <LayoutPanel />
          </div>
          <div
            v-else-if="editor.inspectorTab === 'year'"
            id="workflow-panel-year"
            role="tabpanel"
            aria-labelledby="workflow-tab-year"
          >
            <YearPanel />
          </div>
          <div
            v-else
            id="workflow-panel-export"
            role="tabpanel"
            aria-labelledby="workflow-tab-export"
          >
            <CanvasExportPanel />
          </div>
        </template>
      </div>
    </template>
  </aside>
</template>
