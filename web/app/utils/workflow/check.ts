import type { WorkflowDraftPayload, WorkflowStep } from '~/types/api'
import { cloneSteps, isTerminalTarget, targetLabel } from './model'

export const TIME_RE = /^(?:[01]\d|2[0-3]):[0-5]\d$/
export const ACCOUNT_ID_RE = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/
const VALID_STEP_TYPES = new Set(['send', 'wait', 'click'])
const VALID_MATCH_TYPES = new Set(['exact', 'contains'])

export interface WorkflowIssue {
  id: string
  level: 'error' | 'warning'
  stepIndex: number | null
  field?: string
  caseIndex?: number
  path: string
  message: string
  fixAction?: 'back-jump'
  fixLabel?: string
}

export function checkWorkflowDraft(draft: WorkflowDraftPayload): WorkflowIssue[] {
  const issues: WorkflowIssue[] = []
  let seq = 0
  const push = (issue: Omit<WorkflowIssue, 'id'>) => {
    issues.push({ id: `issue-${seq++}`, ...issue })
  }

  // 基础字段
  if (!draft.id.trim())
    push({ level: 'error', stepIndex: null, field: 'id', path: 'id', message: '工作流标识不能为空' })

  const accountId = draft.account_id.trim()
  if (!accountId)
    push({ level: 'error', stepIndex: null, field: 'account_id', path: 'account', message: '请先选择执行账号' })
  else if (!ACCOUNT_ID_RE.test(accountId))
    push({ level: 'error', stepIndex: null, field: 'account_id', path: 'account', message: '账号标识只能包含字母、数字、点、下划线和连字符，且须以字母或数字开头' })

  if (!draft.target.trim())
    push({ level: 'error', stepIndex: null, field: 'target', path: 'target', message: '请填写目标机器人用户名' })

  if (!draft.times.length) {
    push({ level: 'error', stepIndex: null, field: 'times', path: 'times', message: '请至少添加一个每日执行时间' })
  }
  else {
    draft.times.forEach((t, ti) => {
      if (typeof t !== 'string' || !TIME_RE.test(t.trim())) {
        push({
          level: 'error',
          stepIndex: null,
          field: 'times',
          path: `times[${ti}]`,
          message: `执行时间「${t || '空'}」格式应为 08:00 这样的 24 小时制`,
        })
      }
    })
  }

  // 步骤
  const steps = draft.steps || []
  if (!steps.length) {
    push({ level: 'error', stepIndex: null, field: 'steps', path: 'steps', message: '请至少保留一个步骤' })
    return issues
  }

  const seenStepIds = new Map<string, number>()
  const stepIndexById = new Map<string, number>()
  steps.forEach((step, idx) => {
    const id = (step.id || '').trim()
    if (!id) {
      push({ level: 'error', stepIndex: idx, field: 'id', path: `steps[${idx}].id`, message: '步骤标识不能为空' })
    }
    else if (seenStepIds.has(id)) {
      push({
        level: 'error',
        stepIndex: idx,
        field: 'id',
        path: `steps[${idx}].id`,
        message: `步骤标识「${id}」与第 ${seenStepIds.get(id)! + 1} 步重复`,
      })
    }
    else {
      seenStepIds.set(id, idx)
      stepIndexById.set(id, idx)
    }
  })

  steps.forEach((step, idx) => {
    const stepPath = `steps[${idx}]`
    if (!VALID_STEP_TYPES.has(step.type)) {
      push({ level: 'error', stepIndex: idx, field: 'type', path: `${stepPath}.type`, message: '步骤类型必须是发送消息、等待回复或点击按钮' })
      return
    }

    if (step.timeout !== undefined && step.timeout !== null) {
      if (!Number.isInteger(Number(step.timeout)) || Number(step.timeout) < 1) {
        push({ level: 'error', stepIndex: idx, field: 'timeout', path: `${stepPath}.timeout`, message: '超时时间必须是大于等于 1 的整数（秒）' })
      }
    }

    if (step.type === 'send') {
      if (!step.text || !step.text.trim())
        push({ level: 'error', stepIndex: idx, field: 'text', path: `${stepPath}.text`, message: '还没填要发送的内容' })
      if (step.button_match)
        push({ level: 'error', stepIndex: idx, field: 'button_match', path: `${stepPath}.button_match`, message: '发送消息步骤不支持按钮匹配方式' })
      if (step.timeout_next)
        push({ level: 'error', stepIndex: idx, field: 'timeout_next', path: `${stepPath}.timeout_next`, message: '发送消息步骤不支持超时后跳转' })
      if (step.cases && step.cases.length > 0)
        push({ level: 'error', stepIndex: idx, field: 'cases', path: `${stepPath}.cases`, message: '发送消息步骤不能设置回复判断规则' })

      const nextTarget = (step.next || '').trim()
      if (!nextTarget) {
        push({ level: 'error', stepIndex: idx, field: 'next', path: `${stepPath}.next`, message: '还没设置发完以后去哪一步' })
      }
      else {
        checkJumpTarget(nextTarget, idx, '发完以后', `${stepPath}.next`, 'next', undefined, steps, stepIndexById, push)
      }
      return
    }

    // click / wait
    if (step.type === 'click') {
      if (!step.text || !step.text.trim())
        push({ level: 'error', stepIndex: idx, field: 'text', path: `${stepPath}.text`, message: '还没填按钮上的文字' })
      if (step.button_match && !VALID_MATCH_TYPES.has(step.button_match))
        push({ level: 'error', stepIndex: idx, field: 'button_match', path: `${stepPath}.button_match`, message: '按钮匹配方式只能是“完全是”或“包含”' })
      if (step.timeout_next)
        push({ level: 'error', stepIndex: idx, field: 'timeout_next', path: `${stepPath}.timeout_next`, message: '点击按钮步骤不支持超时后跳转' })
    }

    if (step.type === 'wait' && step.button_match)
      push({ level: 'error', stepIndex: idx, field: 'button_match', path: `${stepPath}.button_match`, message: '等待回复步骤不支持按钮匹配方式' })

    const hasTimeoutNext = step.type === 'wait' && Boolean(step.timeout_next && step.timeout_next.trim())
    if (hasTimeoutNext) {
      checkJumpTarget(
        step.timeout_next!.trim(),
        idx,
        '一直没回复时',
        `${stepPath}.timeout_next`,
        'timeout_next',
        undefined,
        steps,
        stepIndexById,
        push,
      )
    }

    const cases = step.cases || []
    if (!cases.length) {
      push({ level: 'error', stepIndex: idx, field: 'cases', path: `${stepPath}.cases`, message: '请至少添加一种回复判断情况' })
    }
    else {
      const seenCaseIds = new Set<string>()
      cases.forEach((c, ci) => {
        const casePath = `${stepPath}.cases[${ci}]`
        const cid = (c.id || '').trim()
        if (!cid)
          push({ level: 'error', stepIndex: idx, field: 'cases', caseIndex: ci, path: `${casePath}.id`, message: `第 ${ci + 1} 条判断缺少标识` })
        else if (seenCaseIds.has(cid))
          push({ level: 'error', stepIndex: idx, field: 'cases', caseIndex: ci, path: `${casePath}.id`, message: `第 ${ci + 1} 条判断的标识「${cid}」重复` })
        else
          seenCaseIds.add(cid)

        if (!VALID_MATCH_TYPES.has(c.match))
          push({ level: 'error', stepIndex: idx, field: 'match', caseIndex: ci, path: `${casePath}.match`, message: `第 ${ci + 1} 条判断的匹配方式只能是“完全是”或“包含”` })

        if (!c.value || !c.value.trim())
          push({ level: 'error', stepIndex: idx, field: 'value', caseIndex: ci, path: `${casePath}.value`, message: `第 ${ci + 1} 条判断还没填关键词` })

        const cNext = (c.next || '').trim()
        if (!cNext)
          push({ level: 'error', stepIndex: idx, field: 'next', caseIndex: ci, path: `${casePath}.next`, message: `第 ${ci + 1} 条判断还没选跳转目标` })
        else
          checkJumpTarget(cNext, idx, `“${c.value || '…'}”这条判断`, `${casePath}.next`, 'next', ci, steps, stepIndexById, push)
      })
    }

    if (step.next && step.next.trim()) {
      checkJumpTarget(step.next.trim(), idx, '默认下一步', `${stepPath}.next`, 'next', undefined, steps, stepIndexById, push)
    }
  })

  // 环路检测（与后端一致，正常仅在往前跳修复前才可能出现）
  detectCycles(steps, stepIndexById, push)

  // 不可达警告（不阻止保存）
  const reachable = computeReachableStepIds(steps)
  steps.forEach((step, idx) => {
    const id = (step.id || '').trim()
    if (idx > 0 && id && !reachable.has(id)) {
      push({
        level: 'warning',
        stepIndex: idx,
        path: `steps[${idx}]`,
        message: '没有任何步骤会走到这一步，它不会被执行',
      })
    }
  })

  return issues
}

