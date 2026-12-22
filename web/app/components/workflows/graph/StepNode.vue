<script setup lang="ts">
import type { StepNodeData } from '~/composables/useWorkflowGraph'
import { Handle, Position, useVueFlow } from '@vue-flow/core'
import { computed, inject, nextTick, watch } from 'vue'
import {
  getBottomHandlePercent,
  getTopHandlePercent,
  STEP_HEADER_HEIGHT,
  STEP_ROW_HEIGHT,
} from '~/composables/useWorkflowGraph'
import { STEP_TYPE_COLORS, STEP_TYPE_LABELS } from '~/utils/workflow/model'
import { WORKFLOW_GRAPH_CONTEXT_KEY } from './graphContext'

const props = defineProps<{
  id: string
  data: StepNodeData
}>()

const ctx = inject(WORKFLOW_GRAPH_CONTEXT_KEY, null)
const { updateNodeInternals } = useVueFlow()

const isTB = computed(() => props.data.direction === 'TB')
const barColor = computed(() => STEP_TYPE_COLORS[props.data.step.type] || '#2563eb')
const typeText = computed(() => STEP_TYPE_LABELS[props.data.step.type] || props.data.step.type)

const dimClass = computed(() => {
  if (!ctx)
    return 'opacity-100'
  if (ctx.hoveredEdgeId.value)
    return ctx.relatedNodeIds.value.has(props.id) ? 'opacity-100' : 'opacity-35'
  if (ctx.selectedStepId.value && ctx.selectedStepId.value !== props.id)
    return ctx.relatedNodeIds.value.has(props.id) ? 'opacity-100' : 'opacity-55'
  return 'opacity-100'
})

const isHoverRelated = computed(() => {
  return Boolean(ctx?.hoveredEdgeId.value && ctx.relatedNodeIds.value.has(props.id))
})

const topHandleIndexes = computed(() => {
  if (!isTB.value)
    return [0]
  const count = Math.max(1, props.data.incomingCount)
  return Array.from({ length: count }, (_, i) => i)
})

function rowEdgeId(handleId: string): string | null {
  return props.data.edgeIdByHandle[handleId] || null
}

function isRowHovered(handleId: string): boolean {
  const eid = rowEdgeId(handleId)
  return Boolean(eid && ctx?.hoveredEdgeId.value === eid)
}

function shortTargetText(target: string): string {
  if (target === 'success')
    return '成功'
  if (target === 'failure')
    return '失败'
  const idx = props.data.stepIndexById?.[target]
  return idx !== undefined ? `第 ${idx + 1} 步` : '未找到'
}

function targetClass(target: string): string {
  if (target === 'success')
    return 'text-success'
  if (target === 'failure')
    return 'text-destructive'
  return 'text-foreground'
}

function truncateLabel(text: string): string {
  return text.length > 13 ? `${text.slice(0, 12)}…` : text
}

function onRowEnter(handleId: string, event: PointerEvent | MouseEvent) {
  const eid = rowEdgeId(handleId)
  if (eid && ctx && !ctx.isDragging.value)
    ctx.onHoverEdge(eid, event)
}

function onRowMove(handleId: string, event: PointerEvent | MouseEvent) {
  const eid = rowEdgeId(handleId)
  if (eid && ctx && !ctx.isDragging.value)
    ctx.onHoverEdge(eid, event)
}

function onRowLeave() {
  ctx?.onLeaveEdge()
}

function onSelectKey() {
  ctx?.onSelectStep(props.data.stepIndex)
}

watch(
  () => [props.data.direction, props.data.outlets.length, props.data.incomingCount],
  async () => {
    await nextTick()
    updateNodeInternals([props.id])
  },
)
</script>

