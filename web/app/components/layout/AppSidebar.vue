<script setup lang="ts">
import type { NavGroup, NavLink, NavSectionTitle } from '~/types/nav'
import { navMenu } from '~/constants/menus'

const auth = useAuth()
const eventStream = useEventStream()

function resolveNavItemComponent(item: NavLink | NavGroup | NavSectionTitle): any {
  if ('children' in item)
    return resolveComponent('LayoutSidebarNavGroup')
  return resolveComponent('LayoutSidebarNavLink')
}

const schedulerLabel = computed(() => {
  const s = eventStream.schedulerState.value
  if (!s || s.state === 'stopped')
    return '未启动'
  if (s.state === 'busy')
    return s.queue_length > 0 ? `执行中 · 待办 ${s.queue_length}` : '执行中'
  return s.queue_length > 0 ? `待办 ${s.queue_length}` : '运行正常'
})
</script>

<template>
  <Sidebar collapsible="icon" variant="sidebar">
    <SidebarHeader class="border-b h-(--header-height) flex flex-row items-center px-3 gap-2.5">
      <NuxtLink to="/" class="flex items-center gap-2.5 min-w-0 flex-1">
        <div class="w-8 h-8 rounded-lg bg-primary text-primary-foreground flex items-center justify-center shrink-0">
          <Icon name="i-lucide-send" class="w-4 h-4" />
        </div>
        <div class="min-w-0 group-data-[collapsible=icon]:hidden">
          <div class="font-semibold text-sm leading-tight truncate">
            Checkgram
          </div>
          <div class="text-xs text-muted-foreground leading-tight truncate">
            定时工作流
          </div>
        </div>
      </NuxtLink>
    </SidebarHeader>

    <SidebarContent>
      <SidebarGroup v-for="(nav, indexGroup) in navMenu" :key="indexGroup">
        <SidebarGroupLabel v-if="nav.heading">
          {{ nav.heading }}
        </SidebarGroupLabel>
        <component
          :is="resolveNavItemComponent(item)"
          v-for="(item, index) in nav.items"
          :key="index"
          :item="item"
        />
      </SidebarGroup>
    </SidebarContent>

    <SidebarFooter class="border-t p-3 space-y-2 group-data-[collapsible=icon]:p-2">
      <div class="flex items-center justify-between text-xs px-2 py-1.5 rounded-md bg-muted group-data-[collapsible=icon]:hidden">
        <span class="flex items-center gap-1.5 text-muted-foreground">
          <span
            class="w-2 h-2 rounded-full shrink-0"
            :class="eventStream.connected.value ? 'bg-success' : 'bg-warning'"
          />
          调度状态
        </span>
        <span class="font-medium text-foreground">{{ schedulerLabel }}</span>
      </div>
      <div class="flex items-center justify-between gap-2 px-1 group-data-[collapsible=icon]:justify-center">
        <div class="flex items-center gap-2 min-w-0 group-data-[collapsible=icon]:hidden">
          <div class="w-7 h-7 rounded-full bg-accent text-accent-foreground flex items-center justify-center text-xs font-semibold shrink-0">
            {{ (auth.user.value?.username || 'A').slice(0, 1).toUpperCase() }}
          </div>
          <span class="text-xs font-medium truncate">{{ auth.user.value?.username || '管理员' }}</span>
        </div>
        <Button
          variant="ghost"
          size="icon"
          class="h-7 w-7 shrink-0"
          title="退出登录"
          aria-label="退出登录"
          @click="auth.logout()"
        >
          <Icon name="i-lucide-log-out" class="w-4 h-4" />
        </Button>
      </div>
    </SidebarFooter>
    <SidebarRail />
  </Sidebar>
</template>
