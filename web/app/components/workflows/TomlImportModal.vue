<script setup lang="ts">
import { toast } from 'vue-sonner'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '~/components/ui/select'

const props = defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  'imported': []
}>()

const api = useApi()
const tomlText = ref('')
const mode = ref<'merge' | 'replace'>('merge')
const loading = ref(false)
const errorMsg = ref('')
const preview = ref<{
  created: string[]
  updated: string[]
  removed: string[]
  missing_accounts: string[]
} | null>(null)

async function runImport(dryRun: boolean) {
  errorMsg.value = ''
  if (!tomlText.value.trim()) {
    errorMsg.value = '请粘贴或选择配置文件内容'
    return
  }
  loading.value = true
  try {
    const res = await api.request<{
      created: string[]
      updated: string[]
      removed: string[]
      missing_accounts: string[]
    }>('/api/v1/config/import-toml', {
      method: 'POST',
      body: {
        toml_text: tomlText.value,
        mode: mode.value,
        dry_run: dryRun,
      },
    })
    if (dryRun) {
      preview.value = res
    }
    else {
      toast.success('配置已导入并生效')
      preview.value = null
      tomlText.value = ''
      emit('imported')
      emit('update:open', false)
    }
  }
  catch (err) {
    errorMsg.value = extractErrorMessage(err, '导入失败，请检查格式')
  }
  finally {
    loading.value = false
  }
}

function onFileChange(evt: Event) {
  const file = (evt.target as HTMLInputElement).files?.[0]
  if (!file)
    return
  const reader = new FileReader()
  reader.onload = () => {
    tomlText.value = String(reader.result || '')
    preview.value = null
  }
  reader.readAsText(file, 'utf-8')
}
</script>

<template>
  <Dialog :open="open" @update:open="emit('update:open', $event)">
    <DialogContent class="max-w-2xl">
      <DialogHeader>
        <DialogTitle>导入配置</DialogTitle>
        <DialogDescription>上传或粘贴 config.toml，确认变更后再应用。</DialogDescription>
      </DialogHeader>

      <div class="space-y-3 text-xs">
        <div v-if="errorMsg" class="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-destructive">
          {{ errorMsg }}
        </div>

        <div class="flex flex-wrap items-center justify-between gap-2">
          <input type="file" accept=".toml,text/plain" class="text-xs" @change="onFileChange">
          <Select v-model="mode">
            <SelectTrigger size="sm" aria-label="导入模式" class="w-full sm:w-auto min-w-[228px] bg-background text-xs">
              <SelectValue placeholder="选择导入模式" />
            </SelectTrigger>
            <SelectContent align="end">
              <SelectItem value="merge" class="text-xs">
                合并模式（保留现有其他工作流）
              </SelectItem>
              <SelectItem value="replace" class="text-xs">
                替换模式（完全以导入文件为准）
              </SelectItem>
            </SelectContent>
          </Select>
        </div>

        <Textarea
          v-model="tomlText"
          rows="10"
          placeholder="在此粘贴 config.toml 内容..."
          class="font-mono text-xs"
          @input="preview = null"
        />

        <div v-if="preview" class="rounded-md border bg-muted/50 p-3 space-y-1">
          <div>新增：{{ preview.created.length ? preview.created.join('、') : '无' }}</div>
          <div>更新：{{ preview.updated.length ? preview.updated.join('、') : '无' }}</div>
          <div v-if="mode === 'replace'">
            移除：{{ preview.removed.length ? preview.removed.join('、') : '无' }}
          </div>
          <div v-if="preview.missing_accounts.length" class="text-warning">
            以下账号尚未连接：{{ preview.missing_accounts.join('、') }}
          </div>
        </div>

        <div class="flex justify-end gap-2 pt-1">
          <Button type="button" variant="outline" size="sm" :disabled="loading" @click="runImport(true)">
            预览变更
          </Button>
          <Button type="button" size="sm" :disabled="loading || !preview" @click="runImport(false)">
            确认导入
          </Button>
        </div>
      </div>
    </DialogContent>
  </Dialog>
</template>
