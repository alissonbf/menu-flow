export interface TestTokens {
  courier_token: string
  viewer_token: string
}

export interface Gap {
  started_at: number
  seconds: number
  page_hidden: boolean
}

export interface Summary {
  ended: boolean
  active_seconds: number
  positions: number
  median_accuracy_m: number | null
  max_fix_age_seconds: number | null
  max_delivery_delay_seconds: number | null
  gaps: Gap[]
  gap_seconds_total: number
  hidden_count: number
  wake_lock_losses: number
  page_reloads: number
  geo_errors: number
  battery_start: number | null
  battery_end: number | null
}

export interface View {
  position: { lat: number; lng: number; accuracy: number; age_seconds: number } | null
  summary: Summary
}

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(`HTTP ${status}`)
  }
}

export async function request<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method: body === undefined ? 'GET' : 'POST',
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: 'no-store',
    signal: AbortSignal.timeout(10_000),
  })
  if (!response.ok) throw new ApiError(response.status)
  return (response.status === 204 ? undefined : await response.json()) as T
}
