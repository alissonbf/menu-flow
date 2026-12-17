import { LocalNotifications } from '@capacitor/local-notifications'
import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from './api'
import { call, LocationSharing, type Account, type Deliveries, type SharingState } from './delivery'

const REFRESH_MS = 10_000

const all = (state: Deliveries) => [...state.stops, ...state.ready, ...state.preparing]
const numbers = (stops: { number: number }[]) => stops.map((stop) => stop.number).join(', ')

function notify(title: string, body: string) {
  const id = Math.floor(Math.random() * 2 ** 31)
  void LocalNotifications.schedule({ notifications: [{ id, title, body }] }).catch(() => undefined)
}

export function useDeliveries(account: Account, onSignedOut: () => void) {
  const [state, setState] = useState<Deliveries | null>(null)
  const [sharing, setSharing] = useState<SharingState | null>(null)
  const [offline, setOffline] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [removed, setRemoved] = useState<string | null>(null)

  const shown = useRef<Deliveries | null>(null)
  const sharingRef = useRef<LocationSharing | null>(null)
  const acting = useRef(false)
  const loadedAt = useRef(0)
  // Encerrados aqui, mesmo que a resposta do servidor tenha se perdido.
  const closed = useRef(new Set<number>())

  const show = useCallback((next: Deliveries) => {
    const before = shown.current
    if (before) {
      const known = new Set(all(before).map((stop) => stop.id))
      const added = all(next).filter((stop) => !known.has(stop.id))
      if (added.length) notify('Pedido para você', `Pedido ${numbers(added)}`)
      const kept = new Set(all(next).map((stop) => stop.id))
      const gone = before.stops.filter((stop) => !kept.has(stop.id) && !closed.current.has(stop.id))
      if (gone.length) {
        const text = `Pedido ${numbers(gone)} não está mais na sua saída. Fale com o restaurante antes de entregar.`
        setRemoved(text)
        notify('Entrega retirada', text)
      }
    }
    shown.current = next
    setState(next)
    setOffline(false)
    for (const stop of next.ready) closed.current.delete(stop.id)
    if (next.stops.length && !next.simulated_location) sharingRef.current?.start()
    else sharingRef.current?.stop()
  }, [])

  const fail = useCallback(
    (cause: unknown) => {
      if (cause instanceof ApiError && cause.status === 401) {
        sharingRef.current?.stop()
        onSignedOut()
      }
      return cause instanceof ApiError ? cause.message : 'Algo deu errado. Tente de novo.'
    },
    [onSignedOut],
  )

  const refresh = useCallback(async () => {
    loadedAt.current = Date.now()
    const startedAt = loadedAt.current
    try {
      const next = await call<Deliveries>(account, 'GET', '')
      // Uma ação feita enquanto isso já mostrou algo mais novo.
      if (!acting.current && startedAt === loadedAt.current) show(next)
    } catch (cause) {
      fail(cause)
      setOffline(true)
    }
  }, [account, show, fail])

  useEffect(() => {
    const refreshIfOld = () => {
      if (!acting.current && Date.now() - loadedAt.current >= REFRESH_MS - 500) void refresh()
    }
    const instance = new LocationSharing(account, setSharing, refreshIfOld)
    sharingRef.current = instance
    void LocalNotifications.requestPermissions().catch(() => undefined)
    void refresh()
    const timer = setInterval(refreshIfOld, REFRESH_MS)
    const back = () => document.visibilityState === 'visible' && refreshIfOld()
    document.addEventListener('visibilitychange', back)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', back)
      instance.stop()
    }
  }, [account, refresh])

  /** `closing` é o pedido que o próprio entregador está encerrando. */
  async function act(method: string, path: string, data?: unknown, closing?: number): Promise<boolean> {
    if (acting.current) return false
    acting.current = true
    if (closing) closed.current.add(closing)
    let failed = false
    setBusy(true)
    setError(null)
    try {
      const next = await call<Deliveries>(account, method, path, data)
      loadedAt.current = Date.now()
      show(next)
      return true
    } catch (cause) {
      setError(fail(cause))
      failed = true
      return false
    } finally {
      acting.current = false
      setBusy(false)
      // Depois de um erro, a lista pode ter mudado no servidor.
      if (failed) void refresh()
    }
  }

  return {
    state,
    sharing,
    offline,
    busy,
    error,
    removed,
    act,
    dismissRemoved: () => setRemoved(null),
    retryLocation: () => sharingRef.current?.restart(),
  }
}
