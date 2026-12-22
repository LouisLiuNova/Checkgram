<script setup lang="ts">
import type { AccountItem, WorkflowDraftPayload, WorkflowItem, WorkflowValidationResponse } from '~/types/api'
import type { WorkflowIssue } from '~/utils/workflow/check'
import type { WorkflowStepType } from '~/utils/workflow/model'
import type { WorkflowTemplateKey } from '~/utils/workflow/templates'
import { ChevronDown, MoreHorizontal } from 'lucide-vue-next'
import draggable from 'vuedraggable'
import { toast } from 'vue-sonner'
import { statusLabel } from '~/lib/format'
import {
  autoFixStepBackJumps,
  checkWorkflowDraft,
  translateBackendError,
} from '~/utils/workflow/check'
import {
  buildWorkflowPayload,
  changeStepType,
  cloneSteps,
  countIncomingRefs,
  generateCaseId,
  generateWorkflowId,
  getRemoveFallbackTarget,
  insertStepAt,
  moveStep,
  removeStepAt,
  renameStepId,
  targetLabel,
} from '~/utils/workflow/model'
import { cloneTemplateSteps, getWorkflowTemplate } from '~/utils/workflow/templates'
import InsertStepDivider from './InsertStepDivider.vue'
import StepCard from './StepCard.vue'
import TemplatePicker from './TemplatePicker.vue'

const props = defineProps<{
  isNew: boolean
  initial?: WorkflowItem | null
}>()

const api = useApi()

const accounts = ref<AccountItem[]>([])
const accountsLoaded = ref(false)
const selectedStepIndex = ref(0)
const newTime = ref('20:00')
const saving = ref(false)
const validating = ref(false)
const testingTarget = ref(false)
const targetTestMsg = ref<{ ok: boolean, text: string } | null>(null)
const backendIssues = ref<WorkflowIssue[]>([])
const checkPassedNotice = ref(false)
const tomlPreview = ref('')
const tomlDialogOpen = ref(false)
const templatePickerOpen = ref(props.isNew)
const basicAdvancedOpen = ref(false)
const manualIdEdited = ref(!props.isNew)
const mobileGraphExpanded = ref(true)

const confirmTemplateOpen = ref(false)
const pendingDeleteIndex = ref<number | null>(null)
const deleteDialogOpen = ref(false)

const dagRef = ref<{
  renameNodePosition: (oldId: string, newId: string) => void
  resetToAutoLayout: () => Promise<void>
  fitView: (duration?: number) => Promise<void>
} | null>(null)

const initialName = props.initial?.name || '每日签到'
const draft = reactive<WorkflowDraftPayload>({
  id: props.initial?.id || (props.isNew ? generateWorkflowId(initialName) : ''),
  name: props.initial?.name || '',
  description: props.initial?.description || '',
  account_id: props.initial?.account_id || '',
  target: props.initial?.target || '',
  enabled: props.initial?.enabled ?? true,
  times: props.initial?.times ? [...props.initial.times] : ['08:00'],
  steps: props.initial?.steps
    ? cloneSteps(props.initial.steps)
    : cloneTemplateSteps('simple'),
})

const snapshot = ref('')
function makeSnapshot(): string {
  return JSON.stringify({
    id: draft.id,
    name: draft.name,
    description: draft.description,
    account_id: draft.account_id,
    target: draft.target,
    enabled: draft.enabled,
    times: draft.times,
    steps: draft.steps,
  })
}

const isDirty = computed(() => Boolean(snapshot.value) && makeSnapshot() !== snapshot.value)
const skipLeaveConfirm = ref(false)

const localIssues = computed<WorkflowIssue[]>(() => checkWorkflowDraft(draft))
const allIssues = computed<WorkflowIssue[]>(() => {
  const seen = new Set<string>()
  const merged: WorkflowIssue[] = []
  for (const item of [...localIssues.value, ...backendIssues.value]) {
    const key = `${item.level}:${item.path}:${item.message}`
    if (!seen.has(key)) {
      seen.add(key)
      merged.push(item)
    }
  }
  return merged
})

