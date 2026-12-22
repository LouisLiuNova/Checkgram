import type { StepNodeData, WorkflowEdgeData } from '~/composables/useWorkflowGraph'
import { Position } from '@vue-flow/core'
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { WORKFLOW_GRAPH_CONTEXT_KEY } from '~/components/workflows/graph/graphContext'
import StepNode from '~/components/workflows/graph/StepNode.vue'
import WorkflowEdge from '~/components/workflows/graph/WorkflowEdge.vue'
import { buildGraphElements } from '~/composables/useWorkflowGraph'
import { cloneTemplateSteps } from '~/utils/workflow/templates'

vi.mock('@vue-flow/core', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@vue-flow/core')>()
  return {
    ...actual,
    useVueFlow: () => ({ updateNodeInternals: vi.fn() }),
    Handle: {
      name: 'Handle',
      props: ['id', 'type', 'position'],
      template: '<div class="mock-handle" :data-handle-id="id" />',
    },
  }
})

function createContext(overrides?: { hoveredEdgeId?: string | null }) {
  const hoveredEdgeId = ref<string | null>(overrides?.hoveredEdgeId ?? null)
  const selectedStepId = ref<string | null>(null)
  const relatedNodeIds = ref(new Set<string>())
  const isDragging = ref(false)
  const onHoverEdge = vi.fn((edgeId: string) => {
    hoveredEdgeId.value = edgeId
  })
  const onLeaveEdge = vi.fn(() => {
    hoveredEdgeId.value = null
  })
  return {
    hoveredEdgeId,
    selectedStepId,
    relatedNodeIds,
    isDragging,
    onHoverEdge,
    onMoveHover: vi.fn(),
    onLeaveEdge,
    onSelectStep: vi.fn(),
  }
}

describe('graph bidirectional hover highlight', () => {
  it('highlights edge on pointerenter and clears on pointerleave', async () => {
    const ctx = createContext()
    const edgeData: WorkflowEdgeData = {
      sourceStepIndex: 1,
      sourceTitle: '第 2 步 · 等待机器人回复',
      conditionText: '如果回复包含“签到页面”',
      targetLabel: '第 3 步 · 点击「立即签到」按钮',
      targetKind: 'step',
      dashed: false,
      direction: 'TB',
      strokeColor: 'var(--muted-foreground)',
    }

    const wrapper = mount({
      components: { WorkflowEdge },
      template: '<svg><WorkflowEdge v-bind="edgeProps" /></svg>',
      data() {
        return {
          edgeProps: {
            id: 'e-1',
            type: 'workflow',
            source: 'checkin-page',
            target: 'confirm-checkin',
            sourceNode: {} as any,
            targetNode: {} as any,
            sourceX: 100,
            sourceY: 100,
            targetX: 100,
            targetY: 240,
            sourcePosition: Position.Bottom,
            targetPosition: Position.Top,
            markerStart: '',
            markerEnd: '',
            events: {},
            data: edgeData,
          },
        }
      },
    }, {
      global: {
        provide: {
          [WORKFLOW_GRAPH_CONTEXT_KEY as symbol]: ctx,
        },
      },
    })

    const hitPath = wrapper.find('.workflow-edge-hit')
    await hitPath.trigger('pointerenter', { clientX: 120, clientY: 160 })
    expect(ctx.onHoverEdge).toHaveBeenCalledWith('e-1', expect.anything())
    expect(wrapper.find('.workflow-edge').classes()).toContain('hot')
    expect(wrapper.find('.workflow-edge-vis').attributes('stroke-width')).toBe('3.4')

    await hitPath.trigger('pointerleave')
    expect(ctx.onLeaveEdge).toHaveBeenCalled()
    expect(wrapper.find('.workflow-edge').classes()).not.toContain('hot')
  })

  it('triggers edge hover when hovering a branch row inside StepNode', async () => {
    const ctx = createContext()
    const elements = buildGraphElements(cloneTemplateSteps('quiz'), {
      direction: 'TB',
      showImplicit: false,
      positions: {},
      selectedIndex: -1,
      errorStepIndexes: new Set(),
      warningStepIndexes: new Set(),
    })
    const node = elements.nodes.find(n => n.id === 'checkin-page')!
    const data = node.data as StepNodeData
    const firstEdgeId = data.edgeIdByHandle['out-0']!

    const wrapper = mount(StepNode, {
      props: {
        id: node.id,
        data,
      },
      global: {
        provide: {
          [WORKFLOW_GRAPH_CONTEXT_KEY as symbol]: ctx,
        },
      },
    })

    const rows = wrapper.findAll('.branch-row')
    expect(rows).toHaveLength(3)
    await rows[0]!.trigger('pointerenter', { clientX: 50, clientY: 50 })
    expect(ctx.onHoverEdge).toHaveBeenCalledWith(firstEdgeId, expect.anything())
    expect(rows[0]!.classes()).toContain('bg-primary/15')

    await rows[0]!.trigger('pointerleave')
    expect(ctx.onLeaveEdge).toHaveBeenCalled()
    expect(rows[0]!.classes()).not.toContain('bg-primary/15')
  })
})
