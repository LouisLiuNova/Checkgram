<script setup lang="ts">
import type { WorkflowItem } from '~/types/api'

const route = useRoute()
const api = useApi()

const workflow = ref<WorkflowItem | null>(null)
const loading = ref(true)
const errorMsg = ref('')

async function load() {
  loading.value = true
  errorMsg.value = ''
  try {
    workflow.value = await api.request<WorkflowItem>(`/api/v1/workflows/${route.params.id}`)
  }
  catch (err) {
    errorMsg.value = extractErrorMessage(err, '未找到该工作流')
  }
  finally {
    loading.value = false
  }
}

onMounted(() => {
  load()
})
</script>

<template>
  <div>
    <div v-if="loading" class="py-16 text-center text-sm text-muted-foreground">
      加载中...
    </div>
    <Card v-else-if="errorMsg" class="p-8 text-center space-y-3">
      <p class="text-sm text-destructive">
        {{ errorMsg }}
      </p>
      <NuxtLink to="/workflows">
        <Button variant="outline" size="sm">
          返回列表
        </Button>
      </NuxtLink>
    </Card>
    <WorkflowsWorkflowEditor v-else-if="workflow" :is-new="false" :initial="workflow" />
  </div>
</template>
