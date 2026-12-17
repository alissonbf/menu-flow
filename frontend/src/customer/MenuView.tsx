import { useState } from 'react'
import { formatMoney, formatTime } from '../shared/format'
import type { MenuItem, PublicMenu, PublicRestaurant } from './api'
import { lastOrder, type CartLine, type PricedLine } from './cart'
import { ItemDialog } from './ItemDialog'
import { Masthead, Notice, Tag } from '../shared/ui'

const WEEKDAYS = ['segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado', 'domingo']

export function closedMessage({ status, next_opening: next }: PublicRestaurant): string | null {
  if (status === 'open') return null
  if (status === 'paused') return 'O restaurante pausou os pedidos por alguns instantes.'
  if (status === 'closed' && next) {
    return `Fechado agora. Abre ${next.today ? 'hoje' : WEEKDAYS[next.weekday]} às ${formatTime(next.opens)}.`
  }
  return 'O restaurante ainda não está recebendo pedidos por aqui.'
}

export function MenuView(props: {
  menu: PublicMenu
  lines: PricedLine[]
  onAdd: (line: CartLine) => void
}) {
  const { menu, lines } = props
  const { restaurant } = menu
  const [chosen, setChosen] = useState<MenuItem | null>(null)
  const closed = closedMessage(restaurant)
  const order = lastOrder()
  const count = lines.reduce((sum, line) => sum + line.quantity, 0)
  const total = lines.reduce((sum, line) => sum + line.unit_price_cents * line.quantity, 0)

  return (
    <>
      <Masthead wide title={restaurant.name || 'Cardápio'}>
        {!closed &&
          `Entrega ${restaurant.delivery_fee_cents ? formatMoney(restaurant.delivery_fee_cents) : 'grátis'}`}
        {!closed &&
          restaurant.minimum_order_cents > 0 &&
          ` · Pedido mínimo ${formatMoney(restaurant.minimum_order_cents)}`}
      </Masthead>
      <main className="page wide shop">
        {closed && <Notice tone="attention">{closed}</Notice>}
        {order && (
          <p>
            <a href={`#/pedido/${order}`}>Acompanhar meu último pedido</a>
          </p>
        )}

        {menu.categories.map((category) => (
          <section key={category.id}>
            <h2>{category.name}</h2>
            <ul className={category.items.some((item) => item.photo_url) ? 'menu with-photos' : 'menu'}>
              {category.items.map((item) => (
                <li key={item.id}>
                  <button className="item" disabled={!item.available} onClick={() => setChosen(item)}>
                    <span className="about">
                      <strong>{item.name}</strong>
                      {item.description && <span className="muted">{item.description}</span>}
                      <span className="price">
                        {formatMoney(item.price_cents)}
                        {!item.available && <Tag tone="attention">Esgotado</Tag>}
                      </span>
                    </span>
                    <span className="item-photo">
                      {item.photo_url && <img src={item.photo_url} alt="" loading="lazy" />}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ))}
        {menu.categories.length === 0 && <p className="empty">O cardápio ainda não foi publicado.</p>}
      </main>
      {count > 0 && (
        <a className="cart-bar" href="#/carrinho">
          <span>Ver carrinho ({count})</span>
          <strong>{formatMoney(total)}</strong>
        </a>
      )}
      {chosen && (
        <ItemDialog
          item={chosen}
          menu={menu}
          onClose={() => setChosen(null)}
          onAdd={(line) => {
            props.onAdd(line)
            setChosen(null)
          }}
        />
      )}
    </>
  )
}
