<script setup lang="ts">
import type { DailySeriesItem } from '~/types/api'
import { Area, Axis, CurveType, Line } from '@unovis/ts'
import { VisArea, VisAxis, VisLine, VisXYContainer } from '@unovis/vue'
import { useId } from 'reka-ui'

const props = defineProps<{
  data: DailySeriesItem[]
}>()

const mode = ref<'count' | 'rate'>('count')
const chartId = useId()
const colorMode = useColorMode()

const successColor = computed(() => (colorMode.value === 'dark' ? '#22c55e' : '#16a34a'))
const failureColor = computed(() => (colorMode.value === 'dark' ? '#ef4444' : '#dc2626'))
const rateColor = computed(() => (colorMode.value === 'dark' ? '#3b82f6' : '#2563eb'))

const isSinglePoint = computed(() => props.data.length === 1)
const singlePoint = computed(() => props.data[0] || null)

function shortDate(dateStr: string): string {
  return dateStr.length >= 10 ? dateStr.slice(5) : dateStr
}

const maxCount = computed(() => {
  const m = Math.max(4, ...props.data.map(d => Math.max(d.success, d.failure)))
  return Math.ceil(m / 4) * 4
})

const yDomain = computed<[number, number]>(() => (
  mode.value === 'rate' ? [0, 100] : [0, maxCount.value]
))

const yTickValues = computed<number[]>(() => {
  if (mode.value === 'rate')
    return [0, 25, 50, 75, 100]
  const step = Math.max(1, maxCount.value / 4)
  return [0, step, step * 2, step * 3, maxCount.value]
})
</script>

