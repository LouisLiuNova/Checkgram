import type { WorkflowStep } from '~/types/api'
import { cloneSteps } from './model'

export type WorkflowTemplateKey = 'simple' | 'button' | 'quiz' | 'blank'

export interface WorkflowTemplate {
  key: WorkflowTemplateKey
  name: string
  description: string
  defaultName: string
  steps: WorkflowStep[]
}

export const WORKFLOW_TEMPLATES: WorkflowTemplate[] = [
  {
    key: 'simple',
    name: '简单签到',
    description: '发一条命令，看回复里有没有“成功”。适合绝大多数签到机器人。',
    defaultName: '每日签到',
    steps: [
      { id: 'send-1', type: 'send', text: '/checkin', next: 'wait-1', timeout: 30, cases: [] },
      {
        id: 'wait-1',
        type: 'wait',
        timeout: 30,
        timeout_next: null,
        cases: [
          { id: 'case-1', match: 'contains', value: '签到成功', next: 'success' },
          { id: 'case-2', match: 'contains', value: '已签到', next: 'success' },
        ],
      },
    ],
  },
  {
    key: 'button',
    name: '带按钮签到',
    description: '发命令后机器人给出按钮，自动点“签到”按钮再判断结果。',
    defaultName: '按钮签到',
    steps: [
      { id: 'send-1', type: 'send', text: '/start', next: 'click-1', timeout: 30, cases: [] },
      {
        id: 'click-1',
        type: 'click',
        text: '签到',
        button_match: 'contains',
        timeout: 30,
        cases: [
          { id: 'case-1', match: 'contains', value: '成功', next: 'success' },
          { id: 'case-2', match: 'contains', value: '已经', next: 'success' },
        ],
      },
    ],
  },
  {
    key: 'quiz',
    name: '带答题签到（复杂示例）',
    description: '可能需要先点击按钮或回答验证题。演示多分支与超时跳转。',
    defaultName: '答题签到',
    steps: [
      { id: 'open-checkin', type: 'send', text: '/checkin', next: 'checkin-page', timeout: 30, cases: [] },
      {
        id: 'checkin-page',
        type: 'wait',
        timeout: 30,
        timeout_next: null,
        cases: [
          { id: 'done', match: 'contains', value: '今日已签到', next: 'success' },
          { id: 'page', match: 'contains', value: '签到页面', next: 'confirm-checkin' },
          { id: 'quiz', match: 'contains', value: '请先答题', next: 'maybe-quiz' },
        ],
      },
      {
        id: 'confirm-checkin',
        type: 'click',
        text: '立即签到',
        button_match: 'exact',
        timeout: 30,
        cases: [
          { id: 'ok', match: 'contains', value: '签到成功', next: 'success' },
          { id: 'q', match: 'contains', value: '验证', next: 'maybe-quiz' },
          { id: 'ans', match: 'contains', value: '选择答案', next: 'answer-quiz' },
        ],
      },
      {
        id: 'maybe-quiz',
        type: 'wait',
        timeout: 20,
        timeout_next: 'success',
        cases: [
          { id: 'q1', match: 'contains', value: '题目', next: 'answer-quiz' },
          { id: 'q2', match: 'contains', value: '答案', next: 'answer-quiz' },
        ],
      },
      {
        id: 'answer-quiz',
        type: 'click',
        text: 'A',
        button_match: 'contains',
        timeout: 30,
        cases: [
          { id: 'r1', match: 'contains', value: '回答正确', next: 'success' },
        ],
      },
    ],
  },
  {
    key: 'blank',
    name: '空白',
    description: '只有一步“发送消息”，自己从头搭。',
    defaultName: '新工作流',
    steps: [
      { id: 'send-1', type: 'send', text: '/start', next: 'success', timeout: 30, cases: [] },
    ],
  },
]

export function getWorkflowTemplate(key: WorkflowTemplateKey): WorkflowTemplate {
  return WORKFLOW_TEMPLATES.find(t => t.key === key) || WORKFLOW_TEMPLATES[0]!
}

export function cloneTemplateSteps(key: WorkflowTemplateKey): WorkflowStep[] {
  return cloneSteps(getWorkflowTemplate(key).steps)
}
