import type { WorkflowCase, WorkflowDraftPayload, WorkflowStep } from '~/types/api'

export const TERMINAL_TARGETS = ['success', 'failure'] as const
export type TerminalTarget = typeof TERMINAL_TARGETS[number]
export type WorkflowStepType = WorkflowStep['type']

export const STEP_TYPE_LABELS: Record<WorkflowStepType, string> = {
  send: '发送消息',
  wait: '等待回复',
  click: '点击按钮',
}

export const STEP_TYPE_DESCRIPTIONS: Record<WorkflowStepType, string> = {
  send: '给机器人发一条消息或命令',
  wait: '等机器人回复，并按内容分支',
  click: '点击机器人消息下面的按钮',
}

export const STEP_TYPE_COLORS: Record<WorkflowStepType, string> = {
  send: '#2563eb',
  wait: '#d97706',
  click: '#7c3aed',
}

export interface StepOutlet {
  key: string
  handleId: string
  label: string
  fullCondition: string
  target: string
  kind: 'next' | 'case' | 'timeout' | 'implicit'
  caseIndex?: number
}

export function isTerminalTarget(target: string | null | undefined): target is TerminalTarget {
  return target === 'success' || target === 'failure'
}

function randomToken(length = 4): string {
  const chars = 'abcdefghijklmnopqrstuvwxyz0123456789'
  let out = ''
  for (let i = 0; i < length; i++)
    out += chars[Math.floor(Math.random() * chars.length)]
  return out
}

export function generateStepId(type: WorkflowStepType, existingIds: Iterable<string>): string {
  const used = new Set(existingIds)
  for (let attempt = 0; attempt < 50; attempt++) {
    const candidate = `${type}-${randomToken(4)}`
    if (!used.has(candidate))
      return candidate
  }
  let seq = used.size + 1
  while (used.has(`${type}-${seq}`))
    seq++
  return `${type}-${seq}`
}

export function generateCaseId(existingIds: Iterable<string>): string {
  const used = new Set(existingIds)
  for (let seq = 1; seq <= used.size + 100; seq++) {
    const candidate = `case-${seq}`
    if (!used.has(candidate))
      return candidate
  }
  return `case-${randomToken(6)}`
}

export function generateWorkflowId(name: string): string {
  const slug = name
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9\s_-]+/g, '')
    .replace(/[\s_]+/g, '-')
    .replace(/-+/g, '-')
    .replace(/^-+|-+$/g, '')
  if (slug && /^[a-z0-9]/.test(slug))
    return slug.slice(0, 64)
  return `workflow-${randomToken(6)}`
}

export function cloneSteps(steps: WorkflowStep[]): WorkflowStep[] {
  return steps.map(step => ({
    id: step.id,
    type: step.type,
    text: step.text ?? null,
    button_match: step.button_match ?? null,
    timeout: step.timeout ?? null,
    next: step.next ?? null,
    timeout_next: step.timeout_next ?? null,
    cases: step.cases ? step.cases.map(c => ({ ...c })) : [],
  }))
}

export function createStep(
  type: WorkflowStepType,
  nextTarget: string,
  existingIds: Iterable<string>,
): WorkflowStep {
  const id = generateStepId(type, existingIds)
  if (type === 'send') {
    return {
      id,
      type: 'send',
      text: '/start',
      button_match: null,
      timeout: 30,
      next: nextTarget || 'success',
      timeout_next: null,
      cases: [],
    }
  }
  if (type === 'click') {
    return {
      id,
      type: 'click',
      text: '确认',
      button_match: 'exact',
      timeout: 30,
      next: null,
      timeout_next: null,
      cases: [
        { id: 'case-1', match: 'contains', value: '成功', next: nextTarget || 'success' },
      ],
    }
  }
  return {
    id,
    type: 'wait',
    text: null,
    button_match: null,
    timeout: 30,
    next: null,
    timeout_next: null,
    cases: [
      { id: 'case-1', match: 'contains', value: '成功', next: nextTarget || 'success' },
    ],
  }
}

