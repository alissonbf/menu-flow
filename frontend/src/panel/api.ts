import type { OrderBase } from '../shared/order'
import { RequestError, send } from '../shared/http'

export type Role = 'owner' | 'attendant' | 'courier'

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

export type Missing = 'restaurant' | 'delivery_fee' | 'hours' | 'neighborhoods' | 'menu' | 'payment'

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

export interface PanelOrder extends OrderBase {
  id: number
  customer_phone: string
  answered_by: string | null
  courier: { id: number; name: string } | null
  out_at: string | null
  delivery_problem: string
}

export interface Courier {
  id: number
  name: string
  /** Pedidos que está levando agora. */
  out: number
}

export interface Orders {
  active: PanelOrder[]
  finished: PanelOrder[]
  couriers: Courier[]
}

export interface Summary {
  day: string
  today: string
  order_count: number
  canceled_count: number
  items_cents: number
  delivery_fees_cents: number
  received_cents: number
  refunded_cents: number
  net_cents: number
  orders: PanelOrder[]
  refunds_of_other_days: {
    order_number: number
    paid_at: string
    amount_cents: number
    reason: string
    by: string | null
  }[]
}

export const signedOut = new EventTarget()

export async function call<T = void>(method: string, path: string, body?: unknown): Promise<T> {
  try {
    return await send<T>(method, `/panel${path}`, body)
  } catch (error) {
    if (error instanceof RequestError && error.status === 401) {
      signedOut.dispatchEvent(new Event('signedout'))
    }
    throw error
  }
}
