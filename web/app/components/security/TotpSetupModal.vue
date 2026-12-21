<script setup lang="ts">
import QRCode from 'qrcode'
import { toast } from 'vue-sonner'

const props = defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  'enabled': []
}>()

const api = useApi()
const step = ref<'scan' | 'recovery'>('scan')
const secret = ref('')
const qrSvg = ref('')
const code = ref('')
const recoveryCodes = ref<string[]>([])
const busy = ref(false)
const errorMsg = ref('')

async function initSetup() {
  errorMsg.value = ''
  code.value = ''
  step.value = 'scan'
  recoveryCodes.value = []
  try {
    const res = await api.request<{ secret: string; otpauth_uri: string }>('/api/v1/security/totp/setup', {
      method: 'POST',
    })
    secret.value = res.secret
    qrSvg.value = await QRCode.toString(res.otpauth_uri, {
      type: 'svg',
      width: 180,
      margin: 1,
    })
  }
  catch (err) {
    errorMsg.value = extractErrorMessage(err, '生成二维码失败')
  }
}

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen)
      initSetup()
  },
)

async function confirmEnable() {
  errorMsg.value = ''
  busy.value = true
  try {
    const res = await api.request<{ recovery_codes: string[] }>('/api/v1/security/totp/enable', {
      method: 'POST',
      body: { secret: secret.value, code: code.value.trim() },
    })
    recoveryCodes.value = res.recovery_codes
    step.value = 'recovery'
    emit('enabled')
    toast.success('两步验证已开启')
  }
  catch (err) {
    errorMsg.value = extractErrorMessage(err, '验证码错误，请重试')
  }
  finally {
    busy.value = false
  }
}

async function copyCodes() {
  try {
    await navigator.clipboard.writeText(recoveryCodes.value.join('\n'))
    toast.success('恢复码已复制')
  }
  catch {
    toast.error('复制失败，请手动保存')
  }
}
</script>

<template>
  <Dialog :open="open" @update:open="emit('update:open', $event)">
    <DialogContent class="max-w-md">
      <DialogHeader>
        <DialogTitle>{{ step === 'scan' ? '开启两步验证' : '保存备用恢复码' }}</DialogTitle>
        <DialogDescription>
          {{ step === 'scan' ? '使用身份验证器扫描下方二维码，然后输入 6 位验证码。' : '请妥善保存以下一次性恢复码，每个恢复码仅可使用一次。' }}
        </DialogDescription>
      </DialogHeader>

      <div class="space-y-4 text-xs">
        <div v-if="errorMsg" class="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-destructive">
          {{ errorMsg }}
        </div>

        <template v-if="step === 'scan'">
          <div class="flex flex-col items-center gap-3">
            <div v-if="qrSvg" class="bg-white p-2 rounded-lg border" v-html="qrSvg" />
            <div class="text-muted-foreground font-mono break-all text-center">
              {{ secret }}
            </div>
          </div>

          <form class="space-y-3" @submit.prevent="confirmEnable">
            <div class="space-y-1">
              <Label for="totp-verify-code" class="text-xs">动态验证码</Label>
              <Input
                id="totp-verify-code"
                v-model="code"
                placeholder="6 位数字"
                class="font-mono text-center tracking-widest h-9 text-sm"
                required
              />
            </div>
            <Button type="submit" class="w-full" :disabled="busy">
              {{ busy ? '验证中...' : '验证并开启' }}
            </Button>
          </form>
        </template>

        <template v-else>
          <div class="grid grid-cols-2 gap-2 rounded-md border bg-muted/50 p-3 font-mono text-center">
            <span v-for="rc in recoveryCodes" :key="rc" class="py-1">{{ rc }}</span>
          </div>
          <div class="flex gap-2">
            <Button variant="outline" class="flex-1" @click="copyCodes">
              复制全部
            </Button>
            <Button class="flex-1" @click="emit('update:open', false)">
              我已保存
            </Button>
          </div>
        </template>
      </div>
    </DialogContent>
  </Dialog>
</template>
