<script setup lang="ts">
import type { DashboardOverview } from '~/types/api'
import NumberFlow from '@number-flow/vue'
import { formatDuration, formatShortTime, statusColorClass, statusLabel } from '~/lib/format'

const api = useApi()
const eventStream = useEventStream()

const range = ref<'today' | '7d' | '14d' | '30d'>('7d')
const activityTab = ref<'recent' | 'ranking'>('recent')
const overview = ref<DashboardOverview | null>(null)
const loading = ref(true)
const errorMsg = ref('')

const drawerOpen = ref(false)
const activeRunId = ref<string | null>(null)

const nowTick = ref(Date.now())
let tickTimer: ReturnType<typeof setInterval> | null = null

async function loadOverview() {
  loading.value = true
  errorMsg.value = ''
  try {
    overview.value = await api.request<DashboardOverview>('/api/v1/dashboard/overview', {
      query: { range: range.value },
    })
  }
  catch (err) {
    errorMsg.value = extractErrorMessage(err, '加载总览数据失败')
  }
  finally {
    loading.value = false
  }
}

watch(range, () => {
  loadOverview()
})

watch(
  () => eventStream.lastRunUpdate.value,
  () => {
    loadOverview()
  },
)

onMounted(() => {
  loadOverview()
  tickTimer = setInterval(() => {
    nowTick.value = Date.now()
  }, 1000)
})

onBeforeUnmount(() => {
  if (tickTimer)
    clearInterval(tickTimer)
})

const countdownText = computed(() => {
  const next = overview.value?.scheduler?.next_trigger?.scheduled_at
  if (!next)
    return '暂无计划'
  const diffSec = Math.max(0, Math.floor((new Date(next).getTime() - nowTick.value) / 1000))
  const hh = String(Math.floor(diffSec / 3600)).padStart(2, '0')
  const mm = String(Math.floor((diffSec % 3600) / 60)).padStart(2, '0')
  const ss = String(diffSec % 60).padStart(2, '0')
  return `${hh}:${mm}:${ss}`
})

const summaryCounts = computed(() => {
  const stats = overview.value?.workflow_state_stats || []
  const getCount = (k: string) => stats.find(s => s.state === k)?.count || 0
  return `成功 ${getCount('success')} · 失败 ${getCount('failure')} · 取消 ${getCount('cancelled')}`
})

const accountStatusMap = computed(() => {
  const map: Record<string, string> = {}
  for (const acc of overview.value?.account_health || [])
    map[acc.id] = acc.session_status
  return map
})

function openRun(runId: string) {
  activeRunId.value = runId
  drawerOpen.value = true
}

const rangeOptions: { key: 'today' | '7d' | '14d' | '30d'; label: string }[] = [
  { key: 'today', label: '今日' },
  { key: '7d', label: '近 7 天' },
  { key: '14d', label: '近 14 天' },
  { key: '30d', label: '近 30 天' },
]
</script>

