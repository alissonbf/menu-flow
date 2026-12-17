import { ApiError, request } from './api'
import { geoErrorText, LocationWatcher, type Location } from './location'

const POSITION_EVERY_MS = 5_000
const BATCH_SIZE = 200
const MAX_QUEUE = 5_000

type EventType =
  | 'start'
  | 'resume'
  | 'stop'
  | 'position'
  | 'visible'
  | 'hidden'
  | 'geo_error'
  | 'battery'

interface TrackerEvent {
  id: string
  type: EventType
  at: number
  fix_at?: number
  lat?: number
  lng?: number
  accuracy?: number
  value?: number
}

export interface Session {
  server: string
  courierToken: string
  viewerToken: string
}

export interface TrackerState {
  active: boolean
  fixAt: number | null
  accuracy: number | null
  pending: number
  lastSentAt: number | null
  geoError: string | null
  sendError: string | null
}

type BatteryNavigator = Navigator & { getBattery?: () => Promise<{ level: number }> }

/**
 * Teste de localização, sem pedidos. Envia também em segundo plano, a cada
 * posição recebida do Android, e não por temporizador, porque a WebView pode
 * atrasar temporizadores com o aplicativo fora da tela.
 */
export class Tracker {
  state: TrackerState = {
    active: false,
    fixAt: null,
    accuracy: null,
    pending: 0,
    lastSentAt: null,
    geoError: null,
    sendError: null,
  }

  private queue: TrackerEvent[]
  private readonly watcher = new LocationWatcher(
    (location) => this.receive(location),
    (code, message) => this.fail(code, message),
  )
  private lastPositionAt = 0
  private positions = 0
  private flushing = false

  constructor(
    private readonly session: Session,
    private readonly onChange: (state: TrackerState) => void,
  ) {
    this.queue = JSON.parse(localStorage.getItem(this.key('queue')) ?? '[]')
    this.state.pending = this.queue.length
    document.addEventListener('visibilitychange', () => {
      if (this.state.active) this.log(document.visibilityState === 'visible' ? 'visible' : 'hidden')
      void this.flush()
    })
    setInterval(() => void this.flush(), POSITION_EVERY_MS)
    // O Android encerrou o aplicativo durante um teste: retoma.
    if (localStorage.getItem(this.key('active'))) void this.begin('resume')
  }

  async start() {
    if (this.state.active) return
    localStorage.setItem(this.key('active'), '1')
    await this.begin('start')
  }

  async stop() {
    if (!this.state.active) return
    localStorage.removeItem(this.key('active'))
    await this.logBattery()
    this.log('stop')
    this.update({ active: false, geoError: null })
    await this.watcher.stop()
    await this.flush()
  }

  private key(name: string) {
    return `menu-flow:${this.session.courierToken}:${name}`
  }

  private update(change: Partial<TrackerState>) {
    this.state = { ...this.state, ...change }
    this.onChange(this.state)
  }

  private async begin(type: 'start' | 'resume') {
    this.update({ active: true, geoError: null })
    this.log(type)
    void this.logBattery()
    await this.watcher.start('Toque para abrir. Encerre no aplicativo ao terminar.')
  }

  private fail(code: string | undefined, message: string) {
    this.log('geo_error', { value: code === 'NOT_AUTHORIZED' ? 1 : 2 })
    this.update({ geoError: geoErrorText(code, message) })
    void this.flush()
  }

  private receive(location: Location) {
    const now = Date.now()
    const fixAt = Math.min(location.time ?? now, now)
    this.update({ fixAt, accuracy: location.accuracy, geoError: null })
    if (now - this.lastPositionAt < POSITION_EVERY_MS - 500) return
    this.lastPositionAt = now
    this.log('position', {
      fix_at: Math.round(fixAt),
      lat: location.latitude,
      lng: location.longitude,
      accuracy: location.accuracy,
    })
    if (++this.positions % 12 === 0) void this.logBattery()
    void this.flush()
  }

  private async logBattery() {
    const battery = await (navigator as BatteryNavigator).getBattery?.().catch(() => undefined)
    if (battery) this.log('battery', { value: battery.level })
  }

  private log(type: EventType, data: Partial<TrackerEvent> = {}) {
    this.queue.push({ id: crypto.randomUUID(), type, at: Date.now(), ...data })
    if (this.queue.length > MAX_QUEUE) this.queue.splice(0, this.queue.length - MAX_QUEUE)
    this.saveQueue()
  }

  private saveQueue() {
    localStorage.setItem(this.key('queue'), JSON.stringify(this.queue))
    this.update({ pending: this.queue.length })
  }

  private async flush() {
    if (this.flushing) return
    this.flushing = true
    try {
      while (this.queue.length > 0) {
        const batch = this.queue.slice(0, BATCH_SIZE)
        await request('POST', `${this.session.server}/api/courier/${this.session.courierToken}/events`, {
          sent_at: Date.now(),
          events: batch,
        })
        const sent = new Set(batch.map((event) => event.id))
        this.queue = this.queue.filter((event) => !sent.has(event.id))
        this.saveQueue()
        this.update({ lastSentAt: Date.now(), sendError: null })
      }
    } catch (error) {
      this.update({
        sendError:
          error instanceof ApiError && error.status === 404
            ? 'Este teste não existe mais no servidor.'
            : 'Sem conexão com o servidor. As posições serão enviadas depois.',
      })
    } finally {
      this.flushing = false
    }
  }
}
