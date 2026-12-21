<script setup lang="ts">
import type { AccountItem, WorkflowDraftPayload, WorkflowItem, WorkflowStep, WorkflowValidationResponse } from '~/types/api'
import draggable from 'vuedraggable'
import { toast } from 'vue-sonner'
import { statusLabel } from '~/lib/format'

const props = defineProps<{
  isNew: boolean
  initial?: WorkflowItem | null
}>()

const api = useApi()

const accounts = ref<AccountItem[]>([])
const selectedStepIndex = ref(0)
const newTime = ref('')
const saving = ref(false)
const validating = ref(false)
const testingTarget = ref(false)
const targetTestMsg = ref<{ ok: boolean; text: string } | null>(null)
const validationErrors = ref<{ path: string; message: string }[]>([])
const tomlPreview = ref('')
const tomlDialogOpen = ref(false)

const draft = reactive<WorkflowDraftPayload>({
  id: props.initial?.id || '',
  name: props.initial?.name || '',
  description: props.initial?.description || '',
  account_id: props.initial?.account_id || '',
  target: props.initial?.target || '',
  enabled: props.initial?.enabled ?? true,
  times: props.initial?.times ? [...props.initial.times] : ['08:00'],
  steps: props.initial?.steps
    ? JSON.parse(JSON.stringify(props.initial.steps))
    : [
        { id: 'start', type: 'send', text: '/start', next: 'result', timeout: 30, cases: [] },
        {
          id: 'result',
          type: 'wait',
          timeout: 45,
          timeout_next: null,
          cases: [
            { id: 'success', match: 'contains', value: '签到成功', next: 'success' },
            { id: 'already', match: 'contains', value: '已签到', next: 'success' },
            { id: 'failed', match: 'contains', value: '失败', next: 'failure' },
          ],
        },
      ],
})

const errorPaths = computed(() => validationErrors.value.map(e => e.path))

async function loadAccounts() {
  try {
    accounts.value = await api.request<AccountItem[]>('/api/v1/accounts')
    if (!draft.account_id && accounts.value.length > 0)
      draft.account_id = accounts.value[0]!.id
  }
  catch {
    // ignore
  }
}

onMounted(() => {
  loadAccounts()
})

function buildPayload(): WorkflowDraftPayload {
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
      if (s.timeout && s.timeout > 0)
        cleaned.timeout = Number(s.timeout)
      if (s.type === 'send') {
        cleaned.text = s.text ?? ''
        cleaned.next = s.next ?? 'success'
      }
      else if (s.type === 'click') {
        cleaned.text = s.text ?? ''
        cleaned.button_match = s.button_match || 'exact'
        cleaned.cases = (s.cases || []).map(c => ({ ...c }))
      }
      else {
        cleaned.timeout_next = s.timeout_next || null
        cleaned.cases = (s.cases || []).map(c => ({ ...c }))
      }
      return cleaned
    }),
  }
}

function laterStepOptions(stepIndex: number): string[] {
  return draft.steps.slice(stepIndex + 1).map(s => s.id).filter(Boolean)
}

function addTime() {
  const value = newTime.value.trim()
  if (!value)
    return
  if (!draft.times.includes(value))
    draft.times.push(value)
  newTime.value = ''
}

function removeTime(idx: number) {
  if (draft.times.length <= 1) {
    toast.error('请至少保留一个执行时间')
    return
  }
  draft.times.splice(idx, 1)
}

function addStep(type: 'send' | 'wait' | 'click') {
  const newId = `${type}-${draft.steps.length + 1}`
  const step: WorkflowStep = {
    id: newId,
    type,
    timeout: 30,
    text: type === 'send' ? '/start' : type === 'click' ? '确认' : null,
    button_match: type === 'click' ? 'exact' : null,
    next: type === 'send' ? 'success' : null,
    timeout_next: null,
    cases: type === 'send'
      ? []
      : [{ id: `case-1`, match: 'contains', value: '成功', next: 'success' }],
  }
  draft.steps.push(step)
  selectedStepIndex.value = draft.steps.length - 1
}

function onStepTypeChange(step: WorkflowStep) {
  if (step.type === 'send') {
    step.cases = []
    step.timeout_next = null
    if (!step.next)
      step.next = 'success'
    if (!step.text)
      step.text = '/start'
  }
  else {
    step.next = null
    if (!step.cases || !step.cases.length)
      step.cases = [{ id: 'case-1', match: 'contains', value: '成功', next: 'success' }]
    if (step.type === 'click') {
      step.timeout_next = null
      step.button_match = step.button_match || 'exact'
    }
  }
}

