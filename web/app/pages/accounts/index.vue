<script setup lang="ts">
import type { AccountItem, TelegramApiStatus } from '~/types/api'
import { toast } from 'vue-sonner'
import { formatShortTime, statusColorClass, statusLabel } from '~/lib/format'

const api = useApi()
const accounts = ref<AccountItem[]>([])
const apiStatus = ref<TelegramApiStatus | null>(null)
const loading = ref(true)
const authModalOpen = ref(false)
const verifyingId = ref<string | null>(null)

const apiEditorOpen = ref(false)
const apiTesting = ref(false)
const apiSaving = ref(false)
const apiMessage = ref<{ ok: boolean; text: string } | null>(null)
const apiForm = reactive({
  api_id: '',
  api_hash: '',
})

async function loadAll() {
  loading.value = true
  try {
    const [accList, credStatus] = await Promise.all([
      api.request<AccountItem[]>('/api/v1/accounts'),
      api.request<TelegramApiStatus>('/api/v1/settings/telegram-api'),
    ])
    accounts.value = accList
    apiStatus.value = credStatus
    if (credStatus.api_id)
      apiForm.api_id = String(credStatus.api_id)
    if (!credStatus.configured)
      apiEditorOpen.value = true
  }
  catch (err) {
    toast.error(extractErrorMessage(err, '加载账号信息失败'))
  }
  finally {
    loading.value = false
  }
}

onMounted(() => {
  loadAll()
})

async function saveApiCreds() {
  const idNum = Number(apiForm.api_id)
  if (!idNum || idNum <= 0 || !apiForm.api_hash.trim()) {
    toast.error('请填写有效的 API ID 和 API Hash')
    return
  }
  apiSaving.value = true
  apiMessage.value = null
  try {
    apiStatus.value = await api.request<TelegramApiStatus>('/api/v1/settings/telegram-api', {
      method: 'PUT',
      body: { api_id: idNum, api_hash: apiForm.api_hash.trim() },
    })
    apiForm.api_hash = ''
    apiEditorOpen.value = false
    apiMessage.value = { ok: true, text: '凭据已安全保存' }
    toast.success('Telegram API 凭据已更新')
  }
  catch (err) {
    apiMessage.value = { ok: false, text: extractErrorMessage(err, '保存失败') }
  }
  finally {
    apiSaving.value = false
  }
}

async function testApiCreds() {
  apiTesting.value = true
  apiMessage.value = null
  try {
    const body: Record<string, any> = {}
    if (apiEditorOpen.value && apiForm.api_id && apiForm.api_hash.trim()) {
      body.api_id = Number(apiForm.api_id)
      body.api_hash = apiForm.api_hash.trim()
    }
    const res = await api.request<{ reachable: boolean; message: string }>(
      '/api/v1/settings/telegram-api/test',
      { method: 'POST', body },
    )
    apiMessage.value = { ok: res.reachable, text: res.message }
  }
  catch (err) {
    apiMessage.value = { ok: false, text: extractErrorMessage(err, '测试失败') }
  }
  finally {
    apiTesting.value = false
  }
}

async function verifyAccount(acc: AccountItem) {
  verifyingId.value = acc.id
  try {
    const res = await api.request<{ session_status: string; message: string }>(
      `/api/v1/accounts/${acc.id}/verify`,
      { method: 'POST' },
    )
    if (res.session_status === 'ready')
      toast.success(`「${acc.display_name}」${res.message}`)
    else
      toast.warning(`「${acc.display_name}」${res.message}`)
    await loadAll()
  }
  catch (err) {
    toast.error(extractErrorMessage(err, '检测失败'))
  }
  finally {
    verifyingId.value = null
  }
}

async function deleteAccount(acc: AccountItem) {
  if (!confirm(`确定删除账号「${acc.display_name}」吗？`))
    return
  try {
    await api.request(`/api/v1/accounts/${acc.id}`, { method: 'DELETE' })
    toast.success(`已删除账号「${acc.display_name}」`)
    await loadAll()
  }
  catch (err) {
    toast.error(extractErrorMessage(err, '无法删除该账号'))
  }
}

