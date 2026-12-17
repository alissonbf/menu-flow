import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import './ticket.css'
import { formatDateTime, formatMoney } from '../shared/format'
import { orderAddress } from '../shared/OrderLines'
import { Button } from '../shared/ui'
import type { PanelOrder } from './api'

/** Imprime a comanda pela janela de impressão do navegador. */
export function PrintTicket({ order }: { order: PanelOrder }) {
  const [printing, setPrinting] = useState(false)

  useEffect(() => {
    if (!printing) return
    const finish = () => setPrinting(false)
    // No celular, print() volta antes de a impressão acabar: só o evento avisa.
    window.addEventListener('afterprint', finish)
    window.print()
    return () => window.removeEventListener('afterprint', finish)
  }, [printing])

  return (
    <>
      <Button
        variant="secondary"
        aria-label={`Imprimir comanda: pedido ${order.number}`}
        onClick={() => setPrinting(true)}
      >
        Imprimir
      </Button>
      {printing && createPortal(<Ticket order={order} />, document.body)}
    </>
  )
}

function Ticket({ order }: { order: PanelOrder }) {
  return (
    <div className="ticket">
      <h1>Pedido {order.number}</h1>
      <p>{order.paid_at && formatDateTime(order.paid_at)}</p>
      <ul>
        {order.lines.map((line, index) => (
          <li key={index}>
            <strong>
              {line.quantity}× {line.name}
            </strong>
            {line.options.map((option, position) => (
              <div key={position}>
                {option.group}: {option.name}
              </div>
            ))}
            {line.note && <div className="ticket-note">Obs.: {line.note}</div>}
          </li>
        ))}
      </ul>
      <p>
        <strong>{order.customer_name}</strong>
        <br />
        {order.customer_phone}
        <br />
        {orderAddress(order)}
      </p>
      <p>Pago por Pix: {formatMoney(order.total_cents)}</p>
    </div>
  )
}
