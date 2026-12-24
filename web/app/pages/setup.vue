<script setup lang="ts">
import type { AuthUser } from '~/types/api'
import { toast } from 'vue-sonner'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '~/components/ui/select'

definePageMeta({
  layout: 'auth',
})

const auth = useAuth()
const api = useApi()
const setupStatus = computed(() => auth.setupStatus.value)

const form = reactive({
  setup_token: '',
  username: 'admin',
  password: '',
  confirm_password: '',
  timezone: 'Asia/Shanghai',
  import_legacy_config: false,
})

watch(
  () => setupStatus.value?.has_legacy_config,
  (hasLegacy) => {
    if (hasLegacy)
      form.import_legacy_config = true
  },
  { immediate: true },
)

const submitting = ref(false)
const errorMsg = ref('')

const commonTimezones = [
  'Asia/Shanghai',
  'Asia/Tokyo',
  'Asia/Hong_Kong',
  'Asia/Singapore',
  'UTC',
  'America/New_York',
  'Europe/London',
]

async function handleSubmit() {
  errorMsg.value = ''
  if (form.password.length < 8) {
    errorMsg.value = '密码长度至少为 8 位'
    return
  }
  if (form.password !== form.confirm_password) {
    errorMsg.value = '两次输入的密码不一致'
    return
  }
  submitting.value = true
  try {
    const res = await api.request<AuthUser & { imported_workflows: number }>('/api/v1/setup/initialize', {
      method: 'POST',
      skipAuthRedirect: true,
      body: {
        setup_token: form.setup_token.trim(),
        username: form.username.trim(),
        password: form.password,
        timezone: form.timezone.trim(),
        import_legacy_config: form.import_legacy_config,
      },
    })
    auth.setAuthenticated({
      username: res.username,
      totp_enabled: res.totp_enabled,
      csrf_token: res.csrf_token,
    })
    toast.success(
      res.imported_workflows > 0
        ? `初始化完成，已导入 ${res.imported_workflows} 个工作流`
        : '初始化完成',
    )
    await navigateTo('/')
  }
  catch (err) {
    errorMsg.value = extractErrorMessage(err, '初始化失败，请检查填写内容')
  }
  finally {
    submitting.value = false
  }
}
</script>

<template>
  <Card>
    <CardHeader class="space-y-1">
      <CardTitle class="text-lg">
        初始化控制台
      </CardTitle>
      <CardDescription>
        创建管理员账号并确认默认时区。
      </CardDescription>
    </CardHeader>
    <CardContent>
      <form class="space-y-4" @submit.prevent="handleSubmit">
        <div v-if="errorMsg" class="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
          {{ errorMsg }}
        </div>

        <div v-if="setupStatus?.setup_token_required" class="space-y-1.5">
          <Label for="setup-token">初始化口令</Label>
          <Input
            id="setup-token"
            v-model="form.setup_token"
            type="password"
            placeholder="请输入启动时生成的口令"
            autocomplete="off"
            required
          />
        </div>

        <div class="space-y-1.5">
          <Label for="setup-username">管理员用户名</Label>
          <Input id="setup-username" v-model="form.username" autocomplete="username" required />
        </div>

        <div class="space-y-1.5">
          <Label for="setup-password">登录密码</Label>
          <Input id="setup-password" v-model="form.password" type="password" placeholder="至少 8 位" autocomplete="new-password" required />
        </div>

        <div class="space-y-1.5">
          <Label for="setup-confirm">确认密码</Label>
          <Input id="setup-confirm" v-model="form.confirm_password" type="password" placeholder="再次输入密码" autocomplete="new-password" required />
        </div>

        <div class="space-y-1.5">
          <Label for="setup-timezone">默认时区</Label>
          <Select v-model="form.timezone">
            <SelectTrigger id="setup-timezone" aria-label="默认时区" class="w-full bg-background">
              <SelectValue placeholder="选择默认时区" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem v-for="tz in commonTimezones" :key="tz" :value="tz">
                {{ tz }}
              </SelectItem>
            </SelectContent>
          </Select>
        </div>

        <label v-if="setupStatus?.has_legacy_config" class="flex items-center gap-2 text-sm cursor-pointer pt-1">
          <input v-model="form.import_legacy_config" type="checkbox" class="rounded border-input accent-primary">
          <span>导入现有配置文件中的工作流</span>
        </label>

        <Button type="submit" class="w-full" :disabled="submitting">
          {{ submitting ? '正在初始化...' : '完成初始化' }}
        </Button>
      </form>
    </CardContent>
  </Card>
</template>