function moveStep(idx: number, delta: number) {
  const target = idx + delta
  if (target < 0 || target >= draft.steps.length)
    return
  const item = draft.steps.splice(idx, 1)[0]!
  draft.steps.splice(target, 0, item)
  selectedStepIndex.value = target
}

function removeStep(idx: number) {
  if (draft.steps.length <= 1) {
    toast.error('至少需要保留一个步骤')
    return
  }
  draft.steps.splice(idx, 1)
  selectedStepIndex.value = Math.max(0, idx - 1)
}

function addCase(step: WorkflowStep) {
  if (!step.cases)
    step.cases = []
  step.cases.push({
    id: `case-${step.cases.length + 1}`,
    match: 'contains',
    value: '关键词',
    next: 'success',
  })
}

function removeCase(step: WorkflowStep, ci: number) {
  step.cases?.splice(ci, 1)
}

function selectAndScroll(idx: number) {
  selectedStepIndex.value = idx
  const el = document.getElementById(`workflow-step-${idx}`)
  el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

async function runValidate(showSuccess = false): Promise<boolean> {
  const missing: { path: string; message: string }[] = []
  if (!draft.id.trim())
    missing.push({ path: '标识 ID', message: '不能为空' })
  if (!draft.account_id.trim())
    missing.push({ path: '执行账号', message: '请先选择或填写执行账号' })
  if (!draft.target.trim())
    missing.push({ path: '目标机器人', message: '不能为空' })
  if (missing.length) {
    validationErrors.value = missing
    if (showSuccess)
      toast.error(missing[0]!.path + '：' + missing[0]!.message)
    return false
  }
  validating.value = true
  try {
    const res = await api.request<WorkflowValidationResponse>('/api/v1/workflows/validate', {
      method: 'POST',
      body: buildPayload(),
    })
    validationErrors.value = res.errors || []
    tomlPreview.value = res.toml_preview || ''
    if (res.valid) {
      if (showSuccess)
        toast.success('配置校验通过')
      return true
    }
    return false
  }
  catch (err) {
    toast.error(extractErrorMessage(err, '校验失败'))
    return false
  }
  finally {
    validating.value = false
  }
}

async function openTomlPreview() {
  await runValidate(false)
  tomlDialogOpen.value = true
}

async function testTarget() {
  if (!draft.account_id || !draft.target.trim()) {
    toast.error('请先选择账号并填写目标机器人')
    return
  }
  testingTarget.value = true
  targetTestMsg.value = null
  try {
    const res = await api.request<{ reachable: boolean; display_label?: string; message: string }>(
      '/api/v1/workflows/test-target',
      {
        method: 'POST',
        body: { account_id: draft.account_id, target: draft.target.trim() },
      },
    )
    targetTestMsg.value = {
      ok: res.reachable,
      text: res.reachable
        ? `目标可达：${res.display_label || draft.target}（未发送任何消息）`
        : res.message,
    }
  }
  catch (err) {
    targetTestMsg.value = { ok: false, text: extractErrorMessage(err, '检测失败') }
  }
  finally {
    testingTarget.value = false
  }
}

async function handleSave() {
  const ok = await runValidate(false)
  if (!ok) {
    toast.error('请先修正标红的配置问题')
    return
  }
  saving.value = true
  try {
    const payload = buildPayload()
    if (props.isNew) {
      await api.request('/api/v1/workflows', { method: 'POST', body: payload })
      toast.success('工作流已创建并生效')
      await navigateTo(`/workflows/${payload.id}`)
    }
    else {
      await api.request(`/api/v1/workflows/${payload.id}`, { method: 'PUT', body: payload })
      toast.success('工作流已保存并生效')
    }
  }
  catch (err) {
    toast.error(extractErrorMessage(err, '保存失败'))
  }
  finally {
    saving.value = false
  }
}

function stepHasError(idx: number): boolean {
  return validationErrors.value.some(e => e.path.startsWith(`steps[${idx}]`))
}
</script>

<template>
  <div class="space-y-4">
    <!-- 顶部操作条 -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-2 min-w-0">
        <NuxtLink to="/workflows">
          <Button variant="ghost" size="sm" class="gap-1 px-2">
            <Icon name="i-lucide-arrow-left" class="w-4 h-4" />
            返回列表
          </Button>
        </NuxtLink>
        <span class="text-sm font-semibold truncate">
          {{ isNew ? '新建工作流' : (draft.name || draft.id) }}
        </span>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <Button variant="outline" size="sm" @click="openTomlPreview">
          查看配置
        </Button>
        <Button variant="outline" size="sm" :disabled="validating" @click="runValidate(true)">
          {{ validating ? '校验中...' : '校验配置' }}
        </Button>
        <Button size="sm" :disabled="saving" @click="handleSave">
          {{ saving ? '保存中...' : '保存并生效' }}
        </Button>
      </div>
    </div>

    <!-- 校验错误横幅 -->
    <div
      v-if="validationErrors.length"
      class="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-2.5 text-xs text-destructive space-y-1"
    >
      <div v-for="(err, idx) in validationErrors" :key="idx">
        {{ err.path }}：{{ err.message }}
      </div>
    </div>

    <div class="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
      <!-- 左侧编辑表单 -->
      <div class="xl:col-span-7 space-y-4 min-w-0">
        <Card>
          <CardHeader class="pb-3 flex flex-row items-center justify-between space-y-0">
            <CardTitle class="text-sm font-semibold">
              基本信息与时间
            </CardTitle>
            <label class="inline-flex items-center gap-2 text-xs cursor-pointer">
              <Switch v-model:model-value="draft.enabled" />
              <span>{{ draft.enabled ? '已启用' : '已停用' }}</span>
            </label>
          </CardHeader>
          <CardContent class="space-y-3 text-xs">
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div class="space-y-1">
                <Label for="wf-id" class="text-xs text-muted-foreground">标识 ID</Label>
                <Input id="wf-id" v-model="draft.id" :disabled="!isNew" placeholder="daily-checkin" class="font-mono h-9 text-xs" />
              </div>
              <div class="space-y-1">
                <Label for="wf-name" class="text-xs text-muted-foreground">显示名称</Label>
                <Input id="wf-name" v-model="draft.name" placeholder="每日签到" class="h-9 text-xs" />
              </div>
            </div>

            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div class="space-y-1">
                <Label for="wf-account" class="text-xs text-muted-foreground">执行账号</Label>
                <select
                  v-if="accounts.length"
                  id="wf-account"
                  v-model="draft.account_id"
                  class="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <option v-for="acc in accounts" :key="acc.id" :value="acc.id">
                    {{ acc.display_name || acc.id }}（{{ statusLabel(acc.session_status) }}）
                  </option>
                </select>
                <Input v-else id="wf-account" v-model="draft.account_id" placeholder="primary" class="font-mono h-9 text-xs" />
              </div>
              <div class="space-y-1">
                <Label for="wf-target" class="text-xs text-muted-foreground">目标机器人</Label>
                <div class="flex gap-2">
                  <Input id="wf-target" v-model="draft.target" placeholder="@target_bot" class="font-mono h-9 text-xs flex-1" />
                  <Button type="button" variant="outline" size="sm" class="h-9 shrink-0" :disabled="testingTarget" @click="testTarget">
                    {{ testingTarget ? '检测中' : '测试可达' }}
                  </Button>
                </div>
              </div>
            </div>

            <div
              v-if="targetTestMsg"
              class="rounded-md px-3 py-2 border text-xs"
              :class="targetTestMsg.ok ? 'border-success/30 bg-success/10 text-success' : 'border-destructive/30 bg-destructive/10 text-destructive'"
            >
              {{ targetTestMsg.text }}
            </div>

            <div class="space-y-1.5">
              <Label class="text-xs text-muted-foreground">每日执行时间（24 小时制 HH:MM）</Label>
              <div class="flex flex-wrap items-center gap-2">
                <span
                  v-for="(t, i) in draft.times"
                  :key="`${t}-${i}`"
                  class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border bg-muted font-mono text-xs"
                >
                  {{ t }}
                  <button type="button" class="text-muted-foreground hover:text-destructive" aria-label="移除时间" @click="removeTime(i)">
                    ×
                  </button>
                </span>
                <div class="inline-flex items-center gap-1.5">
                  <Input v-model="newTime" placeholder="20:00" class="w-24 h-8 font-mono text-xs" @keydown.enter.prevent="addTime" />
                  <Button type="button" variant="outline" size="sm" class="h-8" @click="addTime">
                    添加
                  </Button>
                </div>
              </div>
            </div>
          </CardContent>
        </Card>

        <!-- 步骤列表 -->
        <div class="space-y-3">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <h2 class="text-sm font-semibold">
              执行步骤
            </h2>
            <div class="flex items-center gap-1.5">
              <Button type="button" variant="outline" size="sm" class="h-7 text-xs" @click="addStep('send')">
                + 发送消息
              </Button>
              <Button type="button" variant="outline" size="sm" class="h-7 text-xs" @click="addStep('wait')">
                + 等待回复
              </Button>
              <Button type="button" variant="outline" size="sm" class="h-7 text-xs" @click="addStep('click')">
                + 点击按钮
              </Button>
            </div>
          </div>

          <draggable
            v-model="draft.steps"
            item-key="id"
            handle=".drag-handle"
            class="space-y-3"
          >
            <template #item="{ element: step, index: idx }">
              <Card
                :id="`workflow-step-${idx}`"
                class="p-3.5 space-y-3 text-xs transition-all cursor-pointer"
                :class="stepHasError(idx) ? 'border-destructive ring-1 ring-destructive' : selectedStepIndex === idx ? 'border-primary ring-1 ring-primary' : ''"
                @click="selectedStepIndex = idx"
              >
                <div class="flex flex-wrap items-center justify-between gap-2">
                  <div class="flex items-center gap-2">
                    <button type="button" class="drag-handle cursor-grab text-muted-foreground hover:text-foreground" title="拖拽排序" aria-label="拖拽排序">
                      <Icon name="i-lucide-grip-vertical" class="w-4 h-4" />
                    </button>
                    <span class="w-5 h-5 rounded-full bg-muted font-mono flex items-center justify-center font-semibold">
                      {{ idx + 1 }}
                    </span>
                    <Input v-model="step.id" class="w-32 h-8 font-mono text-xs" aria-label="步骤 ID" />
                    <select
                      v-model="step.type"
                      class="h-8 rounded-md border border-input bg-background px-2 text-xs"
                      aria-label="步骤类型"
                      @change="onStepTypeChange(step)"
                    >
                      <option value="send">
                        发送消息
                      </option>
                      <option value="wait">
                        等待回复
                      </option>
                      <option value="click">
                        点击按钮
                      </option>
                    </select>
                  </div>
                  <div class="flex items-center gap-1">
                    <Button type="button" variant="outline" size="icon" class="h-7 w-7" :disabled="idx === 0" aria-label="上移" @click.stop="moveStep(idx, -1)">
                      <Icon name="i-lucide-arrow-up" class="w-3.5 h-3.5" />
                    </Button>
                    <Button type="button" variant="outline" size="icon" class="h-7 w-7" :disabled="idx === draft.steps.length - 1" aria-label="下移" @click.stop="moveStep(idx, 1)">
                      <Icon name="i-lucide-arrow-down" class="w-3.5 h-3.5" />
                    </Button>
                    <Button type="button" variant="outline" size="icon" class="h-7 w-7 text-destructive hover:text-destructive" aria-label="删除步骤" @click.stop="removeStep(idx)">
                      <Icon name="i-lucide-trash-2" class="w-3.5 h-3.5" />
                    </Button>
                  </div>
                </div>

                <!-- send 字段 -->
                <div v-if="step.type === 'send'" class="grid grid-cols-1 sm:grid-cols-12 gap-2.5">
                  <div class="sm:col-span-5 space-y-1">
                    <Label class="text-xs text-muted-foreground">发送内容</Label>
                    <Input v-model="step.text" placeholder="/start" class="h-8 font-mono text-xs" />
                  </div>
                  <div class="sm:col-span-5 space-y-1">
                    <Label class="text-xs text-muted-foreground">下一步</Label>
                    <select v-model="step.next" class="flex h-8 w-full rounded-md border border-input bg-background px-2 text-xs">
                      <option v-for="opt in laterStepOptions(idx)" :key="opt" :value="opt">
                        步骤：{{ opt }}
                      </option>
                      <option value="success">
                        结束：成功
                      </option>
                      <option value="failure">
                        结束：失败
                      </option>
                    </select>
                  </div>
                  <div class="sm:col-span-2 space-y-1">
                    <Label class="text-xs text-muted-foreground">超时(秒)</Label>
                    <Input v-model.number="step.timeout" type="number" min="1" class="h-8 font-mono text-xs" />
                  </div>
                </div>

                <!-- wait / click 字段 -->
                <template v-else>
                  <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                    <template v-if="step.type === 'click'">
                      <div class="space-y-1">
                        <Label class="text-xs text-muted-foreground">按钮文字</Label>
                        <Input v-model="step.text" placeholder="确认" class="h-8 text-xs" />
                      </div>
                      <div class="space-y-1">
                        <Label class="text-xs text-muted-foreground">匹配方式</Label>
                        <select v-model="step.button_match" class="flex h-8 w-full rounded-md border border-input bg-background px-2 text-xs">
                          <option value="exact">
                            精确匹配
                          </option>
                          <option value="contains">
                            包含文字
                          </option>
                        </select>
                      </div>
                    </template>
                    <div v-else class="sm:col-span-2 space-y-1">
                      <Label class="text-xs text-muted-foreground">超时后跳转（可选）</Label>
                      <select v-model="step.timeout_next" class="flex h-8 w-full rounded-md border border-input bg-background px-2 text-xs">
                        <option :value="null">
                          超时直接记为失败
                        </option>
                        <option v-for="opt in laterStepOptions(idx)" :key="opt" :value="opt">
                          步骤：{{ opt }}
                        </option>
                        <option value="success">
                          结束：成功
                        </option>
                        <option value="failure">
                          结束：失败
                        </option>
                      </select>
                    </div>
                    <div class="space-y-1">
                      <Label class="text-xs text-muted-foreground">超时(秒)</Label>
                      <Input v-model.number="step.timeout" type="number" min="1" class="h-8 font-mono text-xs" />
                    </div>
                  </div>

                  <div class="space-y-2 pt-1">
                    <div class="flex items-center justify-between text-muted-foreground">
                      <span>回复匹配规则（按顺序命中第一条）</span>
                      <button type="button" class="text-primary hover:underline" @click.stop="addCase(step)">
                        + 添加规则
                      </button>
                    </div>
                    <div
                      v-for="(c, ci) in step.cases || []"
                      :key="`${idx}-case-${ci}`"
                      class="grid grid-cols-12 gap-1.5 items-center bg-muted/60 p-2 rounded-md"
                    >
                      <select v-model="c.match" class="col-span-3 h-8 rounded border border-input bg-background px-1.5 text-xs">
                        <option value="contains">
                          包含
                        </option>
                        <option value="exact">
                          精确
                        </option>
                      </select>
                      <Input v-model="c.value" placeholder="匹配文本" class="col-span-4 h-8 text-xs" />
                      <select v-model="c.next" class="col-span-4 h-8 rounded border border-input bg-background px-1.5 text-xs">
                        <option v-for="opt in laterStepOptions(idx)" :key="opt" :value="opt">
                          {{ opt }}
                        </option>
                        <option value="success">
                          结束：成功
                        </option>
                        <option value="failure">
                          结束：失败
                        </option>
                      </select>
                      <button type="button" class="col-span-1 text-center text-destructive hover:opacity-80" aria-label="删除规则" @click.stop="removeCase(step, ci)">
                        ×
                      </button>
                    </div>
                  </div>
                </template>
              </Card>
            </template>
          </draggable>
        </div>
      </div>

      <!-- 右侧流程图预览 -->
      <div class="xl:col-span-5 min-w-0">
        <WorkflowsWorkflowDagPreview
          :steps="draft.steps"
          :selected-index="selectedStepIndex"
          :error-paths="errorPaths"
          @select="selectAndScroll"
        />
      </div>
    </div>

    <!-- 配置文本预览弹窗 -->
    <Dialog v-model:open="tomlDialogOpen">
      <DialogContent class="max-w-2xl">
        <DialogHeader>
          <DialogTitle>配置预览</DialogTitle>
          <DialogDescription>可直接用于配置文件备份或迁移。</DialogDescription>
        </DialogHeader>
        <pre class="rounded-md border bg-muted/40 p-4 text-xs font-mono overflow-x-auto max-h-[60vh]">{{ tomlPreview || '请先修正配置错误后查看' }}</pre>
      </DialogContent>
    </Dialog>
  </div>
</template>
