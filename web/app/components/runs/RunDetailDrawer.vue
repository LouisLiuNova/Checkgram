<script setup lang="ts">
import type { WorkflowRunDetail } from '~/types/api'
import { formatDateTime, formatDuration, statusColorClass, statusLabel } from '~/lib/format'

const props = defineProps<{
  open: boolean
  runId: string | null
  timezone?: string
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  'cancelled': [runId: string]
}>()

const api = useApi()
const eventStream = useEventStream()

const detail = ref<WorkflowRunDetail | null>(null)
const loading = ref(false)
const errorMsg = ref('')
const cancelling = ref(false)

async function loadDetail() {
  if (!props.runId)
    return
  loading.value = true
  errorMsg.value = ''
  try {
    detail.value = await api.request<WorkflowRunDetail>(`/api/v1/runs/${props.runId}`)
  }
  catch (err) {
    errorMsg.value = extractErrorMessage(err, '加载执行详情失败')
  }
  finally {
    loading.value = false
  }
}

watch(
  () => [props.open, props.runId],
  ([isOpen, id]) => {
    if (isOpen && id)
      loadDetail()
  },
)

watch(
  () => eventStream.lastRunEvent.value,
  (incoming) => {
    if (!incoming || !props.open || !detail.value || incoming.data.run_id !== detail.value.id)
      return
    const exists = detail.value.events.some(e => e.id === incoming.data.event.id)
    if (!exists)
      detail.value.events.push(incoming.data.event)
  },
)

watch(
  () => eventStream.lastRunUpdate.value,
  (incoming) => {
    if (!incoming || !props.open || !props.runId || incoming.data.run_id !== props.runId)
      return
    loadDetail()
  },
)

async function handleCancel() {
  if (!detail.value)
    return
  cancelling.value = true
  try {
    await api.request(`/api/v1/runs/${detail.value.id}/cancel`, { method: 'POST' })
    emit('cancelled', detail.value.id)
    await loadDetail()
  }
  catch (err) {
    errorMsg.value = extractErrorMessage(err, '取消失败')
  }
  finally {
    cancelling.value = false
  }
}
</script>

<template>
  <Sheet :open="open" @update:open="emit('update:open', $event)">
    <SheetContent class="w-full sm:max-w-lg flex flex-col p-0">
      <SheetHeader class="px-5 py-4 border-b">
        <SheetTitle class="text-base">
          {{ detail ? `${detail.workflow_name} · 执行详情` : '执行详情' }}
        </SheetTitle>
        <SheetDescription class="text-xs font-mono">
          {{ detail ? `${detail.account_id} · ${formatDateTime(detail.created_at, timezone)}` : '查看运行结果与步骤记录' }}
        </SheetDescription>
      </SheetHeader>

      <div class="flex-1 overflow-y-auto p-5 space-y-4 text-xs">
        <div v-if="loading && !detail" class="py-10 text-center text-muted-foreground">
          加载中...
        </div>

        <div v-else-if="errorMsg" class="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-destructive">
          {{ errorMsg }}
        </div>

        <template v-else-if="detail">
          <div class="grid grid-cols-2 gap-3 rounded-lg bg-muted/60 p-3.5">
            <div>
              <div class="text-muted-foreground">
                当前状态
              </div>
              <div class="mt-1.5">
                <span class="inline-flex items-center px-2 py-0.5 rounded-full border font-medium whitespace-nowrap" :class="statusColorClass(detail.status)">
                  {{ statusLabel(detail.status) }}
                </span>
              </div>
            </div>
            <div>
              <div class="text-muted-foreground">
                结果说明
              </div>
              <div class="mt-1.5 font-medium">
                {{ detail.reason ? statusLabel(detail.reason) : '-' }}
              </div>
            </div>
            <div>
              <div class="text-muted-foreground">
                尝试次数
              </div>
              <div class="mt-1 font-mono tabular-nums">
                {{ detail.attempts }} 次
              </div>
            </div>
            <div>
              <div class="text-muted-foreground">
                总耗时
              </div>
              <div class="mt-1 font-mono tabular-nums">
                {{ formatDuration(detail.duration_ms) }}
              </div>
            </div>
          </div>

          <div v-if="detail.status === 'queued'" class="flex justify-end">
            <Button variant="outline" size="sm" :disabled="cancelling" @click="handleCancel">
              {{ cancelling ? '取消中...' : '取消排队任务' }}
            </Button>
          </div>

          <div class="space-y-2">
            <div class="font-semibold text-sm">
              执行记录
            </div>
            <div v-if="!detail.events.length" class="py-6 text-center text-muted-foreground border border-dashed rounded-md">
              暂无步骤记录
            </div>
            <div v-else class="space-y-2">
              <div
                v-for="evt in detail.events"
                :key="evt.id"
                class="rounded-md border bg-background p-3 space-y-1"
              >
                <div class="flex items-center justify-between gap-2">
                  <span class="font-mono font-medium">{{ evt.step_id }} · {{ evt.action }}</span>
                  <span class="text-muted-foreground font-mono tabular-nums shrink-0">
                    {{ formatDateTime(evt.created_at, timezone).slice(-8) }}
                  </span>
                </div>
                <div class="flex items-center justify-between gap-2">
                  <span class="text-muted-foreground truncate">{{ evt.message }}</span>
                  <span class="inline-flex items-center px-1.5 py-0.5 rounded border text-xs whitespace-nowrap shrink-0" :class="statusColorClass(evt.result)">
                    {{ statusLabel(evt.result) }}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </template>
      </div>
    </SheetContent>
  </Sheet>
</template>
