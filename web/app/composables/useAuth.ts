import type { AuthUser, SetupStatus } from '~/types/api'

export function useAuth() {
  const user = useState<AuthUser | null>('checkgram-auth-user', () => null)
  const csrfToken = useState<string>('checkgram-csrf-token', () => '')
  const setupStatus = useState<SetupStatus | null>('checkgram-setup-status', () => null)
  const checked = useState<boolean>('checkgram-auth-checked', () => false)

  const isAuthenticated = computed(() => Boolean(user.value))

  async function checkSetupStatus(force = false): Promise<SetupStatus> {
    if (setupStatus.value && !force)
      return setupStatus.value
    const data = await $fetch<SetupStatus>('/api/v1/setup/status', {
      credentials: 'include',
    })
    setupStatus.value = data
    return data
  }

  async function fetchMe(): Promise<AuthUser | null> {
    try {
      const me = await $fetch<AuthUser>('/api/v1/auth/me', {
        credentials: 'include',
      })
      user.value = me
      csrfToken.value = me.csrf_token
      return me
    }
    catch {
      user.value = null
      csrfToken.value = ''
      return null
    }
  }

  function setAuthenticated(me: AuthUser) {
    user.value = me
    csrfToken.value = me.csrf_token
    if (setupStatus.value)
      setupStatus.value = { ...setupStatus.value, initialized: true }
    checked.value = true
  }

  async function logout() {
    const api = useApi()
    try {
      await api.request('/api/v1/auth/logout', { method: 'POST', skipAuthRedirect: true })
    }
    catch {
      // ignore logout error if session already expired
    }
    user.value = null
    csrfToken.value = ''
    await navigateTo('/login')
  }

  return {
    user,
    csrfToken,
    setupStatus,
    checked,
    isAuthenticated,
    checkSetupStatus,
    fetchMe,
    setAuthenticated,
    logout,
  }
}
