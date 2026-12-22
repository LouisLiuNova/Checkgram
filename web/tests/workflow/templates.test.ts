import { describe, expect, it } from 'vitest'
import { checkWorkflowDraft } from '~/utils/workflow/check'
import { buildWorkflowPayload } from '~/utils/workflow/model'
import { cloneTemplateSteps, WORKFLOW_TEMPLATES } from '~/utils/workflow/templates'

describe('workflow templates', () => {
  it('provides four valid templates compatible with backend constraints', () => {
    expect(WORKFLOW_TEMPLATES.map(t => t.key)).toEqual(['simple', 'button', 'quiz', 'blank'])

    for (const tpl of WORKFLOW_TEMPLATES) {
      const payload = buildWorkflowPayload({
        id: `tpl-${tpl.key}`,
        name: tpl.defaultName,
        description: tpl.description,
        account_id: 'primary',
        target: '@checkin_bot',
        enabled: true,
        times: ['08:00'],
        steps: cloneTemplateSteps(tpl.key),
      })

      const issues = checkWorkflowDraft(payload)
      expect(issues, `template ${tpl.key} issues: ${JSON.stringify(issues)}`).toEqual([])

      for (const step of payload.steps) {
        if (step.type === 'send') {
          expect(step.cases).toBeUndefined()
          expect(step.text).toBeTruthy()
          expect(step.next).toBeTruthy()
        }
        else {
          expect(step.cases!.length).toBeGreaterThanOrEqual(1)
        }
      }
    }
  })

  it('cloneTemplateSteps returns an isolated copy', () => {
    const a = cloneTemplateSteps('quiz')
    const b = cloneTemplateSteps('quiz')
    a[0]!.text = '/changed'
    expect(b[0]!.text).toBe('/checkin')
  })
})