function checkJumpTarget(
  target: string,
  stepIndex: number,
  what: string,
  path: string,
  field: string,
  caseIndex: number | undefined,
  steps: WorkflowStep[],
  stepIndexById: Map<string, number>,
  push: (issue: Omit<WorkflowIssue, 'id'>) => void,
) {
  if (isTerminalTarget(target))
    return
  const targetIdx = stepIndexById.get(target)
  if (targetIdx === undefined) {
    push({
      level: 'error',
      stepIndex,
      field,
      caseIndex,
      path,
      message: `${what}指向了不存在的步骤「${target}」`,
      fixAction: 'back-jump',
      fixLabel: '自动修复',
    })
    return
  }
  if (targetIdx <= stepIndex) {
    push({
      level: 'error',
      stepIndex,
      field,
      caseIndex,
      path,
      message: `${what}跳到了${targetIdx === stepIndex ? '自己' : `前面的「${targetLabel(target, steps)}」`}。流程只能往后走，不能回头`,
      fixAction: 'back-jump',
      fixLabel: '自动修复',
    })
  }
}

function detectCycles(
  steps: WorkflowStep[],
  stepIndexById: Map<string, number>,
  push: (issue: Omit<WorkflowIssue, 'id'>) => void,
) {
  const graph = new Map<string, string[]>()
  for (const step of steps) {
    const id = (step.id || '').trim()
    if (!id)
      continue
    const targets = [step.next, step.timeout_next, ...(step.cases || []).map(c => c.next)]
      .filter((t): t is string => Boolean(t && stepIndexById.has(t)))
    graph.set(id, targets)
  }

  const visiting = new Set<string>()
  const visited = new Set<string>()
  const reported = new Set<string>()

  const visit = (id: string) => {
    if (visiting.has(id)) {
      if (!reported.has(id)) {
        reported.add(id)
        const idx = stepIndexById.get(id) ?? null
        push({
          level: 'error',
          stepIndex: idx,
          path: 'steps',
          message: `流程中出现了循环（涉及「${id}」）`,
        })
      }
      return
    }
    if (visited.has(id))
      return
    visiting.add(id)
    for (const nextId of graph.get(id) || [])
      visit(nextId)
    visiting.delete(id)
    visited.add(id)
  }

  for (const id of graph.keys())
    visit(id)
}

