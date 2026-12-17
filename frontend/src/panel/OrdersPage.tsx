import { useState, type ReactNode } from 'react'
import { formatMoney, moneyInput, parseMoney } from '../shared/format'
import { Countdown, orderAddress, OrderLines } from '../shared/OrderLines'
import { Button, Dialog, ErrorText, Field, MoneyField, useAction } from '../shared/ui'
import { call, type Orders, type PanelOrder } from './api'
import { PrintTicket } from './PrintTicket'

export const CANCELED = {
  customer: 'Cancelado pelo cliente',
  refused: 'Recusado',
  no_answer: 'Cancelado por falta de resposta',
  restaurant: 'Cancelado pelo restaurante',
  not_paid: 'Não pago',
}

const time = (value: string) =>
  new Date(value).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })

type Action = 'refuse' | 'cancel' | 'refund'

export function OrdersPage(props: { orders: Orders | null; isOwner: boolean; onChange: () => Promise<void> }) {
  const { orders, isOwner, onChange } = props
  const [open, setOpen] = useState<{ action: Action; order: PanelOrder } | null>(null)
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

  const more = (order: PanelOrder, action: Action, label: string) => (
    <Button
      variant="secondary"
      disabled={busy}
      aria-label={`${label}: pedido ${order.number}`}
      onClick={() => setOpen({ action, order })}
    >
      {label}
    </Button>
  )
  const refundButton = (order: PanelOrder) =>
    isOwner && order.refunded_cents < order.total_cents && more(order, 'refund', 'Estornar')
  const accepted = (order: PanelOrder, next: ReactNode) => (
    <div className="tools">
      {next}
      <PrintTicket order={order} />
      {refundButton(order)}
      {isOwner && more(order, 'cancel', 'Cancelar')}
    </div>
  )

  return (
    <>
      <h1>Pedidos</h1>
      {!open && <ErrorText>{error}</ErrorText>}
      {orders.active.length === 0 && <p className="empty">Nenhum pedido em andamento.</p>}
      <OrderList title="Novos" orders={only('paid')}>
        {(order) => (
          <>
            <p className="deadline">
              Responda em <Countdown order={order} />
            </p>
            <div className="tools">
              {step(order, 'accept', 'Aceitar')}
              {more(order, 'refuse', 'Recusar')}
            </div>
          </>
        )}
      </OrderList>
      <OrderList title="Em preparo" orders={only('preparing')}>
        {(order) => accepted(order, step(order, 'ready', 'Pronto'))}
      </OrderList>
      <OrderList title="Prontos" orders={only('ready')}>
        {(order) => accepted(order, step(order, 'deliver', 'Entregue'))}
      </OrderList>

      {orders.finished.length > 0 && (
        <details>
          <summary>Encerrados nas últimas 12 horas ({orders.finished.length})</summary>
          <OrderList orders={orders.finished}>
            {(order) => (
              <>
                <p className="muted">
                  {order.cancel_reason ? CANCELED[order.cancel_reason] : 'Entregue'}
                  {/* O motivo já aparece no estorno, quando há um. */}
                  {order.refusal_note &&
                    order.refunds.every(({ reason }) => reason !== order.refusal_note) &&
                    `: ${order.refusal_note}`}
                  {order.answered_by && ` · Respondido por ${order.answered_by}`}
                </p>
                {order.status === 'delivered' && refundButton(order)}
              </>
            )}
          </OrderList>
        </details>
      )}

      {open && (
        <ActionDialog
          {...open}
          busy={busy}
          error={error}
          onClose={() => setOpen(null)}
          onSubmit={async (body) => {
            if (await act(open.order, open.action, body)) setOpen(null)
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

const DIALOG = {
  refuse: { title: 'Recusar', submit: 'Recusar e estornar' },
  cancel: { title: 'Cancelar', submit: 'Cancelar e estornar' },
  refund: { title: 'Estornar', submit: 'Estornar' },
}

/** Recusa, cancelamento ou estorno: os três devolvem dinheiro ao cliente. */
export function ActionDialog(props: {
  action: Action
  order: PanelOrder
  busy: boolean
  error: string | null
  onClose: () => void
  onSubmit: (body: unknown) => void
}) {
  const { action, order } = props
  const left = order.total_cents - order.refunded_cents
  const [reason, setReason] = useState('')
  const [amount, setAmount] = useState(moneyInput(left))
  const cents = parseMoney(amount)

  const submit = () =>
    props.onSubmit(
      action === 'refuse'
        ? { note: reason }
        : action === 'cancel'
          ? { reason }
          : { reason, amount_cents: cents, refunded_cents: order.refunded_cents },
    )

  return (
    <Dialog
      title={`${DIALOG[action].title} pedido ${order.number}`}
      submitLabel={
        action === 'refund' && cents ? `Estornar ${formatMoney(cents)}` : DIALOG[action].submit
      }
      closeLabel="Voltar"
      busy={props.busy}
      error={props.error}
      onClose={props.onClose}
      onSubmit={submit}
    >
      {action === 'refund' ? (
        <>
          <p>O pedido continua como está. O valor volta para o cliente por Pix, e não dá para desfazer.</p>
          <MoneyField
            label="Valor (R$)"
            hint={`Até ${formatMoney(left)}.`}
            required
            value={amount}
            onChange={setAmount}
          />
        </>
      ) : (
        <p>O cliente recebe de volta {formatMoney(left)}. Não dá para desfazer.</p>
      )}
      <Field label="Motivo" hint={`${action === 'refuse' ? 'Opcional. ' : ''}O cliente verá este texto.`}>
        <input
          maxLength={200}
          required={action !== 'refuse'}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
      </Field>
    </Dialog>
  )
}
