<script setup lang="ts">
import type { TerminalNodeData } from '~/composables/useWorkflowGraph'
import { Handle, Position, useVueFlow } from '@vue-flow/core'
import { computed, inject, nextTick, watch } from 'vue'
import { getTopHandlePercent } from '~/composables/useWorkflowGraph'
import { WORKFLOW_GRAPH_CONTEXT_KEY } from './graphContext'

const props = defineProps<{
  id: string
  data: TerminalNodeData
}>()

const ctx = inject(WORKFLOW_GRAPH_CONTEXT_KEY, null)
const { updateNodeInternals } = useVueFlow()

const isTB = computed(() => props.data.direction === 'TB')
const isSuccess = computed(() => props.data.kind === 'success')

const topHandleIndexes = computed(() => {
  if (!isTB.value)
    return [0]
  const count = Math.max(1, props.data.incomingCount)
  return Array.from({ length: count }, (_, i) => i)
})

const dimClass = computed(() => {
  if (!ctx)
    return 'opacity-100'
  if (ctx.hoveredEdgeId.value)
    return ctx.relatedNodeIds.value.has(props.id) ? 'opacity-100' : 'opacity-40'
  if (ctx.selectedStepId.value)
    return ctx.relatedNodeIds.value.has(props.id) ? 'opacity-100' : 'opacity-60'
  return 'opacity-100'
})

watch(
  () => [props.data.direction, props.data.incomingCount],
  async () => {
    await nextTick()
    updateNodeInternals([props.id])
  },
)
</script>

<template>
  <div
    class="relative flex items-center justify-center rounded-full border-[1.6px] bg-card text-xs font-semibold transition-opacity select-none"
    :class="[
      isSuccess ? 'border-success text-success' : 'border-destructive text-destructive',
      dimClass,
    ]"
    :style="{ width: `${data.width}px`, height: `${data.height}px` }"
  >
    <template v-if="isTB">
      <Handle
        v-for="idx in topHandleIndexes"
        :id="`in-${idx}`"
        :key="`in-${idx}`"
        type="target"
        :position="Position.Top"
        class="!w-2 !h-2 !opacity-0 pointer-events-none"
        :style="{ left: `${getTopHandlePercent(idx, topHandleIndexes.length)}%` }"
      />
    </template>
    <Handle
      v-else
      id="in-0"
      type="target"
      :position="Position.Left"
      class="!w-2 !h-2 !opacity-0 pointer-events-none"
    />
    <span>{{ isSuccess ? '✓ 成功结束' : '✕ 失败结束' }}</span>
  </div>
</template>
