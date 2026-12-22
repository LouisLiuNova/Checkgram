<script setup lang="ts">
import type { WorkflowStepType } from '~/utils/workflow/model'
import { Plus } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '~/components/ui/dropdown-menu'
import { STEP_TYPE_COLORS, STEP_TYPE_DESCRIPTIONS, STEP_TYPE_LABELS } from '~/utils/workflow/model'

const props = defineProps<{
  index: number
  totalSteps: number
}>()

const emit = defineEmits<{
  insert: [index: number, type: WorkflowStepType]
}>()

const open = ref(false)
const stepTypes: WorkflowStepType[] = ['send', 'wait', 'click']

const isEnd = computed(() => props.index >= props.totalSteps)
const menuTitle = computed(() => (isEnd.value ? '在末尾添加步骤' : `在第 ${props.index + 1} 步之前插入`))
const ariaLabel = computed(() => (isEnd.value ? '在末尾添加步骤' : `在第 ${props.index + 1} 步之前插入步骤`))

function pick(type: WorkflowStepType) {
  open.value = false
  emit('insert', props.index, type)
}
</script>

<template>
  <div class="insert-divider group flex items-center h-6">
    <div class="flex-1 border-t border-dashed border-border transition-colors group-hover:border-primary" />
    <DropdownMenu v-model:open="open">
      <DropdownMenuTrigger as-child>
        <button
          type="button"
          class="insert-plus-btn mx-2 inline-flex h-6 w-6 items-center justify-center rounded-full border border-border bg-card text-muted-foreground shadow-xs transition-all hover:border-primary hover:bg-primary hover:text-primary-foreground hover:scale-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring data-[state=open]:border-primary data-[state=open]:bg-primary data-[state=open]:text-primary-foreground"
          :aria-label="ariaLabel"
          :title="menuTitle"
        >
          <Plus class="w-3.5 h-3.5" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="center" class="w-60">
        <DropdownMenuLabel class="text-xs font-normal text-muted-foreground">
          {{ menuTitle }}
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem
          v-for="type in stepTypes"
          :key="type"
          :data-step-type="type"
          class="items-start gap-2.5 py-2 cursor-pointer"
          @select="pick(type)"
        >
          <span
            class="mt-1 h-2.5 w-2.5 shrink-0 rounded-sm"
            :style="{ backgroundColor: STEP_TYPE_COLORS[type] }"
          />
          <span class="min-w-0">
            <span class="block text-xs font-medium text-foreground">{{ STEP_TYPE_LABELS[type] }}</span>
            <span class="block text-xs text-muted-foreground">{{ STEP_TYPE_DESCRIPTIONS[type] }}</span>
          </span>
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
    <div class="flex-1 border-t border-dashed border-border transition-colors group-hover:border-primary" />
  </div>
</template>