export function renameStepId(
  steps: WorkflowStep[],
  index: number,
  newId: string,
): WorkflowStep[] {
  const current = steps[index]
  if (!current)
    return steps
  const oldId = current.id
  return steps.map((step, i) => {
    const nextStep: WorkflowStep = {
      ...step,
      id: i === index ? newId : step.id,
      cases: step.cases ? step.cases.map(c => ({ ...c })) : [],
    }
    if (oldId && oldId !== newId) {
      if (nextStep.next === oldId)
        nextStep.next = newId
      if (nextStep.timeout_next === oldId)
        nextStep.timeout_next = newId
      if (nextStep.cases) {
        for (const c of nextStep.cases) {
          if (c.next === oldId)
            c.next = newId
        }
      }
    }
    return nextStep
  })
}

export function insertStepAt(
  steps: WorkflowStep[],
  index: number,
  type: WorkflowStepType,
): { steps: WorkflowStep[], insertedIndex: number, insertedStep: WorkflowStep } {
  const clamped = Math.max(0, Math.min(index, steps.length))
  const cloned = cloneSteps(steps)
  const prev = clamped > 0 ? cloned[clamped - 1] : undefined
  const after = clamped < cloned.length ? cloned[clamped] : undefined
  const nextTarget = after ? after.id : 'success'
  const insertedStep = createStep(type, nextTarget, cloned.map(s => s.id))

  // 插入到中间时：上一步若原本直接跳向下一步，自动改为先经过新步骤
  if (prev && after) {
    if (prev.next === after.id)
      prev.next = insertedStep.id
    if (prev.timeout_next === after.id)
      prev.timeout_next = insertedStep.id
    if (prev.cases) {
      for (const c of prev.cases) {
        if (c.next === after.id)
          c.next = insertedStep.id
      }
    }
  }

  cloned.splice(clamped, 0, insertedStep)
  return { steps: cloned, insertedIndex: clamped, insertedStep }
}

export function countIncomingRefs(steps: WorkflowStep[], stepId: string): number {
  if (!stepId)
    return 0
  let count = 0
  for (const step of steps) {
    if (step.id === stepId)
      continue
    if (step.next === stepId)
      count++
    if (step.timeout_next === stepId)
      count++
    for (const c of step.cases || []) {
      if (c.next === stepId)
        count++
    }
  }
  return count
}

export function getRemoveFallbackTarget(step: WorkflowStep): string {
  const candidate = step.next || step.cases?.[0]?.next || 'failure'
  return candidate === step.id ? 'failure' : candidate
}

export function removeStepAt(
  steps: WorkflowStep[],
  index: number,
): { steps: WorkflowStep[], fallbackTarget: string, rewrittenRefs: number } {
  if (steps.length <= 1 || index < 0 || index >= steps.length)
    return { steps: cloneSteps(steps), fallbackTarget: 'failure', rewrittenRefs: 0 }

  const cloned = cloneSteps(steps)
  const targetStep = cloned[index]!
  const removedId = targetStep.id
  const fallbackTarget = getRemoveFallbackTarget(targetStep)
  cloned.splice(index, 1)

  let rewrittenRefs = 0
  if (removedId) {
    for (const step of cloned) {
      if (step.next === removedId) {
        step.next = fallbackTarget
        rewrittenRefs++
      }
      if (step.timeout_next === removedId) {
        step.timeout_next = fallbackTarget === 'failure' ? null : fallbackTarget
        rewrittenRefs++
      }
      if (step.cases) {
        for (const c of step.cases) {
          if (c.next === removedId) {
            c.next = fallbackTarget
            rewrittenRefs++
          }
        }
      }
    }
  }

  return { steps: cloned, fallbackTarget, rewrittenRefs }
}

export function moveStep(steps: WorkflowStep[], fromIndex: number, delta: number): WorkflowStep[] {
  const toIndex = fromIndex + delta
  if (fromIndex < 0 || fromIndex >= steps.length || toIndex < 0 || toIndex >= steps.length || delta === 0)
    return cloneSteps(steps)
  const cloned = cloneSteps(steps)
  const [item] = cloned.splice(fromIndex, 1)
  cloned.splice(toIndex, 0, item!)
  return cloned
}

export function changeStepType(step: WorkflowStep, newType: WorkflowStepType): WorkflowStep {
  const next: WorkflowStep = {
    ...step,
    type: newType,
    cases: step.cases ? step.cases.map(c => ({ ...c })) : [],
  }
  if (newType === 'send') {
    next.cases = []
    next.timeout_next = null
    next.button_match = null
    if (!next.next)
      next.next = 'success'
    if (!next.text)
      next.text = '/start'
  }
  else {
    next.next = null
    if (!next.cases || !next.cases.length)
      next.cases = [{ id: 'case-1', match: 'contains', value: '成功', next: 'success' }]
    if (newType === 'click') {
      next.timeout_next = null
      next.button_match = next.button_match || 'exact'
      if (!next.text)
        next.text = '确认'
    }
    else {
      next.text = null
      next.button_match = null
    }
  }
  return next
}

