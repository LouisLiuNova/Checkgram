<script setup lang="ts">
import type { Edge, Node, NodeDragEvent, NodeMouseEvent } from '@vue-flow/core'
import type { WorkflowStep } from '~/types/api'
import type { GraphDirection, PositionMap, WorkflowEdgeData } from '~/composables/useWorkflowGraph'
import type { WorkflowIssue } from '~/utils/workflow/check'
import { Background } from '@vue-flow/background'
import { VueFlow } from '@vue-flow/core'
import { MiniMap } from '@vue-flow/minimap'
import { computed, nextTick, onBeforeUnmount, onMounted, provide, ref, shallowRef, watch } from 'vue'
import {
  buildGraphElements,
  computeElkLayout,
  loadSavedLayout,
  mergePositionsForNewNodes,
  prunePositions,
  saveLayout,
} from '~/composables/useWorkflowGraph'
import { WORKFLOW_GRAPH_CONTEXT_KEY } from './graph/graphContext'
import StepNode from './graph/StepNode.vue'
import TerminalNode from './graph/TerminalNode.vue'
import WorkflowEdge from './graph/WorkflowEdge.vue'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'
import '@vue-flow/minimap/dist/style.css'

const props = withDefaults(defineProps<{
  steps: WorkflowStep[]
  selectedIndex: number
  issues?: WorkflowIssue[]
  errorPaths?: string[]
  workflowId?: string
  compact?: boolean
}>(), {
  issues: () => [],
  errorPaths: () => [],
  workflowId: '',
  compact: false,
})

const emit = defineEmits<{
  select: [index: number]
}>()

const cardRef = ref<HTMLElement | null>(null)
const canvasRef = ref<HTMLElement | null>(null)
const vfInstance = ref<any>(null)

const direction = ref<GraphDirection>('TB')
const showImplicit = ref(false)
const positions = ref<PositionMap>({})
const hasSavedForCurrentId = ref(false)
const layoutRunning = ref(false)
const isFullscreen = ref(false)
const isDragging = ref(false)
const zoomPercent = ref(100)

const hoveredEdgeId = ref<string | null>(null)
const tipPos = ref<{ x: number, y: number }>({ x: 0, y: 0 })

const errorStepIndexes = computed(() => {
  const set = new Set<number>()
  for (const issue of props.issues) {
    if (issue.level === 'error' && issue.stepIndex !== null)
      set.add(issue.stepIndex)
  }
  for (const path of props.errorPaths) {
    const match = path.match(/^steps\[(\d+)\]/)
    if (match)
      set.add(Number(match[1]))
  }
  return set
})

const warningStepIndexes = computed(() => {
  const set = new Set<number>()
  for (const issue of props.issues) {
    if (issue.level === 'warning' && issue.stepIndex !== null && !errorStepIndexes.value.has(issue.stepIndex))
      set.add(issue.stepIndex)
  }
  return set
})

const issueErrorCount = computed(() => {
  if (props.issues.length)
    return props.issues.filter(i => i.level === 'error').length
  return props.errorPaths.length
})

const graphElements = computed(() =>
  buildGraphElements(props.steps, {
    direction: direction.value,
    showImplicit: showImplicit.value,
    positions: positions.value,
    selectedIndex: props.selectedIndex,
    errorStepIndexes: errorStepIndexes.value,
    warningStepIndexes: warningStepIndexes.value,
  }),
)

const nodes = shallowRef<Node[]>([])
const edges = shallowRef<Edge<WorkflowEdgeData>[]>([])

const selectedStepId = computed(() => props.steps[props.selectedIndex]?.id || null)

const relatedNodeIds = computed(() => {
  const set = new Set<string>()
  const hoveredId = hoveredEdgeId.value
  if (hoveredId) {
    const edge = edges.value.find(e => e.id === hoveredId)
    if (edge) {
      set.add(edge.source)
      set.add(edge.target)
    }
    return set
  }
  const sel = selectedStepId.value
  if (sel) {
    set.add(sel)
    for (const edge of edges.value) {
      if (edge.source === sel)
        set.add(edge.target)
      if (edge.target === sel)
        set.add(edge.source)
    }
  }
  return set
})

