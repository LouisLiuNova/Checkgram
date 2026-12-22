import type { Edge, Node } from '@vue-flow/core'
import type { WorkflowStep } from '~/types/api'
import type { StepOutlet } from '~/utils/workflow/model'
import { getStepOutlets, isTerminalTarget, stepTitle, targetLabel } from '~/utils/workflow/model'

export type GraphDirection = 'TB' | 'LR'

export interface NodePosition {
  x: number
  y: number
}

export type PositionMap = Record<string, NodePosition>

export interface SavedWorkflowLayout {
  direction: GraphDirection
  positions: PositionMap
}

export interface StepNodeData {
  stepIndex: number
  step: WorkflowStep
  title: string
  direction: GraphDirection
  outlets: StepOutlet[]
  edgeIdByHandle: Record<string, string>
  stepIndexById: Record<string, number>
  incomingCount: number
  hasError: boolean
  hasWarning: boolean
  isSelected: boolean
  width: number
  height: number
}

export interface TerminalNodeData {
  kind: 'success' | 'failure'
  label: string
  direction: GraphDirection
  incomingCount: number
  width: number
  height: number
}

export interface WorkflowEdgeData {
  sourceStepIndex: number
  sourceTitle: string
  conditionText: string
  targetLabel: string
  targetKind: 'success' | 'failure' | 'step'
  dashed: boolean
  direction: GraphDirection
  strokeColor: string
}

export const STEP_NODE_WIDTH = 236
export const STEP_HEADER_HEIGHT = 48
export const STEP_ROW_HEIGHT = 24
export const STEP_FOOTER_PADDING = 8
export const TERMINAL_WIDTH = 132
export const TERMINAL_HEIGHT = 38

export function layoutStorageKey(workflowId?: string): string {
  return `checkgram:workflow-layout:${workflowId?.trim() || '__draft__'}`
}

export function getVisibleOutlets(step: WorkflowStep, showImplicit: boolean): StepOutlet[] {
  return getStepOutlets(step).filter(o => o.kind !== 'implicit' || showImplicit)
}

export function getStepNodeHeight(step: WorkflowStep, showImplicit: boolean): number {
  const visible = getVisibleOutlets(step, showImplicit)
  const rows = Math.max(1, visible.length)
  return STEP_HEADER_HEIGHT + rows * STEP_ROW_HEIGHT + STEP_FOOTER_PADDING
}

export function getTopHandlePercent(index: number, total: number): number {
  if (total <= 1)
    return 50
  return 20 + (60 * index) / (total - 1)
}

export function getBottomHandlePercent(index: number, total: number): number {
  if (total <= 0)
    return 50
  return ((index + 1) / (total + 1)) * 100
}

export function edgeStrokeColor(target: string): string {
  if (target === 'success')
    return 'var(--success)'
  if (target === 'failure')
    return 'var(--destructive)'
  return 'var(--muted-foreground)'
}