const errorIssues = computed(() => allIssues.value.filter(i => i.level === 'error'))
const warningIssues = computed(() => allIssues.value.filter(i => i.level === 'warning'))

function issuesForStep(idx: number): WorkflowIssue[] {
  return allIssues.value.filter(i => i.stepIndex === idx)
}

const pendingDeleteInfo = computed(() => {
  const idx = pendingDeleteIndex.value
  if (idx === null || !draft.steps[idx])
    return null
  const step = draft.steps[idx]!
  const refs = countIncomingRefs(draft.steps, step.id)
  const fallback = getRemoveFallbackTarget(step)
  return {
    idx,
    stepNumber: idx + 1,
    refs,
    fallbackText: targetLabel(fallback, draft.steps),
  }
})

// 编辑内容变更时清除旧的后端校验结果
watch(
  () => [draft.id, draft.account_id, draft.target, draft.times, draft.steps],
  () => {
    backendIssues.value = []
    checkPassedNotice.value = false
  },
  { deep: true },
)

async function loadAccounts() {
  try {
    accounts.value = await api.request<AccountItem[]>('/api/v1/accounts')
    if (!draft.account_id && accounts.value.length > 0)
      draft.account_id = accounts.value[0]!.id
  }
  catch {
    // ignore
  }
  finally {
    accountsLoaded.value = true
    if (!snapshot.value)
      snapshot.value = makeSnapshot()
  }
}

function onBeforeUnload(event: BeforeUnloadEvent) {
  if (!isDirty.value || skipLeaveConfirm.value)
    return
  event.preventDefault()
  event.returnValue = ''
}

onBeforeRouteLeave(() => {
  if (!isDirty.value || skipLeaveConfirm.value)
    return true
  return window.confirm('还有未保存的修改，确定离开当前页面吗？')
})

onMounted(() => {
  snapshot.value = makeSnapshot()
  loadAccounts()
  window.addEventListener('beforeunload', onBeforeUnload)
})

onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', onBeforeUnload)
})

function onNameInput(value: string | number) {
  draft.name = String(value ?? '')
  if (props.isNew && !manualIdEdited.value) {
    draft.id = generateWorkflowId(draft.name)
  }
}

function onManualIdInput(value: string | number) {
  manualIdEdited.value = true
  draft.id = String(value ?? '')
}

function requestOpenTemplatePicker() {
  if (isDirty.value && !props.isNew) {
    confirmTemplateOpen.value = true
    return
  }
  templatePickerOpen.value = true
}

function confirmSwitchTemplate() {
  confirmTemplateOpen.value = false
  templatePickerOpen.value = true
}

async function applyTemplate(key: WorkflowTemplateKey) {
  const tpl = getWorkflowTemplate(key)
  draft.steps = cloneTemplateSteps(key)
  if (props.isNew) {
    draft.name = tpl.defaultName
    if (!manualIdEdited.value)
      draft.id = generateWorkflowId(tpl.defaultName)
  }
  selectedStepIndex.value = 0
  backendIssues.value = []
  checkPassedNotice.value = false
  await nextTick()
  await dagRef.value?.resetToAutoLayout()
  if (props.isNew)
    snapshot.value = makeSnapshot()
  toast.success(`已套用「${tpl.name}」模板`)
}

function addTime() {
  const value = newTime.value.trim()
  if (!value)
    return
  if (!draft.times.includes(value)) {
    draft.times.push(value)
    draft.times.sort()
  }
}

function removeTime(idx: number) {
  if (draft.times.length <= 1) {
    toast.error('请至少保留一个执行时间')
    return
  }
  draft.times.splice(idx, 1)
}