<template>
  <div
    class="relative rounded-lg border bg-card text-card-foreground shadow-xs transition-opacity select-none outline-none focus-visible:ring-2 focus-visible:ring-ring"
    :class="[
      data.hasError ? 'border-destructive border-2' : data.isSelected ? 'border-primary border-2' : isHoverRelated ? 'border-primary/80 border-2' : data.hasWarning ? 'border-warning' : 'border-border',
      dimClass,
    ]"
    :style="{ width: `${data.width}px`, minHeight: `${data.height}px` }"
    tabindex="0"
    role="button"
    :aria-label="`第 ${data.stepIndex + 1} 步 ${data.title}（${typeText}）`"
    @keydown.enter.prevent="onSelectKey"
    @keydown.space.prevent="onSelectKey"
  >
    <!-- 顶部（TB）/ 左侧（LR）入口 handles -->
    <template v-if="isTB">
      <Handle
        v-for="idx in topHandleIndexes"
        :id="`in-${idx}`"
        :key="`in-${idx}`"
        type="target"
        :position="Position.Top"
        class="!w-2 !h-2 !bg-background !border-muted-foreground/70 !opacity-0 pointer-events-none"
        :style="{ left: `${getTopHandlePercent(idx, topHandleIndexes.length)}%` }"
      />
    </template>
    <Handle
      v-else
      id="in-0"
      type="target"
      :position="Position.Left"
      class="!w-2 !h-2 !bg-background !border-muted-foreground/70 !opacity-0 pointer-events-none"
    />

    <!-- 左侧类型色条 -->
    <span
      class="absolute left-0 top-0 bottom-0 w-1.5 rounded-l-lg"
      :style="{ backgroundColor: barColor }"
    />

    <!-- 头部 -->
    <div
      class="pl-3.5 pr-3 flex flex-col justify-center border-b border-border"
      :style="{ height: `${STEP_HEADER_HEIGHT}px` }"
    >
      <div class="text-xs font-semibold truncate text-foreground">
        {{ data.stepIndex + 1 }}. {{ data.title }}
      </div>
      <div class="text-xs text-muted-foreground flex items-center gap-1.5">
        <span>{{ typeText }}</span>
        <span v-if="data.hasError" class="text-destructive font-medium">· 有问题</span>
        <span v-else-if="data.hasWarning" class="text-warning font-medium">· 未被到达</span>
      </div>
    </div>

    <!-- 分支行列表 -->
    <div class="py-1 px-1">
      <div
        v-for="(outlet, idx) in data.outlets"
        :key="outlet.key"
        class="branch-row relative flex items-center justify-between gap-2 rounded px-2 text-xs transition-colors"
        :class="isRowHovered(outlet.handleId) ? 'bg-primary/15 text-foreground' : 'text-muted-foreground'"
        :style="{ height: `${STEP_ROW_HEIGHT}px` }"
        :data-edge-id="rowEdgeId(outlet.handleId) || undefined"
        @pointerenter="onRowEnter(outlet.handleId, $event)"
        @pointermove="onRowMove(outlet.handleId, $event)"
        @pointerleave="onRowLeave"
      >
        <span class="truncate">{{ truncateLabel(outlet.label) }}</span>
        <span class="shrink-0 font-medium" :class="targetClass(outlet.target)">
          → {{ shortTargetText(outlet.target) }}
        </span>

        <!-- 横向模式：每行右侧独立出口 -->
        <Handle
          v-if="!isTB"
          :id="outlet.handleId"
          type="source"
          :position="Position.Right"
          class="!w-2.5 !h-2.5 !border-[1.5px] !right-[-6px] transition-transform"
          :class="isRowHovered(outlet.handleId) ? '!scale-125' : ''"
          :style="{
            top: '50%',
            transform: 'translateY(-50%)',
            backgroundColor: isRowHovered(outlet.handleId)
              ? (outlet.target === 'success' ? 'var(--success)' : outlet.target === 'failure' ? 'var(--destructive)' : 'var(--muted-foreground)')
              : 'var(--card)',
            borderColor: outlet.target === 'success' ? 'var(--success)' : outlet.target === 'failure' ? 'var(--destructive)' : 'var(--muted-foreground)',
          }"
        />
      </div>
      <div
        v-if="!data.outlets.length"
        class="px-2 flex items-center text-xs text-muted-foreground"
        :style="{ height: `${STEP_ROW_HEIGHT}px` }"
      >
        无可用出口
      </div>
    </div>

    <!-- 纵向模式：底部均匀分布出口 handles -->
    <template v-if="isTB">
      <Handle
        v-for="(outlet, idx) in data.outlets"
        :id="outlet.handleId"
        :key="`tb-${outlet.key}`"
        type="source"
        :position="Position.Bottom"
        class="!w-2.5 !h-2.5 !border-[1.5px] !bottom-[-5px] transition-transform cursor-pointer"
        :class="isRowHovered(outlet.handleId) ? '!scale-125' : ''"
        :style="{
          left: `${getBottomHandlePercent(idx, data.outlets.length)}%`,
          backgroundColor: isRowHovered(outlet.handleId)
            ? (outlet.target === 'success' ? 'var(--success)' : outlet.target === 'failure' ? 'var(--destructive)' : 'var(--muted-foreground)')
            : 'var(--card)',
          borderColor: outlet.target === 'success' ? 'var(--success)' : outlet.target === 'failure' ? 'var(--destructive)' : 'var(--muted-foreground)',
        }"
        @pointerenter="onRowEnter(outlet.handleId, $event)"
        @pointermove="onRowMove(outlet.handleId, $event)"
        @pointerleave="onRowLeave"
      />
    </template>
  </div>
</template>
