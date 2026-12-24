<script setup lang="ts">
import type { WorkflowItem, WorkflowRunItem } from '~/types/api'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '~/components/ui/select'
import { formatDuration, formatShortTime, statusColorClass, statusLabel } from '~/lib/format'

const route = useRoute()
const api = useApi()
const eventStream = useEventStream()

const items = ref<WorkflowRunItem[]>([])
const total = ref(0)
const loading = ref(true)
const errorMsg = ref('')
const workflows = ref<WorkflowItem[]>([])

const ALL_FILTER = '__all__'

const filters = reactive({
  workflow_id: typeof route.query.workflow_id === 'string' ? route.query.workflow_id : '',
  status: typeof route.query.status === 'string' ? route.query.status : '',
  trigger_type: typeof route.query.trigger_type === 'string' ? route.query.trigger_type : '',
  offset: 0,
  limit: 20,
})

const workflowFilter = computed({
  get: () => filters.workflow_id || ALL_FILTER,
  set: (val: string) => {
    filters.workflow_id = val === ALL_FILTER ? '' : val
  },
})

const statusFilter = computed({
  get: () => filters.status || ALL_FILTER,
  set: (val: string) => {
    filters.status = val === ALL_FILTER ? '' : val
  },
})

const triggerFilter = computed({
  get: () => filters.trigger_type || ALL_FILTER,
  set: (val: string) => {
    filters.trigger_type = val === ALL_FILTER ? '' : val
  },
})

const statusOptions = [
  { value: 'success', label: '成功', dotClass: 'bg-success' },
  { value: 'failure', label: '失败', dotClass: 'bg-destructive' },
  { value: 'running', label: '运行中', dotClass: 'bg-primary' },
  { value: 'queued', label: '排队中', dotClass: 'bg-warning' },
  { value: 'cancelled', label: '已取消', dotClass: 'bg-muted-foreground' },
]

const triggerOptions = [
  { value: 'scheduled', label: '定时执行' },
  { value: 'manual', label: '手动试跑' },
]

const drawerOpen = ref(false)
const activeRunId = ref<string | null>(typeof route.query.run === 'string' ? route.query.run : null)

async function loadRuns() {
  loading.value = true
  errorMsg.value = ''
  try {
    const res = await api.request<{ total: number; items: WorkflowRunItem[] }>('/api/v1/runs', {
      query: {
        workflow_id: filters.workflow_id || undefined,
        status: filters.status || undefined,
        trigger_type: filters.trigger_type || undefined,
        offset: filters.offset,
        limit: filters.limit,
      },
    })
    items.value = res.items
    total.value = res.total
  }
  catch (err) {
    errorMsg.value = extractErrorMessage(err, '加载执行记录失败')
  }
  finally {
    loading.value = false
  }
}

async function loadWorkflowOptions() {
  try {
    workflows.value = await api.request<WorkflowItem[]>('/api/v1/workflows')
  }
  catch {
    // ignore
  }
}

onMounted(() => {
  loadWorkflowOptions()
  loadRuns()
  if (activeRunId.value)
    drawerOpen.value = true
})

watch(
  () => [filters.workflow_id, filters.status, filters.trigger_type],
  () => {
    filters.offset = 0
    loadRuns()
  },
)

watch(
  () => eventStream.lastRunUpdate.value,
  () => {
    loadRuns()
  },
)

function openRun(runId: string) {
  activeRunId.value = runId
  drawerOpen.value = true
}

function prevPage() {
  if (filters.offset >= filters.limit) {
    filters.offset -= filters.limit
    loadRuns()
  }
}