<template>
  <Card class="h-full flex flex-col overflow-hidden min-w-0">
    <CardHeader class="pb-3 flex flex-row flex-wrap items-center justify-between gap-2 space-y-0">
      <div>
        <CardTitle class="text-sm font-semibold">
          执行趋势
        </CardTitle>
        <CardDescription class="text-xs">
          按日统计的运行结果变化
        </CardDescription>
      </div>
      <div class="inline-flex rounded-md border bg-muted p-0.5 text-xs">
        <button
          type="button"
          class="px-2.5 py-1 rounded font-medium transition-colors"
          :class="mode === 'count' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'"
          @click="mode = 'count'"
        >
          成功 / 失败
        </button>
        <button
          type="button"
          class="px-2.5 py-1 rounded font-medium transition-colors"
          :class="mode === 'rate' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'"
          @click="mode = 'rate'"
        >
          成功率
        </button>
      </div>
    </CardHeader>

    <CardContent class="flex-1 flex flex-col justify-between gap-3 pt-0">
      <!-- 空数据 -->
      <div v-if="!data.length" class="h-[230px] flex items-center justify-center text-xs text-muted-foreground border border-dashed rounded-md">
        当前时间范围暂无执行记录
      </div>

      <!-- 单日数据友好展示 -->
      <div v-else-if="isSinglePoint && singlePoint" class="h-[230px] flex flex-col items-center justify-center gap-3 rounded-md bg-muted/40 border border-dashed px-4">
        <div class="text-xs text-muted-foreground font-mono">
          {{ singlePoint.date }}
        </div>
        <div v-if="mode === 'rate'" class="text-center space-y-1">
          <div class="text-4xl font-bold tabular-nums text-primary">
            {{ singlePoint.success_rate }}%
          </div>
          <div class="text-xs text-muted-foreground">
            今日成功率（共 {{ singlePoint.total }} 次）
          </div>
        </div>
        <div v-else class="flex items-center gap-8 text-center">
          <div>
            <div class="text-3xl font-bold tabular-nums text-success">
              {{ singlePoint.success }}
            </div>
            <div class="text-xs text-muted-foreground mt-0.5">
              成功次数
            </div>
          </div>
          <div class="h-10 w-px bg-border" />
          <div>
            <div class="text-3xl font-bold tabular-nums text-destructive">
              {{ singlePoint.failure }}
            </div>
            <div class="text-xs text-muted-foreground mt-0.5">
              失败次数
            </div>
          </div>
        </div>
      </div>

      <!-- 多日平滑曲线图 -->
      <div v-else class="w-full max-w-full overflow-hidden h-[230px] min-w-0">
        <VisXYContainer
          :data="data"
          :y-domain="yDomain"
          :margin="{ top: 12, right: 12, bottom: 8, left: 0 }"
          class="w-full h-full"
        >
          <svg width="0" height="0">
            <defs>
              <linearGradient :id="`${chartId}-succ`" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" :stop-color="successColor" stop-opacity="0.28" />
                <stop offset="95%" :stop-color="successColor" stop-opacity="0.01" />
              </linearGradient>
              <linearGradient :id="`${chartId}-fail`" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" :stop-color="failureColor" stop-opacity="0.18" />
                <stop offset="95%" :stop-color="failureColor" stop-opacity="0" />
              </linearGradient>
              <linearGradient :id="`${chartId}-rate`" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" :stop-color="rateColor" stop-opacity="0.28" />
                <stop offset="95%" :stop-color="rateColor" stop-opacity="0.01" />
              </linearGradient>
            </defs>
          </svg>

          <template v-if="mode === 'count'">
            <VisArea
              :x="(_d: DailySeriesItem, i: number) => i"
              :y="(d: DailySeriesItem) => d.success"
              :curve-type="CurveType.MonotoneX"
              :color="successColor"
              :attributes="{ [Area.selectors.area]: { fill: `url(#${chartId}-succ)` } }"
            />
            <VisLine
              :x="(_d: DailySeriesItem, i: number) => i"
              :y="(d: DailySeriesItem) => d.success"
              :curve-type="CurveType.MonotoneX"
              :color="successColor"
              :line-width="2.5"
            />
            <VisArea
              :x="(_d: DailySeriesItem, i: number) => i"
              :y="(d: DailySeriesItem) => d.failure"
              :curve-type="CurveType.MonotoneX"
              :color="failureColor"
              :attributes="{ [Area.selectors.area]: { fill: `url(#${chartId}-fail)` } }"
            />
            <VisLine
              :x="(_d: DailySeriesItem, i: number) => i"
              :y="(d: DailySeriesItem) => d.failure"
              :curve-type="CurveType.MonotoneX"
              :color="failureColor"
              :line-width="2"
            />
          </template>
          <template v-else>
            <VisArea
              :x="(_d: DailySeriesItem, i: number) => i"
              :y="(d: DailySeriesItem) => d.success_rate"
              :curve-type="CurveType.MonotoneX"
              :color="rateColor"
              :attributes="{ [Area.selectors.area]: { fill: `url(#${chartId}-rate)` } }"
            />
            <VisLine
              :x="(_d: DailySeriesItem, i: number) => i"
              :y="(d: DailySeriesItem) => d.success_rate"
              :curve-type="CurveType.MonotoneX"
              :color="rateColor"
              :line-width="2.5"
            />
          </template>

          <VisAxis
            type="x"
            :grid-line="false"
            :tick-line="false"
            :domain-line="false"
            :tick-format="(i: number) => data[Math.round(i)] ? shortDate(data[Math.round(i)]!.date) : ''"
            tick-text-color="var(--muted-foreground)"
          />
          <VisAxis
            type="y"
            :grid-line="true"
            :tick-line="false"
            :domain-line="false"
            :tick-values="yTickValues"
            :tick-format="(v: number) => mode === 'rate' ? `${Math.round(v)}%` : `${Math.round(v)}`"
            :attributes="{ [Axis.selectors.grid]: { class: 'opacity-40' } }"
            tick-text-color="var(--muted-foreground)"
          />
        </VisXYContainer>
      </div>

      <!-- 简洁图例 -->
      <div class="flex flex-wrap items-center gap-4 text-xs text-muted-foreground">
        <template v-if="mode === 'count'">
          <span class="inline-flex items-center gap-1.5">
            <span class="w-2.5 h-2.5 rounded-full bg-success" />
            成功次数
          </span>
          <span class="inline-flex items-center gap-1.5">
            <span class="w-2.5 h-2.5 rounded-full bg-destructive" />
            失败次数
          </span>
        </template>
        <span v-else class="inline-flex items-center gap-1.5">
          <span class="w-2.5 h-2.5 rounded-full bg-primary" />
          每日成功率 (%)
        </span>
      </div>
    </CardContent>
  </Card>
</template>
