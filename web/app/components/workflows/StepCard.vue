<script setup lang="ts">
import type { WorkflowStep } from '~/types/api'
import type { WorkflowIssue } from '~/utils/workflow/check'
import type { WorkflowStepType } from '~/utils/workflow/model'
import { ChevronDown, Info } from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from '~/components/ui/collapsible'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '~/components/ui/select'
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '~/components/ui/tooltip'
import { STEP_TYPE_COLORS, STEP_TYPE_LABELS } from '~/utils/workflow/model'
import CaseRow from './CaseRow.vue'
import TargetSelect from './TargetSelect.vue'

const props = defineProps<{
  step: WorkflowStep
  index: number
  totalSteps: number
  steps: WorkflowStep[]
  selected: boolean
  issues: WorkflowIssue[]
}>()

const emit = defineEmits<{
  'select': []
  'move': [delta: number]
  'remove': []
  'change-type': [newType: WorkflowStepType]
  'rename-id': [newId: string]
  'add-case': []
  'remove-case': [caseIndex: number]
  'auto-fix': []
}>()

const advancedOpen = ref(false)
const editingId = ref(props.step.id)

watch(
  () => props.step.id,
  (val) => {
    editingId.value = val
  },
)

const hasError = computed(() => props.issues.some(i => i.level === 'error'))
const hasWarning = computed(() => !hasError.value && props.issues.some(i => i.level === 'warning'))
const errorCount = computed(() => props.issues.filter(i => i.level === 'error').length)
const canFix = computed(() => props.issues.some(i => i.fixAction === 'back-jump'))

function caseHasError(caseIndex: number): boolean {
  return props.issues.some(i => i.level === 'error' && i.caseIndex === caseIndex)
}

function commitStepId() {
  const trimmed = editingId.value.trim()
  if (!trimmed) {
    editingId.value = props.step.id
    return
  }
  if (trimmed !== props.step.id)
    emit('rename-id', trimmed)
}

function updateTimeout(value: string | number) {
  const num = Number(value)
  props.step.timeout = Number.isFinite(num) && num > 0 ? Math.floor(num) : null
}
</script>

