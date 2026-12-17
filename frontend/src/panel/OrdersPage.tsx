import { useState, type ReactNode } from 'react'
import { formatMoney } from '../shared/format'
import { Countdown, orderAddress, OrderLines } from '../shared/OrderLines'
import { Button, Dialog, ErrorText, Field, useAction } from '../shared/ui'
import { call, type Orders, type PanelOrder } from './api'

const CANCELED = {
  customer: 'Cancelado pelo cliente',
  refused: 'Recusado',
  no_answer: 'Cancelado por falta de resposta',
  not_paid: 'Não pago',
}

const time = (value: string) =>
  new Date(value).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })

export function OrdersPage({ orders, onChange }: { orders: Orders | null; onChange: () => Promise<void> }) {
  const [refusing, setRefusing] = useState<PanelOrder | null>(null)
  const { busy, error, run } = useAction()

  const act = (order: PanelOrder, action: string, body?: unknown) =>
    run(async () => {
      try {
        await call('POST', `/orders/${order.id}/${action}`, body)
      } finally {
        await onChange()
      }
    })

  if (!orders) return <p>Carregando…</p>
  const only = (status: string) => orders.active.filter((order) => order.status === status)

  const step = (order: PanelOrder, action: string, label: string) => (
    <Button disabled={busy} aria-label={`${label}: pedido ${order.number}`} onClick={() => act(order, action)}>
      {label}
    </Button>
  )

  return (
    <>
      <h1>Pedidos</h1>
      {!refusing && <ErrorText>{error}</ErrorText>}
      {orders.active.length === 0 && <p className="empty">Nenhum pedido em andamento.</p>}
      <OrderList title="Novos" orders={only('paid')}>
        {(order) => (
          <>
            <p className="deadline">
              Responda em <Countdown order={order} />
            </p>
            <div className="tools">
              {step(order, 'accept', 'Aceitar')}
              <Button
                variant="secondary"
                disabled={busy}
                aria-label={`Recusar: pedido ${order.number}`}
                onClick={() => setRefusing(order)}
              >
                Recusar
              </Button>
            </div>
          </>
        )}
      </OrderList>
      <OrderList title="Em preparo" orders={only('preparing')}>
        {(order) => step(order, 'ready', 'Pronto')}
      </OrderList>
      <OrderList title="Prontos" orders={only('ready')}>
        {(order) => step(order, 'deliver', 'Entregue')}
      </OrderList>

      {orders.finished.length > 0 && (
        <details>
          <summary>Encerrados nas últimas 12 horas ({orders.finished.length})</summary>
          <OrderList orders={orders.finished}>
            {(order) => (
              <p className="muted">
                {order.cancel_reason ? CANCELED[order.cancel_reason] : 'Entregue'}
                {order.refusal_note && `: ${order.refusal_note}`}
                {order.refunded_cents > 0 && ` · Estornado ${formatMoney(order.refunded_cents)}`}
                {order.answered_by && ` · Respondido por ${order.answered_by}`}
              </p>
            )}
          </OrderList>
        </details>
      )}

      {refusing && (
        <RefuseDialog
          order={refusing}
          busy={busy}
          error={error}
          onClose={() => setRefusing(null)}
          onRefuse={async (note) => {
            if (await act(refusing, 'refuse', { note })) setRefusing(null)
          }}
        />
      )}
    </>
  )
}

function OrderList(props: {
  title?: string
  orders: PanelOrder[]
  children: (order: PanelOrder) => ReactNode
}) {
  if (props.orders.length === 0) return null
  return (
    <section>
      {props.title && (
        <h2>
          {props.title} ({props.orders.length})
        </h2>
      )}
      <div className="orders">
        {props.orders.map((order) => (
          <article className={`card order ${order.status}`} key={order.id}>
            <div className="heading">
              <h3>Pedido {order.number}</h3>
              <span className="muted">{order.paid_at && `pago às ${time(order.paid_at)}`}</span>
            </div>
            <OrderLines order={order} />
            <p>
              <strong>{order.customer_name}</strong>{' '}
              <a href={`tel:${order.customer_phone.replace(/[^\d+]/g, '')}`}>{order.customer_phone}</a>
              <br />
              {orderAddress(order)}
            </p>
            {props.children(order)}
          </article>
        ))}
      </div>
    </section>
  )
}

function RefuseDialog(props: {
  order: PanelOrder
  busy: boolean
  error: string | null
  onClose: () => void
  onRefuse: (note: string) => void
}) {
  const [note, setNote] = useState('')
  return (
    <Dialog
      title={`Recusar pedido ${props.order.number}`}
      submitLabel="Recusar e estornar"
      busy={props.busy}
      error={props.error}
      onClose={props.onClose}
      onSubmit={() => props.onRefuse(note)}
    >
      <p>O cliente recebe de volta {formatMoney(props.order.total_cents)}. Não dá para desfazer.</p>
      <Field label="Motivo" hint="Opcional. O cliente verá este texto.">
        <input maxLength={200} value={note} onChange={(event) => setNote(event.target.value)} />
      </Field>
    </Dialog>
  )
}
