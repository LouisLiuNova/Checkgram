<script setup lang="ts">
import type { WorkflowCase, WorkflowStep } from '~/types/api'
import { X } from 'lucide-vue-next'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '~/components/ui/select'
import TargetSelect from './TargetSelect.vue'

defineProps<{
  item: WorkflowCase
  index: number
  steps: WorkflowStep[]
  currentStepIndex: number
  canDelete: boolean
  hasError?: boolean
}>()

const emit = defineEmits<{
  'remove': []
  'update:match': [value: 'contains' | 'exact']
  'update:value': [value: string]
  'update:next': [value: string | null]
}>()
</script>

<template>
  <div
    class="flex flex-wrap items-center gap-1.5 rounded-md border bg-background p-2 text-xs"
    :class="hasError ? 'border-destructive/70 ring-1 ring-destructive/40' : 'border-border'"
  >
    <span class="text-muted-foreground shrink-0 w-12">
      {{ index === 0 ? '如果' : '否则如果' }}
    </span>
    <span class="text-foreground shrink-0">回复</span>
    <Select
      :model-value="item.match"
      @update:model-value="val => emit('update:match', val === 'exact' ? 'exact' : 'contains')"
    >
      <SelectTrigger size="sm" aria-label="匹配方式" class="w-[84px] text-xs bg-background">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="contains" class="text-xs">
          包含
        </SelectItem>
        <SelectItem value="exact" class="text-xs">
          完全是
        </SelectItem>
      </SelectContent>
    </Select>
    <Input
      :model-value="item.value"
      placeholder="关键词"
      aria-label="回复匹配关键词"
      class="h-8 w-28 sm:w-32 text-xs"
      @update:model-value="val => emit('update:value', String(val ?? ''))"
    />
    <span class="text-muted-foreground shrink-0">→</span>
    <TargetSelect
      :model-value="item.next"
      :steps="steps"
      :current-step-index="currentStepIndex"
      trigger-class="flex-1 min-w-[160px]"
      aria-label="匹配后跳转目标"
      @update:model-value="val => emit('update:next', val)"
    />
    <Button
      type="button"
      variant="ghost"
      size="icon"
      class="h-7 w-7 shrink-0 text-muted-foreground hover:text-destructive"
      :disabled="!canDelete"
      :title="canDelete ? '删除这条判断' : '至少保留一种回复情况'"
      aria-label="删除这条判断"
      @click.stop="emit('remove')"
    >
      <X class="w-3.5 h-3.5" />
    </Button>
  </div>
</template>
