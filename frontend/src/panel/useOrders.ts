import { useCallback, useEffect, useRef, useState } from 'react'
import { call, type Orders } from './api'

/** Consulta os pedidos a cada 5 segundos e toca enquanto houver algum sem resposta. */
export function useOrders() {
  const [orders, setOrders] = useState<Orders | null>(null)
  const [offline, setOffline] = useState(false)
  const [muted, setMuted] = useState(false)
  const sequence = useRef({ started: 0, shown: 0 })
  const audio = useRef<AudioContext | null>(null)

  const reload = useCallback(async () => {
    const mine = ++sequence.current.started
    try {
      const next = await call<Orders>('GET', '/orders')
      // Descarta a resposta de uma consulta feita antes de outra já exibida.
      if (mine < sequence.current.shown) return
      sequence.current.shown = mine
      setOrders(next)
      setOffline(false)
    } catch {
      setOffline(true)
    }
  }, [])

  useEffect(() => {
    reload()
    const ticker = new Worker(new URL('./ticker.ts', import.meta.url), { type: 'module' })
    ticker.onmessage = reload
    return () => ticker.terminate()
  }, [reload])

  useEffect(() => {
    // O navegador só libera o som depois de um clique ou tecla na página.
    const context = new AudioContext()
    audio.current = context
    const check = () => setMuted(context.state !== 'running')
    const unlock = () => context.resume().then(check, check)
    context.onstatechange = check
    check()
    document.addEventListener('pointerdown', unlock)
    document.addEventListener('keydown', unlock)
    return () => {
      document.removeEventListener('pointerdown', unlock)
      document.removeEventListener('keydown', unlock)
      context.onstatechange = null
      audio.current = null
      context.close()
    }
  }, [])

  const waiting = orders?.active.filter((order) => order.status === 'paid').length ?? 0
  useEffect(() => {
    // Roda a cada consulta, então o aviso se repete até alguém responder.
    if (waiting && audio.current?.state === 'running') ring(audio.current)
  }, [orders, waiting])
  useEffect(() => {
    document.title = waiting ? `(${waiting}) Novo pedido` : 'menu-flow'
    return () => {
      document.title = 'menu-flow'
    }
  }, [waiting])

  return { orders, offline, muted, waiting, reload }
}

function ring(context: AudioContext) {
  for (const [index, frequency] of [880, 1175, 880, 1175].entries()) {
    const start = context.currentTime + index * 0.22
    const tone = context.createOscillator()
    const volume = context.createGain()
    tone.frequency.value = frequency
    volume.gain.setValueAtTime(0.35, start)
    volume.gain.exponentialRampToValueAtTime(0.001, start + 0.2)
    tone.connect(volume).connect(context.destination)
    tone.start(start)
    tone.stop(start + 0.2)
  }
}
