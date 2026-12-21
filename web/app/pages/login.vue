<script setup lang="ts">
import { toast } from 'vue-sonner'

definePageMeta({
  layout: 'auth',
})

const auth = useAuth()
const api = useApi()

const step = ref<'password' | 'totp'>('password')
const username = ref('admin')
const password = ref('')
const challengeToken = ref('')
const totpCode = ref('')
const submitting = ref(false)
const errorMsg = ref('')

async function submitPassword() {
  errorMsg.value = ''
  submitting.value = true
  try {
    const res = await api.request<{
      status: 'authenticated' | 'totp_required'
      username?: string
      totp_enabled?: boolean
      csrf_token?: string
      challenge_token?: string
    }>('/api/v1/auth/login', {
      method: 'POST',
      skipAuthRedirect: true,
      body: {
        username: username.value.trim(),
        password: password.value,
      },
    })
    if (res.status === 'totp_required' && res.challenge_token) {
      challengeToken.value = res.challenge_token
      step.value = 'totp'
      totpCode.value = ''
      return
    }
    if (res.status === 'authenticated' && res.username && res.csrf_token) {
      auth.setAuthenticated({
        username: res.username,
        totp_enabled: Boolean(res.totp_enabled),
        csrf_token: res.csrf_token,
      })
      await navigateTo('/')
    }
  }
  catch (err) {
    errorMsg.value = extractErrorMessage(err, '登录失败，请检查账号和密码')
  }
  finally {
    submitting.value = false
  }
}

async function submitTotp() {
  errorMsg.value = ''
  submitting.value = true
  try {
    const res = await api.request<{
      status: 'authenticated'
      username: string
      totp_enabled: boolean
      used_recovery_code?: boolean
      csrf_token: string
    }>('/api/v1/auth/login/totp', {
      method: 'POST',
      skipAuthRedirect: true,
      body: {
        challenge_token: challengeToken.value,
        code: totpCode.value.trim(),
      },
    })
    auth.setAuthenticated({
      username: res.username,
      totp_enabled: res.totp_enabled,
      csrf_token: res.csrf_token,
    })
    if (res.used_recovery_code)
      toast.warning('本次使用了备用恢复码，请及时补充或保存剩余恢复码')
    await navigateTo('/')
  }
  catch (err) {
    errorMsg.value = extractErrorMessage(err, '验证码无效，请重试')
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
        {{ step === 'password' ? '登录控制台' : '两步验证' }}
      </CardTitle>
      <CardDescription>
        {{ step === 'password' ? '请输入管理员账号和密码。' : '请输入验证器中的 6 位数字或备用恢复码。' }}
      </CardDescription>
    </CardHeader>
    <CardContent>
      <form v-if="step === 'password'" class="space-y-4" @submit.prevent="submitPassword">
        <div v-if="errorMsg" class="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
          {{ errorMsg }}
        </div>

        <div class="space-y-1.5">
          <Label for="login-username">用户名</Label>
          <Input id="login-username" v-model="username" autocomplete="username" required />
        </div>

        <div class="space-y-1.5">
          <Label for="login-password">密码</Label>
          <Input id="login-password" v-model="password" type="password" autocomplete="current-password" required />
        </div>

        <Button type="submit" class="w-full" :disabled="submitting">
          {{ submitting ? '登录中...' : '登录' }}
        </Button>
      </form>

      <form v-else class="space-y-4" @submit.prevent="submitTotp">
        <div v-if="errorMsg" class="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
          {{ errorMsg }}
        </div>

        <div class="space-y-1.5">
          <Label for="login-totp">动态验证码 / 恢复码</Label>
          <Input
            id="login-totp"
            v-model="totpCode"
            placeholder="例如 123456"
            class="font-mono text-center tracking-widest"
            autocomplete="one-time-code"
            required
          />
        </div>

        <div class="flex gap-2">
          <Button type="button" variant="outline" class="flex-1" @click="step = 'password'; errorMsg = ''">
            返回
          </Button>
          <Button type="submit" class="flex-1" :disabled="submitting">
            {{ submitting ? '验证中...' : '确认登录' }}
          </Button>
        </div>
      </form>
    </CardContent>
  </Card>
</template>
