<script setup lang="ts">
const route = useRoute()
const colorMode = useColorMode()
const eventStream = useEventStream()

const pageTitle = computed(() => {
  if (route.path === '/')
    return '总览'
  if (route.path === '/workflows')
    return '工作流'
  if (route.path === '/workflows/new')
    return '新建工作流'
  if (route.path.startsWith('/workflows/'))
    return '编辑工作流'
  if (route.path.startsWith('/runs'))
    return '执行历史'
  if (route.path.startsWith('/accounts'))
    return 'Telegram 账号'
  if (route.path.startsWith('/settings'))
    return '系统设置'
  return 'Checkgram'
})

const statusText = computed(() => {
  const s = eventStream.schedulerState.value
  if (!s)
    return '连接中'
  if (s.state === 'busy')
    return s.queue_length > 0 ? `执行中 · 待办 ${s.queue_length}` : '正在执行'
  if (s.state === 'idle')
    return s.queue_length > 0 ? `待办 ${s.queue_length}` : '调度空闲'
  return '已停止'
})

const statusDotClass = computed(() => {
  const s = eventStream.schedulerState.value
  if (s?.state === 'busy')
    return 'bg-primary animate-pulse'
  if (s?.state === 'idle')
    return 'bg-success'
  return 'bg-muted-foreground'
})
</script>

<template>
  <header class="sticky top-0 z-20 h-(--header-height) flex items-center justify-between gap-3 border-b bg-card/95 backdrop-blur px-4 lg:px-6">
    <div class="flex items-center gap-3 min-w-0">
      <SidebarTrigger class="-ml-1" aria-label="展开或收起导航栏" />
      <Separator orientation="vertical" class="h-4" />
      <h1 class="text-sm sm:text-base font-semibold truncate">
        {{ pageTitle }}
      </h1>
      <span class="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border bg-muted text-foreground whitespace-nowrap">
        <span class="w-1.5 h-1.5 rounded-full shrink-0" :class="statusDotClass" />
        {{ statusText }}
      </span>
    </div>

    <div class="flex items-center gap-2 shrink-0">
      <div class="inline-flex rounded-md border bg-muted p-0.5 text-xs" role="group" aria-label="主题模式">
        <button
          type="button"
          class="px-2 py-1 rounded transition-colors font-medium"
          :class="colorMode.preference === 'light' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'"
          @click="colorMode.preference = 'light'"
        >
          亮色
        </button>
        <button
          type="button"
          class="px-2 py-1 rounded transition-colors font-medium"
          :class="colorMode.preference === 'dark' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'"
          @click="colorMode.preference = 'dark'"
        >
          暗色
        </button>
        <button
          type="button"
          class="px-2 py-1 rounded transition-colors font-medium"
          :class="colorMode.preference === 'system' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'"
          @click="colorMode.preference = 'system'"
        >
          系统
        </button>
      </div>
      <NuxtLink to="/workflows/new" class="hidden md:inline-flex">
        <Button size="sm" class="gap-1.5 h-8">
          <Icon name="i-lucide-plus" class="w-3.5 h-3.5" />
          新建工作流
        </Button>
      </NuxtLink>
    </div>
  </header>
</template>