export function stepTitle(step: WorkflowStep): string {
  if (step.type === 'send')
    return `发送「${step.text?.trim() || '…'}」`
  if (step.type === 'click')
    return `点击「${step.text?.trim() || '…'}」按钮`
  return '等待机器人回复'
}

export function targetLabel(target: string | null | undefined, steps: WorkflowStep[]): string {
  if (!target)
    return '结束：失败（默认）'
  if (target === 'success')
    return '结束：成功'
  if (target === 'failure')
    return '结束：失败'
  const idx = steps.findIndex(s => s.id === target)
  if (idx < 0)
    return '（已删除的步骤）'
  return `第 ${idx + 1} 步 · ${stepTitle(steps[idx]!)}`
}

export function getStepOutlets(step: WorkflowStep): StepOutlet[] {
  const outlets: StepOutlet[] = []
  if (step.type === 'send') {
    outlets.push({
      key: 'next',
      handleId: 'out-0',
      label: '然后',
      fullCondition: '发送完成后',
      target: step.next || 'success',
      kind: 'next',
    })
    return outlets
  }

  let handleIdx = 0
  ;(step.cases || []).forEach((c: WorkflowCase, ci: number) => {
    const val = c.value || '…'
    const prefix = c.match === 'exact' ? '是' : '含'
    outlets.push({
      key: `case-${ci}`,
      handleId: `out-${handleIdx++}`,
      label: `${prefix}“${val}”`,
      fullCondition: `如果回复${c.match === 'exact' ? '完全是' : '包含'}“${val}”`,
      target: c.next || 'failure',
      kind: 'case',
      caseIndex: ci,
    })
  })

  outlets.push({
    key: 'unmatched',
    handleId: `out-${handleIdx++}`,
    label: '其他回复',
    fullCondition: '默认（收到回复但未匹配任何情况）',
    target: 'failure',
    kind: 'implicit',
  })

  if (step.type === 'wait') {
    const hasCustomTimeout = Boolean(step.timeout_next)
    outlets.push({
      key: 'timeout',
      handleId: `out-${handleIdx++}`,
      label: '没回复',
      fullCondition: hasCustomTimeout ? '一直没回复（超时后跳转）' : '一直没回复（默认失败）',
      target: step.timeout_next || 'failure',
      kind: hasCustomTimeout ? 'timeout' : 'implicit',
    })
  }

  return outlets
}

export function buildWorkflowPayload(draft: WorkflowDraftPayload): WorkflowDraftPayload {
  return {
    id: draft.id.trim(),
    name: draft.name.trim() || draft.id.trim(),
    description: draft.description.trim(),
    account_id: draft.account_id.trim(),
    target: draft.target.trim(),
    enabled: draft.enabled,
    times: [...draft.times],
    steps: draft.steps.map((s) => {
      const cleaned: WorkflowStep = { id: s.id.trim(), type: s.type }
      if (s.timeout !== undefined && s.timeout !== null && Number(s.timeout) > 0)
        cleaned.timeout = Number(s.timeout)
      if (s.type === 'send') {
        cleaned.text = s.text ?? ''
        cleaned.next = s.next ?? 'success'
      }
      else if (s.type === 'click') {
        cleaned.text = s.text ?? ''
        cleaned.button_match = s.button_match || 'exact'
        cleaned.cases = ensureUniqueCases(s.cases || [])
      }
      else {
        cleaned.timeout_next = s.timeout_next || null
        cleaned.cases = ensureUniqueCases(s.cases || [])
      }
      return cleaned
    }),
  }
}

function ensureUniqueCases(cases: WorkflowCase[]): WorkflowCase[] {
  const used = new Set<string>()
  return cases.map((c) => {
    let id = (c.id || '').trim()
    if (!id || used.has(id))
      id = generateCaseId(used)
    used.add(id)
    return {
      id,
      match: c.match,
      value: c.value,
      next: c.next,
    }
  })
}