function handleInsertStep(atIndex: number, type: WorkflowStepType) {
  const res = insertStepAt(draft.steps, atIndex, type)
  draft.steps = res.steps
  selectedStepIndex.value = res.insertedIndex
  nextTick(() => {
    const el = document.getElementById(`workflow-step-${res.insertedIndex}`)
    el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  })
}

function handleMoveStep(idx: number, delta: number) {
  const target = idx + delta
  if (target < 0 || target >= draft.steps.length)
    return
  draft.steps = moveStep(draft.steps, idx, delta)
  selectedStepIndex.value = target
}

function requestRemoveStep(idx: number) {
  if (draft.steps.length <= 1) {
    toast.error('至少需要保留一个步骤')
    return
  }
  const step = draft.steps[idx]!
  const refs = countIncomingRefs(draft.steps, step.id)
  if (refs > 0) {
    pendingDeleteIndex.value = idx
    deleteDialogOpen.value = true
    return
  }
  executeRemoveStep(idx)
}

function executeRemoveStep(idx: number) {
  const res = removeStepAt(draft.steps, idx)
  draft.steps = res.steps
  selectedStepIndex.value = Math.max(0, Math.min(idx, draft.steps.length - 1))
  pendingDeleteIndex.value = null
  deleteDialogOpen.value = false
  if (res.rewrittenRefs > 0) {
    toast.info(`已自动将 ${res.rewrittenRefs} 处跳转改为「${targetLabel(res.fallbackTarget, draft.steps)}」`)
  }
}

function handleChangeStepType(idx: number, newType: WorkflowStepType) {
  const step = draft.steps[idx]
  if (!step || step.type === newType)
    return
  draft.steps[idx] = changeStepType(step, newType)
}

function handleRenameStepId(idx: number, newId: string) {
  const current = draft.steps[idx]
  if (!current || current.id === newId)
    return
  const oldId = current.id
  if (draft.steps.some((s, i) => i !== idx && s.id === newId)) {
    toast.error(`步骤标识「${newId}」已存在，请换一个名称`)
    return
  }
  draft.steps = renameStepId(draft.steps, idx, newId)
  dagRef.value?.renameNodePosition(oldId, newId)
  toast.success('已同步更新所有指向该步骤的跳转')
}

function handleAddCase(idx: number) {
  const step = draft.steps[idx]
  if (!step)
    return
  if (!step.cases)
    step.cases = []
  step.cases.push({
    id: generateCaseId(step.cases.map(c => c.id)),
    match: 'contains',
    value: '',
    next: 'success',
  })
}

function handleRemoveCase(idx: number, caseIndex: number) {
  const step = draft.steps[idx]
  if (!step?.cases)
    return
  if (step.cases.length <= 1) {
    toast.error('至少保留一种回复情况')
    return
  }
  step.cases.splice(caseIndex, 1)
}

function handleAutoFix(idx: number) {
  draft.steps = autoFixStepBackJumps(draft.steps, idx)
  backendIssues.value = []
  toast.success(`已自动修复第 ${idx + 1} 步的跳转问题`)
}

function selectAndScroll(idx: number) {
  selectedStepIndex.value = idx
  nextTick(() => {
    const el = document.getElementById(`workflow-step-${idx}`)
    el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  })
}

function buildPayload(): WorkflowDraftPayload {
  return buildWorkflowPayload(draft)
}

