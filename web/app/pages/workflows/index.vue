<script setup lang="ts">
import type { WorkflowItem } from '~/types/api'
import { toast } from 'vue-sonner'
import { formatShortTime, statusColorClass, statusLabel } from '~/lib/format'

const api = useApi()
const workflows = ref<WorkflowItem[]>([])
const loading = ref(true)
const errorMsg = ref('')
const importOpen = ref(false)
const runningId = ref<string | null>(null)

async function loadWorkflows() {
  loading.value = true
  errorMsg.value = ''
  try {
    workflows.value = await api.request<WorkflowItem[]>('/api/v1/workflows')
  }
  catch (err) {
    errorMsg.value = extractErrorMessage(err, '加载工作流失败')
  }
  finally {
    loading.value = false
  }
}

onMounted(() => {
  loadWorkflows()
})

async function toggleEnabled(wf: WorkflowItem, enabled: boolean) {
  try {
    const res = await api.request<{ enabled: boolean; next_run_at: string | null }>(
      `/api/v1/workflows/${wf.id}/toggle`,
      { method: 'PATCH', body: { enabled } },
    )
    wf.enabled = res.enabled
    wf.next_run_at = res.next_run_at
    toast.success(enabled ? `已启用「${wf.name}」` : `已停用「${wf.name}」`)
  }
  catch (err) {
    toast.error(extractErrorMessage(err, '切换状态失败'))
  }
}

async function triggerRun(wf: WorkflowItem) {
  runningId.value = wf.id
  try {
    const res = await api.request<{ run_id: string }>(`/api/v1/workflows/${wf.id}/run`, {
      method: 'POST',
    })
    toast.success(`已加入执行队列`, {
      action: {
        label: '查看记录',
        onClick: () => navigateTo({ path: '/runs', query: { run: res.run_id } }),
      },
    })
  }
  catch (err) {
    toast.error(extractErrorMessage(err, '触发失败'))
  }
  finally {
    runningId.value = null
  }
}

async function removeWorkflow(wf: WorkflowItem) {
  if (!confirm(`确定删除工作流「${wf.name}」吗？`))
    return
  try {
    await api.request(`/api/v1/workflows/${wf.id}`, { method: 'DELETE' })
    toast.success(`已删除「${wf.name}」`)
    await loadWorkflows()
  }
  catch (err) {
    toast.error(extractErrorMessage(err, '删除失败'))
  }
}

function exportConfig() {
  window.open('/api/v1/config/export-toml', '_blank')
}
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <p class="text-xs text-muted-foreground">
        管理定时任务、启用状态与即时试跑，保存后立即生效。
      </p>
      <div class="flex flex-wrap items-center gap-2">
        <Button variant="outline" size="sm" @click="importOpen = true">
          导入配置
        </Button>
        <Button variant="outline" size="sm" @click="exportConfig">
          导出配置
        </Button>
        <NuxtLink to="/workflows/new">
          <Button size="sm" class="gap-1.5">
            <Icon name="i-lucide-plus" class="w-4 h-4" />
            新建工作流
          </Button>
        </NuxtLink>
      </div>
    </div>

    <div v-if="errorMsg" class="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs text-destructive">
      {{ errorMsg }}
    </div>

    <div v-if="loading" class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
      <Card v-for="i in 3" :key="i" class="p-4 h-44 animate-pulse bg-muted/50" />
    </div>

    <Card v-else-if="!workflows.length" class="py-14 text-center space-y-3">
      <p class="text-sm text-muted-foreground">
        还没有任何工作流
      </p>
      <div class="flex justify-center gap-2">
        <Button variant="outline" size="sm" @click="importOpen = true">
          导入现有配置
        </Button>
        <NuxtLink to="/workflows/new">
          <Button size="sm">
            创建第一个工作流
          </Button>
        </NuxtLink>
      </div>
    </Card>

    <div v-else class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
      <Card v-for="wf in workflows" :key="wf.id" class="p-4 flex flex-col gap-3">
        <div class="flex items-start justify-between gap-2">
          <div class="min-w-0">
            <NuxtLink :to="`/workflows/${wf.id}`" class="font-semibold text-sm hover:text-primary truncate block">
              {{ wf.name }}
            </NuxtLink>
            <div class="text-xs font-mono text-muted-foreground truncate">
              {{ wf.target }}
            </div>
          </div>
          <Switch :model-value="wf.enabled" @update:model-value="toggleEnabled(wf, Boolean($event))" />
        </div>

        <div class="space-y-1.5 text-xs">
          <div class="flex items-center justify-between gap-2">
            <span class="text-muted-foreground">执行账号</span>
            <span class="inline-flex items-center gap-1.5 font-mono">
              <span class="w-1.5 h-1.5 rounded-full" :class="wf.account_session_status === 'ready' ? 'bg-success' : 'bg-destructive'" />
              {{ wf.account_id }}
            </span>
          </div>
          <div class="flex items-center justify-between gap-2">
            <span class="text-muted-foreground">触发时间</span>
            <span class="font-mono">{{ wf.times.join(' / ') }}</span>
          </div>
          <div class="flex items-center justify-between gap-2">
            <span class="text-muted-foreground">下次运行</span>
            <span class="font-mono tabular-nums">{{ wf.enabled && wf.next_run_at ? formatShortTime(wf.next_run_at) : '已停用' }}</span>
          </div>
          <div class="flex items-center justify-between gap-2">
            <span class="text-muted-foreground">最近结果</span>
            <span v-if="wf.last_run" class="inline-flex items-center px-2 py-0.5 rounded-full border font-medium whitespace-nowrap" :class="statusColorClass(wf.last_run.status)">
              {{ statusLabel(wf.last_run.status) }}
            </span>
            <span v-else class="text-muted-foreground">暂无记录</span>
          </div>
        </div>

        <div class="flex items-center gap-2 pt-2 border-t mt-auto">
          <Button variant="outline" size="sm" class="flex-1 h-8 text-xs" :disabled="runningId === wf.id" @click="triggerRun(wf)">
            {{ runningId === wf.id ? '触发中...' : '立即试跑' }}
          </Button>
          <NuxtLink :to="`/workflows/${wf.id}`" class="flex-1">
            <Button variant="secondary" size="sm" class="w-full h-8 text-xs">
              编辑流程
            </Button>
          </NuxtLink>
          <Button variant="ghost" size="icon" class="h-8 w-8 text-destructive hover:text-destructive" aria-label="删除工作流" @click="removeWorkflow(wf)">
            <Icon name="i-lucide-trash-2" class="w-3.5 h-3.5" />
          </Button>
        </div>
      </Card>
    </div>

    <WorkflowsTomlImportModal v-model:open="importOpen" @imported="loadWorkflows" />
  </div>
</template>
