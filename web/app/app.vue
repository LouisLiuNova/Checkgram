<script setup lang="ts">
import { ConfigProvider } from 'reka-ui'
import { Toaster } from '@/components/ui/sonner'
import 'vue-sonner/style.css'

const colorMode = useColorMode()
const themeColor = computed(() => (colorMode.value === 'dark' ? '#09090b' : '#ffffff'))

useHead({
  meta: [
    { key: 'theme-color', name: 'theme-color', content: themeColor },
  ],
  htmlAttrs: {
    lang: 'zh-CN',
  },
})

const eventStream = useEventStream()
const auth = useAuth()

watch(
  () => auth.isAuthenticated.value,
  (authenticated) => {
    if (authenticated)
      eventStream.connect()
    else
      eventStream.disconnect()
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  eventStream.disconnect()
})
</script>

<template>
  <Body class="overscroll-none antialiased bg-background text-foreground">
    <ConfigProvider dir="ltr">
      <NuxtPwaManifest />
      <NuxtLayout>
        <NuxtPage />
      </NuxtLayout>
      <Toaster :theme="(colorMode.preference as any) || 'system'" position="bottom-right" rich-colors />
    </ConfigProvider>
  </Body>
</template>
