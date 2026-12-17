const currency = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' })

export const formatMoney = (cents: number) => currency.format(cents / 100)

const dateTime = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short' })

export const formatDateTime = (value: string) => dateTime.format(new Date(value))

/** Valor para um campo de texto: 1250 vira "12,50". */
export const moneyInput = (cents: number) => (cents / 100).toFixed(2).replace('.', ',')

/** Aceita "12", "12,5", "12.50" e "1.234,50"; devolve null se não for um valor. */
export function parseMoney(text: string): number | null {
  let value = text.replace(/^\s*R\$/, '').trim()
  if (/^\d{1,3}(\.\d{3})+(,\d{1,2})?$/.test(value)) value = value.replaceAll('.', '')
  const match = value.match(/^(\d{1,5})(?:[.,](\d{1,2}))?$/)
  if (!match) return null
  return Number(match[1]) * 100 + Number((match[2] ?? '').padEnd(2, '0'))
}

export const formatTime = (minutes: number) =>
  `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`

export function parseTime(text: string): number | null {
  const match = text.match(/^(\d{2}):(\d{2})/)
  return match ? Number(match[1]) * 60 + Number(match[2]) : null
}

export function moved<T>(list: T[], from: number, step: -1 | 1): T[] {
  const copy = [...list]
  const [entry] = copy.splice(from, 1)
  copy.splice(from + step, 0, entry)
  return copy
}