const hoveredEdgeData = computed<WorkflowEdgeData | null>(() => {
  const id = hoveredEdgeId.value
  if (!id)
    return null
  const found = graphElements.value.edges.find(e => e.id === id)
  return found?.data || null
})

function syncElements() {
  const built = graphElements.value
  const hovered = hoveredEdgeId.value
  nodes.value = built.nodes
  edges.value = built.edges.map(edge => ({
    ...edge,
    zIndex: edge.id === hovered ? 1000 : 0,
  }))
}

watch(
  [graphElements, hoveredEdgeId],
  () => syncElements(),
  { immediate: true },
)

function updateTooltipPosition(event: PointerEvent | MouseEvent) {
  const el = canvasRef.value
  if (!el)
    return
  const rect = el.getBoundingClientRect()
  const maxW = Math.max(200, rect.width - 250)
  const maxH = Math.max(120, rect.height - 96)
  tipPos.value = {
    x: Math.min(Math.max(8, event.clientX - rect.left + 14), maxW),
    y: Math.min(Math.max(8, event.clientY - rect.top + 14), maxH),
  }
}

function onHoverEdge(edgeId: string, event: PointerEvent | MouseEvent) {
  if (isDragging.value)
    return
  hoveredEdgeId.value = edgeId
  updateTooltipPosition(event)
}

function onMoveHover(event: PointerEvent | MouseEvent) {
  if (hoveredEdgeId.value && !isDragging.value)
    updateTooltipPosition(event)
}

function onLeaveEdge() {
  hoveredEdgeId.value = null
}

function onSelectStep(index: number) {
  emit('select', index)
}

provide(WORKFLOW_GRAPH_CONTEXT_KEY, {
  hoveredEdgeId,
  selectedStepId,
  relatedNodeIds,
  isDragging,
  onHoverEdge,
  onMoveHover,
  onLeaveEdge,
  onSelectStep,
})

function validNodeIdSet(): Set<string> {
  const set = new Set<string>(['success', 'failure'])
  for (const step of props.steps) {
    if (step.id)
      set.add(step.id)
  }
  return set
}

function persistLayout() {
  const pruned = prunePositions(positions.value, validNodeIdSet())
  positions.value = pruned
  saveLayout(props.workflowId, {
    direction: direction.value,
    positions: pruned,
  })
}

async function fitViewAnimated(duration = 240) {
  await nextTick()
  const inst = vfInstance.value
  if (!inst)
    return
  const prefersReduced = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  await inst.fitView({
    padding: 0.16,
    maxZoom: 1.15,
    minZoom: 0.25,
    duration: prefersReduced ? 0 : duration,
  })
}

async function runAutoLayout(shouldFit = true) {
  layoutRunning.value = true
  try {
    const auto = await computeElkLayout(props.steps, {
      direction: direction.value,
      showImplicit: showImplicit.value,
    })
    positions.value = auto
    hasSavedForCurrentId.value = true
    persistLayout()
    syncElements()
    if (shouldFit)
      await fitViewAnimated(240)
  }
  finally {
    layoutRunning.value = false
  }
}

async function fillPositionsForNewNodes() {
  const validIds = validNodeIdSet()
  const current = prunePositions(positions.value, validIds)
  const missing = [...validIds].some(id => !current[id])
  if (!missing) {
    positions.value = current
    return
  }
  const auto = await computeElkLayout(props.steps, {
    direction: direction.value,
    showImplicit: showImplicit.value,
  })
  positions.value = mergePositionsForNewNodes(current, auto)
  persistLayout()
}

async function initLayoutForWorkflow() {
  const saved = loadSavedLayout(props.workflowId)
  if (saved && Object.keys(saved.positions).length > 0) {
    direction.value = saved.direction
    positions.value = prunePositions(saved.positions, validNodeIdSet())
    hasSavedForCurrentId.value = true
    await fillPositionsForNewNodes()
    await fitViewAnimated(0)
  }
  else {
    hasSavedForCurrentId.value = false
    await runAutoLayout(true)
  }
}

function toggleDirection() {
  direction.value = direction.value === 'TB' ? 'LR' : 'TB'
  runAutoLayout(true)
}

function zoomBy(factor: number) {
  const inst = vfInstance.value
  if (!inst)
    return
  if (factor > 1)
    inst.zoomIn({ duration: 150 })
  else
    inst.zoomOut({ duration: 150 })
}

