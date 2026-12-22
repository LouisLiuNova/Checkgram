<script setup lang="ts">
import type { EdgeProps } from '@vue-flow/core'
import type { WorkflowEdgeData } from '~/composables/useWorkflowGraph'
import { getBezierPath } from '@vue-flow/core'
import { computed, inject } from 'vue'
import { WORKFLOW_GRAPH_CONTEXT_KEY } from './graphContext'

const props = defineProps<EdgeProps<WorkflowEdgeData>>()

const ctx = inject(WORKFLOW_GRAPH_CONTEXT_KEY, null)

const pathResult = computed(() => getBezierPath({
  sourceX: props.sourceX,
  sourceY: props.sourceY,
  sourcePosition: props.sourcePosition,
  targetX: props.targetX,
  targetY: props.targetY,
  targetPosition: props.targetPosition,
  curvature: 0.38,
}))

const edgePath = computed(() => pathResult.value[0])

const isHovered = computed(() => ctx?.hoveredEdgeId.value === props.id)
const hasAnyHover = computed(() => Boolean(ctx?.hoveredEdgeId.value))
const isRelatedToSelected = computed(() => {
  const sel = ctx?.selectedStepId.value
  if (!sel)
    return false
  return props.source === sel || props.target === sel
})

const edgeOpacity = computed(() => {
  if (hasAnyHover.value)
    return isHovered.value ? 1 : 0.1
  if (ctx?.selectedStepId.value)
    return isRelatedToSelected.value ? 1 : 0.18
  return 0.85
})

const strokeWidth = computed(() => {
  if (isHovered.value)
    return 3.4
  if (isRelatedToSelected.value)
    return 2.3
  return 1.5
})

const strokeColor = computed(() => props.data?.strokeColor || 'var(--muted-foreground)')
const markerId = computed(() => {
  const kind = props.data?.targetKind || 'step'
  return `wf-arrow-${kind}`
})

function handleEnter(event: PointerEvent | MouseEvent) {
  if (ctx && !ctx.isDragging.value)
    ctx.onHoverEdge(props.id, event)
}

function handleMove(event: PointerEvent | MouseEvent) {
  if (ctx && !ctx.isDragging.value)
    ctx.onHoverEdge(props.id, event)
}

function handleLeave() {
  ctx?.onLeaveEdge()
}
</script>

<template>
  <g
    class="workflow-edge"
    :class="{ hot: isHovered }"
    :data-edge-id="id"
    :style="{ opacity: edgeOpacity, transition: 'opacity 120ms ease' }"
  >
    <path
      class="workflow-edge-vis"
      :d="edgePath"
      fill="none"
      :stroke="strokeColor"
      :stroke-width="strokeWidth"
      :stroke-dasharray="data?.dashed ? '5 4' : undefined"
      :marker-end="`url(#${markerId})`"
      :style="isHovered ? { filter: `drop-shadow(0 0 3px ${strokeColor})` } : undefined"
    />
    <!-- 宽 14px 透明命中区，方便悬停 -->
    <path
      class="workflow-edge-hit cursor-pointer"
      :d="edgePath"
      fill="none"
      stroke="transparent"
      stroke-width="14"
      pointer-events="stroke"
      @pointerenter="handleEnter"
      @pointermove="handleMove"
      @pointerleave="handleLeave"
    />
  </g>
</template>
