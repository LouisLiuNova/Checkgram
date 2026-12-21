<script setup lang="ts">
import type { StateStatItem } from '~/types/api'
import { VisDonut, VisSingleContainer } from '@unovis/vue'
import { statusHexColor, statusLabel } from '~/lib/format'

const props = defineProps<{
  workflowStats: StateStatItem[]
  stepStats: StateStatItem[]
}>()

const activeTab = ref<'workflow' | 'step'>('workflow')

const currentItems = computed(() => (activeTab.value === 'workflow' ? props.workflowStats : props.stepStats))
const nonZeroItems = computed(() => currentItems.value.filter(i => i.count > 0))
const total = computed(() => currentItems.value.reduce((acc, item) => acc + item.count, 0))
const donutColors = computed(() => nonZeroItems.value.map(item => statusHexColor(item.state)))

function onRowClick(state: string) {
  if (activeTab.value !== 'workflow')
    return
  navigateTo({ path: '/runs', query: { status: state } })
}
</script>

<template>
  <Card class="h-full flex flex-col">
    <CardHeader class="pb-3 flex flex-row flex-wrap items-center justify-between gap-2 space-y-0">
      <div>
        <CardTitle class="text-sm font-semibold">
          状态分布
        </CardTitle>
        <CardDescription class="text-xs">
          {{ activeTab === 'workflow' ? '点击状态可查看对应记录' : '按单步执行结果汇总' }}
        </CardDescription>
      </div>
      <div class="inline-flex rounded-md border bg-muted p-0.5 text-xs">
        <button
          type="button"
          class="px-2.5 py-1 rounded font-medium transition-colors"
          :class="activeTab === 'workflow' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'"
          @click="activeTab = 'workflow'"
        >
          工作流结果
        </button>
        <button
          type="button"
          class="px-2.5 py-1 rounded font-medium transition-colors"
          :class="activeTab === 'step' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'"
          @click="activeTab = 'step'"
        >
          步骤诊断
        </button>
      </div>
    </CardHeader>

    <CardContent class="flex-1 grid grid-cols-1 sm:grid-cols-12 gap-4 items-center pt-0">
      <div class="sm:col-span-5 flex items-center justify-center h-[160px]">
        <div v-if="total === 0" class="w-32 h-32 rounded-full border-[14px] border-muted flex flex-col items-center justify-center">
          <span class="text-xl font-bold tabular-nums">0</span>
          <span class="text-xs text-muted-foreground">{{ activeTab === 'workflow' ? '次运行' : '步记录' }}</span>
        </div>
        <VisSingleContainer v-else :data="nonZeroItems" class="w-full h-[160px]">
          <VisDonut
            :value="(d: StateStatItem) => d.count"
            :color="donutColors"
            :arc-width="18"
            :central-label="String(total)"
            :central-sub-label="activeTab === 'workflow' ? '次运行' : '步记录'"
          />
        </VisSingleContainer>
      </div>

      <div class="sm:col-span-7 overflow-x-auto">
        <table class="w-full text-xs border-collapse">
          <thead>
            <tr class="border-b text-muted-foreground">
              <th class="pb-1.5 text-left font-medium">
                状态
              </th>
              <th class="pb-1.5 text-right font-medium">
                次数
              </th>
              <th class="pb-1.5 text-right font-medium">
                占比
              </th>
            </tr>
          </thead>
          <tbody class="divide-y">
            <tr
              v-for="item in currentItems"
              :key="item.state"
              class="whitespace-nowrap transition-colors"
              :class="activeTab === 'workflow' ? 'cursor-pointer hover:bg-muted/70' : ''"
              @click="onRowClick(item.state)"
            >
              <td class="py-1.5 pr-2">
                <span class="inline-flex items-center gap-2">
                  <span class="w-2 h-2 rounded-full shrink-0" :style="{ backgroundColor: statusHexColor(item.state) }" />
                  <span>{{ statusLabel(item.state) }}</span>
                </span>
              </td>
              <td class="py-1.5 px-2 text-right font-mono tabular-nums font-medium">
                {{ item.count }}
              </td>
              <td class="py-1.5 pl-2 text-right font-mono tabular-nums text-muted-foreground">
                {{ item.percentage }}%
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </CardContent>
  </Card>
</template>
