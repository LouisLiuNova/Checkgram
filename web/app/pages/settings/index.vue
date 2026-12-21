<script setup lang="ts">
import type { ActiveSessionItem, AppSettingsData } from '~/types/api'
import { toast } from 'vue-sonner'
import { formatShortTime } from '~/lib/format'

const api = useApi()
const auth = useAuth()
const colorMode = useColorMode()

const settings = reactive<AppSettingsData>({
  timezone: 'Asia/Shanghai',
  step_timeout: 30,
  run_retention_days: 90,
  run_retention_max: 5000,
  updated_at: '',
})
const sessions = ref<ActiveSessionItem[]>([])
const loading = ref(true)
const savingSettings = ref(false)
const savingPassword = ref(false)
const totpModalOpen = ref(false)
const disableTotpOpen = ref(false)
const disablingTotp = ref(false)

const pwForm = reactive({
  current_password: '',
  new_password: '',
  confirm_password: '',
  revoke_other_sessions: true,
})

const disableForm = reactive({
  password: '',
  code: '',
})

async function loadAll() {
  loading.value = true
  try {
    const [cfg, sess] = await Promise.all([
      api.request<AppSettingsData>('/api/v1/settings'),
      api.request<ActiveSessionItem[]>('/api/v1/security/sessions'),
    ])
    Object.assign(settings, cfg)
    sessions.value = sess
  }
  catch (err) {
    toast.error(extractErrorMessage(err, '加载设置失败'))
  }
  finally {
    loading.value = false
  }
}

onMounted(() => {
  loadAll()
})

async function saveSettings() {
  savingSettings.value = true
  try {
    const updated = await api.request<AppSettingsData>('/api/v1/settings', {
      method: 'PUT',
      body: {
        timezone: settings.timezone.trim(),
        step_timeout: Number(settings.step_timeout),
        run_retention_days: Number(settings.run_retention_days),
        run_retention_max: Number(settings.run_retention_max),
      },
    })
    Object.assign(settings, updated)
    toast.success('运行参数已保存并生效')
  }
  catch (err) {
    toast.error(extractErrorMessage(err, '保存失败'))
  }
  finally {
    savingSettings.value = false
  }
}

async function changePassword() {
  if (pwForm.new_password.length < 8) {
    toast.error('新密码至少需要 8 位')
    return
  }
  if (pwForm.new_password !== pwForm.confirm_password) {
    toast.error('两次输入的新密码不一致')
    return
  }
  savingPassword.value = true
  try {
    await api.request('/api/v1/security/password', {
      method: 'POST',
      body: {
        current_password: pwForm.current_password,
        new_password: pwForm.new_password,
        revoke_other_sessions: pwForm.revoke_other_sessions,
      },
    })
    pwForm.current_password = ''
    pwForm.new_password = ''
    pwForm.confirm_password = ''
    toast.success('管理员密码已更新')
    await loadAll()
  }
  catch (err) {
    toast.error(extractErrorMessage(err, '修改密码失败'))
  }
  finally {
    savingPassword.value = false
  }
}

async function confirmDisableTotp() {
  disablingTotp.value = true
  try {
    await api.request('/api/v1/security/totp/disable', {
      method: 'POST',
      body: { password: disableForm.password, code: disableForm.code.trim() },
    })
    disableTotpOpen.value = false
    disableForm.password = ''
    disableForm.code = ''
    await auth.fetchMe()
    toast.success('已关闭两步验证')
  }
  catch (err) {
    toast.error(extractErrorMessage(err, '关闭失败'))
  }
  finally {
    disablingTotp.value = false
  }
}

async function onTotpEnabled() {
  await auth.fetchMe()
}

async function revokeSession(id: string) {
  try {
    await api.request(`/api/v1/security/sessions/${id}`, { method: 'DELETE' })
    toast.success('该设备已下线')
    await loadAll()
  }
  catch (err) {
    toast.error(extractErrorMessage(err, '操作失败'))
  }
}

async function revokeOthers() {
  try {
    await api.request('/api/v1/security/sessions', { method: 'DELETE' })
    toast.success('已下线其他全部设备')
    await loadAll()
  }
  catch (err) {
    toast.error(extractErrorMessage(err, '操作失败'))
  }
}

