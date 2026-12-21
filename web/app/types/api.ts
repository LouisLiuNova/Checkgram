export interface SetupStatus {
  initialized: boolean
  has_legacy_config: boolean
  setup_token_required: boolean
}

export interface AuthUser {
  username: string
  totp_enabled: boolean
  recovery_codes_remaining?: number
  csrf_token: string
  session_id?: string
}

export interface SchedulerSnapshot {
  state: 'idle' | 'busy' | 'stopped'
  current_run_id: string | null
  current_workflow_id: string | null
  current_trigger_type: string | null
  queue_length: number
  last_error: string | null
  next_trigger: UpcomingSchedule | null
}

export interface UpcomingSchedule {
  workflow_id: string
  workflow_name: string
  account_id: string
  target: string
  scheduled_at: string
}

export interface StateStatItem {
  state: string
  count: number
  percentage: number
}

export interface DailySeriesItem {
  date: string
  total: number
  success: number
  failure: number
  success_rate: number
}

export interface DefinitionByAccountItem {
  account_id: string
  enabled_count: number
  disabled_count: number
}

export interface WorkflowRankingItem {
  workflow_id: string
  name: string
  success: number
  failure: number
  success_rate: number
}

export interface WorkflowRunItem {
  id: string
  workflow_id: string
  workflow_name: string
  account_id: string
  trigger_type: 'scheduled' | 'manual'
  status: 'queued' | 'running' | 'success' | 'failure' | 'cancelled'
  reason: string
  failed_step_id: string | null
  attempts: number
  started_at: string | null
  finished_at: string | null
  duration_ms: number | null
  created_at: string
}

export interface WorkflowRunEventItem {
  id: number
  attempt_number: number
  attempt_id: string
  step_id: string
  action: string
  result: string
  event_kind: string | null
  level: string
  message: string
  created_at: string
}

export interface WorkflowRunDetail extends WorkflowRunItem {
  events: WorkflowRunEventItem[]
}

export interface AccountHealthItem {
  id: string
  display_name: string
  identity_label: string
  session_status: 'ready' | 'missing' | 'invalid'
  last_verified_at: string | null
}

export interface DashboardOverview {
  range: string
  timezone: string
  start_date: string
  end_date: string
  scheduler: SchedulerSnapshot
  kpis: {
    total_workflows: number
    enabled_workflows: number
    disabled_workflows: number
    total_accounts: number
    ready_accounts: number
    unhealthy_accounts: number
    window_total_runs: number
    window_success_rate: number
  }
  workflow_state_stats: StateStatItem[]
  step_state_stats: StateStatItem[]
  daily_series: DailySeriesItem[]
  definition_by_account: DefinitionByAccountItem[]
  workflow_run_ranking: WorkflowRankingItem[]
  upcoming_schedules: UpcomingSchedule[]
  recent_runs: WorkflowRunItem[]
  account_health: AccountHealthItem[]
}

export interface WorkflowCase {
  id: string
  match: 'exact' | 'contains'
  value: string
  next: string
}

export interface WorkflowStep {
  id: string
  type: 'send' | 'wait' | 'click'
  text?: string | null
  button_match?: 'exact' | 'contains' | null
  timeout?: number | null
  next?: string | null
  timeout_next?: string | null
  cases?: WorkflowCase[]
}

export interface WorkflowItem {
  id: string
  name: string
  description: string
  account_id: string
  account_session_status: 'ready' | 'missing' | 'invalid'
  target: string
  enabled: boolean
  times: string[]
  steps: WorkflowStep[]
  next_run_at: string | null
  last_run: WorkflowRunItem | null
  toml_preview?: string
  created_at: string
  updated_at: string
}

export interface WorkflowDraftPayload {
  id: string
  name: string
  description: string
  account_id: string
  target: string
  enabled: boolean
  times: string[]
  steps: WorkflowStep[]
}

export interface WorkflowValidationResponse {
  valid: boolean
  errors: { path: string; message: string }[]
  toml_preview: string
}

export interface AccountItem {
  id: string
  display_name: string
  identity_label: string
  session_status: 'ready' | 'missing' | 'invalid'
  referenced_workflows: string[]
  last_verified_at: string | null
  updated_at: string
}

export interface AppSettingsData {
  timezone: string
  step_timeout: number
  run_retention_days: number
  run_retention_max: number
  updated_at: string
}

export interface TelegramApiStatus {
  configured: boolean
  source: 'database' | 'env' | 'none'
  api_id: number | null
  api_hash_masked: string | null
}

export interface ActiveSessionItem {
  id: string
  is_current: boolean
  ip_hint: string
  user_agent: string
  created_at: string
  last_seen_at: string
  expires_at: string
}
