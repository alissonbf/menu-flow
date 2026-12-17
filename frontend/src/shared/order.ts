export type OrderStatus = 'awaiting_payment' | 'paid' | 'preparing' | 'ready' | 'delivered' | 'canceled'

export interface OrderLine {
  name: string
  quantity: number
  unit_price_cents: number
  options: { group: string; name: string; price_cents: number }[]
  note: string
}

export interface OrderBase {
  number: number
  status: OrderStatus
  seconds_left: number | null
  cancel_reason: 'customer' | 'refused' | 'no_answer' | 'not_paid' | null
  refusal_note: string
  customer_name: string
  neighborhood: string
  street: string
  street_number: string
  complement: string
  subtotal_cents: number
  delivery_fee_cents: number
  total_cents: number
  refunded_cents: number
  created_at: string
  paid_at: string | null
  lines: OrderLine[]
}
