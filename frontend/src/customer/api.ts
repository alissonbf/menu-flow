import type { Position } from '../shared/LiveMap'
import type { OrderBase } from '../shared/order'

export interface MenuOption {
  id: number
  name: string
  price_cents: number
  available: boolean
}

export interface MenuGroup {
  id: number
  name: string
  min_choices: number
  max_choices: number
  options: MenuOption[]
}

export interface MenuItem {
  id: number
  name: string
  description: string
  price_cents: number
  photo_url: string | null
  available: boolean
  group_ids: number[]
}

export interface PublicRestaurant {
  name: string
  phone: string
  status: 'incomplete' | 'paused' | 'open' | 'closed'
  next_opening: { weekday: number; opens: number; today: boolean } | null
  delivery_fee_cents: number | null
  minimum_order_cents: number
  neighborhoods: { id: number; name: string }[]
}

export interface PublicMenu {
  restaurant: PublicRestaurant
  categories: { id: number; name: string; items: MenuItem[] }[]
  groups: MenuGroup[]
}

export interface CustomerOrder extends OrderBase {
  restaurant: { name: string; phone: string }
  /** Só durante a saída do entregador. */
  delivery: { courier: string; stops_before: number; position: Position | null } | null
  delivery_failed: boolean
  can_simulate_payment: boolean
}