export function buildGraphElements(
  steps: WorkflowStep[],
  options: {
    direction: GraphDirection
    showImplicit: boolean
    positions: PositionMap
    selectedIndex: number
    errorStepIndexes: Set<number>
    warningStepIndexes: Set<number>
  },
): { nodes: Node[], edges: Edge<WorkflowEdgeData>[] } {
  const { direction, showImplicit, positions, selectedIndex, errorStepIndexes, warningStepIndexes } = options
  const validNodeIds = new Set<string>(['success', 'failure'])
  const stepIndexById: Record<string, number> = {}
  steps.forEach((step, idx) => {
    if (step.id) {
      validNodeIds.add(step.id)
      stepIndexById[step.id] = idx
    }
  })

  const incomingCountMap: Record<string, number> = {}
  const incomingIndexMap: Record<string, number> = {}
  const edgeIdByStepHandle: Record<string, Record<string, string>> = {}
  const rawEdges: Array<{
    id: string
    source: string
    target: string
    sourceHandle: string
    outlet: StepOutlet
    sourceStepIndex: number
    sourceStep: WorkflowStep
  }> = []

  steps.forEach((step, stepIndex) => {
    if (!step.id)
      return
    const visible = getVisibleOutlets(step, showImplicit)
    edgeIdByStepHandle[step.id] = {}
    visible.forEach((outlet) => {
      if (!validNodeIds.has(outlet.target))
        return
      const edgeId = `${step.id}__${outlet.handleId}__${outlet.target}`
      edgeIdByStepHandle[step.id]![outlet.handleId] = edgeId
      incomingCountMap[outlet.target] = (incomingCountMap[outlet.target] || 0) + 1
      rawEdges.push({
        id: edgeId,
        source: step.id,
        target: outlet.target,
        sourceHandle: outlet.handleId,
        outlet,
        sourceStepIndex: stepIndex,
        sourceStep: step,
      })
    })
  })

  const fallbackPos = computeFallbackLayout(steps, { direction, showImplicit })

  const nodes: Node[] = steps.map((step, stepIndex) => {
    const visible = getVisibleOutlets(step, showImplicit)
    const height = getStepNodeHeight(step, showImplicit)
    const pos = positions[step.id] || fallbackPos[step.id] || { x: 0, y: stepIndex * 140 }
    const data: StepNodeData = {
      stepIndex,
      step,
      title: stepTitle(step),
      direction,
      outlets: visible,
      edgeIdByHandle: edgeIdByStepHandle[step.id] || {},
      stepIndexById,
      incomingCount: Math.max(1, incomingCountMap[step.id] || 0),
      hasError: errorStepIndexes.has(stepIndex),
      hasWarning: warningStepIndexes.has(stepIndex),
      isSelected: stepIndex === selectedIndex,
      width: STEP_NODE_WIDTH,
      height,
    }
    return {
      id: step.id,
      type: 'step',
      position: { x: pos.x, y: pos.y },
      data,
      width: STEP_NODE_WIDTH,
      height,
    }
  })

  for (const term of ['success', 'failure'] as const) {
    const pos = positions[term] || fallbackPos[term] || { x: term === 'success' ? -120 : 120, y: steps.length * 140 }
    const data: TerminalNodeData = {
      kind: term,
      label: term === 'success' ? '成功结束' : '失败结束',
      direction,
      incomingCount: Math.max(1, incomingCountMap[term] || 0),
      width: TERMINAL_WIDTH,
      height: TERMINAL_HEIGHT,
    }
    nodes.push({
      id: term,
      type: 'terminal',
      position: { x: pos.x, y: pos.y },
      data,
      width: TERMINAL_WIDTH,
      height: TERMINAL_HEIGHT,
    })
  }

  const edges: Edge<WorkflowEdgeData>[] = rawEdges.map((item) => {
    const inIdx = incomingIndexMap[item.target] || 0
    incomingIndexMap[item.target] = inIdx + 1
    const targetHandle = direction === 'TB' ? `in-${inIdx}` : 'in-0'
    const strokeColor = edgeStrokeColor(item.target)
    const targetKind = item.target === 'success' ? 'success' : item.target === 'failure' ? 'failure' : 'step'
    return {
      id: item.id,
      type: 'workflow',
      source: item.source,
      target: item.target,
      sourceHandle: item.sourceHandle,
      targetHandle,
      data: {
        sourceStepIndex: item.sourceStepIndex,
        sourceTitle: `第 ${item.sourceStepIndex + 1} 步 · ${stepTitle(item.sourceStep)}`,
        conditionText: item.outlet.fullCondition,
        targetLabel: targetLabel(item.target, steps),
        targetKind,
        dashed: item.outlet.kind === 'timeout' || item.outlet.kind === 'implicit',
        direction,
        strokeColor,
      },
    }
  })

  return { nodes, edges }
}

/**
 * 确定性分层布局（无 elkjs 依赖的兜底与单测辅助）。
 * 前向无环图按最长路径分层，使用重心法减少交叉。
 */
