<script setup lang="ts">
import type { DefinitionByAccountItem, WorkflowRankingItem } from '~/types/api'

const props = defineProps<{
  ranking: WorkflowRankingItem[]
  byAccount: DefinitionByAccountItem[]
}>()

const barMode = ref<'workflow' | 'account'>('workflow')

const maxRanking = computed(() => Math.max(1, ...props.ranking.map(r => r.success + r.failure)))
const maxAccount = computed(() => Math.max(1, ...props.byAccount.map(a => a.enabled_count + a.disabled_count)))
</script>

<template>
  <div class="space-y-3">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <p class="text-xs text-muted-foreground">
        {{ barMode === 'workflow' ? '按工作流查看成功与失败次数' : '按账号查看已启用与已停用的工作流' }}
      </p>
      <div class="inline-flex rounded-md border bg-muted p-0.5 text-xs">
        <button
          type="button"
          class="px-2 py-1 rounded font-medium transition-colors"
          :class="barMode === 'workflow' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'"
          @click="barMode = 'workflow'"
        >
          工作流排行
        </button>
        <button
          type="button"
          class="px-2 py-1 rounded font-medium transition-colors"
          :class="barMode === 'account' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'"
          @click="barMode = 'account'"
        >
          账号分布
        </button>
      </div>
    </div>

    <template v-if="barMode === 'workflow'">
      <div v-if="!ranking.length" class="py-8 text-center text-xs text-muted-foreground">
        当前时间范围暂无运行排行数据
      </div>
      <div v-else class="space-y-3">
        <div v-for="item in ranking" :key="item.workflow_id" class="space-y-1 text-xs">
          <div class="flex items-center justify-between gap-2">
            <span class="font-medium truncate">{{ item.name }}</span>
            <span class="text-muted-foreground tabular-nums shrink-0">成功 {{ item.success }} · 失败 {{ item.failure }}</span>
          </div>
          <div class="h-4 rounded bg-muted overflow-hidden flex">
            <div class="h-full bg-success transition-all" :style="{ width: `${(item.success / maxRanking) * 100}%` }" />
            <div class="h-full bg-destructive transition-all" :style="{ width: `${(item.failure / maxRanking) * 100}%` }" />
          </div>
        </div>
        <div class="flex gap-4 text-xs text-muted-foreground pt-1">
          <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-success" />成功</span>
          <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-destructive" />失败</span>
        </div>
      </div>
    </template>

    <template v-else>
      <div v-if="!byAccount.length" class="py-8 text-center text-xs text-muted-foreground">
        暂无账号或工作流数据
      </div>
      <div v-else class="space-y-3">
        <div v-for="item in byAccount" :key="item.account_id" class="space-y-1 text-xs">
          <div class="flex items-center justify-between gap-2">
            <span class="font-mono font-medium truncate">{{ item.account_id }}</span>
            <span class="text-muted-foreground tabular-nums shrink-0">启用 {{ item.enabled_count }} · 停用 {{ item.disabled_count }}</span>
          </div>
          <div class="h-4 rounded bg-muted overflow-hidden flex">
            <div class="h-full bg-primary transition-all" :style="{ width: `${(item.enabled_count / maxAccount) * 100}%` }" />
            <div class="h-full bg-muted-foreground/40 transition-all" :style="{ width: `${(item.disabled_count / maxAccount) * 100}%` }" />
          </div>
        </div>
        <div class="flex gap-4 text-xs text-muted-foreground pt-1">
          <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-primary" />已启用</span>
          <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-muted-foreground/40" />已停用</span>
        </div>
      </div>
    </template>
  </div>
</template>