export function computeReachableStepIds(steps: WorkflowStep[]): Set<string> {
  const reachable = new Set<string>()
  if (!steps.length)
    return reachable
  const byId = new Map<string, WorkflowStep>()
  for (const step of steps) {
    const id = (step.id || '').trim()
    if (id && !byId.has(id))
      byId.set(id, step)
  }
  const firstId = (steps[0]!.id || '').trim()
  if (!firstId)
    return reachable
  const queue = [firstId]
  reachable.add(firstId)
  while (queue.length) {
    const cur = queue.shift()!
    const step = byId.get(cur)
    if (!step)
      continue
    const targets: (string | null | undefined)[] = step.type === 'send'
      ? [step.next]
      : [step.timeout_next, ...(step.cases || []).map(c => c.next)]
    for (const t of targets) {
      const target = (t || '').trim()
      if (!target || isTerminalTarget(target) || reachable.has(target))
        continue
      if (byId.has(target)) {
        reachable.add(target)
        queue.push(target)
      }
    }
  }
  return reachable
}

export function autoFixStepBackJumps(steps: WorkflowStep[], stepIndex: number): WorkflowStep[] {
  const cloned = cloneSteps(steps)
  const step = cloned[stepIndex]
  if (!step)
    return cloned

  const isBadTarget = (target: string | null | undefined): boolean => {
    const t = (target || '').trim()
    if (!t || isTerminalTarget(t))
      return false
    const idx = cloned.findIndex(s => s.id === t)
    return idx < 0 || idx <= stepIndex
  }

  if (isBadTarget(step.next))
    step.next = 'failure'
  if (isBadTarget(step.timeout_next))
    step.timeout_next = null
  if (step.cases) {
    for (const c of step.cases) {
      if (isBadTarget(c.next))
        c.next = 'failure'
    }
  }
  return cloned
}

type BackendMessageMatcher = [RegExp, (match: RegExpMatchArray, path: string) => string]