export function computeFallbackLayout(
  steps: WorkflowStep[],
  options: { direction: GraphDirection, showImplicit: boolean },
): PositionMap {
  const { direction, showImplicit } = options
  const isTB = direction === 'TB'
  const indexById = new Map<string, number>()
  steps.forEach((s, idx) => {
    if (s.id)
      indexById.set(s.id, idx)
  })

  const layerById: Record<string, number> = {}
  steps.forEach((s) => {
    if (s.id)
      layerById[s.id] = 0
  })
  steps.forEach((s, idx) => {
    if (!s.id)
      return
    getVisibleOutlets(s, showImplicit).forEach((o) => {
      if (!isTerminalTarget(o.target)) {
        const targetIdx = indexById.get(o.target)
        if (targetIdx !== undefined && targetIdx > idx)
          layerById[o.target] = Math.max(layerById[o.target] ?? 0, (layerById[s.id] ?? 0) + 1)
      }
    })
  })

  const maxStepLayer = steps.reduce((acc, s) => Math.max(acc, layerById[s.id] ?? 0), 0)
  layerById.success = maxStepLayer + 1
  layerById.failure = maxStepLayer + 1

  interface LayoutItem { id: string, width: number, height: number, bc: number }
  const layers: LayoutItem[][] = []
  const pushItem = (layer: number, id: string, width: number, height: number) => {
    if (!layers[layer])
      layers[layer] = []
    layers[layer]!.push({ id, width, height, bc: 0 })
  }

  steps.forEach((s) => {
    if (!s.id)
      return
    pushItem(layerById[s.id] ?? 0, s.id, STEP_NODE_WIDTH, getStepNodeHeight(s, showImplicit))
  })
  pushItem(maxStepLayer + 1, 'success', TERMINAL_WIDTH, TERMINAL_HEIGHT)
  pushItem(maxStepLayer + 1, 'failure', TERMINAL_WIDTH, TERMINAL_HEIGHT)

  const orderById: Record<string, number> = {}
  layers.forEach(layer => layer.forEach((item, i) => (orderById[item.id] = i)))

  for (let iter = 0; iter < 4; iter++) {
    layers.forEach((layer, li) => {
      if (li === 0)
        return
      layer.forEach((item) => {
        const parents = steps
          .filter(s => s.id && getVisibleOutlets(s, showImplicit).some(o => o.target === item.id && o.kind !== 'implicit'))
          .map(s => orderById[s.id] ?? 0)
        item.bc = parents.length
          ? parents.reduce((a, b) => a + b, 0) / parents.length
          : (orderById[item.id] ?? 0)
      })
      layer.sort((a, b) => a.bc - b.bc)
      layer.forEach((item, i) => (orderById[item.id] = i))
    })
  }

  const gapCross = isTB ? 64 : 56
  const gapAlong = isTB ? 76 : 96
  const positions: PositionMap = {}
  let along = 0

  layers.forEach((layer) => {
    if (!layer || !layer.length)
      return
    const span = layer.reduce((acc, item) => acc + (isTB ? item.width : item.height), 0) + gapCross * (layer.length - 1)
    let cross = -span / 2
    layer.forEach((item) => {
      positions[item.id] = isTB
        ? { x: Math.round(cross), y: Math.round(along) }
        : { x: Math.round(along), y: Math.round(cross) }
      cross += (isTB ? item.width : item.height) + gapCross
    })
    along += Math.max(...layer.map(item => (isTB ? item.height : item.width))) + gapAlong
  })

  return positions
}

/**
 * 使用 elkjs layered 算法计算分层布局（按需懒加载）。
 * TB 模式使用 DOWN + SOUTH/NORTH FIXED_ORDER 端口；LR 模式使用 RIGHT + EAST/WEST FIXED_ORDER 端口。
 * 不使用 ORTHOGONAL 绕行，配合底部/右侧平滑贝塞尔曲线与悬停高亮区分重叠路径。
 */
