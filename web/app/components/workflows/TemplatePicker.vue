<script setup lang="ts">
import type { WorkflowTemplateKey } from '~/utils/workflow/templates'
import { STEP_TYPE_LABELS } from '~/utils/workflow/model'
import { WORKFLOW_TEMPLATES } from '~/utils/workflow/templates'

defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  'select': [key: WorkflowTemplateKey]
}>()

function onSelect(key: WorkflowTemplateKey) {
  emit('select', key)
  emit('update:open', false)
}
</script>

<template>
  <Dialog :open="open" @update:open="emit('update:open', $event)">
    <DialogContent class="max-w-2xl">
      <DialogHeader>
        <DialogTitle>新建工作流：从哪种场景开始？</DialogTitle>
        <DialogDescription>
          选一个最接近的模板，进入后所有内容都可以自由修改。
        </DialogDescription>
      </DialogHeader>

      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
        <button
          v-for="tpl in WORKFLOW_TEMPLATES"
          :key="tpl.key"
          type="button"
          class="text-left rounded-lg border bg-card p-3.5 space-y-1.5 transition-colors hover:border-primary hover:bg-accent/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          @click="onSelect(tpl.key)"
        >
          <div class="text-sm font-semibold text-foreground">
            {{ tpl.name }}
          </div>
          <p class="text-xs text-muted-foreground leading-relaxed">
            {{ tpl.description }}
          </p>
          <div class="pt-1 text-xs text-muted-foreground font-mono">
            {{ tpl.steps.map(s => STEP_TYPE_LABELS[s.type]).join(' → ') }}
          </div>
        </button>
      </div>
    </DialogContent>
  </Dialog>
</template>