async function toggleFullscreen() {
  const el = cardRef.value
  if (!el)
    return
  if (document.fullscreenElement)
    await document.exitFullscreen()
  else
    await el.requestFullscreen?.()
}

function onFullscreenChange() {
  isFullscreen.value = document.fullscreenElement === cardRef.value
  setTimeout(() => fitViewAnimated(160), 60)
}

let resizeObserver: ResizeObserver | null = null
let resizeTimer: ReturnType<typeof setTimeout> | null = null
let lastCanvasWidth = 0

function onPaneReady(instance: any) {
  vfInstance.value = instance
  const vp = instance.getViewport?.()
  if (vp?.zoom)
    zoomPercent.value = Math.round(vp.zoom * 100)
  fitViewAnimated(0)
}

function onViewportChange(vp: { zoom: number }) {
  zoomPercent.value = Math.round(vp.zoom * 100)
}

function onNodeDragStart() {
  isDragging.value = true
  hoveredEdgeId.value = null
}

function onNodeDragStop(event: NodeDragEvent) {
  isDragging.value = false
  const next: PositionMap = { ...positions.value }
  for (const node of event.nodes) {
    next[node.id] = {
      x: Math.round(node.position.x),
      y: Math.round(node.position.y),
    }
  }
  positions.value = next
  persistLayout()
}

function onNodeClick(event: NodeMouseEvent) {
  const stepIdx = props.steps.findIndex(s => s.id === event.node.id)
  if (stepIdx >= 0)
    emit('select', stepIdx)
}

function onKeydown(event: KeyboardEvent) {
  const target = event.target as HTMLElement | null
  if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable))
    return
  if (event.key === 'l' || event.key === 'L') {
    event.preventDefault()
    runAutoLayout(true)
  }
  else if (event.key === 'f' || event.key === 'F') {
    event.preventDefault()
    fitViewAnimated(220)
  }
  else if (event.key === '+' || event.key === '=') {
    event.preventDefault()
    zoomBy(1.2)
  }
  else if (event.key === '-') {
    event.preventDefault()
    zoomBy(0.8)
  }
}

watch(
  () => props.steps.map(s => s.id).join('|'),
  () => {
    if (hasSavedForCurrentId.value)
      fillPositionsForNewNodes()
  },
)

watch(
  () => props.workflowId,
  () => {
    initLayoutForWorkflow()
  },
)

onMounted(() => {
  initLayoutForWorkflow()
  document.addEventListener('fullscreenchange', onFullscreenChange)
  if (canvasRef.value && typeof ResizeObserver !== 'undefined') {
    lastCanvasWidth = canvasRef.value.clientWidth
    resizeObserver = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect.width || 0
      if (width > 0 && Math.abs(width - lastCanvasWidth) > 24) {
        lastCanvasWidth = width
        if (resizeTimer)
          clearTimeout(resizeTimer)
        resizeTimer = setTimeout(() => fitViewAnimated(140), 120)
      }
    })
    resizeObserver.observe(canvasRef.value)
  }
})

onBeforeUnmount(() => {
  document.removeEventListener('fullscreenchange', onFullscreenChange)
  resizeObserver?.disconnect()
  if (resizeTimer)
    clearTimeout(resizeTimer)
})

function miniMapNodeColor(node: Node): string {
  if (node.id === 'success')
    return '#16a34a'
  if (node.id === 'failure')
    return '#dc2626'
  const data = node.data as { step?: WorkflowStep } | undefined
  if (data?.step?.type === 'send')
    return '#2563eb'
  if (data?.step?.type === 'wait')
    return '#d97706'
  return '#7c3aed'
}

function renameNodePosition(oldId: string, newId: string) {
  if (!oldId || !newId || oldId === newId)
    return
  const prev = positions.value[oldId]
  if (!prev)
    return
  const next: PositionMap = { ...positions.value }
  next[newId] = { ...prev }
  delete next[oldId]
  positions.value = next
  persistLayout()
}

async function resetToAutoLayout() {
  positions.value = {}
  await runAutoLayout(true)
}

defineExpose({
  renameNodePosition,
  resetToAutoLayout,
  fitView: fitViewAnimated,
})
</script>

