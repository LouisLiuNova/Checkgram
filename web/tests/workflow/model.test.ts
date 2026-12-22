import type { WorkflowDraftPayload, WorkflowStep } from '~/types/api'
import { describe, expect, it } from 'vitest'
import {
  buildWorkflowPayload,
  changeStepType,
  countIncomingRefs,
  generateStepId,
  generateWorkflowId,
  getStepOutlets,
  insertStepAt,
  moveStep,
  removeStepAt,
  renameStepId,
  stepTitle,
  targetLabel,
} from '~/utils/workflow/model'

function sampleSteps(): WorkflowStep[] {
  return [
    { id: 'send-1', type: 'send', text: '/checkin', next: 'wait-1', timeout: 30, cases: [] },
    {
      id: 'wait-1',
      type: 'wait',
      timeout: 30,
      timeout_next: 'click-1',
      cases: [
        { id: 'c1', match: 'contains', value: '签到页面', next: 'click-1' },
        { id: 'c2', match: 'exact', value: '已签到', next: 'success' },
      ],
    },
    {
      id: 'click-1',
      type: 'click',
      text: '立即签到',
      button_match: 'exact',
      timeout: 30,
      cases: [
        { id: 'c1', match: 'contains', value: '成功', next: 'success' },
      ],
    },
  ]
}