const BACKEND_MESSAGE_MATCHERS: BackendMessageMatcher[] = [
  [/^must point only to a later step$/i, () => '只能跳到后面的步骤，不能回头'],
  [/^unknown step '(.+)'$/i, m => `跳转目标「${m[1]}」不存在`],
  [/^is required for send steps$/i, () => '还没填要发送的内容'],
  [/^is required for click steps$/i, () => '还没填按钮上的文字'],
  [/^is only supported for click steps$/i, () => '该选项仅适用于“点击按钮”步骤'],
  [/^is only supported for wait steps$/i, () => '该选项仅适用于“等待回复”步骤'],
  [/^must contain at least one case for (\w+) steps$/i, () => '至少需要一种回复判断情况'],
  [/^send steps cannot define cases$/i, () => '发送消息步骤不能设置回复判断规则'],
  [/^must contain at least one step$/i, () => '至少需要保留一个步骤'],
  [/^must contain at least one time$/i, () => '请至少添加一个执行时间'],
  [/^must have an exit through next, a case, success, or failure$/i, () => '这一步缺少去向（请设置下一步或回复判断）'],
  [/^duplicate id '(.+)' at index (\d+)$/i, m => `标识「${m[1]}」重复（第 ${Number(m[2]) + 1} 项）`],
  [/^contains a cycle at '(.+)'$/i, m => `流程中出现了循环（涉及「${m[1]}」）`],
  [/^must use strict HH:MM format$/i, () => '时间格式应为 08:00 这样的 24 小时制'],
  [/^must be a safe account ID/i, () => '账号标识只能包含字母、数字、点、下划线和连字符，且须以字母或数字开头'],
  [/^must be a valid IANA timezone$/i, () => '时区不是有效的 IANA 时区名称'],
  [/^must be exact or contains$/i, () => '匹配方式只能是“完全是”或“包含”'],
  [/^must be one of (.+)$/i, (m, path) => {
    if (path.endsWith('.type'))
      return '步骤类型必须是发送消息、等待回复或点击按钮'
    if (path.endsWith('.match'))
      return '匹配方式只能是“完全是”或“包含”'
    return `取值必须是以下之一：${m[1]}`
  }],
  [/^must be a positive integer$/i, () => '必须是大于等于 1 的整数'],
  [/^is no longer supported/i, () => '不支持旧版 accounts 字段，请先在账号页面添加账号'],
  [/^is required$/i, () => '该项为必填项'],
  [/^must not be empty$/i, () => '不能为空'],
  [/^must be a string$/i, () => '内容必须是文本'],
  [/^must be an array$/i, () => '配置格式应为列表'],
  [/^must be a table$/i, () => '配置格式应为对象'],
]

export function parseBackendPath(path: string): {
  stepIndex: number | null
  caseIndex?: number
  field?: string
} {
  const normalized = path.replace(/^workflows\[\d+\]\./, '')
  const stepCaseMatch = normalized.match(/^steps\[(\d+)\]\.cases\[(\d+)\](?:\.(\w+))?/)
  if (stepCaseMatch) {
    return {
      stepIndex: Number(stepCaseMatch[1]),
      caseIndex: Number(stepCaseMatch[2]),
      field: stepCaseMatch[3],
    }
  }
  const stepMatch = normalized.match(/^steps\[(\d+)\](?:\.(\w+))?/)
  if (stepMatch) {
    return {
      stepIndex: Number(stepMatch[1]),
      field: stepMatch[2],
    }
  }
  if (normalized.startsWith('times'))
    return { stepIndex: null, field: 'times' }
  if (normalized === 'account' || normalized === 'account_id')
    return { stepIndex: null, field: 'account_id' }
  if (normalized === 'target')
    return { stepIndex: null, field: 'target' }
  if (normalized === 'id')
    return { stepIndex: null, field: 'id' }
  return { stepIndex: null, field: normalized || undefined }
}

const FIELD_LABELS: Record<string, string> = {
  id: '标识 ID',
  account_id: '执行账号',
  target: '目标机器人',
  times: '执行时间',
  text: '内容/文字',
  next: '跳转目标',
  timeout: '超时时间',
  timeout_next: '超时后跳转',
  button_match: '按钮匹配方式',
  cases: '回复判断',
  match: '匹配方式',
  value: '关键词',
  type: '步骤类型',
}

export function translateBackendError(
  err: { path: string, message: string },
  _steps: WorkflowStep[] = [],
): WorkflowIssue {
  const rawPath = (err.path || '').trim()
  const rawMessage = (err.message || '').trim()
  const { stepIndex, caseIndex, field } = parseBackendPath(rawPath)

  let translated = rawMessage
  for (const [pattern, formatter] of BACKEND_MESSAGE_MATCHERS) {
    const match = rawMessage.match(pattern)
    if (match) {
      translated = formatter(match, rawPath)
      break
    }
  }

  let prefix = ''
  if (stepIndex !== null) {
    prefix = caseIndex !== undefined
      ? `第 ${stepIndex + 1} 步的第 ${caseIndex + 1} 条判断`
      : `第 ${stepIndex + 1} 步`
  }
  else if (field && FIELD_LABELS[field]) {
    prefix = FIELD_LABELS[field]!
  }

  const message = prefix && !translated.startsWith(prefix) && !translated.startsWith('流程')
    ? `${translated}`
    : translated

  const isBackJump = /must point only to a later step|unknown step/i.test(rawMessage)
  return {
    id: `backend-${rawPath}-${rawMessage}`,
    level: 'error',
    stepIndex,
    caseIndex,
    field,
    path: rawPath,
    message,
    fixAction: isBackJump && stepIndex !== null ? 'back-jump' : undefined,
    fixLabel: isBackJump && stepIndex !== null ? '自动修复' : undefined,
  }
}
