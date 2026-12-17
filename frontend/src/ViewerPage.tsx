import { useEffect, useState } from 'react'
import { ApiError, request, type Summary, type View } from './api'
import { LiveMap } from './shared/LiveMap'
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