<template>
  <div class="space-y-4">
    <!-- 顶部时间窗口 -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <p class="text-xs text-muted-foreground">
        {{ overview ? `统计时区：${overview.timezone}` : '实时汇总工作流运行状况' }}
      </p>
      <div class="flex items-center gap-2 flex-wrap">
        <div class="inline-flex rounded-md border bg-card p-0.5 text-xs" role="tablist" aria-label="统计时间范围">
          <button
            v-for="opt in rangeOptions"
            :key="opt.key"
            type="button"
            class="px-2.5 py-1 rounded font-medium transition-colors"
            :class="range === opt.key ? 'bg-primary text-primary-foreground' : 'text-muted-foreground hover:text-foreground'"
            @click="range = opt.key"
          >
            {{ opt.label }}
          </button>
        </div>
        <span v-if="overview" class="text-xs font-mono text-muted-foreground tabular-nums">
          {{ overview.start_date }} ~ {{ overview.end_date }}
        </span>
      </div>
    </div>

    <div v-if="errorMsg" class="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs text-destructive flex items-center justify-between gap-2">
      <span>{{ errorMsg }}</span>
      <Button size="sm" variant="outline" class="h-7 text-xs" @click="loadOverview">
        重试
      </Button>
    </div>

    <!-- 骨架态 -->
    <div v-if="loading && !overview" class="grid grid-cols-1 md:grid-cols-3 gap-4">
      <Card v-for="i in 3" :key="i" class="p-4 h-24 animate-pulse bg-muted/50" />
    </div>

    <template v-else-if="overview">
      <!-- 概览指标卡 -->
      <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card class="p-4 flex flex-col justify-between gap-2">
          <div class="flex items-center justify-between text-xs text-muted-foreground">
            <span>运行成功率</span>
            <span class="font-mono text-success tabular-nums">{{ overview.kpis.window_total_runs }} 次运行</span>
          </div>
          <div class="flex items-baseline justify-between gap-2 flex-wrap">
            <span class="text-2xl font-bold tabular-nums">
              <NumberFlow :value="overview.kpis.window_success_rate" suffix="%" />
            </span>
            <span class="text-xs text-muted-foreground font-mono tabular-nums">{{ summaryCounts }}</span>
          </div>
        </Card>

        <Card class="p-4 flex flex-col justify-between gap-2">
          <div class="flex items-center justify-between text-xs text-muted-foreground">
            <span>下一次计划触发</span>
            <span class="font-mono text-primary">
              {{ overview.scheduler.next_trigger ? formatShortTime(overview.scheduler.next_trigger.scheduled_at, overview.timezone) : '-' }}
            </span>
          </div>
          <div class="flex items-baseline justify-between gap-2 flex-wrap">
            <span class="text-2xl font-bold font-mono tabular-nums">{{ countdownText }}</span>
            <span class="text-xs text-muted-foreground truncate">
              {{ overview.scheduler.next_trigger ? overview.scheduler.next_trigger.workflow_name : '请添加或启用工作流' }}
            </span>
          </div>
        </Card>

        <Card class="p-4 flex flex-col justify-between gap-2">
          <div class="flex items-center justify-between text-xs text-muted-foreground">
            <span>资源状态</span>
            <NuxtLink
              v-if="overview.kpis.unhealthy_accounts > 0"
              to="/accounts"
              class="text-warning hover:underline whitespace-nowrap"
            >
              {{ overview.kpis.unhealthy_accounts }} 个账号待处理 →
            </NuxtLink>
            <span v-else class="text-success">全部就绪</span>
          </div>
          <div class="flex items-baseline gap-4 flex-wrap text-xs">
            <div class="flex items-baseline gap-1.5">
              <span class="text-2xl font-bold tabular-nums">
                {{ overview.kpis.enabled_workflows }}<span class="text-sm font-medium text-muted-foreground">/{{ overview.kpis.total_workflows }}</span>
              </span>
              <span class="text-muted-foreground">已启用工作流</span>
            </div>
            <div class="w-px h-5 bg-border hidden sm:block" />
            <div class="flex items-baseline gap-1.5">
              <span class="text-2xl font-bold tabular-nums">
                {{ overview.kpis.ready_accounts }}<span class="text-sm font-medium text-muted-foreground">/{{ overview.kpis.total_accounts }}</span>
              </span>
              <span class="text-muted-foreground">可用账号</span>
            </div>
          </div>
        </Card>
      </div>

      <!-- 核心图表区 -->
      <div class="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div class="xl:col-span-7 min-w-0">
          <DashboardExecutionTrendChart :data="overview.daily_series" />
        </div>
        <div class="xl:col-span-5 min-w-0">
          <DashboardStateDistributionCard
            :workflow-stats="overview.workflow_state_stats"
            :step-stats="overview.step_state_stats"
          />
        </div>
      </div>

      <!-- 实操与计划区 -->
      <div class="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <Card class="xl:col-span-8 min-w-0">
          <CardHeader class="pb-3 flex flex-row flex-wrap items-center justify-between gap-2 space-y-0">
            <div class="inline-flex rounded-md border bg-muted p-0.5 text-xs">
              <button
                type="button"
                class="px-2.5 py-1 rounded font-medium transition-colors"
                :class="activityTab === 'recent' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'"
                @click="activityTab = 'recent'"
              >
                近期执行记录
              </button>
              <button
                type="button"
                class="px-2.5 py-1 rounded font-medium transition-colors"
                :class="activityTab === 'ranking' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'"
                @click="activityTab = 'ranking'"
              >
                稳定性与分布
              </button>
            </div>
            <NuxtLink to="/runs" class="text-xs text-primary hover:underline whitespace-nowrap shrink-0">
              查看全部 →
            </NuxtLink>
          </CardHeader>

          <CardContent class="pt-0">
            <div v-if="activityTab === 'recent'" class="overflow-x-auto">
              <div v-if="!overview.recent_runs.length" class="py-10 text-center text-xs text-muted-foreground">
                暂无执行记录
              </div>
              <table v-else class="w-full text-xs border-collapse">
                <thead>
                  <tr class="border-b text-muted-foreground text-left whitespace-nowrap">
                    <th class="py-2 pr-3 font-medium">
                      工作流
                    </th>
                    <th class="py-2 px-3 font-medium">
                      账号
                    </th>
                    <th class="py-2 px-3 font-medium">
                      触发方式
                    </th>
                    <th class="py-2 px-3 font-medium">
                      状态
                    </th>
                    <th class="py-2 px-3 font-medium">
                      尝试 / 耗时
                    </th>
                    <th class="py-2 pl-3 font-medium text-right">
                      时间
                    </th>
                  </tr>
                </thead>
                <tbody class="divide-y">
                  <tr
                    v-for="run in overview.recent_runs"
                    :key="run.id"
                    class="cursor-pointer hover:bg-muted/60 whitespace-nowrap transition-colors"
                    @click="openRun(run.id)"
                  >
                    <td class="py-2.5 pr-3 font-medium">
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
                    <td class="py-2.5 px-3 font-mono tabular-nums">
                      {{ run.attempts }} 次 · {{ formatDuration(run.duration_ms) }}
                    </td>
                    <td class="py-2.5 pl-3 text-right font-mono tabular-nums text-muted-foreground">
                      {{ formatShortTime(run.created_at, overview.timezone) }}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <DashboardDefinitionStatsChart
              v-else
              :ranking="overview.workflow_run_ranking"
              :by-account="overview.definition_by_account"
            />
          </CardContent>
        </Card>

        <Card class="xl:col-span-4 min-w-0">
          <CardContent class="p-4 space-y-4">
            <div class="space-y-2.5">
              <div class="flex items-center justify-between">
                <h2 class="text-sm font-semibold">
                  未来 24 小时计划
                </h2>
                <span class="text-xs text-muted-foreground">按序执行</span>
              </div>

              <div v-if="!overview.upcoming_schedules.length" class="py-6 text-center text-xs text-muted-foreground border border-dashed rounded-md">
                未来 24 小时无待执行任务
              </div>
              <div v-else class="space-y-2 text-xs">
                <div
                  v-for="(item, idx) in overview.upcoming_schedules.slice(0, 5)"
                  :key="`${item.workflow_id}-${item.scheduled_at}`"
                  class="flex items-center justify-between gap-2 p-2.5 rounded-md bg-muted/60"
                >
                  <div class="min-w-0">
                    <div class="font-medium truncate">
                      {{ item.workflow_name }}
                    </div>
                    <div class="text-muted-foreground flex items-center gap-1.5">
                      <span
                        class="w-1.5 h-1.5 rounded-full shrink-0"
                        :class="accountStatusMap[item.account_id] === 'ready' ? 'bg-success' : 'bg-destructive'"
                      />
                      <span class="font-mono truncate">{{ item.account_id }}</span>
                    </div>
                  </div>
                  <div class="text-right font-mono tabular-nums shrink-0">
                    <div class="font-semibold">
                      {{ formatShortTime(item.scheduled_at, overview.timezone) }}
                    </div>
                    <div class="text-muted-foreground">
                      第 {{ idx + 1 }} 位
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <div class="border-t pt-3 space-y-2">
              <div class="flex items-center justify-between">
                <h3 class="text-xs font-semibold text-muted-foreground">
                  账号状态
                </h3>
                <NuxtLink to="/accounts" class="text-xs text-primary hover:underline whitespace-nowrap">
                  管理 →
                </NuxtLink>
              </div>
              <div v-if="!overview.account_health.length" class="text-xs text-muted-foreground py-2">
                尚未添加 Telegram 账号
              </div>
              <div v-else class="space-y-1.5 text-xs">
                <div
                  v-for="acc in overview.account_health"
                  :key="acc.id"
                  class="flex items-center justify-between gap-2 py-1"
                >
                  <span class="font-mono truncate">{{ acc.display_name || acc.id }}</span>
                  <span class="inline-flex items-center px-2 py-0.5 rounded-full border font-medium whitespace-nowrap" :class="statusColorClass(acc.session_status)">
                    {{ statusLabel(acc.session_status) }}
                  </span>
                </div>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </template>

    <RunsRunDetailDrawer
      v-model:open="drawerOpen"
      :run-id="activeRunId"
      :timezone="overview?.timezone"
      @cancelled="loadOverview"
    />
  </div>
</template>
