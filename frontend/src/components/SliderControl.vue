<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    modelValue: number
    label: string
    min: number
    max: number
    step?: number
    unit?: string
    display?: (value: number) => string
    disabled?: boolean
  }>(),
  {
    step: 1,
    unit: '',
    disabled: false,
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: number]
  change: [value: number]
}>()

const percent = computed(() => {
  const span = Math.max(0.0001, props.max - props.min)
  return Math.min(100, Math.max(0, ((props.modelValue - props.min) / span) * 100))
})

const shown = computed(() => {
  if (props.display) return props.display(props.modelValue)
  const decimals = props.step < 0.1 ? 2 : props.step < 1 ? 1 : 0
  return `${Number(props.modelValue).toFixed(decimals)}${props.unit}`
})

function onInput(event: Event) {
  emit('update:modelValue', Number((event.target as HTMLInputElement).value))
}

function onChange(event: Event) {
  emit('change', Number((event.target as HTMLInputElement).value))
}
</script>

<template>
  <label class="slider-control" :class="{ 'is-disabled': disabled }">
    <span class="slider-control__head">
      <span class="slider-control__label">{{ label }}</span>
      <span class="slider-control__value">{{ shown }}</span>
    </span>
    <input
      class="range-input"
      type="range"
      :min="min"
      :max="max"
      :step="step"
      :value="modelValue"
      :disabled="disabled"
      :style="{ '--range-fill': `${percent}%` }"
      @input="onInput"
      @change="onChange"
    />
  </label>
</template>
