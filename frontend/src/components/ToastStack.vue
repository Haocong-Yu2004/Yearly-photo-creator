<script setup lang="ts">
import {
  CheckCircle2,
  CircleAlert,
  Info,
  TriangleAlert,
  X,
} from 'lucide-vue-next'
import {
  dismissToast,
  editor,
  runToastAction,
} from '@/stores/editor'

const icons = {
  info: Info,
  success: CheckCircle2,
  warning: TriangleAlert,
  error: CircleAlert,
}
</script>

<template>
  <div class="toast-stack" aria-live="polite" aria-atomic="false">
    <TransitionGroup name="toast">
      <div
        v-for="item in editor.toasts"
        :key="item.id"
        class="toast-item"
        :class="`toast-item--${item.type}`"
        role="status"
      >
        <component :is="icons[item.type]" :size="17" class="toast-item__icon" />
        <span class="toast-item__message">{{ item.message }}</span>
        <button
          v-if="item.actionLabel"
          type="button"
          class="toast-item__action"
          @click="runToastAction(item.id)"
        >
          {{ item.actionLabel }}
        </button>
        <button
          type="button"
          class="toast-item__close"
          aria-label="关闭提示"
          title="关闭"
          @click="dismissToast(item.id)"
        >
          <X :size="14" />
        </button>
      </div>
    </TransitionGroup>
  </div>
</template>
