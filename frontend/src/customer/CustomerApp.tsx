import { useCallback, useEffect, useState } from 'react'
import { send } from '../shared/http'
import { Button, ErrorText, useAction } from '../shared/ui'
import type { PublicMenu } from './api'
import { loadCart, priceLine, saveCart, type CartLine } from './cart'
import { CheckoutPage } from './CheckoutPage'
import { MenuView } from './MenuView'
import { OrderPage } from './OrderPage'
import './customer.css'

export function CustomerApp({ page, token }: { page?: string; token?: string }) {
  useEffect(() => {
    // Sem chaves, o retorno de scrollTo viraria a limpeza do efeito e quebraria a página.
    scrollTo(0, 0)
  }, [page, token])
  if (page === 'pedido' && token) return <OrderPage key={token} token={token} />
  return <Shop page={page} />
}

function Shop({ page }: { page?: string }) {
  const [menu, setMenu] = useState<PublicMenu | null>(null)
  const [cart, setCart] = useState(loadCart)
  const { error, run } = useAction()

  const load = useCallback(() => run(async () => setMenu(await send<PublicMenu>('GET', '/menu'))), [])
  useEffect(() => {
    load()
    // Preços e itens esgotados mudam com a página aberta.
    const timer = setInterval(() => document.visibilityState === 'visible' && load(), 60_000)
    return () => clearInterval(timer)
  }, [load, page])

  function change(next: CartLine[]) {
    setCart(next)
    saveCart(next)
  }

  if (!menu)
    return (
      <main className="page">
        <ErrorText>{error}</ErrorText>
        {error ? <Button block onClick={load}>Tentar de novo</Button> : <p>Carregando…</p>}
      </main>
    )

  const lines = cart.map((line) => priceLine(menu, line))
  return page === 'carrinho' ? (
    <CheckoutPage menu={menu} lines={lines} cart={cart} onChange={change} onReload={load} />
  ) : (
    <MenuView menu={menu} lines={lines} onAdd={(line) => change([...cart, line])} />
  )
}
