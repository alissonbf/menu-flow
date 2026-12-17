import { CapacitorHttp } from '@capacitor/core'

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(`HTTP ${status}`)
  }
}

/**
 * Usa o HTTP nativo: depois de 5 minutos em segundo plano, o Android limita as
 * requisições feitas pela WebView.
 */
export async function post<T>(url: string, data: unknown): Promise<T> {
  const response = await CapacitorHttp.post({
    url,
    data,
    headers: { 'Content-Type': 'application/json' },
    connectTimeout: 10_000,
    readTimeout: 10_000,
  })
  if (response.status < 200 || response.status >= 300) throw new ApiError(response.status)
  return response.data as T
}
