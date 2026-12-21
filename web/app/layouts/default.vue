<script setup lang="ts">
</script>

<template>
  <SidebarProvider>
    <LayoutAppSidebar />
    <SidebarInset class="min-w-0 overflow-x-hidden">
      <LayoutHeader />
      <main class="flex flex-col flex-1 min-w-0 overflow-x-hidden">
        <div class="p-4 lg:p-6 grow max-w-[1440px] w-full mx-auto min-w-0">
          <slot />
        </div>
      </main>
    </SidebarInset>
  </SidebarProvider>
</template>
