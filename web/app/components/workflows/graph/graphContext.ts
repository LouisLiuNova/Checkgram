import type { InjectionKey, Ref } from 'vue'

export interface WorkflowGraphContext {
  hoveredEdgeId: Ref<string | null>
  selectedStepId: Ref<string | null>
  relatedNodeIds: Ref<Set<string>>
  isDragging: Ref<boolean>
  onHoverEdge: (edgeId: string, event: PointerEvent | MouseEvent) => void
  onMoveHover: (event: PointerEvent | MouseEvent) => void
  onLeaveEdge: () => void
  onSelectStep: (stepIndex: number) => void
}

export const WORKFLOW_GRAPH_CONTEXT_KEY: InjectionKey<WorkflowGraphContext> = Symbol('workflow-graph-context')