export async function computeElkLayout(
  steps: WorkflowStep[],
  options: { direction: GraphDirection, showImplicit: boolean },
): Promise<PositionMap> {
  const { direction, showImplicit } = options
  const isTB = direction === 'TB'

  try {
    const mod = await import('elkjs/lib/elk.bundled.js')
    const ELK = mod.default || mod
    const elk = new ELK()

    const validIds = new Set<string>(['success', 'failure'])
    steps.forEach((s) => {
      if (s.id)
        validIds.add(s.id)
    })

    const children: any[] = []
    const edges: any[] = []
    const incomingCount: Record<string, number> = {}
    const outgoingOutlets: Record<string, StepOutlet[]> = {}

    steps.forEach((s) => {
      if (!s.id)
        return
      const outlets = getVisibleOutlets(s, showImplicit).filter(o => validIds.has(o.target))
      outgoingOutlets[s.id] = outlets
      outlets.forEach((o) => {
        incomingCount[o.target] = (incomingCount[o.target] || 0) + 1
      })
    })

    steps.forEach((s) => {
      if (!s.id)
        return
      const h = getStepNodeHeight(s, showImplicit)
      const outs = outgoingOutlets[s.id] || []
      const ports: any[] = []
      const inTotal = Math.max(1, incomingCount[s.id] || 0)
      for (let i = 0; i < (isTB ? inTotal : 1); i++) {
        ports.push({
          id: `${s.id}:in-${i}`,
          properties: {
            'port.side': isTB ? 'NORTH' : 'WEST',
            'port.index': String(i),
          },
        })
      }
      outs.forEach((o, i) => {
        ports.push({
          id: `${s.id}:${o.handleId}`,
          properties: {
            'port.side': isTB ? 'SOUTH' : 'EAST',
            'port.index': String(i),
          },
        })
      })
      children.push({
        id: s.id,
        width: STEP_NODE_WIDTH,
        height: h,
        ports,
        properties: { 'elk.portConstraints': 'FIXED_ORDER' },
      })
    })

    for (const term of ['success', 'failure'] as const) {
      const inTotal = Math.max(1, incomingCount[term] || 0)
      const ports: any[] = []
      for (let i = 0; i < (isTB ? inTotal : 1); i++) {
        ports.push({
          id: `${term}:in-${i}`,
          properties: {
            'port.side': isTB ? 'NORTH' : 'WEST',
            'port.index': String(i),
          },
        })
      }
      children.push({
        id: term,
        width: TERMINAL_WIDTH,
        height: TERMINAL_HEIGHT,
        ports,
        properties: { 'elk.portConstraints': 'FIXED_ORDER' },
      })
    }

    const inCursor: Record<string, number> = {}
    steps.forEach((s) => {
      if (!s.id)
        return
      ;(outgoingOutlets[s.id] || []).forEach((o) => {
        const idx = inCursor[o.target] || 0
        inCursor[o.target] = idx + 1
        edges.push({
          id: `${s.id}-${o.handleId}-${o.target}`,
          sources: [`${s.id}:${o.handleId}`],
          targets: [`${o.target}:in-${isTB ? idx : 0}`],
        })
      })
    })

    const result = await elk.layout({
      id: 'root',
      layoutOptions: {
        'elk.algorithm': 'layered',
        'elk.direction': isTB ? 'DOWN' : 'RIGHT',
        'elk.spacing.nodeNode': isTB ? '56' : '48',
        'elk.layered.spacing.nodeNodeBetweenLayers': isTB ? '76' : '96',
        'elk.layered.crossingMinimization.strategy': 'LAYER_SWEEP',
        'elk.layered.nodePlacement.strategy': 'BRANDES_KOEPF',
        'elk.padding': '[top=16,left=16,bottom=16,right=16]',
      },
      children,
      edges,
    })

    const positions: PositionMap = {}
    for (const child of result.children || []) {
      if (child.id && typeof child.x === 'number' && typeof child.y === 'number' && Number.isFinite(child.x) && Number.isFinite(child.y)) {
        positions[child.id] = { x: Math.round(child.x), y: Math.round(child.y) }
      }
    }
    if (Object.keys(positions).length >= children.length) {
      // 确保没有入边的终点节点（如默认隐藏失败线时的 failure）仍排在最底层与另一终点并排，不漂浮到左上角
      const stepNodes = steps.filter(s => s.id && positions[s.id])
      if (stepNodes.length > 0) {
        for (const term of ['success', 'failure'] as const) {
          if ((incomingCount[term] || 0) > 0)
            continue
          const other = term === 'success' ? 'failure' : 'success'
          if (isTB) {
            const maxStepBottom = Math.max(
              ...stepNodes.map(s => positions[s.id]!.y + getStepNodeHeight(s, showImplicit)),
            )
            const targetY = (incomingCount[other] || 0) > 0 && positions[other]
              ? Math.max(positions[other]!.y, maxStepBottom + 76)
              : maxStepBottom + 76
            const baseX = positions[other]?.x ?? 0
            positions[term] = {
              x: term === 'failure' ? baseX + TERMINAL_WIDTH + 56 : Math.max(16, baseX - TERMINAL_WIDTH - 56),
              y: Math.round(targetY),
            }
          }
          else {
            const maxStepRight = Math.max(...stepNodes.map(s => positions[s.id]!.x + STEP_NODE_WIDTH))
            const targetX = (incomingCount[other] || 0) > 0 && positions[other]
              ? Math.max(positions[other]!.x, maxStepRight + 96)
              : maxStepRight + 96
            const baseY = positions[other]?.y ?? 0
            positions[term] = {
              x: Math.round(targetX),
              y: term === 'failure' ? baseY + TERMINAL_HEIGHT + 44 : Math.max(16, baseY - TERMINAL_HEIGHT - 44),
            }
          }
        }
      }
      return positions
    }
  }
  catch {
    // 降级到确定性分层布局
  }

  return computeFallbackLayout(steps, options)
}