describe('workflow model', () => {
  it('generates unique step IDs and safe workflow IDs', () => {
    const id = generateStepId('send', ['send-1', 'send-2'])
    expect(id).toMatch(/^send-[a-z0-9]{4}$/)
    expect(generateWorkflowId('Daily Checkin!')).toBe('daily-checkin')
    expect(generateWorkflowId('每日签到')).toMatch(/^workflow-[a-z0-9]{6}$/)
  })

  it('renameStepId synchronizes next, timeout_next and cases.next', () => {
    const updated = renameStepId(sampleSteps(), 2, 'confirm-btn')
    expect(updated[2]!.id).toBe('confirm-btn')
    expect(updated[1]!.timeout_next).toBe('confirm-btn')
    expect(updated[1]!.cases![0]!.next).toBe('confirm-btn')
    expect(updated[1]!.cases![1]!.next).toBe('success')
  })

  it('insertStepAt inserts at head, middle and tail and rewrites previous direct jump', () => {
    const base = sampleSteps()

    const head = insertStepAt(base, 0, 'send')
    expect(head.insertedIndex).toBe(0)
    expect(head.steps).toHaveLength(4)
    expect(head.steps[0]!.next).toBe('send-1')

    const mid = insertStepAt(base, 1, 'wait')
    expect(mid.insertedIndex).toBe(1)
    expect(mid.steps[0]!.next).toBe(mid.insertedStep.id)
    expect(mid.steps[1]!.cases![0]!.next).toBe('wait-1')

    const midToClick = insertStepAt(base, 2, 'send')
    expect(midToClick.steps[1]!.timeout_next).toBe(midToClick.insertedStep.id)
    expect(midToClick.steps[1]!.cases![0]!.next).toBe(midToClick.insertedStep.id)
    expect(midToClick.steps[2]!.next).toBe('click-1')

    const tail = insertStepAt(base, base.length, 'click')
    expect(tail.insertedIndex).toBe(3)
    expect(tail.steps[3]!.cases![0]!.next).toBe('success')
  })

  it('countIncomingRefs and removeStepAt rewrite references safely without dangling links', () => {
    const base = sampleSteps()
    expect(countIncomingRefs(base, 'click-1')).toBe(2)

    const removed = removeStepAt(base, 2)
    expect(removed.steps).toHaveLength(2)
    expect(removed.fallbackTarget).toBe('success')
    expect(removed.rewrittenRefs).toBe(2)
    expect(removed.steps[1]!.timeout_next).toBe('success')
    expect(removed.steps[1]!.cases![0]!.next).toBe('success')

    // 至少保留一步
    const single = removeStepAt([base[0]!], 0)
    expect(single.steps).toHaveLength(1)
    expect(single.rewrittenRefs).toBe(0)
  })

  it('removeStepAt normalizes timeout_next to null when fallback is failure', () => {
    const steps: WorkflowStep[] = [
      { id: 'w1', type: 'wait', timeout: 30, timeout_next: 'w2', cases: [{ id: 'c1', match: 'contains', value: 'go', next: 'w2' }] },
      { id: 'w2', type: 'wait', timeout: 30, timeout_next: null, cases: [{ id: 'c1', match: 'contains', value: 'bad', next: 'failure' }] },
    ]
    const removed = removeStepAt(steps, 1)
    expect(removed.fallbackTarget).toBe('failure')
    expect(removed.steps[0]!.timeout_next).toBeNull()
    expect(removed.steps[0]!.cases![0]!.next).toBe('failure')
  })

  it('moveStep reorders steps cleanly', () => {
    const moved = moveStep(sampleSteps(), 2, -1)
    expect(moved.map(s => s.id)).toEqual(['send-1', 'click-1', 'wait-1'])
  })

  it('changeStepType cleans incompatible fields and initializes required defaults', () => {
    const waitToSend = changeStepType(sampleSteps()[1]!, 'send')
    expect(waitToSend.cases).toEqual([])
    expect(waitToSend.timeout_next).toBeNull()
    expect(waitToSend.next).toBe('success')
    expect(waitToSend.text).toBeTruthy()

    const sendToClick = changeStepType(sampleSteps()[0]!, 'click')
    expect(sendToClick.next).toBeNull()
    expect(sendToClick.button_match).toBe('exact')
    expect(sendToClick.cases!.length).toBeGreaterThanOrEqual(1)

    const clickToWait = changeStepType(sendToClick, 'wait')
    expect(clickToWait.text).toBeNull()
    expect(clickToWait.button_match).toBeNull()
  })

  it('formats human-readable step titles and target labels', () => {
    const steps = sampleSteps()
    expect(stepTitle(steps[0]!)).toBe('发送「/checkin」')
    expect(stepTitle(steps[1]!)).toBe('等待机器人回复')
    expect(stepTitle(steps[2]!)).toBe('点击「立即签到」按钮')
    expect(targetLabel('success', steps)).toBe('结束：成功')
    expect(targetLabel('failure', steps)).toBe('结束：失败')
    expect(targetLabel('click-1', steps)).toBe('第 3 步 · 点击「立即签到」按钮')
    expect(targetLabel('missing', steps)).toBe('（已删除的步骤）')
  })

  it('getStepOutlets returns expected outlets and order for all step types', () => {
    const [sendStep, waitStep, clickStep] = sampleSteps()
    const sendOutlets = getStepOutlets(sendStep!)
    expect(sendOutlets).toHaveLength(1)
    expect(sendOutlets[0]!.handleId).toBe('out-0')
    expect(sendOutlets[0]!.kind).toBe('next')

    const waitOutlets = getStepOutlets(waitStep!)
    expect(waitOutlets.map(o => o.kind)).toEqual(['case', 'case', 'implicit', 'timeout'])
    expect(waitOutlets.map(o => o.handleId)).toEqual(['out-0', 'out-1', 'out-2', 'out-3'])

    const clickOutlets = getStepOutlets(clickStep!)
    expect(clickOutlets.map(o => o.kind)).toEqual(['case', 'implicit'])
  })

  it('buildWorkflowPayload enforces unique case IDs and backend-compatible shape', () => {
    const draft: WorkflowDraftPayload = {
      id: ' demo ',
      name: '',
      description: ' desc ',
      account_id: ' primary ',
      target: ' @bot ',
      enabled: true,
      times: ['08:00'],
      steps: [
        { id: 's1', type: 'send', text: '/hi', next: 'w1', timeout: 30, button_match: 'exact', timeout_next: 'success', cases: [{ id: 'x', match: 'contains', value: 'a', next: 'success' }] },
        {
          id: 'w1',
          type: 'wait',
          timeout: 20,
          timeout_next: null,
          cases: [
            { id: '', match: 'contains', value: 'ok', next: 'success' },
            { id: 'case-1', match: 'exact', value: 'done', next: 'success' },
          ],
        },
      ],
    }
    const payload = buildWorkflowPayload(draft)
    expect(payload.id).toBe('demo')
    expect(payload.name).toBe('demo')
    expect(payload.steps[0]!.cases).toBeUndefined()
    expect(payload.steps[0]!.button_match).toBeUndefined()
    expect(payload.steps[0]!.timeout_next).toBeUndefined()
    const caseIds = payload.steps[1]!.cases!.map(c => c.id)
    expect(new Set(caseIds).size).toBe(2)
    expect(caseIds.every(Boolean)).toBe(true)
  })
})
