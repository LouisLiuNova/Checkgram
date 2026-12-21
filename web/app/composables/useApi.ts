export function extractErrorMessage(err: unknown, fallback = '操作失败，请稍后重试'): string {
  if (!err || typeof err !== 'object')
    return fallback
  const e = err as { data?: { detail?: unknown }; message?: string; statusMessage?: string }
  const detail = e.data?.detail
  if (typeof detail === 'string' && detail.trim())
    return detail
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { loc?: unknown[]; msg?: string }
    const field = Array.isArray(first?.loc) ? String(first.loc[first.loc.length - 1] || '') : ''
    const fieldMap: Record<string, string> = {
      id: '标识 ID',
      account_id: '执行账号',
      target: '目标机器人',
      times: '执行时间',
      steps: '执行步骤',
      username: '用户名',
      password: '密码',
      timezone: '时区',
    }
    const label = fieldMap[field] || field
    return label ? `请检查「${label}」字段填写是否正确` : fallback
  }
  if (detail && typeof detail === 'object') {
    const obj = detail as { message?: string; path?: string; workflows?: string[] }
    if (obj.path && obj.message)
      return `${obj.path}: ${obj.message}`
    if (obj.message && Array.isArray(obj.workflows) && obj.workflows.length)
      return `${obj.message}：${obj.workflows.join('、')}`
    if (obj.message)
      return obj.message
  }
  return e.statusMessage || e.message || fallback
}

export function useApi() {
  const csrfToken = useState<string>('checkgram-csrf-token', () => '')
  const authUser = useState<any>('checkgram-auth-user', () => null)

  async function request<T>(
    url: string,
    options: {
      method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
      body?: Record<string, any> | string | null
      query?: Record<string, string | number | boolean | undefined | null>
      skipAuthRedirect?: boolean
    } = {},
  ): Promise<T> {
    const method = options.method || 'GET'
    const headers: Record<string, string> = {}
    if (method !== 'GET' && csrfToken.value) {
      headers['X-CSRF-Token'] = csrfToken.value
    }

    const cleanQuery: Record<string, string | number | boolean> = {}
    if (options.query) {
      for (const [k, v] of Object.entries(options.query)) {
        if (v !== undefined && v !== null && v !== '')
          cleanQuery[k] = v
      }
    }

    try {
      return await $fetch<T>(url, {
        method,
        body: options.body ?? undefined,
        query: Object.keys(cleanQuery).length ? cleanQuery : undefined,
        headers,
        credentials: 'include',
      })
    }
    catch (err: any) {
      const code = err?.statusCode || err?.response?.status
      if (code === 401 && !options.skipAuthRedirect) {
        authUser.value = null
        csrfToken.value = ''
        const route = useRoute()
        if (route.path !== '/login' && route.path !== '/setup') {
          await navigateTo('/login')
        }
      }
      throw err
    }
  }

  return { request, csrfToken }
}
