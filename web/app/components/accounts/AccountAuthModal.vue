<script setup lang="ts">
import { toast } from 'vue-sonner'

const props = defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  'saved': []
}>()

const api = useApi()
const tab = ref<'login' | 'token'>('login')
const step = ref<1 | 2 | 3>(1)
const flowId = ref('')
const busy = ref(false)
const errorMsg = ref('')

const loginForm = reactive({
  account_id: '',
  display_name: '',
  phone: '',
  code: '',
  password: '',
  overwrite: false,
})

const tokenForm = reactive({
  account_id: '',
  display_name: '',
  string_session: '',
  overwrite: false,
})

async function cleanupFlow() {
  if (!flowId.value)
    return
  const id = flowId.value
  flowId.value = ''
  try {
    await api.request(`/api/v1/accounts/auth/${id}`, { method: 'DELETE' })
  }
  catch {
    // ignore
  }
}

watch(
  () => props.open,
  (isOpen) => {
    if (!isOpen) {
      cleanupFlow()
      step.value = 1
      errorMsg.value = ''
      loginForm.code = ''
      loginForm.password = ''
      tokenForm.string_session = ''
    }
  },
)

async function startLogin() {
  errorMsg.value = ''
  busy.value = true
  try {
    const res = await api.request<{ flow_id: string }>('/api/v1/accounts/auth/start', {
      method: 'POST',
      body: {
        account_id: loginForm.account_id.trim(),
        display_name: loginForm.display_name.trim(),
        phone: loginForm.phone.trim(),
        overwrite: loginForm.overwrite,
      },
    })
    flowId.value = res.flow_id
    step.value = 2
  }
  catch (err) {
    errorMsg.value = extractErrorMessage(err, '发送验证码失败')
  }
  finally {
    busy.value = false
  }
}

async function submitCode() {
  errorMsg.value = ''
  busy.value = true
  try {
    const res = await api.request<{ stage: string }>(`/api/v1/accounts/auth/${flowId.value}/verify-code`, {
      method: 'POST',
      body: { code: loginForm.code.trim() },
    })
    if (res.stage === 'awaiting_password') {
      step.value = 3
      return
    }
    flowId.value = ''
    toast.success('账号登录成功')
    emit('saved')
    emit('update:open', false)
  }
  catch (err) {
    errorMsg.value = extractErrorMessage(err, '验证码校验失败')
    step.value = 1
    flowId.value = ''
  }
  finally {
    busy.value = false
  }
}

async function submitPassword() {
  errorMsg.value = ''
  busy.value = true
  try {
    await api.request(`/api/v1/accounts/auth/${flowId.value}/verify-password`, {
      method: 'POST',
      body: { password: loginForm.password },
    })
    flowId.value = ''
    toast.success('账号登录成功')
    emit('saved')
    emit('update:open', false)
  }
  catch (err) {
    errorMsg.value = extractErrorMessage(err, '两步验证密码错误')
    step.value = 1
    flowId.value = ''
  }
  finally {
    busy.value = false
  }
}

async function submitImport() {
  errorMsg.value = ''
  busy.value = true
  try {
    await api.request('/api/v1/accounts/import-session', {
      method: 'POST',
      body: {
        account_id: tokenForm.account_id.trim(),
        display_name: tokenForm.display_name.trim(),
        string_session: tokenForm.string_session.trim(),
        overwrite: tokenForm.overwrite,
      },
    })
    toast.success('会话验证通过并已保存')
    emit('saved')
    emit('update:open', false)
  }
  catch (err) {
    errorMsg.value = extractErrorMessage(err, '导入会话失败')
  }
  finally {
    busy.value = false
  }
}
</script>