<template>
  <Card
    :id="`workflow-step-${index}`"
    class="relative overflow-hidden p-3.5 pl-4 space-y-2.5 text-xs transition-all cursor-pointer"
    :class="[
      hasError ? 'border-destructive ring-1 ring-destructive/60' : selected ? 'border-primary ring-1 ring-primary' : hasWarning ? 'border-warning' : '',
    ]"
    @click="emit('select')"
  >
    <!-- 左侧类型色条 -->
    <span
      class="absolute left-0 top-0 bottom-0 w-1"
      :style="{ backgroundColor: STEP_TYPE_COLORS[step.type] }"
    />

    <!-- 卡片头部 -->
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div class="flex items-center gap-2 min-w-0">
        <button
          type="button"
          class="drag-handle cursor-grab active:cursor-grabbing text-muted-foreground hover:text-foreground"
          title="拖拽排序"
          aria-label="拖拽排序"
          @click.stop
        >
          <Icon name="i-lucide-grip-vertical" class="w-4 h-4" />
        </button>
        <span class="font-semibold text-foreground text-xs sm:text-sm">
          第 {{ index + 1 }} 步 · {{ STEP_TYPE_LABELS[step.type] }}
        </span>
        <Badge v-if="errorCount" variant="destructive" class="text-xs px-1.5 py-0 h-5">
          {{ errorCount }} 个问题
        </Badge>
        <Badge v-else-if="hasWarning" variant="outline" class="text-xs px-1.5 py-0 h-5 border-warning text-warning">
          未被到达
        </Badge>
      </div>

      <div class="flex items-center gap-1 shrink-0">
        <Button
          type="button"
          variant="outline"
          size="icon"
          class="h-7 w-7"
          :disabled="index === 0"
          aria-label="上移"
          title="上移"
          @click.stop="emit('move', -1)"
        >
          <Icon name="i-lucide-arrow-up" class="w-3.5 h-3.5" />
        </Button>
        <Button
          type="button"
          variant="outline"
          size="icon"
          class="h-7 w-7"
          :disabled="index === totalSteps - 1"
          aria-label="下移"
          title="下移"
          @click.stop="emit('move', 1)"
        >
          <Icon name="i-lucide-arrow-down" class="w-3.5 h-3.5" />
        </Button>
        <Button
          type="button"
          variant="outline"
          size="icon"
          class="h-7 w-7 text-destructive hover:text-destructive"
          aria-label="删除步骤"
          title="删除步骤"
          @click.stop="emit('remove')"
        >
          <Icon name="i-lucide-trash-2" class="w-3.5 h-3.5" />
        </Button>
      </div>
    </div>

    <!-- send 句子式编辑 -->
    <div v-if="step.type === 'send'" class="space-y-2 pt-0.5">
      <div class="flex flex-wrap items-center gap-2">
        <span class="text-muted-foreground">给机器人发送</span>
        <Input
          :model-value="step.text ?? ''"
          placeholder="例如 /checkin"
          aria-label="发送内容"
          class="h-8 w-44 sm:w-52 font-mono text-xs"
          @update:model-value="val => (step.text = String(val ?? ''))"
        />
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <span class="text-muted-foreground">发完以后</span>
        <TargetSelect
          :model-value="step.next"
          :steps="steps"
          :current-step-index="index"
          trigger-class="flex-1 min-w-[180px]"
          aria-label="发完以后跳转目标"
          @update:model-value="val => (step.next = val || 'success')"
        />
      </div>
    </div>

    <!-- wait / click 句子式编辑 -->
    <div v-else class="space-y-2 pt-0.5">
      <div v-if="step.type === 'click'" class="flex flex-wrap items-center gap-1.5 leading-relaxed">
        <span class="text-muted-foreground">点击上一条消息里文字</span>
        <Select
          :model-value="step.button_match || 'exact'"
          @update:model-value="val => (step.button_match = val === 'contains' ? 'contains' : 'exact')"
        >
          <SelectTrigger size="sm" aria-label="按钮文字匹配方式" class="w-[84px] text-xs bg-background">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="exact" class="text-xs">
              完全是
            </SelectItem>
            <SelectItem value="contains" class="text-xs">
              包含
            </SelectItem>
          </SelectContent>
        </Select>
        <Input
          :model-value="step.text ?? ''"
          placeholder="按钮上的字"
          aria-label="按钮文字"
          class="h-8 w-32 text-xs"
          @update:model-value="val => (step.text = String(val ?? ''))"
        />
        <span class="text-muted-foreground">的按钮，然后看回复：</span>
      </div>

      <div v-else class="flex flex-wrap items-center gap-1.5">
        <span class="text-muted-foreground">等机器人回复，最多等</span>
        <Input
          :model-value="step.timeout ?? 30"
          type="number"
          min="1"
          aria-label="等待超时秒数"
          class="h-8 w-16 font-mono text-xs"
          @update:model-value="updateTimeout"
        />
        <span class="text-muted-foreground">秒，然后看回复：</span>
      </div>

      <!-- 回复判断行 -->
      <div class="space-y-1.5">
        <CaseRow
          v-for="(c, ci) in step.cases || []"
          :key="`${step.id}-case-${ci}`"
          :item="c"
          :index="ci"
          :steps="steps"
          :current-step-index="index"
          :can-delete="(step.cases?.length || 0) > 1"
          :has-error="caseHasError(ci)"
          @update:match="val => (c.match = val)"
          @update:value="val => (c.value = val)"
          @update:next="val => (c.next = val || 'success')"
          @remove="emit('remove-case', ci)"
        />

        <button
          type="button"
          class="text-xs text-primary hover:underline pl-1"
          @click.stop="emit('add-case')"
        >
          + 再加一种回复情况
        </button>

        <!-- 隐含失败规则明示 -->
        <div class="flex flex-wrap items-center gap-1.5 pl-1 pt-0.5 text-muted-foreground">
          <span>其他回复 →</span>
          <span class="font-medium text-destructive">结束：失败</span>
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger as-child>
                <button type="button" class="inline-flex text-muted-foreground hover:text-foreground" aria-label="规则说明" @click.stop>
                  <Info class="w-3.5 h-3.5" />
                </button>
              </TooltipTrigger>
              <TooltipContent class="max-w-xs text-xs">
                Checkgram 规定：收到机器人回复但未匹配以上任何一条情况时，统一记为失败。
              </TooltipContent>
            </Tooltip>
          </TooltipProvider>
        </div>

        <!-- wait 独有的超时跳转 -->
        <div v-if="step.type === 'wait'" class="flex flex-wrap items-center gap-1.5 pl-1 text-muted-foreground">
          <span>一直没回复 →</span>
          <TargetSelect
            :model-value="step.timeout_next"
            :steps="steps"
            :current-step-index="index"
            :allow-null="true"
            null-label="结束：失败（默认）"
            aria-label="超时后跳转目标"
            trigger-class="min-w-[160px]"
            @update:model-value="val => (step.timeout_next = val)"
          />
        </div>
      </div>
    </div>

    <!-- 内联问题提示 -->
    <div v-if="issues.length" class="space-y-1 rounded-md bg-destructive/10 px-2.5 py-2 text-xs">
      <div
        v-for="issue in issues"
        :key="issue.id"
        class="flex flex-wrap items-center justify-between gap-2"
        :class="issue.level === 'warning' ? 'text-warning' : 'text-destructive'"
      >
        <span>{{ issue.level === 'warning' ? '提示：' : '' }}{{ issue.message }}</span>
        <button
          v-if="issue.fixAction === 'back-jump'"
          type="button"
          class="text-primary underline hover:opacity-80 shrink-0"
          @click.stop="emit('auto-fix')"
        >
          {{ issue.fixLabel || '自动修复' }}
        </button>
      </div>
      <div v-if="canFix && issues.filter(i => i.fixAction === 'back-jump').length > 1" class="pt-0.5">
        <button type="button" class="text-primary underline hover:opacity-80" @click.stop="emit('auto-fix')">
          一键修复本步所有跳转问题
        </button>
      </div>
    </div>

    <!-- 高级设置（步骤标识 / 类型切换 / 单步超时） -->
    <Collapsible v-model:open="advancedOpen" class="pt-1 border-t border-border/60">
      <CollapsibleTrigger
        class="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition-colors"
        @click.stop
      >
        <ChevronDown class="w-3.5 h-3.5 transition-transform" :class="advancedOpen ? 'rotate-180' : ''" />
        高级设置
      </CollapsibleTrigger>
      <CollapsibleContent class="pt-2.5 space-y-2.5" @click.stop>
        <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          <div class="space-y-1">
            <Label class="text-xs text-muted-foreground">步骤类型</Label>
            <Select
              :model-value="step.type"
              @update:model-value="val => emit('change-type', val as WorkflowStepType)"
            >
              <SelectTrigger size="sm" aria-label="步骤类型" class="w-full text-xs bg-background">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="send" class="text-xs">
                  发送消息
                </SelectItem>
                <SelectItem value="wait" class="text-xs">
                  等待回复
                </SelectItem>
                <SelectItem value="click" class="text-xs">
                  点击按钮
                </SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div class="space-y-1">
            <Label class="text-xs text-muted-foreground">步骤标识（自动同步引用）</Label>
            <Input
              v-model="editingId"
              class="h-8 font-mono text-xs"
              aria-label="步骤标识"
              @blur="commitStepId"
              @keydown.enter.prevent="commitStepId"
            />
          </div>
          <div v-if="step.type !== 'wait'" class="space-y-1">
            <Label class="text-xs text-muted-foreground">单步超时（秒）</Label>
            <Input
              :model-value="step.timeout ?? 30"
              type="number"
              min="1"
              class="h-8 font-mono text-xs"
              aria-label="单步超时秒数"
              @update:model-value="updateTimeout"
            />
          </div>
        </div>
      </CollapsibleContent>
    </Collapsible>
  </Card>
</template>
