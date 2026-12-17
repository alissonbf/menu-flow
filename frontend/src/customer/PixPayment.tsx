import { formatDateTime, formatMoney } from '../shared/format'
import { Countdown } from '../shared/OrderLines'
import { Button, Notice } from '../shared/ui'
import type { CustomerOrder } from './api'
import { CopyField } from './CopyField'
import qrCode from './pix-qr.svg'

/*
 * Dados fixos: o Pix é sempre simulado. O código tem o formato de um Pix, mas a
 * chave é nula e o verificador (os quatro últimos dígitos) está errado de
 * propósito, para que nenhum banco o aceite. pix-qr.svg traz este mesmo código.
 */
const CODE =
  '00020126580014br.gov.bcb.pix013600000000-0000-0000-0000-000000000000' +
  '5204000053039865802BR5912DEMONSTRACAO6009MENU FLOW62070503***63040000'
const RECEIVER_BANK = 'Banco Aurora'
const PAYER_BANK = 'Banco Serra Azul'

export function PixPayment(props: { order: CustomerOrder; busy: boolean; onPay: () => void }) {
  const { order } = props
  return (
    <section className="card pix">
      <h2>Pague com Pix</h2>
      <p className="pix-total">{formatMoney(order.total_cents)}</p>
      <p>
        O código vale por <Countdown order={order} />. Depois disso, o pedido é cancelado.
      </p>
      <img className="pix-qr" src={qrCode} alt="QR Code do Pix" width="228" height="228" />
      <CopyField label="Pix copia e cola" value={CODE} button="Copiar código" done="Código copiado" />
      <dl>
        <dt>Para</dt>
        <dd>{order.restaurant.name}</dd>
        <dt>Banco</dt>
        <dd>{RECEIVER_BANK}</dd>
      </dl>
      {order.can_simulate_payment && (
        <>
          <Notice tone="attention">
            Demonstração: este Pix não existe e nenhum valor é cobrado. Use o botão abaixo no lugar do
            aplicativo do banco.
          </Notice>
          <Button block disabled={props.busy} onClick={props.onPay}>
            Simular pagamento
          </Button>
        </>
      )}
    </section>
  )
}

export function PixReceipt({ order }: { order: CustomerOrder }) {
  if (!order.paid_at) return null
  return (
    <details className="card">
      <summary>Comprovante do Pix</summary>
      <dl className="receipt">
        <dt>Valor</dt>
        <dd>{formatMoney(order.total_cents)}</dd>
        <dt>Pago em</dt>
        <dd>{formatDateTime(order.paid_at)}</dd>
        <dt>De</dt>
        <dd>
          {order.customer_name}, {PAYER_BANK}
        </dd>
        <dt>Para</dt>
        <dd>
          {order.restaurant.name}, {RECEIVER_BANK}
        </dd>
        <dt>Identificador</dt>
        <dd>{order.pix_id}</dd>
      </dl>
      <p className="muted">Comprovante de demonstração, sem valor.</p>
    </details>
  )
}
