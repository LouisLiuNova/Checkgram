<script setup lang="ts">
import type { WorkflowStep } from '~/types/api'
import { computed } from 'vue'
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectSeparator,
  SelectTrigger,
  SelectValue,
} from '~/components/ui/select'
import { isTerminalTarget, stepTitle, targetLabel } from '~/utils/workflow/model'

const props = withDefaults(defineProps<{
  modelValue: string | null | undefined
  steps: WorkflowStep[]
  currentStepIndex: number
  allowNull?: boolean
  nullLabel?: string
  placeholder?: string
  ariaLabel?: string
  triggerClass?: string
}>(), {
  allowNull: false,
  nullLabel: '结束：失败（默认）',
  placeholder: '选择跳转目标',
  ariaLabel: '选择跳转目标',
  triggerClass: '',
})

const emit = defineEmits<{
  'update:modelValue': [value: string | null]
}>()

const NULL_SENTINEL = '__timeout_default__'

const laterOptions = computed(() =>
  props.steps
    .map((step, idx) => ({ step, idx }))
    .filter(({ step, idx }) => idx > props.currentStepIndex && Boolean(step.id))
    .map(({ step, idx }) => ({
      value: step.id,
      label: `去第 ${idx + 1} 步 · ${stepTitle(step)}`,
    })),
)

const isCurrentInvalid = computed(() => {
  const val = props.modelValue
  if (!val)
    return !props.allowNull
  if (isTerminalTarget(val))
    return false
  const idx = props.steps.findIndex(s => s.id === val)
  return idx < 0 || idx <= props.currentStepIndex
})

const invalidLabel = computed(() => {
  const val = props.modelValue
  if (!val)
    return '⚠ 未设置跳转目标'
  return `⚠ ${targetLabel(val, props.steps)}（只能往后跳）`
})

const selectValue = computed<string>({
  get() {
    if (!props.modelValue && props.allowNull)
      return NULL_SENTINEL
    return props.modelValue || ''
  },
  set(value: string) {
    if (value === NULL_SENTINEL)
      emit('update:modelValue', null)
    else
      emit('update:modelValue', value)
  },
})
</script>

<template>
  <Select v-model="selectValue">
    <SelectTrigger size="sm" :aria-label="ariaLabel" :class="['text-xs bg-background min-w-[140px]', triggerClass]">
      <SelectValue :placeholder="placeholder" />
    </SelectTrigger>
    <SelectContent class="max-w-[340px]">
      <template v-if="isCurrentInvalid && modelValue">
        <SelectGroup>
          <SelectLabel class="text-xs text-destructive">
            当前无效目标
          </SelectLabel>
          <SelectItem :value="modelValue" class="text-xs text-destructive">
            {{ invalidLabel }}
          </SelectItem>
        </SelectGroup>
        <SelectSeparator />
      </template>

      <SelectGroup v-if="laterOptions.length">
        <SelectLabel class="text-xs">
          跳到后面的步骤
        </SelectLabel>
        <SelectItem
          v-for="opt in laterOptions"
          :key="opt.value"
          :value="opt.value"
          class="text-xs"
        >
          {{ opt.label }}
        </SelectItem>
      </SelectGroup>

      <SelectSeparator v-if="laterOptions.length" />

      <SelectGroup>
        <SelectLabel class="text-xs">
          结束工作流
        </SelectLabel>
        <SelectItem v-if="allowNull" :value="NULL_SENTINEL" class="text-xs">
          {{ nullLabel }}
        </SelectItem>
        <SelectItem value="success" class="text-xs text-success focus:text-success">
          ✓ 结束：成功
        </SelectItem>
        <SelectItem value="failure" class="text-xs text-destructive focus:text-destructive">
          ✕ 结束：失败
        </SelectItem>
      </SelectGroup>
    </SelectContent>
  </Select>
</template>
