import { ApiError, request } from './api'

const TICK_MS = 5_000
const BATCH_SIZE = 200
const MAX_QUEUE = 5_000

type EventType =
  | 'start'
  | 'resume'
  | 'stop'
  | 'position'
  | 'visible'
  | 'hidden'
  | 'wake_lock_on'
  | 'wake_lock_off'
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

interface Fix {
  at: number
  lat: number
  lng: number
  accuracy: number
}

export interface TrackerState {
  active: boolean
  wakeLock: 'on' | 'off' | 'unsupported'
  fix: Fix | null
  pending: number
  lastSentAt: number | null
  geoError: number | null
  sendError: string | null
}

type BatteryNavigator = Navigator & { getBattery?: () => Promise<{ level: number }> }

/**
 * Envia a localização enquanto a página estiver ativa e registra tudo que pode
 * interrompê-la. A fila fica no localStorage para sobreviver a falhas de rede
 * e a recarregamentos da página.
 */
export class Tracker {
  state: TrackerState = {
    active: false,
    wakeLock: 'wakeLock' in navigator ? 'off' : 'unsupported',
    fix: null,
    pending: 0,
    lastSentAt: null,
    geoError: null,
    sendError: null,
  }

  private queue: TrackerEvent[]
  private sentinel: WakeLockSentinel | null = null
  private watchId: number | null = null
  private timer: number
  private flushing = false
  private disposed = false
  private ticks = 0

  constructor(
    private readonly token: string,
    private readonly onChange: (state: TrackerState) => void,
  ) {
    this.queue = JSON.parse(localStorage.getItem(this.key('queue')) ?? '[]')
    this.timer = window.setInterval(() => this.tick(), TICK_MS)
    document.addEventListener('visibilitychange', this.handleVisibility)
    window.addEventListener('online', this.flush)
    this.update({ pending: this.queue.length })
    if (localStorage.getItem(this.key('active'))) this.begin('resume')
    else void this.flush()
  }

  start() {
    if (this.state.active) return
    localStorage.setItem(this.key('active'), '1')
    this.begin('start')
  }

  stop() {
    if (!this.state.active) return
    localStorage.removeItem(this.key('active'))
    void this.logBattery()
    this.log('stop')
    this.release()
    this.update({ active: false })
    void this.flush()
  }

  dispose() {
    this.disposed = true
    this.release()
    clearInterval(this.timer)
    document.removeEventListener('visibilitychange', this.handleVisibility)
    window.removeEventListener('online', this.flush)
  }

  private key(name: string) {
    return `menu-flow:${this.token}:${name}`
  }

  private update(change: Partial<TrackerState>) {
    this.state = { ...this.state, ...change }
    if (!this.disposed) this.onChange(this.state)
  }

  private begin(type: 'start' | 'resume') {
    this.update({ active: true, geoError: null })
    this.log(type)
    if (document.visibilityState === 'hidden') this.log('hidden')
    void this.logBattery()
    void this.acquireWakeLock()
    this.watchId = navigator.geolocation.watchPosition(
      ({ coords }) =>
        this.update({
          fix: {
            at: Date.now(),
            lat: coords.latitude,
            lng: coords.longitude,
            accuracy: coords.accuracy,
          },
          geoError: null,
        }),
      (error) => {
        this.log('geo_error', { value: error.code })
        this.update({ geoError: error.code })
      },
      { enableHighAccuracy: true, maximumAge: 0, timeout: 30_000 },
    )
  }

  private release() {
    if (this.watchId !== null) navigator.geolocation.clearWatch(this.watchId)
    this.watchId = null
    const sentinel = this.sentinel
    this.sentinel = null // antes do release, para não contar como perda
    void sentinel?.release()
    if (this.state.wakeLock === 'on') this.update({ wakeLock: 'off' })
  }

  private tick() {
    const { active, fix } = this.state
    if (active && fix) {
      this.log('position', {
        fix_at: fix.at,
        lat: fix.lat,
        lng: fix.lng,
        accuracy: fix.accuracy,
      })
    }
    if (active && ++this.ticks % 12 === 0) void this.logBattery()
    if (active && !this.sentinel) void this.acquireWakeLock()
    void this.flush()
  }

  private handleVisibility = () => {
    if (!this.state.active) return
    const visible = document.visibilityState === 'visible'
    this.log(visible ? 'visible' : 'hidden')
    if (visible) void this.acquireWakeLock()
    void this.flush()
  }

  private async acquireWakeLock() {
    if (!('wakeLock' in navigator) || this.sentinel || document.visibilityState !== 'visible') return
    try {
      const sentinel = await navigator.wakeLock.request('screen')
      if (this.disposed || !this.state.active || this.sentinel) {
        void sentinel.release()
        return
      }
      this.sentinel = sentinel
      this.log('wake_lock_on')
      this.update({ wakeLock: 'on' })
      sentinel.addEventListener('release', () => {
        if (this.sentinel !== sentinel) return
        this.sentinel = null
        this.log('wake_lock_off')
        this.update({ wakeLock: 'off' })
      })
    } catch {
      // Recusado, por exemplo com economia de bateria: tenta de novo no próximo ciclo.
      this.update({ wakeLock: 'off' })
    }
  }

  private async logBattery() {
    const battery = await (navigator as BatteryNavigator).getBattery?.().catch(() => undefined)
    if (battery && !this.disposed) this.log('battery', { value: battery.level })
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

  private flush = async () => {
    if (this.flushing || this.disposed) return
    this.flushing = true
    try {
      while (this.queue.length > 0 && !this.disposed) {
        const batch = this.queue.slice(0, BATCH_SIZE)
        await request(`/api/courier/${this.token}/events`, { sent_at: Date.now(), events: batch })
        // Outra instância já assumiu a fila; o servidor descarta o reenvio pelo id.
        if (this.disposed) return
        const sent = new Set(batch.map((event) => event.id))
        this.queue = this.queue.filter((event) => !sent.has(event.id))
        this.saveQueue()
        this.update({ lastSentAt: Date.now(), sendError: null })
      }
    } catch (error) {
      const status = error instanceof ApiError ? error.status : null
      this.update({
        sendError:
          status === 404
            ? 'Este teste não existe mais no servidor.'
            : 'Sem conexão com o servidor. As posições serão enviadas depois.',
      })
    } finally {
      this.flushing = false
    }
  }
}
