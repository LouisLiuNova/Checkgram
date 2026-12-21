<script setup lang="ts">
const colorMode = useColorMode()
</script>

<template>
  <div class="min-h-screen bg-background text-foreground flex flex-col">
    <div class="flex items-center justify-between px-4 sm:px-6 h-14 border-b bg-card/60">
      <div class="flex items-center gap-2.5">
        <div class="w-8 h-8 rounded-lg bg-primary text-primary-foreground flex items-center justify-center shrink-0">
          <Icon name="i-lucide-send" class="w-4 h-4" />
        </div>
        <span class="font-semibold text-sm tracking-tight">Checkgram</span>
      </div>
      <div class="inline-flex rounded-md border bg-muted p-0.5 text-xs">
        <button
          type="button"
          class="px-2 py-1 rounded transition-colors"
          :class="colorMode.preference === 'light' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'"
          @click="colorMode.preference = 'light'"
        >
          亮色
        </button>
        <button
          type="button"
          class="px-2 py-1 rounded transition-colors"
          :class="colorMode.preference === 'dark' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'"
          @click="colorMode.preference = 'dark'"
        >
          暗色
        </button>
        <button
          type="button"
          class="px-2 py-1 rounded transition-colors"
          :class="colorMode.preference === 'system' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'"
          @click="colorMode.preference = 'system'"
        >
          系统
        </button>
      </div>
    </div>

    <div class="flex-1 flex items-center justify-center p-4 sm:p-6">
      <div class="w-full max-w-md">
        <slot />
      </div>
    </div>
  </div>
</template>
