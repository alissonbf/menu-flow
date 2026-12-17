export type Role = 'owner' | 'attendant'

export interface User {
  id: number
  name: string
  login: string
  role: Role
  active: boolean
}

export interface Period {
  weekday: number
  opens: number
  closes: number
}

export type Missing = 'restaurant' | 'delivery_fee' | 'hours' | 'neighborhoods' | 'menu'

export interface Settings {
  name: string
  phone: string
  timezone: string
  delivery_fee_cents: number | null
  minimum_order_cents: number
  paused: boolean
  status: 'incomplete' | 'paused' | 'open' | 'closed'
  missing: Missing[]
  hours: Period[]
  neighborhoods: { id: number; name: string }[]
}

export interface Item {
  id: number
  category_id: number
  name: string
  description: string
  price_cents: number
  visible: boolean
  sold_out: boolean
  photo_url: string | null
  group_ids: number[]
}

export interface Category {
  id: number
  name: string
  items: Item[]
}

export interface Option {
  id: number
  name: string
  price_cents: number
  sold_out: boolean
}

export interface Group {
  id: number
  name: string
  min_choices: number
  max_choices: number
  options: Option[]
}

export interface Menu {
  categories: Category[]
  groups: Group[]
}

export class PanelError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

export const signedOut = new EventTarget()

async function errorMessage(response: Response): Promise<string> {
  const detail = await response
    .json()
    .then((body) => body.detail)
    .catch(() => null)
  if (typeof detail === 'string') return detail
  // As mensagens próprias da API chegam com este prefixo; as demais são técnicas.
  const own = Array.isArray(detail) && String(detail[0]?.msg).match(/^Value error, (.+\.)$/)
  if (own) return own[1]
  if (response.status === 422) return 'Confira os campos: há um valor inválido.'
  return 'O servidor não respondeu como esperado. Tente de novo.'
}

export async function call<T = void>(method: string, path: string, body?: unknown): Promise<T> {
  const isFile = body instanceof Blob
  let response: Response
  try {
    response = await fetch(`/api/panel${path}`, {
      method,
      headers: body === undefined || isFile ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : isFile ? body : JSON.stringify(body),
      cache: 'no-store',
      signal: AbortSignal.timeout(isFile ? 60_000 : 15_000),
    })
  } catch {
    throw new PanelError(0, 'Sem conexão com o servidor. Tente de novo.')
  }
  if (!response.ok) {
    const message = await errorMessage(response)
    if (response.status === 401) signedOut.dispatchEvent(new Event('signedout'))
    throw new PanelError(response.status, message)
  }
  return (response.status === 204 ? undefined : await response.json()) as T
}