function nextPage() {
  if (filters.offset + filters.limit < total.value) {
    filters.offset += filters.limit
    loadRuns()
  }
}
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <p class="text-xs text-muted-foreground">
        共 {{ total }} 条记录，点击任意行查看步骤明细。
      </p>
      <div class="flex flex-wrap items-center gap-2 text-xs">
        <Select v-model="workflowFilter">
          <SelectTrigger size="sm" aria-label="筛选工作流" class="min-w-[136px] bg-card text-xs">
            <SelectValue placeholder="全部工作流" />
          </SelectTrigger>
          <SelectContent align="end">
            <SelectItem :value="ALL_FILTER" class="text-xs">
              全部工作流
            </SelectItem>
            <SelectItem v-for="wf in workflows" :key="wf.id" :value="wf.id" class="text-xs">
              {{ wf.name }}
            </SelectItem>
          </SelectContent>
        </Select>

        <Select v-model="statusFilter">
          <SelectTrigger size="sm" aria-label="筛选状态" class="min-w-[116px] bg-card text-xs">
            <SelectValue placeholder="全部状态" />
          </SelectTrigger>
          <SelectContent align="end">
            <SelectItem :value="ALL_FILTER" class="text-xs">
              全部状态
            </SelectItem>
            <SelectItem v-for="opt in statusOptions" :key="opt.value" :value="opt.value" class="text-xs">
              <span class="size-1.5 rounded-full shrink-0" :class="opt.dotClass" aria-hidden="true" />
              <span>{{ opt.label }}</span>
            </SelectItem>
          </SelectContent>
        </Select>

        <Select v-model="triggerFilter">
          <SelectTrigger size="sm" aria-label="筛选触发方式" class="min-w-[116px] bg-card text-xs">
            <SelectValue placeholder="全部方式" />
          </SelectTrigger>
          <SelectContent align="end">
            <SelectItem :value="ALL_FILTER" class="text-xs">
              全部方式
            </SelectItem>
            <SelectItem v-for="opt in triggerOptions" :key="opt.value" :value="opt.value" class="text-xs">
              {{ opt.label }}
            </SelectItem>
          </SelectContent>
        </Select>
      </div>
    </div>

    <div v-if="errorMsg" class="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs text-destructive">
      {{ errorMsg }}
    </div>

    <Card class="overflow-hidden">
      <div class="overflow-x-auto">
        <table class="w-full text-xs border-collapse">
          <thead>
            <tr class="border-b bg-muted/40 text-muted-foreground text-left whitespace-nowrap">
              <th class="py-2.5 px-4 font-medium">
                工作流
              </th>
              <th class="py-2.5 px-3 font-medium">
                账号
              </th>
              <th class="py-2.5 px-3 font-medium">
                触发方式
              </th>
              <th class="py-2.5 px-3 font-medium">
                状态
              </th>
              <th class="py-2.5 px-3 font-medium">
                结果说明
              </th>
              <th class="py-2.5 px-3 font-medium">
                尝试 / 耗时
              </th>
              <th class="py-2.5 px-4 font-medium text-right">
                时间
              </th>
            </tr>
          </thead>
          <tbody class="divide-y">
            <tr v-if="loading && !items.length">
              <td colspan="7" class="py-10 text-center text-muted-foreground">
                加载中...
              </td>
            </tr>
            <tr v-else-if="!items.length">
              <td colspan="7" class="py-10 text-center text-muted-foreground">
                当前筛选条件下暂无执行记录
              </td>
            </tr>
            <tr
              v-for="run in items"
              :key="run.id"
              class="cursor-pointer hover:bg-muted/60 whitespace-nowrap transition-colors"
              @click="openRun(run.id)"
            >
              <td class="py-2.5 px-4 font-medium">
                {{ run.workflow_name }}
              </td>
              <td class="py-2.5 px-3 font-mono text-muted-foreground">
                {{ run.account_id }}
              </td>
              <td class="py-2.5 px-3">
                {{ run.trigger_type === 'scheduled' ? '定时' : '手动' }}
              </td>
              <td class="py-2.5 px-3">
                <span class="inline-flex items-center px-2 py-0.5 rounded-full border font-medium whitespace-nowrap" :class="statusColorClass(run.status)">
                  {{ statusLabel(run.status) }}
                </span>
              </td>
              <td class="py-2.5 px-3 text-muted-foreground">
                {{ run.reason ? statusLabel(run.reason) : '-' }}
              </td>
              <td class="py-2.5 px-3 font-mono tabular-nums">
                {{ run.attempts }} 次 · {{ formatDuration(run.duration_ms) }}
              </td>
              <td class="py-2.5 px-4 text-right font-mono tabular-nums text-muted-foreground">
                {{ formatShortTime(run.created_at) }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="total > filters.limit" class="flex items-center justify-between px-4 py-3 border-t text-xs">
        <span class="text-muted-foreground tabular-nums">
          显示 {{ filters.offset + 1 }} - {{ Math.min(total, filters.offset + filters.limit) }} / 共 {{ total }} 条
        </span>
        <div class="flex gap-2">
          <Button variant="outline" size="sm" class="h-7 text-xs" :disabled="filters.offset === 0" @click="prevPage">
            上一页
          </Button>
          <Button variant="outline" size="sm" class="h-7 text-xs" :disabled="filters.offset + filters.limit >= total" @click="nextPage">
            下一页
          </Button>
        </div>
      </div>
    </Card>

    <RunsRunDetailDrawer v-model:open="drawerOpen" :run-id="activeRunId" @cancelled="loadRuns" />
  </div>
</template>
