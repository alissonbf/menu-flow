import { useRef, useState } from 'react'
import { formatMoney } from '../shared/format'
import { send } from '../shared/http'
import { Button, ErrorText, Field, Masthead, Notice, Tag, useAction } from '../shared/ui'
import type { PublicMenu } from './api'
import { randomKey, rememberOrder, type CartLine, type PricedLine } from './cart'
import { Quantity } from './ItemDialog'
import { closedMessage } from './MenuView'

export function CheckoutPage(props: {
  menu: PublicMenu
  lines: PricedLine[]
  cart: CartLine[]
  onChange: (cart: CartLine[]) => void
  onReload: () => void
}) {
  const { lines, cart } = props
  const { restaurant } = props.menu
  const [form, setForm] = useState({
    customer_name: '',
    customer_phone: '',
    neighborhood_id: '',
    street: '',
    street_number: '',
    complement: '',
  })
  // Mesma chave enquanto o pedido for igual: reenviar após uma falha não duplica.
  const attempt = useRef({ content: '', key: '' })
  const { busy, error, run } = useAction()

  const set = (field: keyof typeof form) => (event: { target: { value: string } }) =>
    setForm({ ...form, [field]: event.target.value })

  const subtotal = lines.reduce((sum, line) => sum + line.unit_price_cents * line.quantity, 0)
  const fee = restaurant.delivery_fee_cents ?? 0
  const missing = restaurant.minimum_order_cents - subtotal
  const closed = closedMessage(restaurant)
  const blocked = closed
    ? closed
    : lines.some((line) => line.problem)
      ? 'Tire os itens indisponíveis para continuar.'
      : missing > 0
        ? `Faltam ${formatMoney(missing)} para o pedido mínimo.`
        : null

  async function submit() {
    const body = {
      ...form,
      neighborhood_id: Number(form.neighborhood_id),
      lines: cart.map(({ item_id, quantity, option_ids, note }) => ({
        item_id,
        quantity,
        option_ids,
        note,
      })),
      expected_total_cents: subtotal + fee,
    }
    const content = JSON.stringify(body)
    if (attempt.current.content !== content) attempt.current = { content, key: randomKey() }

    const done = await run(async () => {
      const request = { ...body, request_key: attempt.current.key }
      const { token } = await send<{ token: string }>('POST', '/orders', request)
      rememberOrder(token)
      props.onChange([])
      location.hash = `#/pedido/${token}`
    })
    if (!done) props.onReload()
  }

  if (lines.length === 0)
    return (
      <>
        <Masthead title="Carrinho" />
        <main className="page shop">
          <p>O carrinho está vazio.</p>
          <a href="#/">Ver o cardápio</a>
        </main>
      </>
    )

  return (
    <>
      <Masthead title="Carrinho">
        <a href="#/">← Continuar escolhendo</a>
      </Masthead>
      <main className="page shop">
        <ul className="rows card">
          {lines.map((line) => (
            <li key={line.key}>
              <div className="grow">
                <strong>{line.name}</strong>
                {line.problem && <Tag tone="attention">{line.problem}</Tag>}
                {line.options.length > 0 && (
                  <div className="muted">{line.options.map((option) => option.name).join(', ')}</div>
                )}
                {line.note && <div className="muted">Obs.: {line.note}</div>}
                <div>{formatMoney(line.unit_price_cents * line.quantity)}</div>
              </div>
              <Quantity
                name={line.name}
                value={line.quantity}
                onChange={(quantity) =>
                  props.onChange(cart.map((other) => (other.key === line.key ? { ...other, quantity } : other)))
                }
              />
              <Button
                variant="secondary"
                aria-label={`Tirar ${line.name}`}
                onClick={() => props.onChange(cart.filter((other) => other.key !== line.key))}
              >
                Tirar
              </Button>
            </li>
          ))}
        </ul>
        <dl className="totals">
          <dt>Itens</dt>
          <dd>{formatMoney(subtotal)}</dd>
          <dt>Taxa de entrega</dt>
          <dd>{fee ? formatMoney(fee) : 'Grátis'}</dd>
          <dt>Total</dt>
          <dd>{formatMoney(subtotal + fee)}</dd>
        </dl>

        <form
          onSubmit={(event) => {
            event.preventDefault()
            submit()
          }}
        >
          <h2>Entrega</h2>
          <Field label="Seu nome">
            <input
              required
              maxLength={80}
              autoComplete="name"
              value={form.customer_name}
              onChange={set('customer_name')}
            />
          </Field>
          <Field label="Telefone com DDD" hint="O restaurante só liga se precisar falar sobre o pedido.">
            <input
              required
              type="tel"
              maxLength={20}
              autoComplete="tel-national"
              value={form.customer_phone}
              onChange={set('customer_phone')}
            />
          </Field>
          <Field label="Bairro" hint="Só aparecem os bairros atendidos.">
            <select required value={form.neighborhood_id} onChange={set('neighborhood_id')}>
              <option value="" disabled>
                Escolha o bairro
              </option>
              {restaurant.neighborhoods.map((neighborhood) => (
                <option key={neighborhood.id} value={neighborhood.id}>
                  {neighborhood.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Rua">
            <input
              required
              maxLength={120}
              autoComplete="address-line1"
              value={form.street}
              onChange={set('street')}
            />
          </Field>
          <div className="pair">
            <Field label="Número">
              <input required maxLength={20} value={form.street_number} onChange={set('street_number')} />
            </Field>
            <Field label="Complemento ou referência">
              <input maxLength={120} value={form.complement} onChange={set('complement')} />
            </Field>
          </div>
          <ErrorText>{error}</ErrorText>
          {blocked && <Notice tone="attention">{blocked}</Notice>}
          <Button block disabled={busy || blocked !== null}>Ir para o pagamento</Button>
        </form>
      </main>
    </>
  )
}
