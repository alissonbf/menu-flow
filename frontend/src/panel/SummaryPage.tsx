import { useCallback, useEffect, useRef, useState } from 'react'
import './summary.css'
import { formatDateTime, formatMoney } from '../shared/format'
import { orderAddress, OrderLines } from '../shared/OrderLines'
import type { OrderStatus } from '../shared/order'
import { Button, ErrorText, Tag, useAction } from '../shared/ui'
import { call, type PanelOrder, type Summary } from './api'
import { ActionDialog, CANCELED } from './OrdersPage'
import { PrintTicket } from './PrintTicket'

const STATUS: Record<OrderStatus, string> = {
  awaiting_payment: 'Aguardando pagamento',
  paid: 'Esperando aceite',
  preparing: 'Em preparo',
  ready: 'Pronto',
  out: 'Saiu para entrega',
  delivered: 'Entregue',
  canceled: 'Cancelado',
}
const REFUNDABLE: OrderStatus[] = ['preparing', 'ready', 'out', 'delivered']

/** Soma dias a uma data "AAAA-MM-DD", sem passar pelo fuso do aparelho. */
function addDays(day: string, days: number) {
  const date = new Date(`${day}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}

const longDate = (day: string) =>
  new Date(`${day}T00:00:00Z`).toLocaleDateString('pt-BR', { dateStyle: 'full', timeZone: 'UTC' })

export function SummaryPage() {
  const [summary, setSummary] = useState<Summary | null>(null)
  const [refunding, setRefunding] = useState<PanelOrder | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const { busy, error, run, setError } = useAction()
  // Trocar de dia depressa não pode deixar na tela a resposta do dia anterior.
  const latest = useRef(0)

  const load = useCallback(async (day?: string) => {
    const mine = ++latest.current
    try {
      const next = await call<Summary>('GET', `/summary${day ? `?day=${day}` : ''}`)
      if (mine !== latest.current) return
      setSummary(next)
      setLoadError(null)
    } catch (cause) {
      if (mine === latest.current) setLoadError(cause instanceof Error ? cause.message : 'Tente de novo.')
    }
  }, [])
  useEffect(() => void load(), [load])

  if (!summary) return loadError ? <ErrorText>{loadError}</ErrorText> : <p>Carregando…</p>

  const { day, today } = summary
  return (
    <>
      <div className="heading">
        <h1>Resumo do dia</h1>
        <div className="tools">
          <Button variant="secondary" icon aria-label="Dia anterior" onClick={() => load(addDays(day, -1))}>
            ←
          </Button>
          <input
            className="day-input"
            type="date"
            aria-label="Dia"
            max={today}
            value={day}
            onChange={(event) => event.target.validity.valid && event.target.value && load(event.target.value)}
          />
          <Button
            variant="secondary"
            icon
            aria-label="Dia seguinte"
            disabled={day >= today}
            onClick={() => load(addDays(day, 1))}
          >
            →
          </Button>
          <Button variant="secondary" onClick={() => load(day)}>
            Atualizar
          </Button>
        </div>
      </div>
      <ErrorText>{loadError}</ErrorText>
      <p className="muted">
        {day === today ? 'Hoje, ' : ''}
        {longDate(day)}
      </p>

      <section className="card">
        <dl className="day-totals">
          <dt>Pedidos pagos</dt>
          <dd>{summary.order_count}</dd>
          <dt>Cancelados depois de pagos</dt>
          <dd>{summary.canceled_count}</dd>
          <dt>Itens</dt>
          <dd>{formatMoney(summary.items_cents)}</dd>
          <dt>Taxas de entrega</dt>
          <dd>{formatMoney(summary.delivery_fees_cents)}</dd>
          <dt>Recebido por Pix</dt>
          <dd>{formatMoney(summary.received_cents)}</dd>
          <dt>Estornos feitos no dia</dt>
          <dd>{formatMoney(summary.refunded_cents && -summary.refunded_cents)}</dd>
          <dt className="net">Saldo do dia</dt>
          <dd className="net">{formatMoney(summary.net_cents)}</dd>
        </dl>
        <p className="muted">O estorno conta no dia em que foi feito, mesmo que o pedido seja de outro dia.</p>
      </section>

      {summary.refunds_of_other_days.length > 0 && (
        <section>
          <h2 className="day-title">Estornos de pedidos de outros dias</h2>
          <ul className="rows card">
            {summary.refunds_of_other_days.map((refund, index) => (
              <li key={index}>
                <span className="grow">
                  <strong>Pedido {refund.order_number}</strong>
                  {refund.reason && `: ${refund.reason}`}
                  <div className="muted">
                    Pago em {formatDateTime(refund.paid_at)} · {refund.by ?? 'automático'}
                  </div>
                </span>
                <strong>{formatMoney(-refund.amount_cents)}</strong>
              </li>
            ))}
          </ul>
        </section>
      )}

      <h2 className="day-title">Pedidos</h2>
      {summary.orders.length === 0 ? (
        <p className="empty">Nenhum pedido pago neste dia.</p>
      ) : (
        <div className="day-orders">
          {summary.orders.map((order) => (
            <details className="card" key={order.id}>
              <summary>
                <strong>Pedido {order.number}</strong>
                <span className="grow">
                  {order.customer_name}
                  <Tag tone={order.status === 'canceled' ? 'attention' : 'neutral'}>
                    {order.cancel_reason ? CANCELED[order.cancel_reason] : STATUS[order.status]}
                  </Tag>
                </span>
                <strong>{formatMoney(order.total_cents)}</strong>
              </summary>
              <OrderLines order={order} />
              <p className="muted">
                Pago em {formatDateTime(order.paid_at!)} · {order.customer_phone} · {orderAddress(order)}
                {order.answered_by && ` · Respondido por ${order.answered_by}`}
                {order.courier && ` · Entregador: ${order.courier.name}`}
              </p>
              <div className="tools">
                <PrintTicket order={order} />
                {REFUNDABLE.includes(order.status) && order.refunded_cents < order.total_cents && (
                  <Button
                    variant="secondary"
                    aria-label={`Estornar: pedido ${order.number}`}
                    onClick={() => {
                      setError(null)
                      setRefunding(order)
                    }}
                  >
                    Estornar
                  </Button>
                )}
              </div>
            </details>
          ))}
        </div>
      )}

      {refunding && (
        <ActionDialog
          action="refund"
          order={refunding}
          busy={busy}
          error={error}
          onClose={() => setRefunding(null)}
          onSubmit={async (body) => {
            const done = await run(() => call('POST', `/orders/${refunding.id}/refund`, body))
            await load(day)
            if (done) setRefunding(null)
          }}
        />
      )}
    </>
  )
}
