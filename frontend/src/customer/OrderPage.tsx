import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { formatMoney } from '../shared/format'
import { RequestError, send } from '../shared/http'
import type { OrderStatus } from '../shared/order'
import { Countdown, orderAddress, OrderLines } from '../shared/OrderLines'
import { Button, ErrorText, Masthead, Notice, useAction } from '../shared/ui'
import type { CustomerOrder } from './api'
import { lastOrder, rememberOrder } from './cart'
import { CopyField } from './CopyField'
import { PixPayment, PixReceipt } from './PixPayment'

const DeliveryMap = lazy(() => import('./DeliveryMap').then((m) => ({ default: m.DeliveryMap })))

const STEPS: { status: OrderStatus; label: string }[] = [
  { status: 'awaiting_payment', label: 'Pagamento' },
  { status: 'paid', label: 'Confirmação do restaurante' },
  { status: 'preparing', label: 'Em preparo' },
  { status: 'ready', label: 'Pronto para entrega' },
  { status: 'out', label: 'Saiu para entrega' },
  { status: 'delivered', label: 'Entregue' },
]

const CANCELED = {
  customer: 'Você cancelou o pedido.',
  refused: 'O restaurante não pôde aceitar o pedido.',
  no_answer: 'O restaurante não respondeu a tempo, e o pedido foi cancelado.',
  restaurant: 'O restaurante precisou cancelar o pedido.',
  not_paid: 'O prazo para pagar terminou, e o pedido foi cancelado.',
}

export function OrderPage({ token }: { token: string }) {
  const [order, setOrder] = useState<CustomerOrder | null>(null)
  const [missing, setMissing] = useState<string | null>(null)
  const [offline, setOffline] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const { busy, error, run } = useAction()
  // Descarta a resposta de uma consulta feita antes de outra já exibida.
  const sequence = useRef({ started: 0, shown: 0 })

  const refresh = useCallback(
    async (method = 'GET', action = '') => {
      const mine = ++sequence.current.started
      const next = await send<CustomerOrder>(method, `/orders/${token}${action}`)
      if (mine < sequence.current.shown) return
      sequence.current.shown = mine
      setOrder(next)
      setOffline(false)
    },
    [token],
  )

  const finished = order?.status === 'delivered' || order?.status === 'canceled'
  useEffect(() => {
    if (finished || missing) return
    const load = () =>
      refresh().catch((cause) => {
        if (cause instanceof RequestError && [404, 422].includes(cause.status)) {
          if (lastOrder() === token) rememberOrder(null)
          setMissing('Pedido não encontrado. O link pode ter expirado.')
        } else setOffline(true)
      })
    load()
    const timer = setInterval(() => document.visibilityState === 'visible' && load(), 5000)
    document.addEventListener('visibilitychange', load)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', load)
    }
  }, [refresh, finished, missing, token])

  const act = (action: string) =>
    run(async () => {
      try {
        await refresh('POST', action)
      } catch (cause) {
        await refresh().catch(() => {})
        throw cause
      }
      setConfirming(false)
    })

  if (missing)
    return (
      <>
        <Masthead title="Pedido" />
        <main className="page shop">
          <p>{missing}</p>
          <a href="#/">Ver o cardápio</a>
        </main>
      </>
    )
  if (!order)
    return (
      <main className="page shop">
        <p>{offline ? 'Sem conexão com o servidor. Tentando de novo…' : 'Carregando…'}</p>
      </main>
    )

  const step = STEPS.findIndex(({ status }) => status === order.status)
  return (
    <>
      <Masthead title={`Pedido nº ${order.number}`}>{order.restaurant.name}</Masthead>
      <main className="page shop">
        {offline && (
          <Notice tone="danger" role="alert">
            Sem conexão. A situação abaixo pode estar desatualizada.
          </Notice>
        )}

        {order.status === 'canceled' ? (
          <Notice tone="danger" role="status">
            <strong>{CANCELED[order.cancel_reason!]}</strong>
            {order.refusal_note && <div>Motivo: {order.refusal_note}</div>}
            {order.refunded_cents > 0 && <div>Valor devolvido por Pix: {formatMoney(order.refunded_cents)}.</div>}
          </Notice>
        ) : (
          <ol className="steps" aria-label="Andamento do pedido">
            {STEPS.map(({ status, label }, index) => {
              const done = index < step || order.status === 'delivered'
              return (
                <li
                  key={status}
                  className={done ? 'done' : index === step ? 'current' : ''}
                  aria-current={index === step ? 'step' : undefined}
                >
                  {label}
                </li>
              )
            })}
          </ol>
        )}

        {order.delivery_failed && (
          <Notice tone="attention" role="status">
            <strong>O entregador não conseguiu fazer a entrega.</strong>
            <div>Ligue para o restaurante para combinar o que fazer.</div>
          </Notice>
        )}
        {order.delivery && (
          <Suspense fallback={<p>Carregando o mapa…</p>}>
            <DeliveryMap delivery={order.delivery} />
          </Suspense>
        )}
        {order.status === 'awaiting_payment' && (
          <PixPayment order={order} busy={busy} onPay={() => act('/simulated-payment')} />
        )}
        {order.status === 'paid' && (
          <p>
            O restaurante tem <Countdown order={order} /> para responder. Sem resposta, o pedido é cancelado
            e o valor, estornado.
          </p>
        )}
        <ErrorText>{error}</ErrorText>
        {(order.status === 'awaiting_payment' || order.status === 'paid') && (
          <Button
            block
            variant={confirming ? 'danger' : 'secondary'}
            disabled={busy}
            onClick={() => (confirming ? act('/cancel') : setConfirming(true))}
          >
            {confirming ? 'Confirmar cancelamento' : 'Cancelar pedido'}
          </Button>
        )}

        <section className="card summary">
          <OrderLines order={order} />
          <p className="muted">
            Entrega para {order.customer_name}: {orderAddress(order)}
          </p>
        </section>
        <PixReceipt order={order} />
        <p>
          Precisa de ajuda? Ligue para o restaurante:{' '}
          <a href={`tel:${order.restaurant.phone.replace(/[^\d+]/g, '')}`}>{order.restaurant.phone}</a>
        </p>
        {!finished && (
          <section className="card">
            <CopyField
              label="Link deste pedido"
              hint="Guarde para acompanhar em outro aparelho. Quem tem o link vê o pedido."
              value={location.href}
              button="Copiar link"
              done="Link copiado"
            />
          </section>
        )}
        <p>
          <a href="#/">Ver o cardápio</a>
        </p>
      </main>
    </>
  )
}