async function runValidate(showSuccess = false): Promise<boolean> {
  backendIssues.value = []
  checkPassedNotice.value = false

  const currentLocalErrors = localIssues.value.filter(i => i.level === 'error')
  if (currentLocalErrors.length > 0) {
    if (showSuccess)
      toast.error(`还有 ${currentLocalErrors.length} 个问题需要处理`)
    const firstStep = currentLocalErrors.find(i => i.stepIndex !== null)?.stepIndex
    if (firstStep !== null && firstStep !== undefined)
      selectAndScroll(firstStep)
    return false
  }

  validating.value = true
  try {
    const res = await api.request<WorkflowValidationResponse>('/api/v1/workflows/validate', {
      method: 'POST',
      body: buildPayload(),
    })
    backendIssues.value = (res.errors || []).map(err => translateBackendError(err, draft.steps))
    tomlPreview.value = res.toml_preview || ''
    if (res.valid) {
      checkPassedNotice.value = true
      if (showSuccess)
        toast.success('流程检查通过，可以保存')
      return true
    }
    if (showSuccess && backendIssues.value.length)
      toast.error(backendIssues.value[0]!.message)
    return false
  }
  catch (err) {
    toast.error(extractErrorMessage(err, '检查失败'))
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
    const res = await api.request<{ reachable: boolean, display_label?: string, message: string }>(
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
    toast.error('请先修正标红的问题后再保存')
    return
  }
  saving.value = true
  try {
    const payload = buildPayload()
    if (props.isNew) {
      await api.request('/api/v1/workflows', { method: 'POST', body: payload })
      snapshot.value = makeSnapshot()
      skipLeaveConfirm.value = true
      toast.success('工作流已创建并生效')
      await navigateTo(`/workflows/${payload.id}`)
    }
    else {
      await api.request(`/api/v1/workflows/${payload.id}`, { method: 'PUT', body: payload })
      snapshot.value = makeSnapshot()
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

function toggleMobileGraph() {
  mobileGraphExpanded.value = !mobileGraphExpanded.value
  if (mobileGraphExpanded.value) {
    nextTick(() => dagRef.value?.fitView(120))
  }
}
</script>

<template>
  <div class="space-y-4">
    <!-- 顶部操作条 -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex flex-wrap items-center gap-2 min-w-0">
        <NuxtLink to="/workflows">
          <Button variant="ghost" size="sm" class="gap-1 px-2">
            <Icon name="i-lucide-arrow-left" class="w-4 h-4" />
            返回列表
          </Button>
        </NuxtLink>
        <Button type="button" variant="outline" size="sm" class="h-8 gap-1 text-xs" @click="requestOpenTemplatePicker">
          <Icon name="i-lucide-layout-template" class="w-3.5 h-3.5" />
          换个模板
        </Button>
        <span class="text-sm font-semibold truncate max-w-[200px] sm:max-w-[320px]">
          {{ isNew ? (draft.name || '新建工作流') : (draft.name || draft.id) }}
        </span>
        <Badge v-if="isDirty" variant="outline" class="text-xs border-warning text-warning">
          未保存
        </Badge>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <DropdownMenu>
          <DropdownMenuTrigger as-child>
            <Button type="button" variant="outline" size="sm" class="gap-1">
              更多
              <MoreHorizontal class="w-3.5 h-3.5" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" class="w-44">
            <DropdownMenuItem class="text-xs cursor-pointer" @select="openTomlPreview">
              <Icon name="i-lucide-file-code-2" class="w-3.5 h-3.5 mr-2" />
              查看配置（TOML）
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>

        <Button type="button" variant="outline" size="sm" :disabled="validating" @click="runValidate(true)">
          {{ validating ? '检查中...' : '检查流程' }}
        </Button>
        <Button type="button" size="sm" :disabled="saving" @click="handleSave">
          {{ saving ? '保存中...' : (draft.enabled ? '保存并启用' : '保存修改') }}
        </Button>
      </div>
    </div>

    <!-- 校验问题 / 通过提示 -->
    <div
      v-if="errorIssues.length"
      class="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs space-y-1.5"
      role="alert"
    >
      <div class="font-semibold text-destructive">
        还有 {{ errorIssues.length }} 个问题需要处理才能保存
      </div>
      <div v-for="err in errorIssues" :key="err.id" class="flex flex-wrap items-center gap-1.5 text-destructive">
        <button
          v-if="err.stepIndex !== null"
          type="button"
          class="font-medium underline underline-offset-2 hover:opacity-80"
          @click="selectAndScroll(err.stepIndex)"
        >
          第 {{ err.stepIndex + 1 }} 步
        </button>
        <span v-else class="font-medium">基础配置</span>
        <span>：{{ err.message }}</span>
        <button
          v-if="err.fixAction === 'back-jump' && err.stepIndex !== null"
          type="button"
          class="text-primary underline ml-1 hover:opacity-80"
          @click="handleAutoFix(err.stepIndex)"
        >
          自动修复
        </button>
      </div>
    </div>

    <div
      v-else-if="checkPassedNotice"
      class="rounded-lg border border-success/40 bg-success/10 px-4 py-2.5 text-xs text-success flex items-center gap-2"
    >
      <Icon name="i-lucide-check-circle-2" class="w-4 h-4 shrink-0" />
      <span>流程检查通过，可以保存</span>
    </div>

    <div
      v-if="warningIssues.length && !errorIssues.length"
      class="rounded-lg border border-warning/40 bg-warning/10 px-4 py-2.5 text-xs text-warning space-y-1"
    >
      <div v-for="warn in warningIssues" :key="warn.id" class="flex flex-wrap items-center gap-1.5">
        <button
          v-if="warn.stepIndex !== null"
          type="button"
          class="font-medium underline underline-offset-2"
          @click="selectAndScroll(warn.stepIndex)"
        >
          第 {{ warn.stepIndex + 1 }} 步
        </button>
        <span>：{{ warn.message }}</span>
      </div>
    </div>

    <!-- 主布局：宽屏左 5 右 7；窄屏顶部可折叠单一流程图实例 -->
    <div class="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
      <!-- 右侧流程图（窄屏置于上方并支持折叠） -->
      <div class="order-1 xl:order-2 xl:col-span-7 min-w-0 space-y-2">
        <div class="xl:hidden">
          <Button
            type="button"
            variant="outline"
            size="sm"
            class="w-full justify-between text-xs"
            @click="toggleMobileGraph"
          >
            <span class="inline-flex items-center gap-1.5">
              <Icon name="i-lucide-git-branch" class="w-3.5 h-3.5" />
              {{ mobileGraphExpanded ? '收起流程图' : '展开流程图' }}
            </span>
            <ChevronDown class="w-4 h-4 transition-transform" :class="mobileGraphExpanded ? 'rotate-180' : ''" />
          </Button>
        </div>

        <div v-show="mobileGraphExpanded" class="xl:!block">
          <WorkflowsWorkflowDagPreview
            ref="dagRef"
            :steps="draft.steps"
            :selected-index="selectedStepIndex"
            :issues="allIssues"
            :workflow-id="isNew ? '' : draft.id"
            @select="selectAndScroll"
          />
        </div>
      </div>

      <!-- 左侧编辑表单 -->
      <div class="order-2 xl:order-1 xl:col-span-5 space-y-4 min-w-0">
        <!-- ① 基本信息与时间 -->
        <Card>
          <CardHeader class="pb-3 flex flex-row items-center justify-between gap-2 space-y-0">
            <CardTitle class="text-sm font-semibold">
              ① 和谁对话、什么时候运行
            </CardTitle>
            <label class="inline-flex items-center gap-2 text-xs cursor-pointer shrink-0">
              <Switch v-model:model-value="draft.enabled" />
              <span>{{ draft.enabled ? '已启用' : '已停用' }}</span>
            </label>
          </CardHeader>

          <CardContent class="space-y-3 text-xs">
            <div class="space-y-1">
              <Label for="wf-name" class="text-xs text-muted-foreground">显示名称</Label>
              <Input
                id="wf-name"
                :model-value="draft.name"
                placeholder="例如：每日签到"
                class="h-9 text-xs"
                @update:model-value="onNameInput"
              />
            </div>

            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div class="space-y-1">
                <Label class="text-xs text-muted-foreground">用哪个 Telegram 账号</Label>
                <Select v-if="accounts.length" v-model="draft.account_id">
                  <SelectTrigger size="sm" aria-label="选择执行账号" class="w-full h-9 text-xs bg-background">
                    <SelectValue placeholder="请选择账号" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem v-for="acc in accounts" :key="acc.id" :value="acc.id" class="text-xs">
                      {{ acc.display_name || acc.id }}（{{ statusLabel(acc.session_status) }}）
                    </SelectItem>
                  </SelectContent>
                </Select>

                <div
                  v-else-if="accountsLoaded"
                  class="rounded-md border border-dashed border-warning/60 bg-warning/10 p-2.5 space-y-1.5"
                >
                  <p class="text-xs text-foreground">
                    还没有可用的 Telegram 账号
                  </p>
                  <NuxtLink to="/accounts">
                    <Button type="button" variant="outline" size="sm" class="h-7 text-xs">
                      前往添加账号
                    </Button>
                  </NuxtLink>
                </div>
                <div v-else class="h-9 rounded-md border bg-muted/40 animate-pulse" />
              </div>

              <div class="space-y-1">
                <Label for="wf-target" class="text-xs text-muted-foreground">对话的机器人</Label>
                <div class="flex gap-1.5">
                  <Input
                    id="wf-target"
                    v-model="draft.target"
                    placeholder="@checkin_bot"
                    class="font-mono h-9 text-xs flex-1 min-w-0"
                  />
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    class="h-9 shrink-0 px-2.5"
                    :disabled="testingTarget"
                    @click="testTarget"
                  >
                    {{ testingTarget ? '检测中' : '测试' }}
                  </Button>
                </div>
                <p class="text-xs text-muted-foreground">
                  在 Telegram 机器人资料页查看 @ 开头的用户名
                </p>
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
              <Label class="text-xs text-muted-foreground">每天几点运行</Label>
              <div class="flex flex-wrap items-center gap-1.5">
                <span
                  v-for="(t, i) in draft.times"
                  :key="`${t}-${i}`"
                  class="inline-flex items-center gap-1 pl-2.5 pr-1 h-8 rounded-md border bg-background font-mono text-xs"
                >
                  {{ t }}
                  <button
                    type="button"
                    class="h-6 w-5 inline-flex items-center justify-center rounded text-muted-foreground hover:text-destructive"
                    :aria-label="`移除时间 ${t}`"
                    @click="removeTime(i)"
                  >
                    ×
                  </button>
                </span>
                <input
                  v-model="newTime"
                  type="time"
                  aria-label="新增运行时间"
                  class="h-8 rounded-md border border-input bg-background px-2 font-mono text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  @keydown.enter.prevent="addTime"
                >
                <Button type="button" variant="outline" size="sm" class="h-8 text-xs" @click="addTime">
                  + 添加时间
                </Button>
              </div>
            </div>

            <Collapsible v-model:open="basicAdvancedOpen" class="pt-2 border-t border-border/60">
              <CollapsibleTrigger class="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
                <ChevronDown class="w-3.5 h-3.5 transition-transform" :class="basicAdvancedOpen ? 'rotate-180' : ''" />
                高级设置（工作流标识与备注）
              </CollapsibleTrigger>
              <CollapsibleContent class="pt-2.5 space-y-2.5">
                <div class="space-y-1">
                  <Label for="wf-id" class="text-xs text-muted-foreground">
                    工作流标识 ID（{{ isNew ? '自动生成，可按需修改' : '创建后不可修改' }}）
                  </Label>
                  <Input
                    id="wf-id"
                    :model-value="draft.id"
                    :disabled="!isNew"
                    placeholder="daily-checkin"
                    class="font-mono h-8 text-xs"
                    @update:model-value="onManualIdInput"
                  />
                </div>
                <div class="space-y-1">
                  <Label for="wf-desc" class="text-xs text-muted-foreground">备注说明（可选）</Label>
                  <Input
                    id="wf-desc"
                    v-model="draft.description"
                    placeholder="例如：每天早上自动签到的主任务"
                    class="h-8 text-xs"
                  />
                </div>
              </CollapsibleContent>
            </Collapsible>
          </CardContent>
        </Card>

        <!-- ② 执行步骤 -->
        <div class="space-y-1.5">
          <div class="flex flex-wrap items-center justify-between gap-2 px-0.5">
            <h2 class="text-sm font-semibold">
              ② 一步步要做什么
            </h2>
            <span class="text-xs text-muted-foreground">
              点分割线中的 + 插入 · 点右侧方块定位
            </span>
          </div>

          <InsertStepDivider :index="0" :total-steps="draft.steps.length" @insert="handleInsertStep" />

          <draggable
            v-model="draft.steps"
            item-key="id"
            handle=".drag-handle"
            class="space-y-1.5"
          >
            <template #item="{ element: step, index: idx }">
              <div class="space-y-1.5">
                <StepCard
                  :step="step"
                  :index="idx"
                  :total-steps="draft.steps.length"
                  :steps="draft.steps"
                  :selected="selectedStepIndex === idx"
                  :issues="issuesForStep(idx)"
                  @select="selectedStepIndex = idx"
                  @move="delta => handleMoveStep(idx, delta)"
                  @remove="requestRemoveStep(idx)"
                  @change-type="newType => handleChangeStepType(idx, newType)"
                  @rename-id="newId => handleRenameStepId(idx, newId)"
                  @add-case="handleAddCase(idx)"
                  @remove-case="ci => handleRemoveCase(idx, ci)"
                  @auto-fix="handleAutoFix(idx)"
                />
                <InsertStepDivider
                  :index="idx + 1"
                  :total-steps="draft.steps.length"
                  @insert="handleInsertStep"
                />
              </div>
            </template>
          </draggable>
        </div>
      </div>
    </div>

    <!-- 模板选择弹窗 -->
    <TemplatePicker v-model:open="templatePickerOpen" @select="applyTemplate" />

    <!-- 切换模板二次确认 -->
    <AlertDialog v-model:open="confirmTemplateOpen">
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>确定要换个模板吗？</AlertDialogTitle>
          <AlertDialogDescription>
            套用新模板会替换当前已编辑的步骤内容，未保存的修改将会丢失。
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>取消</AlertDialogCancel>
          <AlertDialogAction @click="confirmSwitchTemplate">
            继续选择模板
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>

    <!-- 删除被引用步骤确认 -->
    <AlertDialog v-model:open="deleteDialogOpen">
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>删除第 {{ pendingDeleteInfo?.stepNumber }} 步？</AlertDialogTitle>
          <AlertDialogDescription v-if="pendingDeleteInfo">
            有 {{ pendingDeleteInfo.refs }} 处会跳到这一步。删除后，这些跳转将自动改为「{{ pendingDeleteInfo.fallbackText }}」。
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel @click="pendingDeleteIndex = null">
            取消
          </AlertDialogCancel>
          <AlertDialogAction
            class="bg-destructive text-white hover:bg-destructive/90"
            @click="pendingDeleteIndex !== null && executeRemoveStep(pendingDeleteIndex)"
          >
            确认删除并改写跳转
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>

    <!-- 配置文本预览弹窗 -->
    <Dialog v-model:open="tomlDialogOpen">
      <DialogContent class="max-w-2xl">
        <DialogHeader>
          <DialogTitle>配置预览（TOML）</DialogTitle>
          <DialogDescription>可直接用于配置文件备份或迁移。</DialogDescription>
        </DialogHeader>
        <pre class="rounded-md border bg-muted/40 p-4 text-xs font-mono overflow-x-auto max-h-[60vh]">{{ tomlPreview || '请先修正配置问题后再查看' }}</pre>
      </DialogContent>
    </Dialog>
  </div>
</template>