function exportConfig() {
  window.open('/api/v1/config/export-toml', '_blank')
}
</script>

<template>
  <div class="space-y-4">
    <div v-if="loading" class="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <Card v-for="i in 2" :key="i" class="p-6 h-52 animate-pulse bg-muted/50" />
    </div>

    <div v-else class="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <!-- 运行参数 -->
      <Card class="p-5 space-y-4 text-xs">
        <div class="flex items-center justify-between gap-2">
          <div>
            <h2 class="text-sm font-semibold">
              运行参数与记录保留
            </h2>
            <p class="text-muted-foreground mt-0.5">
              修改时区后会立即重算所有计划时间
            </p>
          </div>
          <NuxtLink to="/accounts" class="text-primary hover:underline whitespace-nowrap shrink-0">
            应用凭据 →
          </NuxtLink>
        </div>

        <form class="space-y-3" @submit.prevent="saveSettings">
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div class="space-y-1">
              <Label for="set-tz" class="text-xs text-muted-foreground">业务时区</Label>
              <Input id="set-tz" v-model="settings.timezone" class="font-mono h-9 text-xs" required />
            </div>
            <div class="space-y-1">
              <Label for="set-timeout" class="text-xs text-muted-foreground">默认超时（秒）</Label>
              <Input id="set-timeout" v-model.number="settings.step_timeout" type="number" min="1" class="font-mono h-9 text-xs" required />
            </div>
            <div class="space-y-1">
              <Label for="set-days" class="text-xs text-muted-foreground">记录保留天数</Label>
              <Input id="set-days" v-model.number="settings.run_retention_days" type="number" min="1" class="font-mono h-9 text-xs" required />
            </div>
            <div class="space-y-1">
              <Label for="set-max" class="text-xs text-muted-foreground">最大保留条数</Label>
              <Input id="set-max" v-model.number="settings.run_retention_max" type="number" min="10" class="font-mono h-9 text-xs" required />
            </div>
          </div>

          <div class="flex flex-wrap items-center gap-2 pt-1">
            <Button type="submit" size="sm" :disabled="savingSettings">
              {{ savingSettings ? '保存中...' : '保存设置' }}
            </Button>
            <Button type="button" variant="outline" size="sm" @click="exportConfig">
              导出配置备份
            </Button>
          </div>
        </form>
      </Card>

      <!-- 外观与两步验证 -->
      <Card class="p-5 space-y-4 text-xs">
        <div class="space-y-2">
          <h2 class="text-sm font-semibold">
            外观模式
          </h2>
          <div class="inline-flex rounded-md border bg-muted p-0.5 text-xs">
            <button
              type="button"
              class="px-3 py-1.5 rounded font-medium"
              :class="colorMode.preference === 'light' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground'"
              @click="colorMode.preference = 'light'"
            >
              亮色
            </button>
            <button
              type="button"
              class="px-3 py-1.5 rounded font-medium"
              :class="colorMode.preference === 'dark' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground'"
              @click="colorMode.preference = 'dark'"
            >
              暗色
            </button>
            <button
              type="button"
              class="px-3 py-1.5 rounded font-medium"
              :class="colorMode.preference === 'system' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground'"
              @click="colorMode.preference = 'system'"
            >
              跟随系统
            </button>
          </div>
        </div>

        <Separator />

        <div class="space-y-3">
          <div class="flex items-center justify-between gap-2">
            <div>
              <h2 class="text-sm font-semibold">
                两步验证
              </h2>
              <p class="text-muted-foreground mt-0.5">
                {{ auth.user.value?.totp_enabled ? `已启用 · 剩余恢复码 ${auth.user.value?.recovery_codes_remaining ?? 0} 个` : '尚未启用，建议开启以提升登录安全性' }}
              </p>
            </div>
            <Badge :variant="auth.user.value?.totp_enabled ? 'default' : 'secondary'">
              {{ auth.user.value?.totp_enabled ? '已开启' : '未开启' }}
            </Badge>
          </div>
          <div>
            <Button v-if="!auth.user.value?.totp_enabled" size="sm" @click="totpModalOpen = true">
              开启两步验证
            </Button>
            <Button v-else variant="outline" size="sm" class="text-destructive hover:text-destructive" @click="disableTotpOpen = true">
              关闭两步验证
            </Button>
          </div>
        </div>
      </Card>

      <!-- 修改密码 -->
      <Card class="p-5 space-y-4 text-xs">
        <h2 class="text-sm font-semibold">
          修改管理员密码
        </h2>
        <form class="space-y-3" @submit.prevent="changePassword">
          <div class="space-y-1">
            <Label for="pw-cur" class="text-xs text-muted-foreground">当前密码</Label>
            <Input id="pw-cur" v-model="pwForm.current_password" type="password" class="h-9 text-xs" required />
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div class="space-y-1">
              <Label for="pw-new" class="text-xs text-muted-foreground">新密码</Label>
              <Input id="pw-new" v-model="pwForm.new_password" type="password" placeholder="至少 8 位" class="h-9 text-xs" required />
            </div>
            <div class="space-y-1">
              <Label for="pw-confirm" class="text-xs text-muted-foreground">确认新密码</Label>
              <Input id="pw-confirm" v-model="pwForm.confirm_password" type="password" class="h-9 text-xs" required />
            </div>
          </div>
          <label class="flex items-center gap-2 cursor-pointer">
            <input v-model="pwForm.revoke_other_sessions" type="checkbox" class="accent-primary">
            <span>同时下线其他已登录设备</span>
          </label>
          <Button type="submit" size="sm" :disabled="savingPassword">
            {{ savingPassword ? '更新中...' : '更新密码' }}
          </Button>
        </form>
      </Card>

      <!-- 活跃设备 -->
      <Card class="p-5 space-y-4 text-xs">
        <div class="flex items-center justify-between gap-2">
          <h2 class="text-sm font-semibold">
            已登录设备
          </h2>
          <Button v-if="sessions.length > 1" variant="outline" size="sm" class="h-7 text-xs" @click="revokeOthers">
            全部其他下线
          </Button>
        </div>

        <div class="space-y-2">
          <div
            v-for="sess in sessions"
            :key="sess.id"
            class="flex items-center justify-between gap-3 p-3 rounded-md bg-muted/60"
          >
            <div class="min-w-0">
              <div class="font-medium truncate">
                {{ sess.user_agent || '未知浏览器' }}
              </div>
              <div class="text-muted-foreground font-mono">
                {{ sess.ip_hint || '-' }} · {{ formatShortTime(sess.last_seen_at) }}
              </div>
            </div>
            <span v-if="sess.is_current" class="text-success font-medium whitespace-nowrap shrink-0">
              当前设备
            </span>
            <button v-else type="button" class="text-destructive hover:underline whitespace-nowrap shrink-0" @click="revokeSession(sess.id)">
              下线
            </button>
          </div>
        </div>
      </Card>
    </div>

    <SecurityTotpSetupModal v-model:open="totpModalOpen" @enabled="onTotpEnabled" />

    <Dialog v-model:open="disableTotpOpen">
      <DialogContent class="max-w-sm">
        <DialogHeader>
          <DialogTitle>关闭两步验证</DialogTitle>
          <DialogDescription>请输入当前密码及动态验证码以确认关闭。</DialogDescription>
        </DialogHeader>
        <form class="space-y-3 text-xs" @submit.prevent="confirmDisableTotp">
          <div class="space-y-1">
            <Label class="text-xs">登录密码</Label>
            <Input v-model="disableForm.password" type="password" class="h-9 text-xs" required />
          </div>
          <div class="space-y-1">
            <Label class="text-xs">验证码 / 恢复码</Label>
            <Input v-model="disableForm.code" class="font-mono h-9 text-xs" required />
          </div>
          <Button type="submit" variant="destructive" class="w-full" :disabled="disablingTotp">
            {{ disablingTotp ? '处理中...' : '确认关闭' }}
          </Button>
        </form>
      </DialogContent>
    </Dialog>
  </div>
</template>
