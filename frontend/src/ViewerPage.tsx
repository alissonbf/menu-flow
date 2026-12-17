import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, useRef, useState } from 'react'
import { ApiError, request, type Summary, type View } from './api'
import { Masthead, Notice } from './shared/ui'

const POLL_MS = 3_000
const ENDED_POLL_MS = 30_000 // o entregador ainda pode iniciar de novo
const STALE_SECONDS = 20

function duration(seconds: number | null) {
  if (seconds === null) return '—'
  const minutes = Math.floor(seconds / 60)
  return minutes > 0 ? `${minutes} min ${seconds % 60} s` : `${seconds} s`
}

function percent(value: number) {
  return `${Math.round(value * 100)}%`
}

function LiveMap({ position }: { position: View['position'] }) {
  const container = useRef<HTMLDivElement>(null)
  const layers = useRef<{ map: L.Map; dot: L.CircleMarker; area: L.Circle } | null>(null)

  useEffect(() => {
    const map = L.map(container.current!)
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(map)
    // O Leaflet pinta com atributos do SVG, que não aceitam var(): lê o valor do tema.
    const theme = getComputedStyle(document.documentElement)
    const accent = theme.getPropertyValue('--color-accent').trim()
    const border = theme.getPropertyValue('--color-surface').trim()
    const area = L.circle([0, 0], { radius: 0, weight: 1, color: accent })
    const dot = L.circleMarker([0, 0], { radius: 9, color: border, fillColor: accent, fillOpacity: 1 })
    layers.current = { map, dot, area }
    return () => {
      map.remove()
      layers.current = null
    }
  }, [])

  useEffect(() => {
    if (!layers.current || !position) return
    const { map, dot, area } = layers.current
    const point: L.LatLngTuple = [position.lat, position.lng]
    area.setLatLng(point).setRadius(position.accuracy)
    dot.setLatLng(point)
    if (!map.hasLayer(dot)) {
      map.setView(point, 16)
      area.addTo(map)
      dot.addTo(map)
    } else {
      map.panTo(point)
    }
  }, [position])

  return <div className="map" ref={container} />
}

function Report({ summary }: { summary: Summary }) {
  return (
    <>
      <dl>
        <dt>Tempo de teste</dt>
        <dd>{duration(summary.active_seconds)}</dd>
        <dt>Posições recebidas</dt>
        <dd>{summary.positions}</dd>
        <dt>Interrupções (mais de 15 s)</dt>
        <dd>
          {summary.gaps.length} ({duration(summary.gap_seconds_total)} no total)
        </dd>
        <dt>Precisão típica</dt>
        <dd>{summary.median_accuracy_m === null ? '—' : `${summary.median_accuracy_m} m`}</dd>
        <dt>Maior tempo sem GPS novo</dt>
        <dd>{duration(summary.max_fix_age_seconds)}</dd>
        <dt>Maior atraso de envio</dt>
        <dd>{duration(summary.max_delivery_delay_seconds)}</dd>
        <dt>Saídas da página</dt>
        <dd>{summary.hidden_count}</dd>
        <dt>Bloqueio de tela perdido</dt>
        <dd>{summary.wake_lock_losses}</dd>
        <dt>Recarregamentos</dt>
        <dd>{summary.page_reloads}</dd>
        <dt>Erros do GPS</dt>
        <dd>{summary.geo_errors}</dd>
        <dt>Bateria (início e fim)</dt>
        <dd>
          {summary.battery_start === null || summary.battery_end === null
            ? 'não informada'
            : `${percent(summary.battery_start)} / ${percent(summary.battery_end)}`}
        </dd>
      </dl>
      {summary.gaps.length > 0 && (
        <ul>
          {summary.gaps.map((gap) => (
            <li key={gap.started_at}>
              {new Date(gap.started_at).toLocaleTimeString('pt-BR')}: {duration(gap.seconds)} sem envio
              {gap.page_hidden ? ', com a página em segundo plano ou a tela apagada' : ''}
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

export function ViewerPage({ token }: { token: string }) {
  const [view, setView] = useState<View | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let timer: number
    let cancelled = false
    let delay = POLL_MS
    async function poll() {
      try {
        const next = await request<View>(`/api/viewer/${token}`)
        if (cancelled) return
        setView(next)
        delay = next.summary.ended ? ENDED_POLL_MS : POLL_MS
        setError(null)
      } catch (cause) {
        if (cancelled) return
        if (cause instanceof ApiError && cause.status === 404) {
          setError('Teste não encontrado.')
          return
        }
        setError('Sem conexão. Tentando de novo.')
      }
      timer = window.setTimeout(poll, delay)
    }
    void poll()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [token])

  const position = view?.position ?? null
  const ended = view?.summary.ended ?? false
  const stale = position !== null && !ended && position.age_seconds > STALE_SECONDS

  return (
    <>
      <Masthead title="Acompanhar entregador" />
      <main className="page">
        {error && (
          <Notice tone="danger" role="alert">
            {error}
          </Notice>
        )}
        {view && (
          <Notice tone={stale ? 'attention' : position && !ended ? 'success' : 'neutral'}>
            {ended
              ? 'Teste encerrado'
              : position
                ? `${stale ? 'Sem sinal: última posição' : 'Ao vivo: atualizado'} há ${duration(position.age_seconds)}`
                : 'Aguardando a primeira posição'}
          </Notice>
        )}
        <LiveMap position={position} />
        {view && (
          <section>
            <h2>Resultado do teste</h2>
            <Report summary={view.summary} />
            <a href={`/api/viewer/${token}/events.csv`} download>
              Baixar dados (CSV)
            </a>
          </section>
        )}
      </main>
    </>
  )
}
