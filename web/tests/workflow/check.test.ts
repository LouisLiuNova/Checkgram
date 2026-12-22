import type { WorkflowDraftPayload } from '~/types/api'
import { describe, expect, it } from 'vitest'
import {
  autoFixStepBackJumps,
  checkWorkflowDraft,
  parseBackendPath,
  translateBackendError,
} from '~/utils/workflow/check'

function validDraft(): WorkflowDraftPayload {
  return {
    id: 'daily-checkin',
    name: '每日签到',
    description: '',
    account_id: 'primary',
    target: '@target_bot',
    enabled: true,
    times: ['08:00'],
    steps: [
      { id: 'start', type: 'send', text: '/start', next: 'result', timeout: 30, cases: [] },
      {
        id: 'result',
        type: 'wait',
        timeout: 30,
        timeout_next: null,
        cases: [
          { id: 'ok', match: 'contains', value: 'success', next: 'success' },
        ],
      },
    ],
  }
}

describe('workflow check', () => {
  it('accepts valid workflow drafts with zero issues', () => {
    expect(checkWorkflowDraft(validDraft())).toEqual([])
  })

  it('collects multiple errors at once without short-circuiting', () => {
    const draft = validDraft()
    draft.account_id = 'bad account!'
    draft.target = ''
    draft.times = ['8:00']
    draft.steps[0]!.text = ''
    draft.steps[0]!.next = 'start'
    draft.steps[1]!.cases![0]!.value = ''

    const issues = checkWorkflowDraft(draft)
    const errors = issues.filter(i => i.level === 'error')
    expect(errors.length).toBeGreaterThanOrEqual(6)
    expect(errors.some(i => i.path === 'account')).toBe(true)
    expect(errors.some(i => i.path === 'target')).toBe(true)
    expect(errors.some(i => i.path === 'times[0]')).toBe(true)
    expect(errors.some(i => i.path === 'steps[0].text')).toBe(true)
    expect(errors.some(i => i.path === 'steps[0].next' && i.fixAction === 'back-jump')).toBe(true)
    expect(errors.some(i => i.path === 'steps[1].cases[0].value')).toBe(true)
  })

  it('detects unreachable steps as warnings without blocking save', () => {
    const draft = validDraft()
    draft.steps[0]!.next = 'success'
    const issues = checkWorkflowDraft(draft)
    expect(issues.filter(i => i.level === 'error')).toHaveLength(0)
    expect(issues.some(i => i.level === 'warning' && i.stepIndex === 1)).toBe(true)
  })

  it('autoFixStepBackJumps fixes backward, self and unknown targets', () => {
    const draft = validDraft()
    draft.steps[0]!.next = 'missing'
    draft.steps[1]!.timeout_next = 'start'
    draft.steps[1]!.cases![0]!.next = 'result'

    draft.steps = autoFixStepBackJumps(draft.steps, 0)
    draft.steps = autoFixStepBackJumps(draft.steps, 1)

    expect(draft.steps[0]!.next).toBe('failure')
    expect(draft.steps[1]!.timeout_next).toBeNull()
    expect(draft.steps[1]!.cases![0]!.next).toBe('failure')
  })

  it('matches invalid workflow mutations aligned with tests/test_config.py', () => {
    const cases: Array<{ mutate: (d: WorkflowDraftPayload) => void, path: string }> = [
      { mutate: d => (d.account_id = ''), path: 'account' },
      { mutate: d => (d.times = ['8:00']), path: 'times[0]' },
      { mutate: d => ((d.steps[0] as any).type = 'unknown'), path: 'steps[0].type' },
      { mutate: d => (d.steps[0]!.next = 'missing'), path: 'steps[0].next' },
      { mutate: d => (d.steps[0]!.next = 'start'), path: 'steps[0].next' },
      { mutate: d => (d.steps[1]!.cases![0]!.value = ''), path: 'steps[1].cases[0].value' },
      { mutate: d => (d.steps[1]!.cases = []), path: 'steps[1].cases' },
      { mutate: d => ((d.steps[1]!.cases![0] as any).match = 'regex'), path: 'steps[1].cases[0].match' },
      { mutate: d => (d.steps[1]!.cases![0]!.next = 'result'), path: 'steps[1].cases[0].next' },
      { mutate: d => (d.steps[0]!.text = ''), path: 'steps[0].text' },
      { mutate: d => (d.steps[0]!.next = null), path: 'steps[0].next' },
      { mutate: d => (d.steps[0]!.button_match = 'contains'), path: 'steps[0].button_match' },
      { mutate: d => (d.steps[0]!.timeout_next = 'success'), path: 'steps[0].timeout_next' },
      {
        mutate: d => d.steps.push({
          id: 'result',
          type: 'wait',
          cases: [{ id: 'ok', match: 'exact', value: 'x', next: 'success' }],
        }),
        path: 'steps[2].id',
      },
      { mutate: d => (d.steps = []), path: 'steps' },
      {
        mutate: d => d.steps[1]!.cases!.push({ id: 'ok', match: 'exact', value: 'again', next: 'success' }),
        path: 'steps[1].cases[1].id',
      },
    ]

    for (const { mutate, path } of cases) {
      const draft = validDraft()
      mutate(draft)
      const errors = checkWorkflowDraft(draft).filter(i => i.level === 'error')
      expect(errors.length, `expected error for ${path}`).toBeGreaterThan(0)
      expect(errors.some(e => e.path === path), `expected path ${path}, got ${errors.map(e => e.path).join(', ')}`).toBe(true)
    }
  })

  it('parses backend paths and translates all known _fail messages to Chinese', () => {
    expect(parseBackendPath('workflows[0].steps[1].cases[0].next')).toEqual({
      stepIndex: 1,
      caseIndex: 0,
      field: 'next',
    })
    expect(parseBackendPath('times[0]')).toEqual({ stepIndex: null, field: 'times' })

    const samples: Array<[string, string, RegExp]> = [
      ['steps[1].cases[0].next', 'must point only to a later step', /不能回头/],
      ['steps[0].next', 'unknown step \'foo\'', /不存在/],
      ['steps[0].text', 'is required for send steps', /发送的内容/],
      ['steps[2].text', 'is required for click steps', /按钮上的文字/],
      ['steps[0].button_match', 'is only supported for click steps', /点击按钮/],
      ['steps[0].timeout_next', 'is only supported for wait steps', /等待回复/],
      ['steps[1].cases', 'must contain at least one case for wait steps', /至少需要一种回复判断/],
      ['steps[0].cases', 'send steps cannot define cases', /不能设置回复判断/],
      ['steps', 'must contain at least one step', /至少需要保留一个步骤/],
      ['times', 'must contain at least one time', /至少添加一个执行时间/],
      ['steps[0]', 'must have an exit through next, a case, success, or failure', /缺少去向/],
      ['steps', 'duplicate id \'x\' at index 1', /重复/],
      ['steps', 'contains a cycle at \'a\'', /循环/],
      ['times[0]', 'must use strict HH:MM format', /24 小时制/],
      ['account', 'must be a safe account ID (letters, numbers, ., _, - only)', /账号标识/],
      ['app.timezone', 'must be a valid IANA timezone', /时区/],
      ['steps[1].button_match', 'must be exact or contains', /完全是/],
      ['steps[0].type', 'must be one of click, send, wait', /步骤类型/],
      ['steps[0].timeout', 'must be a positive integer', /整数/],
      ['accounts', 'is no longer supported; run auth ACCOUNT_ID to create an account', /accounts/],
      ['target', 'is required', /必填项/],
      ['target', 'must not be empty', /不能为空/],
      ['target', 'must be a string', /文本/],
      ['times', 'must be an array', /列表/],
      ['steps[0]', 'must be a table', /对象/],
    ]

    for (const [path, message, expected] of samples) {
      const issue = translateBackendError({ path, message })
      expect(issue.message, `message for "${message}"`).toMatch(expected)
    }

    const unknown = translateBackendError({ path: 'foo', message: 'unexpected backend text' })
    expect(unknown.message).toBe('unexpected backend text')
  })
})