<template>
  <Card ref="cardRef" class="overflow-hidden workflow-graph-card" :class="{ 'xl:sticky xl:top-20': !compact && !isFullscreen, 'rounded-none border-0 h-screen flex flex-col': isFullscreen }">
    <CardHeader class="px-3.5 py-2.5 border-b flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 space-y-0">
      <div class="min-w-0">
        <div class="flex items-center gap-2">
          <CardTitle class="text-sm font-semibold">
            流程图
          </CardTitle>
          <Badge :variant="issueErrorCount ? 'destructive' : 'secondary'" class="shrink-0 text-xs">
            {{ issueErrorCount ? `${issueErrorCount} 处待修正` : '校验通过' }}
          </Badge>
        </div>
        <CardDescription class="text-xs leading-snug">
          拖动方块调整位置 · 拖动空白处平移 · 滚轮缩放 · 悬停连线查看条件
        </CardDescription>
      </div>

      <div class="flex flex-wrap items-center gap-1.5 shrink-0">
        <Button type="button" size="sm" class="h-7 px-2.5 text-xs gap-1" :disabled="layoutRunning" title="快捷键 L" @click="runAutoLayout(true)">
          <Icon name="i-lucide-sparkles" class="w-3.5 h-3.5" />
          一键整理
        </Button>
        <Button type="button" variant="outline" size="sm" class="h-7 px-2 text-xs" title="快捷键 F" @click="fitViewAnimated(220)">
          适应画布
        </Button>
        <Button type="button" variant="outline" size="icon" class="h-7 w-7" aria-label="放大" @click="zoomBy(1.2)">
          <Icon name="i-lucide-plus" class="w-3.5 h-3.5" />
        </Button>
        <Button type="button" variant="outline" size="icon" class="h-7 w-7" aria-label="缩小" @click="zoomBy(0.8)">
          <Icon name="i-lucide-minus" class="w-3.5 h-3.5" />
        </Button>
        <Button type="button" variant="outline" size="sm" class="h-7 px-2 text-xs gap-1" @click="toggleDirection">
          <Icon :name="direction === 'TB' ? 'i-lucide-arrow-down-up' : 'i-lucide-arrow-left-right'" class="w-3.5 h-3.5" />
          {{ direction === 'TB' ? '纵向' : '横向' }}
        </Button>
        <label class="inline-flex items-center gap-1.5 h-7 px-2 rounded-md border bg-background text-xs cursor-pointer select-none whitespace-nowrap">
          <input v-model="showImplicit" type="checkbox" class="accent-primary w-3.5 h-3.5">
          默认失败线
        </label>
        <Button type="button" variant="outline" size="icon" class="h-7 w-7" :aria-label="isFullscreen ? '退出全屏' : '全屏查看'" @click="toggleFullscreen">
          <Icon :name="isFullscreen ? 'i-lucide-minimize-2' : 'i-lucide-maximize-2'" class="w-3.5 h-3.5" />
        </Button>
      </div>
    </CardHeader>

    <CardContent class="p-0 relative flex-1">
      <div
        ref="canvasRef"
        class="workflow-flow-canvas relative w-full bg-background outline-none"
        :class="isFullscreen ? 'h-[calc(100vh-58px)]' : compact ? 'h-[360px]' : 'h-[560px] xl:h-[calc(100vh-210px)] xl:min-h-[500px]'"
        tabindex="0"
        aria-label="工作流流程图画布，快捷键 L 一键整理，F 适应画布"
        @keydown="onKeydown"
        @pointerleave="onLeaveEdge"
      >
        <ClientOnly>
          <VueFlow
            v-model:nodes="nodes"
            v-model:edges="edges"
            :min-zoom="0.25"
            :max-zoom="2.5"
            :nodes-connectable="false"
            :elements-selectable="false"
            :delete-key-code="null"
            :fit-view-on-init="false"
            class="w-full h-full"
            @pane-ready="onPaneReady"
            @viewport-change="onViewportChange"
            @node-drag-start="onNodeDragStart"
            @node-drag-stop="onNodeDragStop"
            @node-click="onNodeClick"
          >
            <!-- 自定义箭头 marker（跟随语义色） -->
            <template #connection-line />
            <Background :gap="18" :size="1" pattern-color="var(--border)" />
            <MiniMap
              v-if="!compact"
              pannable
              zoomable
              class="!bg-card !border !border-border !rounded-md !shadow-xs"
              :node-color="miniMapNodeColor"
              mask-color="rgba(100, 116, 139, 0.14)"
            />

            <template #node-step="nodeProps">
              <StepNode :id="nodeProps.id" :data="nodeProps.data" />
            </template>
            <template #node-terminal="nodeProps">
              <TerminalNode :id="nodeProps.id" :data="nodeProps.data" />
            </template>
            <template #edge-workflow="edgeProps">
              <WorkflowEdge v-bind="edgeProps" />
            </template>
          </VueFlow>

          <!-- 独立的 SVG marker defs，供所有 WorkflowEdge 的 marker-end 引用 -->
          <svg class="absolute w-0 h-0 pointer-events-none" aria-hidden="true">
            <defs>
              <marker id="wf-arrow-success" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
                <path d="M0,0 L10,5 L0,10 z" fill="var(--success)" />
              </marker>
              <marker id="wf-arrow-failure" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
                <path d="M0,0 L10,5 L0,10 z" fill="var(--destructive)" />
              </marker>
              <marker id="wf-arrow-step" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
                <path d="M0,0 L10,5 L0,10 z" fill="var(--muted-foreground)" />
              </marker>
            </defs>
          </svg>
        </ClientOnly>

        <!-- 左下角图例 -->
        <div class="pointer-events-none absolute left-2.5 bottom-2.5 z-10 flex flex-wrap items-center gap-2.5 rounded-md border bg-card/95 backdrop-blur-xs px-2.5 py-1.5 text-xs text-muted-foreground shadow-xs">
          <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-[#2563eb]" />发送消息</span>
          <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-[#d97706]" />等待回复</span>
          <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-[#7c3aed]" />点击按钮</span>
          <span class="inline-flex items-center gap-1.5"><span class="w-3.5 border-t-2 border-dashed border-muted-foreground" />超时/默认</span>
        </div>

        <!-- 缩放比例 -->
        <div class="pointer-events-none absolute right-2.5 bottom-2.5 z-10 rounded-md border bg-card/95 backdrop-blur-xs px-2 py-1 font-mono text-xs text-muted-foreground shadow-xs">
          {{ zoomPercent }}%
        </div>

        <!-- 悬停连线/分支行气泡 -->
        <div
          v-if="hoveredEdgeData"
          class="pointer-events-none absolute z-30 max-w-[260px] rounded-md border bg-popover text-popover-foreground px-2.5 py-1.5 text-xs shadow-md space-y-0.5"
          :style="{ left: `${tipPos.x}px`, top: `${tipPos.y}px` }"
        >
          <div class="font-semibold">
            {{ hoveredEdgeData.sourceTitle }}
          </div>
          <div class="text-muted-foreground">
            {{ hoveredEdgeData.conditionText }}
          </div>
          <div class="font-medium" :style="{ color: hoveredEdgeData.strokeColor }">
            → {{ hoveredEdgeData.targetLabel }}
          </div>
        </div>
      </div>
    </CardContent>
  </Card>
</template>

<style scoped>
.workflow-flow-canvas :deep(.vue-flow__edges) {
  z-index: 1;
}

.workflow-flow-canvas :deep(.vue-flow__nodes) {
  z-index: 2;
}

/* 当有高亮边时（zIndex: 1000），提升该边所在的 svg 层叠顺序以覆盖淡化的中间节点 */
.workflow-flow-canvas :deep(.vue-flow__edge[style*="z-index: 1000"]) {
  z-index: 1000 !important;
}

.workflow-flow-canvas :deep(.vue-flow__minimap) {
  right: 10px;
  bottom: 42px;
  width: 140px;
  height: 92px;
}

.workflow-flow-canvas :deep(.vue-flow__attribution) {
  display: none;
}

:global(.dark) .workflow-flow-canvas :deep(.vue-flow__minimap-mask) {
  fill: rgba(15, 23, 42, 0.55);
}

@media (prefers-reduced-motion: reduce) {
  .workflow-flow-canvas :deep(*) {
    transition: none !important;
  }
}
</style>