export function loadSavedLayout(workflowId?: string): SavedWorkflowLayout | null {
  if (typeof window === 'undefined' || !window.localStorage)
    return null
  try {
    const raw = window.localStorage.getItem(layoutStorageKey(workflowId))
    if (!raw)
      return null
    const parsed = JSON.parse(raw) as Partial<SavedWorkflowLayout>
    const direction: GraphDirection = parsed.direction === 'LR' ? 'LR' : 'TB'
    const positions: PositionMap = {}
    if (parsed.positions && typeof parsed.positions === 'object') {
      for (const [id, pos] of Object.entries(parsed.positions)) {
        if (pos && typeof pos.x === 'number' && typeof pos.y === 'number' && Number.isFinite(pos.x) && Number.isFinite(pos.y))
          positions[id] = { x: pos.x, y: pos.y }
      }
    }
    return { direction, positions }
  }
  catch {
    return null
  }
}

export function saveLayout(workflowId: string | undefined, layout: SavedWorkflowLayout): void {
  if (typeof window === 'undefined' || !window.localStorage)
    return
  try {
    window.localStorage.setItem(layoutStorageKey(workflowId), JSON.stringify(layout))
  }
  catch {
    // ignore quota errors
  }
}

export function prunePositions(positions: PositionMap, validNodeIds: Iterable<string>): PositionMap {
  const valid = new Set(validNodeIds)
  const out: PositionMap = {}
  for (const [id, pos] of Object.entries(positions)) {
    if (valid.has(id) && Number.isFinite(pos.x) && Number.isFinite(pos.y))
      out[id] = { x: pos.x, y: pos.y }
  }
  return out
}

export function mergePositionsForNewNodes(existing: PositionMap, autoPositions: PositionMap): PositionMap {
  const merged: PositionMap = {}
  const occupied: Array<{ x: number, y: number, w: number, h: number }> = []
  const sizeOf = (id: string) => ({
    w: isTerminalTarget(id) ? TERMINAL_WIDTH : STEP_NODE_WIDTH,
    h: isTerminalTarget(id) ? TERMINAL_HEIGHT : 132,
  })
  const overlaps = (x: number, y: number, w: number, h: number) => {
    const pad = 20
    return occupied.some(o =>
      x < o.x + o.w + pad
      && x + w + pad > o.x
      && y < o.y + o.h + pad
      && y + h + pad > o.y,
    )
  }

  for (const [id, pos] of Object.entries(existing)) {
    if (id in autoPositions) {
      merged[id] = { ...pos }
      const { w, h } = sizeOf(id)
      occupied.push({ x: pos.x, y: pos.y, w, h })
    }
  }

  for (const [id, pos] of Object.entries(autoPositions)) {
    if (merged[id])
      continue
    const { w, h } = sizeOf(id)
    let x = pos.x
    let y = pos.y
    let guard = 0
    while (overlaps(x, y, w, h) && guard < 16) {
      x += w + 48
      guard++
    }
    merged[id] = { x, y }
    occupied.push({ x, y, w, h })
  }
  return merged
}
