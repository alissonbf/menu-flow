import { useEffect, useState } from 'react'
import './order.css'
import { formatDateTime, formatMoney } from './format'
import type { OrderBase } from './order'

export function OrderLines({ order }: { order: OrderBase }) {
  return (
    <>
      <ul className="lines">
        {order.lines.map((line, index) => (
          <li key={index}>
            <div>
              <strong>
                {line.quantity}× {line.name}
              </strong>
              {line.options.map((option, position) => (
                <div className="muted" key={position}>
                  {option.group}: {option.name}
                </div>
              ))}
              {line.note && <div className="line-note">Obs.: {line.note}</div>}
            </div>
            <span>{formatMoney(line.unit_price_cents * line.quantity)}</span>
          </li>
        ))}
      </ul>
      <dl className="totals">
        <dt>Itens</dt>
        <dd>{formatMoney(order.subtotal_cents)}</dd>
        <dt>Taxa de entrega</dt>
        <dd>{formatMoney(order.delivery_fee_cents)}</dd>
        <dt>Total</dt>
        <dd>{formatMoney(order.total_cents)}</dd>
      </dl>
      {order.refunds.length > 0 && (
        <ul className="refunds">
          {order.refunds.map((refund, index) => (
            <li key={index}>
              <strong>Estorno de {formatMoney(refund.amount_cents)}</strong>
              {refund.reason && `: ${refund.reason}`}
              <div className="muted">
                {formatDateTime(refund.created_at)}
                {refund.by && ` · ${refund.by}`}
                {refund.by === null && ' · automático'}
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

export const orderAddress = (order: OrderBase) =>
  [`${order.street}, ${order.street_number}`, order.complement, order.neighborhood]
    .filter(Boolean)
    .join(' · ')

/** Conta a partir do tempo informado pelo servidor, sem depender do relógio do aparelho. */
export function Countdown({ order }: { order: OrderBase }) {
  const [left, setLeft] = useState(order.seconds_left ?? 0)
  useEffect(() => {
    const end = performance.now() + (order.seconds_left ?? 0) * 1000
    const update = () => setLeft(Math.max(0, Math.round((end - performance.now()) / 1000)))
    update()
    const timer = setInterval(update, 1000)
    return () => clearInterval(timer)
  }, [order])
  return (
    <span className="countdown">
      {Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')}
    </span>
  )
}