function sourceLabel(source: string | undefined): string {
  if (source === 'database')
    return '已加密保存'
  if (source === 'env')
    return '来自环境变量'
  return '未配置'
}
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <p class="text-xs text-muted-foreground">
        在此统一配置应用凭据、登录账号及检测连接状态。
      </p>
      <Button size="sm" class="gap-1.5" @click="authModalOpen = true">
        <Icon name="i-lucide-plus" class="w-4 h-4" />
        添加 / 更新账号
      </Button>
    </div>

    <!-- 顶部紧凑 API 凭据条 -->
    <Card class="p-4 space-y-3 text-xs">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div class="flex flex-wrap items-center gap-2.5 min-w-0">
          <span class="w-2 h-2 rounded-full shrink-0" :class="apiStatus?.configured ? 'bg-success' : 'bg-destructive'" />
          <span class="text-sm font-semibold">Telegram 应用凭据</span>
          <Badge variant="secondary">
            {{ sourceLabel(apiStatus?.source) }}
          </Badge>
          <span v-if="apiStatus?.api_id" class="font-mono text-muted-foreground">
            ID: <span class="text-foreground">{{ apiStatus.api_id }}</span>
          </span>
          <span v-if="apiStatus?.api_hash_masked" class="font-mono text-muted-foreground">
            Hash: <span class="text-foreground">{{ apiStatus.api_hash_masked }}</span>
          </span>
        </div>
        <div class="flex items-center gap-2 shrink-0">
          <Button variant="outline" size="sm" class="h-8 text-xs" :disabled="apiTesting || !apiStatus?.configured" @click="testApiCreds">
            {{ apiTesting ? '测试中...' : '测试连接' }}
          </Button>
          <Button variant="secondary" size="sm" class="h-8 text-xs" @click="apiEditorOpen = !apiEditorOpen">
            {{ apiEditorOpen ? '收起' : '编辑凭据' }}
          </Button>
        </div>
      </div>

      <div
        v-if="apiMessage"
        class="rounded-md px-3 py-2 border"
        :class="apiMessage.ok ? 'border-success/30 bg-success/10 text-success' : 'border-destructive/30 bg-destructive/10 text-destructive'"
      >
        {{ apiMessage.text }}
      </div>

      <form v-if="apiEditorOpen" class="pt-3 border-t grid grid-cols-1 sm:grid-cols-12 gap-3 items-end" @submit.prevent="saveApiCreds">
        <div class="sm:col-span-4 space-y-1">
          <Label for="tg-api-id" class="text-xs text-muted-foreground">API ID</Label>
          <Input id="tg-api-id" v-model="apiForm.api_id" type="number" placeholder="12345678" class="font-mono h-9 text-xs" required />
        </div>
        <div class="sm:col-span-5 space-y-1">
          <Label for="tg-api-hash" class="text-xs text-muted-foreground">API Hash（保存后仅显示掩码）</Label>
          <Input id="tg-api-hash" v-model="apiForm.api_hash" type="password" placeholder="粘贴新的 API Hash" class="font-mono h-9 text-xs" required />
        </div>
        <div class="sm:col-span-3">
          <Button type="submit" size="sm" class="w-full h-9" :disabled="apiSaving">
            {{ apiSaving ? '保存中...' : '保存凭据' }}
          </Button>
        </div>
      </form>
    </Card>

    <!-- 账号网格 -->
    <div v-if="loading" class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
      <Card v-for="i in 3" :key="i" class="p-4 h-40 animate-pulse bg-muted/50" />
    </div>

    <Card v-else-if="!accounts.length" class="py-14 text-center space-y-3">
      <p class="text-sm text-muted-foreground">
        尚未连接任何 Telegram 账号
      </p>
      <Button size="sm" @click="authModalOpen = true">
        立即添加账号
      </Button>
    </Card>

    <div v-else class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
      <Card v-for="acc in accounts" :key="acc.id" class="p-4 space-y-3 text-xs flex flex-col">
        <div class="flex items-start justify-between gap-2">
          <div class="min-w-0">
            <div class="text-sm font-semibold truncate">
              {{ acc.display_name }}
            </div>
            <div class="font-mono text-muted-foreground">
              {{ acc.id }}
            </div>
          </div>
          <span class="inline-flex items-center px-2 py-0.5 rounded-full border font-medium whitespace-nowrap shrink-0" :class="statusColorClass(acc.session_status)">
            {{ statusLabel(acc.session_status) }}
          </span>
        </div>

        <div class="p-2.5 rounded-md bg-muted/60 font-mono text-foreground break-all">
          {{ acc.identity_label || '尚未完成连接校验' }}
        </div>

        <div class="flex items-center justify-between gap-2 text-muted-foreground">
          <span class="truncate">
            关联工作流：{{ acc.referenced_workflows.length ? acc.referenced_workflows.join('、') : '无' }}
          </span>
          <span class="shrink-0">
            {{ acc.last_verified_at ? formatShortTime(acc.last_verified_at) : '未检测' }}
          </span>
        </div>

        <div class="flex items-center gap-2 pt-2 border-t mt-auto">
          <Button variant="outline" size="sm" class="flex-1 h-8 text-xs" :disabled="verifyingId === acc.id" @click="verifyAccount(acc)">
            {{ verifyingId === acc.id ? '检测中...' : '测试连通性' }}
          </Button>
          <Button variant="ghost" size="sm" class="h-8 text-xs text-destructive hover:text-destructive" @click="deleteAccount(acc)">
            删除
          </Button>
        </div>
      </Card>
    </div>

    <AccountsAccountAuthModal v-model:open="authModalOpen" @saved="loadAll" />
  </div>
</template>
