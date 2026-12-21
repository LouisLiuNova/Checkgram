export function statusLabel(status: string): string {
  const map: Record<string, string> = {
    success: '成功',
    failure: '失败',
    running: '运行中',
    queued: '排队中',
    cancelled: '已取消',
    ready: '就绪',
    missing: '未连接',
    invalid: '已失效',
    step_ok: '正常推进',
    timeout_next: '超时转分支',
    timeout: '超时',
    unmatched: '未匹配回复',
    button_error: '按钮异常',
    button_missing: '未找到按钮',
    button_ambiguous: '匹配到多个按钮',
    unsupported_button: '不支持的按钮',
    send_failed: '发送失败',
    budget_exhausted: '超出重试时限',
    cancelled_by_user: '手动取消',
    auth_or_config_error: '账号或配置异常',
    config_error: '配置错误',
    unexpected_error: '执行异常',
    workflow_deleted: '工作流已删除',
    started: '开始执行',
  }
  return map[status] || status
}

export function statusColorClass(status: string): string {
  switch (status) {
    case 'success':
    case 'ready':
    case 'step_ok':
      return 'text-success bg-success/10 border-success/20'
    case 'failure':
    case 'missing':
    case 'button_error':
    case 'button_missing':
    case 'button_ambiguous':
    case 'unsupported_button':
    case 'send_failed':
    case 'budget_exhausted':
    case 'auth_or_config_error':
    case 'config_error':
    case 'unexpected_error':
      return 'text-destructive bg-destructive/10 border-destructive/20'
    case 'running':
      return 'text-primary bg-primary/10 border-primary/20'
    case 'queued':
    case 'invalid':
    case 'timeout_next':
    case 'timeout':
    case 'unmatched':
      return 'text-warning bg-warning/15 border-warning/30'
    default:
      return 'text-muted-foreground bg-muted border-border'
  }
}

export function statusHexColor(status: string): string {
  switch (status) {
    case 'success':
    case 'step_ok':
      return '#16a34a'
    case 'failure':
    case 'button_error':
    case 'send_failed':
    case 'budget_exhausted':
      return '#dc2626'
    case 'running':
    case 'timeout_next':
      return '#2563eb'
    case 'queued':
    case 'timeout':
      return '#d97706'
    case 'unmatched':
      return '#7c3aed'
    default:
      return '#64748b'
  }
}

export function formatDateTime(iso: string | null | undefined, timezone?: string): string {
  if (!iso)
    return '-'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime()))
    return iso
  try {
    return new Intl.DateTimeFormat('zh-CN', {
      timeZone: timezone || undefined,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    }).format(d)
  }
  catch {
    return d.toLocaleString('zh-CN')
  }
}

export function formatShortTime(iso: string | null | undefined, timezone?: string): string {
  if (!iso)
    return '-'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime()))
    return iso
  try {
    return new Intl.DateTimeFormat('zh-CN', {
      timeZone: timezone || undefined,
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).format(d)
  }
  catch {
    return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
  }
}

export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined)
    return '-'
  if (ms < 1000)
    return `${ms} 毫秒`
  const totalSec = Math.round(ms / 1000)
  if (totalSec < 60)
    return `${(ms / 1000).toFixed(1)} 秒`
  const min = Math.floor(totalSec / 60)
  const sec = totalSec % 60
  return `${min} 分 ${sec} 秒`
}
