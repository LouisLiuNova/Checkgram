<script setup lang="ts">
import type { WorkflowStep } from '~/types/api'

const props = defineProps<{
  steps: WorkflowStep[]
  selectedIndex: number
  errorPaths: string[]
}>()

const emit = defineEmits<{
  select: [index: number]
}>()

const nodeW = 216
const nodeH = 46
const centerX = 185

const nodeLayouts = computed(() =>
  props.steps.map((step, idx) => ({
    id: step.id,
    type: step.type,
    idx,
    y: 24 + idx * 84,
  })),
)

const terminalY = computed(() => 24 + props.steps.length * 84)
const svgHeight = computed(() => Math.max(220, terminalY.value + 60))

const errorStepIndexes = computed(() => {
  const set = new Set<number>()
  for (const path of props.errorPaths) {
    const match = path.match(/^steps\[(\d+)\]/)
    if (match)
      set.add(Number(match[1]))
  }
  return set
})

const posMap = computed(() => {
  const map = new Map<string, { x: number; y: number }>()
  for (const node of nodeLayouts.value)
    map.set(node.id, { x: centerX, y: node.y })
  map.set('success', { x: 102, y: terminalY.value })
  map.set('failure', { x: 268, y: terminalY.value })
  return map
})

const edges = computed(() => {
  const list: { d: string; stroke: string; dashed: boolean; key: string }[] = []
  props.steps.forEach((step, sIdx) => {
    const from = posMap.value.get(step.id)
    if (!from)
      return
    const links: { to: string; dashed: boolean }[] = []
    if (step.type === 'send' && step.next)
      links.push({ to: step.next, dashed: false })
    if (step.type !== 'send') {
      for (const c of step.cases || []) {
        if (c.next)
          links.push({ to: c.next, dashed: false })
      }
      if (step.type === 'wait' && step.timeout_next)
        links.push({ to: step.timeout_next, dashed: true })
    }
    links.forEach((lk, li) => {
      const to = posMap.value.get(lk.to)
      if (!to)
        return
      const x1 = from.x
      const y1 = from.y + nodeH
      const x2 = to.x
      const y2 = to.y
      const curve = (li - (links.length - 1) / 2) * 32
      const cx1 = x1 + curve
      const cy1 = y1 + (y2 - y1) * 0.45
      const cx2 = x2 + curve
      const cy2 = y1 + (y2 - y1) * 0.65
      const stroke = lk.to === 'success'
        ? '#16a34a'
        : lk.to === 'failure'
          ? '#dc2626'
          : 'var(--muted-foreground)'
      list.push({
        key: `${sIdx}-${li}-${lk.to}`,
        d: `M ${x1} ${y1} C ${cx1} ${cy1}, ${cx2} ${cy2}, ${x2} ${y2}`,
        stroke,
        dashed: lk.dashed,
      })
    })
  })
  return list
})

function barColor(type: string): string {
  if (type === 'send')
    return '#2563eb'
  if (type === 'wait')
    return '#d97706'
  return '#7c3aed'
}

function typeLabel(type: string): string {
  if (type === 'send')
    return '发送消息'
  if (type === 'wait')
    return '等待回复'
  return '点击按钮'
}
</script>

<template>
  <Card class="xl:sticky xl:top-20">
    <CardHeader class="pb-3 flex flex-row items-center justify-between gap-2 space-y-0">
      <div>
        <CardTitle class="text-sm font-semibold">
          流程预览
        </CardTitle>
        <CardDescription class="text-xs">
          点击节点可定位左侧步骤
        </CardDescription>
      </div>
      <Badge :variant="errorPaths.length ? 'destructive' : 'secondary'" class="shrink-0">
        {{ errorPaths.length ? `${errorPaths.length} 处待修正` : '校验通过' }}
      </Badge>
    </CardHeader>

    <CardContent class="space-y-3 pt-0">
      <div class="rounded-md border bg-background p-2 overflow-x-auto">
        <svg :viewBox="`0 0 370 ${svgHeight}`" class="w-full min-w-[280px]" :style="{ height: `${svgHeight}px` }">
          <path
            v-for="edge in edges"
            :key="edge.key"
            :d="edge.d"
            fill="none"
            :stroke="edge.stroke"
            stroke-width="1.6"
            :stroke-dasharray="edge.dashed ? '4 3' : undefined"
          />

          <g
            v-for="node in nodeLayouts"
            :key="`${node.idx}-${node.id}`"
            class="cursor-pointer"
            @click="emit('select', node.idx)"
          >
            <rect
              :x="centerX - nodeW / 2"
              :y="node.y"
              :width="nodeW"
              :height="nodeH"
              rx="8"
              fill="var(--card)"
              :stroke="errorStepIndexes.has(node.idx) ? '#dc2626' : selectedIndex === node.idx ? 'var(--primary)' : 'var(--border)'"
              :stroke-width="selectedIndex === node.idx || errorStepIndexes.has(node.idx) ? 2.2 : 1.2"
            />
            <rect
              :x="centerX - nodeW / 2"
              :y="node.y"
              width="6"
              :height="nodeH"
              rx="3"
              :fill="barColor(node.type)"
            />
            <text
              :x="centerX - nodeW / 2 + 18"
              :y="node.y + 19"
              fill="var(--foreground)"
              font-size="12"
              font-weight="600"
            >
              {{ node.idx + 1 }}. {{ node.id || '未命名步骤' }}
            </text>
            <text
              :x="centerX - nodeW / 2 + 18"
              :y="node.y + 36"
              fill="var(--muted-foreground)"
              font-size="12"
            >
              {{ typeLabel(node.type) }}
            </text>
          </g>

          <g>
            <rect x="37" :y="terminalY" width="130" height="36" rx="18" fill="var(--card)" stroke="#16a34a" stroke-width="1.5" />
            <text x="102" :y="terminalY + 22" text-anchor="middle" fill="#16a34a" font-size="12" font-weight="600">
              结束：成功
            </text>
          </g>
          <g>
            <rect x="203" :y="terminalY" width="130" height="36" rx="18" fill="var(--card)" stroke="#dc2626" stroke-width="1.5" />
            <text x="268" :y="terminalY + 22" text-anchor="middle" fill="#dc2626" font-size="12" font-weight="600">
              结束：失败
            </text>
          </g>
        </svg>
      </div>

      <div class="flex flex-wrap gap-3 text-xs text-muted-foreground">
        <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-[#2563eb]" />发送消息</span>
        <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-[#d97706]" />等待回复</span>
        <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-[#7c3aed]" />点击按钮</span>
      </div>
    </CardContent>
  </Card>
</template>
