import type { SchedulerSnapshot, WorkflowRunEventItem } from '~/types/api'

type RunUpdatePayload = {
  run_id: string
  workflow_id: string
  status: string
  reason?: string
  attempts?: number
  duration_ms?: number
}

type RunEventPayload = {
  run_id: string
  event: WorkflowRunEventItem
}

export function useEventStream() {
  const schedulerState = useState<SchedulerSnapshot | null>('checkgram-live-scheduler', () => null)
  const lastRunUpdate = useState<{ ts: number; data: RunUpdatePayload } | null>('checkgram-live-run-update', () => null)
  const lastRunEvent = useState<{ ts: number; data: RunEventPayload } | null>('checkgram-live-run-event', () => null)
  const connected = useState<boolean>('checkgram-live-connected', () => false)

  let source: EventSource | null = null
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null
  let manualClose = false

  function connect() {
    if (import.meta.server || source)
      return
    manualClose = false
    source = new EventSource('/api/v1/events/stream', { withCredentials: true })

    source.onopen = () => {
      connected.value = true
    }

    source.addEventListener('scheduler_state', (evt: MessageEvent) => {
      try {
        const parsed = JSON.parse(evt.data)
        if (parsed?.data)
          schedulerState.value = parsed.data
      }
      catch {
        // ignore malformed frames
      }
    })

    source.addEventListener('run_updated', (evt: MessageEvent) => {
      try {
        const parsed = JSON.parse(evt.data)
        if (parsed?.data)
          lastRunUpdate.value = { ts: Date.now(), data: parsed.data }
      }
      catch {
        // ignore
      }
    })

    source.addEventListener('run_event', (evt: MessageEvent) => {
      try {
        const parsed = JSON.parse(evt.data)
        if (parsed?.data)
          lastRunEvent.value = { ts: Date.now(), data: parsed.data }
      }
      catch {
        // ignore
      }
    })

    source.onerror = () => {
      connected.value = false
      if (source) {
        source.close()
        source = null
      }
      if (!manualClose && !reconnectTimer) {
        reconnectTimer = setTimeout(() => {
          reconnectTimer = null
          connect()
        }, 4000)
      }
    }
  }

  function disconnect() {
    manualClose = true
    connected.value = false
    if (reconnectTimer) {
      clearTimeout(reconnectTimer)
      reconnectTimer = null
    }
    if (source) {
      source.close()
      source = null
    }
  }

  return {
    schedulerState,
    lastRunUpdate,
    lastRunEvent,
    connected,
    connect,
    disconnect,
  }
}
