import type { MenuGroup, MenuItem, MenuOption, PublicMenu } from './api'

const CART = 'menu-flow:cart'
const LAST_ORDER = 'menu-flow:last-order'

export interface CartLine {
  key: string
  item_id: number
  name: string
  option_ids: number[]
  quantity: number
  note: string
}

export interface PricedLine extends CartLine {
  item?: MenuItem
  options: MenuOption[]
  unit_price_cents: number
  /** Motivo pelo qual a linha não pode ser pedida. */
  problem: string | null
}

function read<T>(key: string, fallback: T): T {
  try {
    return (JSON.parse(localStorage.getItem(key) ?? 'null') as T | null) ?? fallback
  } catch {
    return fallback
  }
}

function write(key: string, value: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(value))
  } catch {
    // Sem armazenamento, o carrinho vale só enquanto a página estiver aberta.
  }
}

export const loadCart = () => read<CartLine[]>(CART, [])
export const saveCart = (cart: CartLine[]) => write(CART, cart)
export const lastOrder = () => read<string | null>(LAST_ORDER, null)
export const rememberOrder = (token: string | null) => write(LAST_ORDER, token)

/** crypto.randomUUID só existe em HTTPS; este funciona também no teste pela rede local. */
export const randomKey = () =>
  Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) =>
    byte.toString(16).padStart(2, '0'),
  ).join('')

export const groupsOf = (menu: PublicMenu, item: MenuItem): MenuGroup[] =>
  item.group_ids.flatMap((id) => menu.groups.find((group) => group.id === id) ?? [])

/** Confere a linha com o cardápio atual, que pode ter mudado desde a escolha. */
export function priceLine(menu: PublicMenu, line: CartLine): PricedLine {
  const item = menu.categories.flatMap((category) => category.items).find((i) => i.id === line.item_id)
  const groups = item ? groupsOf(menu, item) : []
  const options = groups.flatMap((group) => group.options.filter((o) => line.option_ids.includes(o.id)))

  let problem: string | null = null
  if (!item) problem = 'Saiu do cardápio'
  else if (!item.available) problem = 'Esgotado'
  else if (options.some((option) => !option.available)) problem = 'Uma opção esgotou'
  else if (
    options.length !== line.option_ids.length ||
    groups.some((group) => {
      const count = group.options.filter((option) => line.option_ids.includes(option.id)).length
      return count < group.min_choices || count > group.max_choices
    })
  )
    problem = 'As opções mudaram'

  return {
    ...line,
    item,
    name: item?.name ?? line.name,
    options,
    unit_price_cents: options.reduce((sum, o) => sum + o.price_cents, item?.price_cents ?? 0),
    problem,
  }
}
