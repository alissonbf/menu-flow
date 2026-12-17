import { ApiError, request } from './api'
import { geoErrorText, LocationWatcher, type Location } from './location'

const POSITION_EVERY_MS = 5_000

export interface Account {
  server: string
  token: string
}

export interface Stop {
  id: number
  number: number
  customer_name: string
  customer_phone: string
  neighborhood: string
  street: string
  street_number: string
  complement: string
  waiting_seconds: number
  /** Só com a localização simulada. */
  map_point: [number, number] | null
  lines: { name: string; quantity: number; note: string }[]
}

export interface Deliveries {
  name: string
  /** O servidor move o entregador sozinho: o aplicativo não usa o GPS. */
  simulated_location: boolean
  /** Na rua, na ordem das paradas. Vazio quando não há saída aberta. */
  stops: Stop[]
  ready: Stop[]
  preparing: Stop[]
}

export const call = <T>(account: Account, method: string, path: string, data?: unknown) =>
  request<T>(method, `${account.server}/api/delivery${path}`, data, account.token)

export interface SharingState {
  active: boolean
  lastSentAt: number | null
  error: string | null
}

/**
 * Envia a localização enquanto houver uma saída. Guarda só a posição mais nova:
 * para o cliente, as atrasadas não servem. O envio parte de cada posição do
 * Android, e não de temporizador, que atrasa com o aplicativo fora da tela.
 */
export class LocationSharing {
  state: SharingState = { active: false, lastSentAt: null, error: null }
  private sending = false
  private lastTryAt = 0
  private readonly watcher = new LocationWatcher(
    (location) => void this.send(location),
    (code, message) => this.update({ error: geoErrorText(code, message) }),
  )

  constructor(
    private readonly account: Account,
    private readonly onChange: (state: SharingState) => void,
    /** Também mantém a lista de pedidos em dia com o aplicativo fora da tela. */
    private readonly onSent: () => void,
  ) {}

  start() {
    if (!this.state.active) this.restart()
  }

  /** Depois de uma falha, só a pedido do entregador: pode abrir o pedido de permissão. */
  restart() {
    this.update({ active: true, error: null })
    void this.watcher.start('A localização para sozinha na última entrega.')
  }

  stop() {
    if (!this.state.active) return
    this.update({ active: false, lastSentAt: null, error: null })
    void this.watcher.stop()
  }

  private update(change: Partial<SharingState>) {
    this.state = { ...this.state, ...change }
    this.onChange(this.state)
  }

  private async send(location: Location) {
    const now = Date.now()
    if (this.sending || now - this.lastTryAt < POSITION_EVERY_MS - 500) return
    this.sending = true
    this.lastTryAt = now
    try {
      await call(this.account, 'POST', '/position', {
        sent_at: now,
        fix_at: Math.round(Math.min(location.time ?? now, now)),
        lat: location.latitude,
        lng: location.longitude,
        accuracy: location.accuracy,
      })
      if (this.state.active) this.update({ lastSentAt: Date.now(), error: null })
    } catch (error) {
      if (this.state.active && !(error instanceof ApiError && error.status === 401))
        this.update({ error: 'Sem conexão: o cliente vê a última posição enviada.' })
    } finally {
      this.sending = false
      this.onSent()
    }
  }
}