<template>
  <Dialog :open="open" @update:open="emit('update:open', $event)">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle>添加或更新账号</DialogTitle>
        <DialogDescription>可通过手机号登录，或直接粘贴已有会话字符串。</DialogDescription>
      </DialogHeader>

      <div class="space-y-4 text-xs">
        <div class="grid grid-cols-2 rounded-md border bg-muted p-0.5">
          <button
            type="button"
            class="py-1.5 rounded font-medium transition-colors"
            :class="tab === 'login' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'"
            @click="tab = 'login'; errorMsg = ''"
          >
            手机号登录
          </button>
          <button
            type="button"
            class="py-1.5 rounded font-medium transition-colors"
            :class="tab === 'token' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'"
            @click="tab = 'token'; errorMsg = ''"
          >
            导入会话凭证
          </button>
        </div>

        <div v-if="errorMsg" class="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-destructive">
          {{ errorMsg }}
        </div>

        <!-- Tab 1: 手机号分步登录 -->
        <template v-if="tab === 'login'">
          <div class="flex items-center gap-2 text-muted-foreground">
            <span :class="step === 1 ? 'text-primary font-semibold' : ''">1. 填写手机号</span>
            <span>→</span>
            <span :class="step === 2 ? 'text-primary font-semibold' : ''">2. 验证码</span>
            <span>→</span>
            <span :class="step === 3 ? 'text-primary font-semibold' : ''">3. 二次密码</span>
          </div>

          <form v-if="step === 1" class="space-y-3" @submit.prevent="startLogin">
            <div class="grid grid-cols-2 gap-2.5">
              <div class="space-y-1">
                <Label class="text-xs">账号标识</Label>
                <Input v-model="loginForm.account_id" placeholder="primary" class="font-mono h-9 text-xs" required />
              </div>
              <div class="space-y-1">
                <Label class="text-xs">备注名称</Label>
                <Input v-model="loginForm.display_name" placeholder="主力账号" class="h-9 text-xs" />
              </div>
            </div>
            <div class="space-y-1">
              <Label class="text-xs">手机号（含区号）</Label>
              <Input v-model="loginForm.phone" placeholder="+8613800138000" class="font-mono h-9 text-xs" required />
            </div>
            <label class="flex items-center gap-2 cursor-pointer">
              <input v-model="loginForm.overwrite" type="checkbox" class="accent-primary">
              <span>若账号已存在，覆盖原有会话</span>
            </label>
            <Button type="submit" class="w-full" :disabled="busy">
              {{ busy ? '发送中...' : '发送验证码' }}
            </Button>
          </form>

          <form v-else-if="step === 2" class="space-y-3" @submit.prevent="submitCode">
            <p class="text-muted-foreground">
              请输入 Telegram 客户端收到的登录验证码。
            </p>
            <Input v-model="loginForm.code" placeholder="12345" class="font-mono text-center tracking-widest h-10 text-sm" required />
            <Button type="submit" class="w-full" :disabled="busy">
              {{ busy ? '验证中...' : '提交验证码' }}
            </Button>
          </form>

          <form v-else class="space-y-3" @submit.prevent="submitPassword">
            <p class="text-warning">
              该账号已开启两步验证，请输入云端密码。
            </p>
            <Input v-model="loginForm.password" type="password" placeholder="请输入两步验证密码" class="h-9 text-xs" required />
            <Button type="submit" class="w-full" :disabled="busy">
              {{ busy ? '验证中...' : '完成登录' }}
            </Button>
          </form>
        </template>

        <!-- Tab 2: 导入会话凭证 -->
        <form v-else class="space-y-3" @submit.prevent="submitImport">
          <div class="grid grid-cols-2 gap-2.5">
            <div class="space-y-1">
              <Label class="text-xs">账号标识</Label>
              <Input v-model="tokenForm.account_id" placeholder="secondary" class="font-mono h-9 text-xs" required />
            </div>
            <div class="space-y-1">
              <Label class="text-xs">备注名称</Label>
              <Input v-model="tokenForm.display_name" placeholder="备用账号" class="h-9 text-xs" />
            </div>
          </div>
          <div class="space-y-1">
            <Label class="text-xs">会话字符串</Label>
            <Textarea v-model="tokenForm.string_session" rows="3" placeholder="粘贴完整的会话凭证，验证通过后自动保存且不再明文显示" class="font-mono text-xs" required />
          </div>
          <label class="flex items-center gap-2 cursor-pointer">
            <input v-model="tokenForm.overwrite" type="checkbox" class="accent-primary">
            <span>若账号已存在，覆盖原有会话</span>
          </label>
          <Button type="submit" class="w-full" :disabled="busy">
            {{ busy ? '验证并保存中...' : '验证并保存' }}
          </Button>
        </form>
      </div>
    </DialogContent>
  </Dialog>
</template>
