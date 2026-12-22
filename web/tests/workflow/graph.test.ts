import type { WorkflowStep } from '~/types/api'
import { beforeEach, describe, expect, it } from 'vitest'
import {
  buildGraphElements,
  computeFallbackLayout,
  getBottomHandlePercent,
  getTopHandlePercent,
  loadSavedLayout,
  mergePositionsForNewNodes,
  prunePositions,
  saveLayout,
} from '~/composables/useWorkflowGraph'
import { cloneTemplateSteps } from '~/utils/workflow/templates'

function quizSteps(): WorkflowStep[] {
  return cloneTemplateSteps('quiz')
}

describe('useWorkflowGraph', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('builds unique terminal nodes and matches outlets with edges', () => {
    const steps = quizSteps()
    const hidden = buildGraphElements(steps, {
      direction: 'TB',
      showImplicit: false,
      positions: {},
      selectedIndex: 0,
      errorStepIndexes: new Set(),
      warningStepIndexes: new Set(),
    })

    const terminalNodes = hidden.nodes.filter(n => n.type === 'terminal')
    expect(terminalNodes.map(n => n.id).sort()).toEqual(['failure', 'success'])
    expect(hidden.nodes).toHaveLength(steps.length + 2)
    // quiz 在隐藏默认失败线时：1(send)+3(wait)+3(click)+3(wait:2 case+1 timeout)+1(click) = 11
    expect(hidden.edges).toHaveLength(11)

    const shown = buildGraphElements(steps, {
      direction: 'TB',
      showImplicit: true,
      positions: {},
      selectedIndex: 0,
      errorStepIndexes: new Set(),
      warningStepIndexes: new Set(),
    })
    // 显示默认失败线增加 4 条 unmatched + 1 条 checkin-page 的默认超时失败 = 16
    expect(shown.edges).toHaveLength(16)
  })

  it('computes TB bottom handle spacing (single centered, multiple evenly distributed) and top incoming handle spacing', () => {
    expect(getBottomHandlePercent(0, 1)).toBeCloseTo(50)
    expect(getBottomHandlePercent(0, 3)).toBeCloseTo(25)
    expect(getBottomHandlePercent(1, 3)).toBeCloseTo(50)
    expect(getBottomHandlePercent(2, 3)).toBeCloseTo(75)

    expect(getTopHandlePercent(0, 1)).toBeCloseTo(50)
    expect(getTopHandlePercent(0, 3)).toBeCloseTo(20)
    expect(getTopHandlePercent(1, 3)).toBeCloseTo(50)
    expect(getTopHandlePercent(2, 3)).toBeCloseTo(80)

    const tb = buildGraphElements(quizSteps(), {
      direction: 'TB',
      showImplicit: false,
      positions: {},
      selectedIndex: -1,
      errorStepIndexes: new Set(),
      warningStepIndexes: new Set(),
    })
    const successIncoming = tb.edges.filter(e => e.target === 'success')
    expect(successIncoming.length).toBe(4)
    expect(new Set(successIncoming.map(e => e.targetHandle)).size).toBe(4)
  })

  it('maps LR mode incoming handles to in-0 and preserves right-side outlet handle IDs', () => {
    const lr = buildGraphElements(quizSteps(), {
      direction: 'LR',
      showImplicit: false,
      positions: {},
      selectedIndex: -1,
      errorStepIndexes: new Set(),
      warningStepIndexes: new Set(),
    })
    expect(lr.edges.every(e => e.targetHandle === 'in-0')).toBe(true)
    const stepNode = lr.nodes.find(n => n.id === 'checkin-page')!
    expect(stepNode.data.outlets.map((o: any) => o.handleId)).toEqual(['out-0', 'out-1', 'out-2'])
  })

  it('produces finite layout coordinates for TB and LR fallback layout', () => {
    for (const direction of ['TB', 'LR'] as const) {
      const pos = computeFallbackLayout(quizSteps(), { direction, showImplicit: false })
      for (const [id, coord] of Object.entries(pos)) {
        expect(Number.isFinite(coord.x), `${direction} ${id} x`).toBe(true)
        expect(Number.isFinite(coord.y), `${direction} ${id} y`).toBe(true)
      }
      expect(pos.success).toBeDefined()
      expect(pos.failure).toBeDefined()
    }
  })

  it('persists, loads, prunes deleted nodes, and merges new nodes without moving existing ones', () => {
    const saved = {
      direction: 'LR' as const,
      positions: {
        'a': { x: 100, y: 200 },
        'deleted-step': { x: 500, y: 600 },
      },
    }
    saveLayout('wf-demo', saved)
    expect(loadSavedLayout('wf-demo')).toEqual(saved)

    const pruned = prunePositions(saved.positions, ['a', 'success', 'failure'])
    expect(pruned).toEqual({ a: { x: 100, y: 200 } })

    const merged = mergePositionsForNewNodes(pruned, {
      a: { x: 0, y: 0 },
      b: { x: 400, y: 80 },
      success: { x: 760, y: 80 },
    })
    expect(merged.a).toEqual({ x: 100, y: 200 })
    expect(merged.b).toEqual({ x: 400, y: 80 })
    expect(merged.success).toEqual({ x: 760, y: 80 })
  })

  it('shifts new node positions to avoid overlapping existing manually placed nodes', () => {
    const existing = {
      'old-a': { x: 100, y: 100 },
    }
    const auto = {
      'old-a': { x: 100, y: 100 },
      'new-b': { x: 100, y: 100 },
    }
    const merged = mergePositionsForNewNodes(existing, auto)
    expect(merged['old-a']).toEqual({ x: 100, y: 100 })
    expect(merged['new-b']!.x).not.toBe(100)
  })
})
