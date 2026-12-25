<script setup lang="ts">
withDefaults(
  defineProps<{
    label: string
    active?: boolean
    disabled?: boolean
    variant?: 'ghost' | 'outline' | 'danger'
    size?: 'sm' | 'md'
  }>(),
  {
    active: false,
    disabled: false,
    variant: 'ghost',
    size: 'md',
  },
)

defineEmits<{
  click: [event: MouseEvent]
}>()
</script>

<template>
  <button
    type="button"
    class="icon-btn"
    :class="[`icon-btn--${variant}`, `icon-btn--${size}`, { 'is-active': active }]"
    :disabled="disabled"
    :aria-label="label"
    :aria-pressed="active || undefined"
    :title="label"
    :data-tooltip="label"
    @click="$emit('click', $event)"
  >
    <slot />
  </button>
</template>
