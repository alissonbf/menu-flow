import { Capacitor, CapacitorHttp } from '@capacitor/core'

/** Falso em /entregador/, a versão aberta no navegador. */
export const isApp = Capacitor.isNativePlatform()

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

/**
 * Usa o HTTP nativo: depois de 5 minutos em segundo plano, o Android limita as
 * requisições feitas pela WebView.
 */
export async function request<T>(method: string, url: string, data?: unknown, token?: string): Promise<T> {
  const headers: Record<string, string> = {}
  if (data !== undefined) headers['Content-Type'] = 'application/json'
  if (token) headers.Authorization = `Bearer ${token}`
  const response = await CapacitorHttp.request({
    method,
    url,
    data,
    headers,
    connectTimeout: 10_000,
    readTimeout: 10_000,
  }).catch(() => {
    throw new ApiError(0, 'Sem conexão com o servidor. Tente de novo.')
  })
  if (response.status < 200 || response.status >= 300) {
    const detail = response.data?.detail
    throw new ApiError(
      response.status,
      typeof detail === 'string' ? detail : 'O servidor não respondeu como esperado. Tente de novo.',
    )
  }
  return response.data as T
}

const SERVER_KEY = 'menu-flow:server'
export const savedServer = () => localStorage.getItem(SERVER_KEY) ?? (isApp ? '' : location.origin)
export const saveServer = (server: string) => localStorage.setItem(SERVER_KEY, server)

/** Sem o protocolo, só endereços da rede local usam HTTP: pela internet, a senha iria aberta. */
export function parseServer(value: string): string | null {
  const text = value.trim()
  const local = /^(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(text)
  try {
    return new URL(/^https?:\/\//i.test(text) ? text : `${local ? 'http' : 'https'}://${text}`).origin
  } catch {
    return null
  }
}
